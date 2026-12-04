from fastapi import APIRouter, Depends, Request
from asyncpg import Pool
import redis.asyncio as redis
from ..schemas import ReserveRequest, ReserveResponse
from ..db import get_pool
from ..cache import get_redis, cache_set
from ..config import settings

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.post("/reserve", response_model=ReserveResponse)
async def reserve(
    request_data: ReserveRequest,
    request: Request,
    pool: Pool = Depends(get_pool),
    redis_client: redis.Redis = Depends(get_redis),
):
    # VULNERABLE: Read-Modify-Write pattern without transaction or FOR UPDATE
    async with pool.acquire() as conn:
        record = await conn.fetchrow(
            "SELECT quantity FROM inventory WHERE item_id = $1",
            request_data.item_id,
        )

        if not record:
            return ReserveResponse(status="error", message="Item not found")

        quantity: int = record["quantity"]

        if quantity < request_data.quantity:
            return ReserveResponse(status="error", message="Not enough inventory")

        new_quantity = quantity - request_data.quantity

        await conn.execute(
            "UPDATE inventory SET quantity = $1 WHERE item_id = $2",
            new_quantity,
            request_data.item_id,
        )

        trace_id = getattr(request.state, "trace_id", "unknown")
        await conn.execute(
            "INSERT INTO reservations (item_id, quantity, pod_name, trace_id) VALUES ($1, $2, $3, $4)",
            request_data.item_id,
            request_data.quantity,
            settings.POD_NAME,
            trace_id,
        )

        await cache_set(redis_client, f"inventory:{request_data.item_id}", str(new_quantity))

        return ReserveResponse(status="success", remaining=new_quantity, message="Reserved")
