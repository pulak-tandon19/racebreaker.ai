from fastapi import APIRouter, Depends, Request
from asyncpg import Pool
import redis.asyncio as redis
from ..schemas import RedeemRequest, RedeemResponse
from ..db import get_pool
from ..cache import get_redis, cache_get, cache_set, cache_delete
from ..config import settings
from decimal import Decimal

router = APIRouter(prefix="/voucher", tags=["voucher"])


@router.post("/redeem", response_model=RedeemResponse)
async def redeem(
    request_data: RedeemRequest,
    request: Request,
    pool: Pool = Depends(get_pool),
    redis_client: redis.Redis = Depends(get_redis),
):
    cache_key = f"voucher:{request_data.code}"
    trace_id = getattr(request.state, "trace_id", "unknown")

    # VULNERABLE: Check-then-act across PG + Redis without transaction or FOR UPDATE
    async with pool.acquire() as conn:
        cached_voucher = await cache_get(redis_client, cache_key)
        if isinstance(cached_voucher, dict) and cached_voucher.get("redeemed"):
            return RedeemResponse(status="error", message="Voucher already redeemed")

        row = await conn.fetchrow(
            "SELECT value, redeemed FROM vouchers WHERE code = $1",
            request_data.code,
        )
        if not row:
            return RedeemResponse(status="error", message="Voucher not found")
        if row["redeemed"]:
            return RedeemResponse(status="error", message="Voucher already redeemed")

        value: Decimal = row["value"]

        await conn.execute(
            "UPDATE vouchers SET redeemed = true, redeemed_by = $2, redeemed_at = now() WHERE code = $1",
            request_data.code,
            request_data.user_id,
        )

        await conn.execute(
            "UPDATE wallets SET balance = balance + $1 WHERE user_id = $2",
            value,
            request_data.user_id,
        )

        await conn.execute(
            "INSERT INTO redemptions (code, user_id, pod_name, trace_id) VALUES ($1, $2, $3, $4)",
            request_data.code,
            request_data.user_id,
            settings.POD_NAME,
            trace_id,
        )

        await conn.execute(
            "INSERT INTO ledger (user_id, amount, type, pod_name, trace_id) VALUES ($1, $2, 'redeem', $3, $4)",
            request_data.user_id,
            value,
            settings.POD_NAME,
            trace_id,
        )

        await cache_set(redis_client, cache_key, {"value": str(value), "redeemed": True})

    return RedeemResponse(status="success", value=value, message="Voucher redeemed")
