import os
import sqlite3
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

load_dotenv()

SQLITE_PATH = os.path.join(os.path.dirname(__file__), "serverless_autoscaler.db")


def get_db():
    """Returns a SQLite connection configured with row factory for zero-setup portability."""
    conn = sqlite3.connect(SQLITE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript('''
    CREATE TABLE IF NOT EXISTS functions (
        function_id TEXT PRIMARY KEY,
        route_path TEXT NOT NULL,
        runtime TEXT NOT NULL DEFAULT 'python3.11',
        memory_mb INTEGER NOT NULL DEFAULT 256,
        sla_target_ms INTEGER NOT NULL DEFAULT 200,
        profiled_cold_ms REAL NOT NULL DEFAULT 500.0,
        profiled_exec_ms REAL NOT NULL DEFAULT 45.0,
        workload_class TEXT DEFAULT 'PERIODIC',
        max_warm_pool INTEGER NOT NULL DEFAULT 50
    );

    CREATE TABLE IF NOT EXISTS function_dag_edges (
        edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
        parent_id TEXT NOT NULL,
        child_id TEXT NOT NULL,
        invocation_prob REAL NOT NULL DEFAULT 1.0
    );

    CREATE TABLE IF NOT EXISTS telemetry_1m (
        record_id INTEGER PRIMARY KEY AUTOINCREMENT,
        function_id TEXT NOT NULL,
        step_idx INTEGER NOT NULL,
        invocations INTEGER NOT NULL DEFAULT 0,
        cold_starts INTEGER NOT NULL DEFAULT 0,
        avg_exec_ms REAL NOT NULL DEFAULT 0.0,
        p95_latency_ms REAL NOT NULL DEFAULT 0.0,
        est_cost_usd REAL NOT NULL DEFAULT 0.0
    );

    CREATE TABLE IF NOT EXISTS scaling_events (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        step_idx INTEGER NOT NULL,
        function_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        prev_warm INTEGER NOT NULL,
        new_warm INTEGER NOT NULL,
        predicted_load REAL NOT NULL,
        cost_delta_usd REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'developer'
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_email TEXT,
        action TEXT NOT NULL,
        details TEXT
    );
    ''')

    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("System Admin", "admin@serverlesspulse.io", generate_password_hash("Admin@1234"), "admin"),
        )
        cur.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            ("Cloud Developer", "dev@serverlesspulse.io", generate_password_hash("Dev@1234"), "developer"),
        )

    default_fns = [
        ("auth-service", "/api/auth/login", "python3.11", 256, 200, 450.0, 45.0, "PERIODIC", 50),
        ("product-search", "/api/catalog/search", "python3.11", 512, 200, 620.0, 60.0, "BURSTY", 50),
        ("checkout-dag", "/api/checkout/process", "python3.11", 512, 250, 850.0, 85.0, "PERIODIC", 50),
        ("webhook-sync", "/api/webhooks/payment", "nodejs20", 128, 500, 400.0, 35.0, "SPORADIC", 20),
    ]
    for fn in default_fns:
        cur.execute(
            "INSERT OR IGNORE INTO functions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", fn
        )

    cur.execute("SELECT COUNT(*) FROM function_dag_edges")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO function_dag_edges (parent_id, child_id, invocation_prob) VALUES ('checkout-dag', 'auth-service', 1.0)")
        cur.execute("INSERT INTO function_dag_edges (parent_id, child_id, invocation_prob) VALUES ('checkout-dag', 'product-search', 0.8)")

    conn.commit()
    conn.close()
