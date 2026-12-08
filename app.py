import os
import time
from flask import Flask, request, jsonify, session, send_file
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

from database.db_connection import get_db, init_db
from auth.role_auth import require_role
from scaler.telemetry import classify_workload
from scaler.predictor import HybridPredictor
from scaler.optimizer import compute_optimal_warm_pool, PRICE_PER_GB_SEC
from scaler.pool_manager import ContainerPoolManager

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "serverless-pulse-dev-secret")
CORS(app, supports_credentials=True)

init_db()

telemetry_history = {}
predictions_history = {}
runtime_stats = {}
predictor = HybridPredictor()
pool_mgr = ContainerPoolManager()
step_counter = 0


def _sync_function_state():
    conn = get_db()
    rows = conn.execute("SELECT * FROM functions").fetchall()
    conn.close()
    for r in rows:
        fid = r["function_id"]
        telemetry_history.setdefault(fid, [])
        predictions_history.setdefault(fid, [])
        runtime_stats.setdefault(fid, {
            "invocations": 0,
            "cold_starts": 0,
            "sla_violations": 0,
            "latencies": [],
            "cost_usd": 0.0,
            "class": r["workload_class"],
            "tau": 180,
        })


_sync_function_state()


@app.route("/health")
def health():
    return jsonify({"status": "healthy", "service": "ServerlessPulse Control Plane"})


@app.route("/api/auth/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    if not name or not email or len(password) < 6:
        return jsonify({"error": "Name, valid email, and password (min 6 chars) required"}), 400
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'developer')",
            (name, email, generate_password_hash(password)),
        )
        conn.commit()
    except Exception:
        conn.close()
        return jsonify({"error": "Email already registered"}), 409
    conn.close()
    return jsonify({"message": "Registered successfully"}), 201


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid credentials"}), 401
    session["user_email"] = user["email"]
    session["role"] = user["role"]
    return jsonify({"email": user["email"], "name": user["name"], "role": user["role"]})


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"})


@app.route("/api/functions", methods=["GET"])
def list_functions():
    _sync_function_state()
    conn = get_db()
    rows = [dict(r) for r in conn.execute("SELECT * FROM functions").fetchall()]
    conn.close()
    return jsonify(rows)


@app.route("/api/functions/register", methods=["POST"])
@require_role("admin", "developer")
def register_function():
    data = request.get_json() or {}
    fid = data.get("function_id", "").strip()
    route = data.get("route_path", f"/api/{fid}")
    mem = int(data.get("memory_mb", 256))
    sla = int(data.get("sla_target_ms", 200))
    cold = float(data.get("profiled_cold_ms", 500.0))
    exec_ms = float(data.get("profiled_exec_ms", 45.0))
    if not fid or mem not in (128, 256, 512, 1024, 2048):
        return jsonify({"error": "Invalid function_id or memory tier"}), 400
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO functions VALUES (?, ?, 'python3.11', ?, ?, ?, ?, 'PERIODIC', 50)",
        (fid, route, mem, sla, cold, exec_ms),
    )
    conn.execute(
        "INSERT INTO audit_logs (user_email, action, details) VALUES (?, 'REGISTER_FUNCTION', ?)",
        (session.get("user_email"), f"Registered {fid} ({mem}MB)"),
    )
    conn.commit()
    conn.close()
    _sync_function_state()
    return jsonify({"message": f"Function {fid} registered"}), 201


@app.route("/api/invoke/<fn_id>", methods=["POST"])
def invoke_function(fn_id):
    _sync_function_state()
    conn = get_db()
    fn = conn.execute("SELECT * FROM functions WHERE function_id = ?", (fn_id,)).fetchone()
    conn.close()
    if not fn:
        return jsonify({"error": "Function not found"}), 404

    s = runtime_stats[fn_id]
    is_cold, latency_ms = pool_mgr.invoke(fn_id, fn["profiled_cold_ms"], fn["profiled_exec_ms"], s["tau"])
    s["invocations"] += 1
    if is_cold:
        s["cold_starts"] += 1
    if latency_ms > fn["sla_target_ms"]:
        s["sla_violations"] += 1
    s["latencies"].append(latency_ms)

    mem_gb = fn["memory_mb"] / 1024.0
    s["cost_usd"] += mem_gb * (latency_ms / 1000.0) * PRICE_PER_GB_SEC
    return jsonify({"function_id": fn_id, "cold_start": is_cold, "latency_ms": latency_ms})


