import redis

from app.core.config import settings


class RedisClient:
    """Redis 客户端封装；连接失败时降级为 None，不阻塞关键路径（会话/缓存可缺失）。"""

    def __init__(self) -> None:
        self._client: redis.Redis | None = None
        self._tried = False

    @property
    def client(self) -> redis.Redis | None:
        if not self._tried:
            self._tried = True
            try:
                c = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
                c.ping()
                self._client = c
            except Exception:
                self._client = None
        return self._client


redis_client = RedisClient()
