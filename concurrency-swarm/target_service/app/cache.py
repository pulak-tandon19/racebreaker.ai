import redis.asyncio as redis
from fastapi import Request
import json
from typing import Any

async def init_redis(url: str) -> redis.Redis:
    client = redis.from_url(url)
    return client

async def close_redis(client: redis.Redis):
    await client.aclose()

async def get_redis(request: Request) -> redis.Redis:
    return request.app.state.redis

async def cache_get(client: redis.Redis, key: str) -> Any:
    val = await client.get(key)
    if val:
        return json.loads(val)
    return None

async def cache_set(client: redis.Redis, key: str, value: Any, ttl: int = 60):
    await client.setex(key, ttl, json.dumps(value))

async def cache_delete(client: redis.Redis, key: str):
    await client.delete(key)
