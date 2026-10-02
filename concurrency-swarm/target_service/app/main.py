from fastapi import FastAPI
from contextlib import asynccontextmanager
from .config import settings
from .db import init_pool, close_pool
from .cache import init_redis, close_redis
from .middleware import ResponseHeadersMiddleware
from .routes import wallet, inventory, voucher
from .lifecycle import setup_lifecycle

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
