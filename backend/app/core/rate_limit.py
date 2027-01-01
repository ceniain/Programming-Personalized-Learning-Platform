"""轻量限流：优先 Redis 计数，不可用时进程内内存降级。"""
import time
from threading import Lock

from app.db.redis import redis_client


class RateLimiter:
    def __init__(self) -> None:
        self._mem: dict[str, tuple[float, float]] = {}  # key -> (count, expire_at)
        self._lock = Lock()

    def incr(self, key: str, window_seconds: int) -> int:
        c = redis_client.client
        if c is not None:
            try:
                n = int(c.incr(key))
                if n == 1:
                    c.expire(key, window_seconds)
                return n
            except Exception:
                pass
        now = time.time()
        with self._lock:
            count, exp = self._mem.get(key, (0.0, 0.0))
            if exp <= now:
                count, exp = 0.0, now + window_seconds
            self._mem[key] = (count + 1, exp)
            return int(count + 1)

    def get_count(self, key: str) -> int:
        c = redis_client.client
        if c is not None:
            try:
                return int(c.get(key) or 0)
            except Exception:
                pass
        with self._lock:
            count, exp = self._mem.get(key, (0.0, 0.0))
            return int(count) if exp > time.time() else 0

    def reset(self, key: str) -> None:
        c = redis_client.client
        if c is not None:
            try:
                c.delete(key)
                return
            except Exception:
                pass
        with self._lock:
            self._mem.pop(key, None)

    def ttl(self, key: str, fallback: int) -> int:
        c = redis_client.client
        if c is not None:
            try:
                t = int(c.ttl(key))
                return t if t > 0 else fallback
            except Exception:
                pass
        with self._lock:
            _count, exp = self._mem.get(key, (0.0, 0.0))
            return max(0, int(exp - time.time()))


limiter = RateLimiter()
