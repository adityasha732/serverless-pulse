import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import math
from scaler.telemetry import classify_workload
from scaler.predictor import HybridPredictor
from scaler.optimizer import compute_optimal_warm_pool
from scaler.pool_manager import ContainerPoolManager
from database.db_connection import init_db


def test_classifier():
    periodic = [15 + 10 * math.sin(2 * math.pi * i / 24) for i in range(72)]
    sporadic = [0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0]
    bursty = [2, 2, 3, 2, 45, 3, 2, 2, 50, 2, 2, 3]
    assert classify_workload(periodic) == "PERIODIC"
    assert classify_workload(sporadic) == "SPORADIC"
    assert classify_workload(bursty) == "BURSTY"
    print("[PASS] test_classifier")


def test_hybrid_predictor():
    pred = HybridPredictor()
    hist = [10 + 8 * math.sin(i / 4.0) for i in range(40)]
    pred.fit("test-fn", hist)
    out = pred.predict_next("test-fn", hist, 41)
    assert out["predicted"] >= 0
    print(f"[PASS] test_hybrid_predictor -> forecast={out['predicted']}")


def test_cost_optimizer():
    w_high, tau_high = compute_optimal_warm_pool(25.0, 512, 620.0, 60.0, "PERIODIC")
    w_sporadic, tau_sporadic = compute_optimal_warm_pool(25.0, 512, 620.0, 60.0, "SPORADIC")
    assert w_high >= 1
    assert w_sporadic == 0
    print(f"[PASS] test_cost_optimizer -> periodic W*={w_high} (tau={tau_high}s), sporadic W*={w_sporadic}")


def test_pool_and_dag_cascade():
    init_db()
    mgr = ContainerPoolManager()
    prev_w, new_w = mgr.prewarm("checkout-dag", 3, 180, cascade=True)
    assert new_w == 3
    child_counts = mgr.get_counts("auth-service")
    assert child_counts["total"] == 3
    is_cold, lat = mgr.invoke("checkout-dag", 850.0, 85.0, 180)
    assert is_cold is False and lat == 85.0
    print("[PASS] test_pool_and_dag_cascade")


if __name__ == "__main__":
    test_classifier()
    test_hybrid_predictor()
    test_cost_optimizer()
    test_pool_and_dag_cascade()
    print("\nAll tests passed successfully!")
