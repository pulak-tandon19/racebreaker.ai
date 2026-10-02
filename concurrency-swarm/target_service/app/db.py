import asyncpg
from fastapi import Request

_pool: asyncpg.Pool | None = None

async def init_pool(dsn: str) -> asyncpg.Pool:
    global _pool
    _pool = await asyncpg.create_pool(dsn)
    return _pool

async def close_pool():
    global _pool
    if _pool:
        await _pool.close()

async def get_pool(request: Request) -> asyncpg.Pool:
    return request.app.state.pool
