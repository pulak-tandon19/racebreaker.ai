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
async def redeem(request_data: RedeemRequest, request: Request, pool: Pool = Depends(get_pool), redis_client: redis.Redis = Depends(get_redis)):
    cache_key = f"voucher:{request_data.code}"
    
    # Check cache FIRST before PG (cache-aside read pattern)
    cached_voucher = await cache_get(redis_client, cache_key)
    if cached_voucher:
        if cached_voucher.get("redeemed"):
            return RedeemResponse(status="error", message="Voucher already redeemed")
        value = Decimal(cached_voucher["value"])
    else:
        async with pool.acquire() as conn:
            row = await conn.fetchrow("SELECT value, redeemed FROM vouchers WHERE code = $1", request_data.code)
            if not row:
                return RedeemResponse(status="error", message="Voucher not found")
            if row["redeemed"]:
                return RedeemResponse(status="error", message="Voucher already redeemed")
            value = row["value"]
            await cache_set(redis_client, cache_key, {"value": str(value), "redeemed": False})
            
    async with pool.acquire() as conn:
        # Step 1: UPDATE vouchers SET redeemed=true WHERE code=$1 AND redeemed=false
        result = await conn.execute(
            "UPDATE vouchers SET redeemed = true WHERE code = $1 AND redeemed = false",
            request_data.code
        )
        
        if result == "UPDATE 0":
            return RedeemResponse(status="error", message="Voucher already redeemed")
            
        # Credit user balance
        await conn.execute(
            "UPDATE user_balances SET balance = balance + $1 WHERE user_id = $2",
            value, request_data.user_id
        )
        
        # Insert ledger
        trace_id = getattr(request.state, "trace_id", "unknown")
        await conn.execute(
            """
            INSERT INTO ledger (user_id, amount, pod_name, trace_id, action) 
            VALUES ($1, $2, $3, $4, 'redeem_voucher')
            """,
            request_data.user_id, value, settings.POD_NAME, trace_id
        )
        
    # VULNERABLE DUAL-WRITE
    # Step 2: DELETE Redis cache key AFTER PG write - this is the vulnerability gap
    await cache_delete(redis_client, cache_key)
    
    return RedeemResponse(status="success", value=value, message="Voucher redeemed")
