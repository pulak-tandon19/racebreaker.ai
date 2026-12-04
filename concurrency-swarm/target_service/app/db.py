from __future__ import annotations
from typing import Any
import asyncpg
from fastapi import Request

_pool: asyncpg.Pool | None = None


async def init_pool(dsn: str) -> asyncpg.Pool:
    global _pool
    try:
        _pool = await asyncpg.create_pool(dsn, timeout=3.0)
        return _pool
    except Exception as e:
        raise RuntimeError(
            f"PostgreSQL connection failed for DSN '{dsn}': {e}. "
            "Ensure PostgreSQL is running, user/password/database match DATABASE_URL, "
            "and k8s/infra/init.sql has been applied."
        ) from e


async def close_pool() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def get_pool(request: Request) -> Any:
    return request.app.state.pool