@app.route("/api/scaler/tick", methods=["POST"])
def scaler_tick():
    global step_counter
    step_counter += 1
    _sync_function_state()
    payload = request.get_json(silent=True) or {}
    arrivals_map = payload.get("arrivals", {})

    conn = get_db()
    fns = conn.execute("SELECT * FROM functions").fetchall()
    t0 = time.perf_counter()
    summary = {}

    for fn in fns:
        fid = fn["function_id"]
        actual_rpm = float(arrivals_map.get(fid, 0.0))
        telemetry_history[fid].append(actual_rpm)
        hist = telemetry_history[fid]

        w_class = classify_workload(hist)
        runtime_stats[fid]["class"] = w_class
        conn.execute("UPDATE functions SET workload_class = ? WHERE function_id = ?", (w_class, fid))

        if len(hist) >= 20 and step_counter % 15 == 0:
            predictor.fit(fid, hist)

        fc = predictor.predict_next(fid, hist, step_counter)
        pred_rpm = fc["predicted"]
        predictions_history[fid].append(pred_rpm)

        opt_w, tau = compute_optimal_warm_pool(
            pred_rpm, fn["memory_mb"], fn["profiled_cold_ms"], fn["profiled_exec_ms"], w_class, max_pool=fn["max_warm_pool"]
        )
        runtime_stats[fid]["tau"] = tau

        mem_gb = fn["memory_mb"] / 1024.0
        before_counts = pool_mgr.get_counts(fid)
        idle_cost = before_counts["total"] * mem_gb * 60.0 * PRICE_PER_GB_SEC
        runtime_stats[fid]["cost_usd"] += idle_cost

        prev_w, new_w = pool_mgr.prewarm(fid, opt_w, tau, cascade=True)
        if new_w > prev_w:
            conn.execute(
                "INSERT INTO scaling_events (step_idx, function_id, event_type, prev_warm, new_warm, predicted_load, cost_delta_usd) VALUES (?, ?, 'PREDICTIVE_PREWARM', ?, ?, ?, ?)",
                (step_counter, fid, prev_w, new_w, pred_rpm, round(idle_cost, 6)),
            )

        conn.execute(
            "INSERT INTO telemetry_1m (function_id, step_idx, invocations, cold_starts, avg_exec_ms, p95_latency_ms, est_cost_usd) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (fid, step_counter, int(actual_rpm), runtime_stats[fid]["cold_starts"], fn["profiled_exec_ms"], fn["sla_target_ms"], round(runtime_stats[fid]["cost_usd"], 6)),
        )

        summary[fid] = {
            "actual": actual_rpm,
            "predicted": pred_rpm,
            "class": w_class,
            "warm_containers": new_w,
            "tau_sec": tau,
        }

    conn.commit()
    conn.close()
    decision_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return jsonify({"step": step_counter, "decision_latency_ms": decision_ms, "functions": summary})


@app.route("/api/analytics/overview")
def analytics_overview():
    _sync_function_state()
    total_inv = sum(s["invocations"] for s in runtime_stats.values())
    total_cold = sum(s["cold_starts"] for s in runtime_stats.values())
    total_viol = sum(s["sla_violations"] for s in runtime_stats.values())
    total_cost = sum(s["cost_usd"] for s in runtime_stats.values())
    csr = round((total_cold / total_inv) * 100, 2) if total_inv else 0.0
    svr = round((total_viol / total_inv) * 100, 2) if total_inv else 0.0

    fn_map = {}
    for fid, s in runtime_stats.items():
        lats = sorted(s["latencies"])
        p95 = lats[int(0.95 * len(lats))] if lats else 0.0
        fn_map[fid] = {
            "class": s["class"],
            "invocations": s["invocations"],
            "cold_starts": s["cold_starts"],
            "p95_ms": round(p95, 1),
            "warm_pool": pool_mgr.get_counts(fid)["total"],
            "tau_sec": s["tau"],
            "cost_usd": round(s["cost_usd"], 5),
        }

    conn = get_db()
    logs = [dict(r) for r in conn.execute("SELECT * FROM scaling_events ORDER BY event_id DESC LIMIT 12").fetchall()]
    conn.close()

    return jsonify({
        "total_invocations": total_inv,
        "cold_start_rate": csr,
        "sla_violation_rate": svr,
        "total_cost_usd": round(total_cost, 5),
        "functions": fn_map,
        "series": {
            "actual": telemetry_history.get("product-search", [])[-40:],
            "predicted": predictions_history.get("product-search", [])[-40:],
        },
        "logs": logs,
    })


@app.route("/")
def index():
    dash_path = os.path.join(os.path.dirname(__file__), "frontend", "dashboard.html")
    return send_file(dash_path)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
