import numpy as np
import pandas as pd


def classify_workload(series: list[float]) -> str:
    """Classifies function arrival series into PERIODIC, BURSTY, or SPORADIC using CV and ACF."""
    if len(series) < 8:
        return "PERIODIC"
    arr = np.array(series, dtype=float)
    mean_val = float(np.mean(arr))
    if mean_val < 0.5:
        return "SPORADIC"

    cv = float(np.std(arr) / (mean_val + 1e-6))
    lag = min(24, len(arr) // 2)
    if lag >= 2 and np.std(arr[:-lag]) > 0 and np.std(arr[lag:]) > 0:
        acf = float(np.corrcoef(arr[:-lag], arr[lag:])[0, 1])
    else:
        acf = 0.0

    if acf > 0.6:
        return "PERIODIC"
    if cv > 1.2:
        return "BURSTY"
    return "PERIODIC"


def extract_features(history: list[float], step: int) -> pd.DataFrame:
    """Builds sliding-window lag, rolling volatility, and cyclical trigonometric features."""
    s = pd.Series(history if len(history) > 0 else [0.0])
    row = {
        "lag_1": float(s.iloc[-1]) if len(s) >= 1 else 0.0,
        "lag_2": float(s.iloc[-2]) if len(s) >= 2 else 0.0,
        "lag_3": float(s.iloc[-3]) if len(s) >= 3 else 0.0,
        "lag_5": float(s.iloc[-5]) if len(s) >= 5 else 0.0,
        "lag_15": float(s.iloc[-15]) if len(s) >= 15 else float(s.mean()),
        "roll_mean_5": float(s.tail(5).mean()),
        "roll_std_5": float(s.tail(5).std()) if len(s) >= 2 else 0.0,
        "roll_mean_15": float(s.tail(15).mean()),
        "hour_sin": float(np.sin(2 * np.pi * (step % 1440) / 1440.0)),
        "hour_cos": float(np.cos(2 * np.pi * (step % 1440) / 1440.0)),
    }
    return pd.DataFrame([row])
