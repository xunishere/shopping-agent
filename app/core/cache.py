"""Redis cache abstraction used by the shopping-agent backend.

The cache layer is intentionally lightweight in the first iteration.
It provides a small async wrapper around Redis and degrades gracefully
when Redis is unavailable, allowing local development to continue.
"""

from __future__ import annotations

from typing import Optional
import json

from redis import asyncio as aioredis
from redis.asyncio import Redis

from app.core.config import get_settings


class RedisCache:
    """Async Redis cache wrapper with graceful fallback behavior.

    Args:
        None. Configuration is loaded from application settings.

    Returns:
        A cache service instance that can connect, disconnect, get and set
        JSON-serializable values.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self.redis_url = settings.redis_url
        self.redis: Optional[Redis] = None

    async def connect(self) -> None:
        """Create a Redis connection if the server is reachable.

        Returns:
            None.

        Exceptions:
            Propagates Redis connection exceptions to the caller so the
            application can decide whether to fail fast or degrade.
        """

        self.redis = await aioredis.from_url(
            self.redis_url,
            decode_responses=True,
            encoding="utf-8",
        )
        await self.redis.ping()

    async def disconnect(self) -> None:
        """Close the Redis connection if it exists.

        Returns:
            None.
        """

        if self.redis is not None:
            await self.redis.close()
            self.redis = None

    async def get_json(self, key: str) -> Optional[dict]:
        """Read a JSON object from Redis.

        Args:
            key: Redis key.

        Returns:
            The decoded dictionary value, or `None` when the key does not
            exist or Redis is currently unavailable.
        """

        if self.redis is None:
            return None

        raw_value = await self.redis.get(key)
        if not raw_value:
            return None

        return json.loads(raw_value)

    async def set_json(self, key: str, value: dict, ttl_seconds: int) -> None:
        """Persist a JSON-serializable dictionary in Redis.

        Args:
            key: Redis key.
            value: JSON-serializable dictionary payload.
            ttl_seconds: Expiration time in seconds.

        Returns:
            None.
        """

        if self.redis is None:
            return

        await self.redis.set(
            key,
            json.dumps(value, ensure_ascii=False),
            ex=ttl_seconds,
        )


_cache_instance: Optional[RedisCache] = None


def get_cache() -> RedisCache:
    """Return a singleton-like cache service instance.

    Returns:
        A shared `RedisCache` instance for the current process.
    """

    global _cache_instance
    if _cache_instance is None:
        _cache_instance = RedisCache()
    return _cache_instance
