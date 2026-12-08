CREATE DATABASE IF NOT EXISTS serverless_autoscaler CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE serverless_autoscaler;

CREATE TABLE IF NOT EXISTS functions (
    function_id VARCHAR(64) PRIMARY KEY,
    route_path VARCHAR(128) NOT NULL,
    runtime VARCHAR(32) NOT NULL DEFAULT 'python3.11',
    memory_mb INT NOT NULL DEFAULT 256,
    sla_target_ms INT NOT NULL DEFAULT 200,
    profiled_cold_ms FLOAT NOT NULL DEFAULT 500.0,
    profiled_exec_ms FLOAT NOT NULL DEFAULT 45.0,
    workload_class ENUM('PERIODIC', 'BURSTY', 'SPORADIC') DEFAULT 'PERIODIC',
    max_warm_pool INT NOT NULL DEFAULT 50,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS function_dag_edges (
    edge_id INT AUTO_INCREMENT PRIMARY KEY,
    parent_id VARCHAR(64) NOT NULL,
    child_id VARCHAR(64) NOT NULL,
    invocation_prob FLOAT NOT NULL DEFAULT 1.0,
    FOREIGN KEY (parent_id) REFERENCES functions(function_id) ON DELETE CASCADE,
    FOREIGN KEY (child_id) REFERENCES functions(function_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS telemetry_1m (
    record_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    function_id VARCHAR(64) NOT NULL,
    bucket_ts DATETIME NOT NULL,
    invocations INT NOT NULL DEFAULT 0,
    cold_starts INT NOT NULL DEFAULT 0,
    avg_exec_ms FLOAT NOT NULL DEFAULT 0.0,
    p95_latency_ms FLOAT NOT NULL DEFAULT 0.0,
    est_cost_usd DECIMAL(10, 6) NOT NULL DEFAULT 0.000000,
    UNIQUE KEY uq_fn_bucket (function_id, bucket_ts),
    FOREIGN KEY (function_id) REFERENCES functions(function_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS predictions (
    pred_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    function_id VARCHAR(64) NOT NULL,
    target_ts DATETIME NOT NULL,
    predicted_lambda FLOAT NOT NULL,
    lower_bound FLOAT NOT NULL,
    upper_bound FLOAT NOT NULL,
    sarima_component FLOAT NOT NULL,
    lgbm_residual FLOAT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (function_id) REFERENCES functions(function_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS container_pool (
    container_id VARCHAR(64) PRIMARY KEY,
    function_id VARCHAR(64) NOT NULL,
    state ENUM('PENDING_WARM', 'WARM_IDLE', 'BUSY', 'EVICTED') NOT NULL,
    spawned_at DATETIME NOT NULL,
    last_used_at DATETIME NOT NULL,
    expires_at DATETIME NOT NULL,
    FOREIGN KEY (function_id) REFERENCES functions(function_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS scaling_events (
    event_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    function_id VARCHAR(64) NOT NULL,
    event_type VARCHAR(32) NOT NULL,
    prev_warm INT NOT NULL,
    new_warm INT NOT NULL,
    predicted_load FLOAT NOT NULL,
    cost_delta_usd DECIMAL(10, 6) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (function_id) REFERENCES functions(function_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(120) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'developer') NOT NULL DEFAULT 'developer',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    action VARCHAR(128) NOT NULL,
    details TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
