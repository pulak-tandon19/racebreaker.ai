from __future__ import annotations
import hashlib
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI
from .config import settings
from .db import init_pool, close_pool
from .cache import init_redis, close_redis
from .middleware import ResponseHeadersMiddleware
from .routes import wallet, inventory, voucher
from .lifecycle import setup_lifecycle

_ROUTES_DIR = Path(__file__).resolve().parent / "routes"


def _compute_route_hashes() -> dict[str, str]:
    hashes: dict[str, str] = {}
    for route_name in ("wallet.py", "inventory.py", "voucher.py"):
        route_file = _ROUTES_DIR / route_name
        if route_file.exists():
            hashes[route_name] = hashlib.sha256(route_file.read_bytes()).hexdigest()
    return hashes


BOOT_CODE_HASHES: dict[str, str] = _compute_route_hashes()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pool = await init_pool(settings.DATABASE_URL)
    app.state.redis = await init_redis(settings.REDIS_URL)
    app.state.shutting_down = False

    yield

    await close_redis(app.state.redis)
    await close_pool()


app = FastAPI(lifespan=lifespan, title=settings.APP_NAME)

app.add_middleware(ResponseHeadersMiddleware)

setup_lifecycle(app)

app.include_router(wallet.router)
app.include_router(inventory.router)
app.include_router(voucher.router)


@app.get("/health")
async def health():
    if getattr(app.state, "shutting_down", False):
        return {"status": "shutting down"}
    return {"status": "ok"}


@app.get("/_meta/code-hashes")
async def meta_code_hashes():
    return {
        "pod_name": settings.POD_NAME,
        "code_hashes": BOOT_CODE_HASHES,
    }
