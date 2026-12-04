from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Optional, Any, List, Dict
from datetime import datetime
from decimal import Decimal


class InvariantResult(BaseModel):
    name: str
    passed: bool
    expected: Any
    actual: Any
    discrepancy: Any = None
    race_window_us: Optional[int] = None
    details: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

class AuditReport(BaseModel):
    invariants: List[InvariantResult]
    financial_discrepancy: Decimal = Decimal('0')
    double_spend_amount: Decimal = Decimal('0')
    cache_mismatches: int = 0
    orphaned_entries: int = 0
    timestamp: datetime
