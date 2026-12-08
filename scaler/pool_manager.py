import time
import uuid
import threading
from database.db_connection import get_db


class ContainerPoolManager:
    """Thread-safe sandbox pool manager supporting predictive pre-warming, DAG cascade, and reactive fallback."""
    def __init__(self):
        self.lock = threading.Lock()
        self.pools = {}

    def _get_dag_children(self, parent_id: str) -> list[tuple[str, float]]:
        conn = get_db()
        rows = conn.execute(
            "SELECT child_id, invocation_prob FROM function_dag_edges WHERE parent_id = ?",
            (parent_id,),
        ).fetchall()
        conn.close()
        return [(r["child_id"], float(r["invocation_prob"])) for r in rows]

    def get_counts(self, fn_id: str) -> dict:
        with self.lock:
            now = time.time()
            active = [c for c in self.pools.get(fn_id, []) if c["expires_at"] > now]
            self.pools[fn_id] = active
            idle = sum(1 for c in active if c["state"] == "WARM_IDLE")
            busy = sum(1 for c in active if c["state"] == "BUSY")
            return {"total": len(active), "idle": idle, "busy": busy}

    def prewarm(self, fn_id: str, target_w: int, tau_sec: int, cascade: bool = True) -> tuple[int, int]:
        spawned = 0
        with self.lock:
            now = time.time()
            pool = [c for c in self.pools.get(fn_id, []) if c["expires_at"] > now]
            prev_count = len(pool)
            for c in pool:
                c["expires_at"] = max(c["expires_at"], now + tau_sec)
            deficit = max(0, target_w - prev_count)
            for _ in range(deficit):
                pool.append({
                    "id": str(uuid.uuid4())[:8],
                    "state": "WARM_IDLE",
                    "expires_at": now + tau_sec,
                })
                spawned += 1
            self.pools[fn_id] = pool

        if cascade and spawned > 0:
            for child_id, prob in self._get_dag_children(fn_id):
                child_target = max(1, int(round(target_w * prob)))
                self.prewarm(child_id, child_target, tau_sec, cascade=False)

        return prev_count, prev_count + spawned

    def invoke(self, fn_id: str, cold_ms: float, exec_ms: float, tau_sec: int = 180) -> tuple[bool, float]:
        with self.lock:
            now = time.time()
            pool = [c for c in self.pools.get(fn_id, []) if c["expires_at"] > now]
            warm_container = next((c for c in pool if c["state"] == "WARM_IDLE"), None)

            if warm_container:
                warm_container["expires_at"] = now + tau_sec
                self.pools[fn_id] = pool
                return False, round(exec_ms, 2)

            pool.append({
                "id": str(uuid.uuid4())[:8],
                "state": "WARM_IDLE",
                "expires_at": now + tau_sec,
            })
            self.pools[fn_id] = pool
            return True, round(cold_ms + exec_ms, 2)
