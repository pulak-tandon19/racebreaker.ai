from fastapi import APIRouter, Depends, Request
from asyncpg import Pool
from ..schemas import DebitRequest, DebitResponse
from ..db import get_pool
from ..config import settings
from decimal import Decimal

router = APIRouter(prefix="/wallet", tags=["wallet"])

@router.post("/debit", response_model=DebitResponse)
async def debit(request_data: DebitRequest, request: Request, pool: Pool = Depends(get_pool)):
    # VULNERABLE: Read-Modify-Write without FOR UPDATE or transaction
    # Fetches balance with plain SELECT, checks >= amount in Python, then UPDATEs
    async with pool.acquire() as conn:
        balance_record = await conn.fetchrow(
            "SELECT balance FROM user_balances WHERE user_id = $1", 
            request_data.user_id
        )
        
        if not balance_record:
            return DebitResponse(status="error", message="User not found")
            
        current_balance: Decimal = balance_record["balance"]
        
        if current_balance < request_data.amount:
            return DebitResponse(status="error", message="Insufficient funds")
            
        new_balance = current_balance - request_data.amount
        
        await conn.execute(
            "UPDATE user_balances SET balance = $1 WHERE user_id = $2",
            new_balance, request_data.user_id
        )
        
        # Insert into ledger as a SEPARATE statement (not in same transaction)
        trace_id = getattr(request.state, "trace_id", "unknown")
        await conn.execute(
            """
            INSERT INTO ledger (user_id, amount, pod_name, trace_id, action) 
            VALUES ($1, $2, $3, $4, 'debit')
            """,
            request_data.user_id, request_data.amount, settings.POD_NAME, trace_id
        )
        
        return DebitResponse(status="success", new_balance=new_balance, message="Debit successful")
