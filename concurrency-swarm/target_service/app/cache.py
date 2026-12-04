from __future__ import annotations
import json
from typing import Any
import redis.asyncio as redis
from fastapi import Request


async def init_redis(url: str) -> redis.Redis:
    try:
        client = redis.from_url(url, socket_connect_timeout=3.0)
        await client.ping()
        return client
    except Exception as e:
        raise RuntimeError(
            f"Redis connection failed for URL '{url}': {e}. "
            "Ensure Redis is running on localhost:6379 (or update REDIS_URL)."
        ) from e


async def close_redis(client: Any) -> None:
    if client:
        await client.aclose()


async def get_redis(request: Request) -> Any:
    return request.app.state.redis


async def cache_get(client: Any, key: str) -> Any:
    val = await client.get(key)
    if val is not None:
        text = val.decode("utf-8") if isinstance(val, bytes) else str(val)
        try:
            return json.loads(text)
        except Exception:
            return text
    return None


async def cache_set(client: Any, key: str, value: Any, ttl: int = 60) -> None:
    serialized = value if isinstance(value, str) else json.dumps(value)
    await client.setex(key, ttl, serialized)


async def cache_delete(client: Any, key: str) -> None:
    await client.delete(key)
