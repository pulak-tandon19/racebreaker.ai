from fastapi import APIRouter, Depends
from asyncpg import Pool
from ..schemas import ReserveRequest, ReserveResponse
from ..db import get_pool

router = APIRouter(prefix="/inventory", tags=["inventory"])

@router.post("/reserve", response_model=ReserveResponse)
async def reserve(request_data: ReserveRequest, pool: Pool = Depends(get_pool)):
    # VULNERABLE: Read-Modify-Write pattern
    # SELECT quantity, check in Python, UPDATE quantity - N
    async with pool.acquire() as conn:
        record = await conn.fetchrow(
            "SELECT quantity FROM inventory WHERE item_id = $1",
            request_data.item_id
        )
        
        if not record:
            return ReserveResponse(status="error", message="Item not found")
            
        quantity: int = record["quantity"]
        
        if quantity < request_data.quantity:
            return ReserveResponse(status="error", message="Not enough inventory")
            
        new_quantity = quantity - request_data.quantity
        
        await conn.execute(
            "UPDATE inventory SET quantity = $1 WHERE item_id = $2",
            new_quantity, request_data.item_id
        )
        
        return ReserveResponse(status="success", remaining=new_quantity, message="Reserved")
