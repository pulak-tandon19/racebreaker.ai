from __future__ import annotations
import json
from typing import Any
import redis.asyncio as redis
from fastapi import Request

class MockRedis:
    def __init__(self):
        self._store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self._store.get(key)

    async def setex(self, key: str, ttl: int, value: str):
        self._store[key] = value

    async def delete(self, key: str):
        self._store.pop(key, None)

    async def aclose(self):
        pass

    async def ping(self) -> bool:
        return True

async def init_redis(url: str) -> Any:
    try:
        client = redis.from_url(url, socket_connect_timeout=2.0)
        await client.ping()
        return client
    except Exception as e:
        print(f"[Info] Redis connection failed ({e}). Using in-memory fallback cache for local dev.")
        return MockRedis()

async def close_redis(client: Any):
    if client:
        await client.aclose()

async def get_redis(request: Request) -> Any:
    return request.app.state.redis

async def cache_get(client: Any, key: str) -> Any:
    val = await client.get(key)
    if val:
        try:
            return json.loads(val)
        except Exception:
            return val
    return None

async def cache_set(client: Any, key: str, value: Any, ttl: int = 60):
    await client.setex(key, ttl, json.dumps(value))

async def cache_delete(client: Any, key: str):
    await client.delete(key)
