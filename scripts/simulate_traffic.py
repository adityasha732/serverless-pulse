import time
import math
import random
import requests

BASE = "http://127.0.0.1:5000"

print("Starting workload trace simulation against", BASE)
for step in range(1, 120):
    diurnal = max(1, int(12 + 10 * math.sin(step / 6.0)))
    burst = 18 if 35 <= step <= 45 else 0

    arrivals = {
        "auth-service": diurnal + random.randint(0, 3),
        "product-search": diurnal + burst + random.randint(0, 4),
        "checkout-dag": max(1, diurnal // 3),
        "webhook-sync": 2 if step % 9 == 0 else 0,
    }

    tick_res = requests.post(f"{BASE}/api/scaler/tick", json={"arrivals": arrivals}).json()

    for fn_id, count in arrivals.items():
        for _ in range(count):
            requests.post(f"{BASE}/api/invoke/{fn_id}")

    print(
        f"[Tick {step:03d}] Decision Latency: {tick_res['decision_latency_ms']} ms | "
        f"product-search actual={arrivals['product-search']} pred={tick_res['functions']['product-search']['predicted']} "
        f"pool={tick_res['functions']['product-search']['warm_containers']}"
    )
    time.sleep(1.0)
