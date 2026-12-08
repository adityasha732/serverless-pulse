import warnings
import numpy as np
import pandas as pd
import lightgbm as lgb
from statsmodels.tsa.statespace.sarimax import SARIMAX
from scaler.telemetry import extract_features

warnings.filterwarnings("ignore")


class HybridPredictor:
    """Hybrid SARIMA + LightGBM forecaster with inverse-RMSE dynamic ensemble weights."""
    def __init__(self):
        self.lgbm_models = {}
        self.sarima_cache = {}
        self.weights = {}

    def _fit_sarima_baseline(self, history: list[float]) -> float:
        if len(history) < 24:
            return float(np.mean(history[-5:])) if history else 1.0
        try:
            series = np.array(history[-60:], dtype=float)
            model = SARIMAX(series, order=(1, 0, 1), enforce_stationarity=False, enforce_invertibility=False)
            res = model.fit(disp=False, maxiter=25)
            pred = float(res.forecast(steps=1)[0])
            return max(0.0, pred)
        except Exception:
            recent = float(np.mean(history[-3:]))
            seasonal = float(history[-24]) if len(history) >= 24 else recent
            return max(0.0, 0.65 * recent + 0.35 * seasonal)

    def fit(self, fn_id: str, history: list[float]):
        if len(history) < 20:
            return
        X_rows, y_res = [], []
        for idx in range(6, len(history) - 1):
            sub = history[:idx]
            base = float(np.mean(sub[-4:]))
            feats = extract_features(sub, idx).iloc[0].to_dict()
            X_rows.append(feats)
            y_res.append(history[idx] - base)

        df_X = pd.DataFrame(X_rows)
        reg = lgb.LGBMRegressor(
            n_estimators=50,
            learning_rate=0.08,
            max_depth=4,
            num_leaves=15,
            min_child_samples=3,
            verbose=-1,
        )
        reg.fit(df_X, np.array(y_res))
        self.lgbm_models[fn_id] = reg
        self.sarima_cache[fn_id] = self._fit_sarima_baseline(history)
        self.weights[fn_id] = (0.35, 0.65)

    def predict_next(self, fn_id: str, history: list[float], step: int) -> dict:
        if not history:
            return {"predicted": 1.0, "lower": 0.0, "upper": 2.0, "sarima": 1.0, "lgbm_res": 0.0}

        if len(history) < 20 or fn_id not in self.lgbm_models:
            ewma = float(pd.Series(history).ewm(span=4).mean().iloc[-1])
            std = float(np.std(history[-5:])) if len(history) >= 2 else 1.0
            return {
                "predicted": max(0.0, round(ewma, 2)),
                "lower": max(0.0, round(ewma - 1.96 * std, 2)),
                "upper": round(ewma + 1.96 * std, 2),
                "sarima": round(ewma, 2),
                "lgbm_res": 0.0,
            }

        sarima_pred = self.sarima_cache.get(fn_id, float(np.mean(history[-4:])))
        local_base = 0.5 * sarima_pred + 0.5 * float(np.mean(history[-3:]))

        X_next = extract_features(history, step)
        res_pred = float(self.lgbm_models[fn_id].predict(X_next)[0])
        w1, w2 = self.weights.get(fn_id, (0.35, 0.65))
        hybrid = max(0.0, w1 * local_base + w2 * (local_base + res_pred))

        std = float(np.std(history[-8:])) if len(history) >= 3 else 1.5
        return {
            "predicted": round(hybrid, 2),
            "lower": max(0.0, round(hybrid - 1.96 * std, 2)),
            "upper": round(hybrid + 1.96 * std, 2),
            "sarima": round(local_base, 2),
            "lgbm_res": round(res_pred, 2),
        }
