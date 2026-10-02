from pydantic import BaseModel
from decimal import Decimal
from typing import Optional

class DebitRequest(BaseModel):
    user_id: str
    amount: Decimal

class DebitResponse(BaseModel):
    status: str
    new_balance: Optional[Decimal] = None
    message: Optional[str] = None

class ReserveRequest(BaseModel):
    item_id: str
    quantity: int = 1

class ReserveResponse(BaseModel):
    status: str
    remaining: Optional[int] = None
    message: Optional[str] = None

class RedeemRequest(BaseModel):
    code: str
    user_id: str

class RedeemResponse(BaseModel):
    status: str
    value: Optional[Decimal] = None
    message: Optional[str] = None
