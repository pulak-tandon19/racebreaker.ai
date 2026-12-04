from decimal import Decimal
from fastapi import APIRouter, Depends, Request
from asyncpg import Pool
import redis.asyncio as redis
from ..schemas import DebitRequest, DebitResponse
from ..db import get_pool
from ..cache import get_redis, cache_set
from ..config import settings

router = APIRouter(prefix="/wallet", tags=["wallet"])


@router.post("/debit", response_model=DebitResponse)
async def debit(
    request_data: DebitRequest,
    request: Request,
    pool: Pool = Depends(get_pool),
    redis_client: redis.Redis = Depends(get_redis),
):
    # VULNERABLE: Read-Modify-Write without transaction or FOR UPDATE row lock
    async with pool.acquire() as conn:
        balance_record = await conn.fetchrow(
            "SELECT balance FROM wallets WHERE user_id = $1",
            request_data.user_id,
        )

        if not balance_record:
            return DebitResponse(status="error", message="User not found")

        current_balance: Decimal = balance_record["balance"]

        if current_balance < request_data.amount:
            return DebitResponse(status="error", message="Insufficient funds")

        new_balance = current_balance - request_data.amount

        await conn.execute(
            "UPDATE wallets SET balance = $1 WHERE user_id = $2",
            new_balance,
            request_data.user_id,
        )

        trace_id = getattr(request.state, "trace_id", "unknown")
        await conn.execute(
            "INSERT INTO ledger (user_id, amount, type, pod_name, trace_id) VALUES ($1, $2, 'debit', $3, $4)",
            request_data.user_id,
            request_data.amount,
            settings.POD_NAME,
            trace_id,
        )

        await cache_set(redis_client, f"balance:{request_data.user_id}", f"{new_balance:.2f}")

        return DebitResponse(status="success", new_balance=new_balance, message="Debit successful")
