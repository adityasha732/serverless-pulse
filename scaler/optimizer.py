import numpy as np
from scipy.stats import poisson

PRICE_PER_GB_SEC = 0.0000166667


def compute_optimal_warm_pool(
    predicted_rpm: float,
    memory_mb: int,
    cold_start_ms: float,
    exec_ms: float,
    workload_class: str = "PERIODIC",
    sla_penalty_usd: float = 0.00045,
    max_pool: int = 50,
) -> tuple[int, int]:
    """
    Solves Equation (4.5) via Poisson arrival tail probabilities to find
    cost-optimal warm container pool W* and adaptive keep-alive timeout tau_f.
    """
    if workload_class == "SPORADIC" or predicted_rpm <= 0.25:
        return 0, 90

    mem_gb = memory_mb / 1024.0
    cold_sec = cold_start_ms / 1000.0
    exec_sec = max(exec_ms / 1000.0, 0.01)
    interval_sec = 60.0

    marginal_idle_cost = mem_gb * interval_sec * PRICE_PER_GB_SEC
    per_cold_penalty = (mem_gb * cold_sec * PRICE_PER_GB_SEC) + sla_penalty_usd
    cap_per_container = max(1.0, (interval_sec / exec_sec) * 0.25)

    optimal_w = 0
    for w in range(max_pool):
        current_cap = int(np.floor(w * cap_per_container))
        overflow_prob = float(poisson.sf(current_cap, mu=predicted_rpm))
        expected_marginal_savings = overflow_prob * per_cold_penalty
        if expected_marginal_savings > marginal_idle_cost:
            optimal_w = w + 1
        else:
            break

    if predicted_rpm >= 2.0 and optimal_w == 0:
        optimal_w = 1

    raw_tau = (1.0 / (predicted_rpm + 1e-3)) * 180.0
    adaptive_tau = int(np.clip(raw_tau, 60, 600))
    return optimal_w, adaptive_tau
