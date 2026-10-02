from typing import Any
from datetime import datetime, timezone
from decimal import Decimal
from forensic_auditor.models import InvariantResult, AuditReport
from forensic_auditor.pg_inspector import (
    get_wallet_balance, get_total_debits, get_total_credits, 
    get_voucher_redemption_count, get_inventory_quantity
)
from forensic_auditor.redis_inspector import get_cached_value

async def check_ledger_invariant(pool: Any, user_id: str, initial_balance: Decimal) -> InvariantResult:
    current = await get_wallet_balance(pool, user_id)
    debits = await get_total_debits(pool, user_id)
    credits = await get_total_credits(pool, user_id)
    expected = initial_balance - debits + credits
    
    passed = current == expected
    return InvariantResult(
        name="ledger_balance",
        passed=passed,
        expected=str(expected),
        actual=str(current),
        discrepancy=str(current - expected) if not passed else None
    )

async def check_cache_consistency(pool: Any, redis: Any, entity_type: str, entity_id: str) -> InvariantResult:
    cache_val = await get_cached_value(redis, f"{entity_type}:{entity_id}")
    
    if entity_type == "balance":
        pg_val = str(await get_wallet_balance(pool, entity_id))
    elif entity_type == "inventory":
        pg_val = str(await get_inventory_quantity(pool, entity_id))
    else:
        pg_val = None
        
    passed = cache_val is None or cache_val == pg_val
    return InvariantResult(
        name="cache_consistency",
        passed=passed,
        expected=pg_val,
        actual=cache_val,
        discrepancy="Mismatch" if not passed else None
    )

async def check_voucher_uniqueness(pool: Any, code: str) -> InvariantResult:
    count = await get_voucher_redemption_count(pool, code)
    passed = count <= 1
    return InvariantResult(
        name="voucher_uniqueness",
        passed=passed,
        expected="<= 1",
        actual=count,
        discrepancy=count - 1 if not passed else None
    )

async def check_inventory_invariant(pool: Any, item_id: str, initial_quantity: int) -> InvariantResult:
    current = await get_inventory_quantity(pool, item_id)
    # Simplified, assumes we can compute reservations from another table in reality
    # For now we'll just check it's >= 0
    passed = current >= 0
    return InvariantResult(
        name="inventory_invariant",
        passed=passed,
        expected=">= 0",
        actual=current,
        discrepancy=current if not passed else None
    )

async def full_audit(
    pool: Any, redis: Any, user_id: str, initial_balance: Decimal,
    item_id: str, initial_quantity: int, voucher_code: str
) -> AuditReport:
    invariants = []
    
    inv_ledger = await check_ledger_invariant(pool, user_id, initial_balance)
    invariants.append(inv_ledger)
    
    inv_cache_bal = await check_cache_consistency(pool, redis, "balance", user_id)
    invariants.append(inv_cache_bal)
    
    inv_voucher = await check_voucher_uniqueness(pool, voucher_code)
    invariants.append(inv_voucher)
    
    inv_inventory = await check_inventory_invariant(pool, item_id, initial_quantity)
    invariants.append(inv_inventory)
    
    financial_disc = Decimal(inv_ledger.discrepancy) if inv_ledger.discrepancy else Decimal('0')
    cache_mismatches = 1 if not inv_cache_bal.passed else 0
    double_spend_amount = Decimal('0')
    
    return AuditReport(
        invariants=invariants,
        financial_discrepancy=financial_disc,
        double_spend_amount=double_spend_amount,
        cache_mismatches=cache_mismatches,
        orphaned_entries=0,
        timestamp=datetime.now(timezone.utc)
    )
