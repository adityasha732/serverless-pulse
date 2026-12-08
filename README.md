# ServerlessPulse: Workload-Aware Predictive Auto-Scaling for Cost-Effective Serverless Web Applications

## Project Architecture & Modules
- `app.py`: Full Flask REST API control plane, telemetry ingestion, predictive scheduler, RBAC authentication, and embedded interactive dashboard.
- `scaler/telemetry.py`: 1-minute metric aggregation, sliding-window lag/rolling feature extraction, and automated `PERIODIC` / `BURSTY` / `SPORADIC` workload classification.
- `scaler/predictor.py`: Hybrid SARIMA + LightGBM demand forecaster with EWMA cold-start fallback and inverse-RMSE dynamic ensemble weighting.
- `scaler/optimizer.py`: Marginal cost-utility Poisson tail solver and adaptive keep-alive timeout optimizer.
- `scaler/pool_manager.py`: Thread-safe container pool manager, DAG downstream cascading pre-warmer, and reactive flash-crowd fallback controller.
- `database/schema.sql` & `database/db_connection.py`: Complete MySQL 8.0 relational DDL schema + zero-config SQLite persistence so the project runs out-of-the-box without external setup.
- `auth/role_auth.py`: Salted password hashing (`scrypt`), session management, and RBAC route decorators (`admin` vs `developer`).
- `frontend/`: Complete React 19 + Vite + Chart.js source code (`App.jsx`).
- `tests/`: Automated verification suite covering classifier, hybrid predictor, cost optimizer, and DAG cascade.

## Quick Start (Zero External DB Setup Required)
1. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the Control Plane & Web Dashboard (Terminal 1):
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser (Default demo login: `admin@serverlesspulse.io` / `Admin@1234`).
3. Run the Workload Trace Simulator & Baseline Benchmark (Terminal 2):
   ```bash
   python scripts/simulate_traffic.py
   ```
4. Run the Automated Test Suite:
   ```bash
   python tests/run_all_tests.py
   ```
