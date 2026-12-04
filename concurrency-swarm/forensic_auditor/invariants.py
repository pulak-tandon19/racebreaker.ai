from typing import Any
from datetime import datetime, timezone
from decimal import Decimal
from forensic_auditor.models import InvariantResult, AuditReport
from forensic_auditor.pg_inspector import (
    get_wallet_balance,
    get_total_debits,
    get_total_credits,
    get_voucher_redemption_count,
    get_inventory_quantity,
    get_total_reserved,
)
from forensic_auditor.redis_inspector import get_cached_value


async def check_ledger_invariant(pool: Any, user_id: str, initial_balance: Decimal) -> InvariantResult:
    current = await get_wallet_balance(pool, user_id)
    debits = await get_total_debits(pool, user_id)
    credits = await get_total_credits(pool, user_id)

    raw_expected = initial_balance - debits + credits
    expected_floor = max(Decimal("0.00"), raw_expected)
    overdraft = max(Decimal("0.00"), -raw_expected)
    actually_deducted = (initial_balance + credits) - current
    lost_deductions = max(Decimal("0.00"), current - expected_floor)
    total_discrepancy = current - raw_expected  # overdraft + (current - expected_floor)

    passed = (current == raw_expected) and (current >= Decimal("0.00"))
    detail_extra = f", Overdraft=${overdraft:.2f}" if overdraft > 0 else ""
    return InvariantResult(
        name="ledger_balance",
        passed=passed,
        expected=f"{expected_floor:.2f}",
        actual=f"{current:.2f}",
        discrepancy=f"{total_discrepancy:+.2f}" if not passed else None,
        details=(
            f"Initial=${initial_balance:.2f}, Approved Debits=${debits:.2f}, Credits=${credits:.2f}, "
            f"Actually Deducted=${actually_deducted:.2f}, Expected=${expected_floor:.2f}, Actual DB=${current:.2f}{detail_extra}."
        ),
        metadata={
            "initial_balance": float(initial_balance),
            "approved_debits": float(debits),
            "credits": float(credits),
            "actually_deducted": float(actually_deducted),
            "expected_balance": float(expected_floor),
            "actual_balance": float(current),
            "overdraft": float(overdraft),
            "lost_deductions": float(lost_deductions),
            "total_discrepancy": float(total_discrepancy),
        },
    )


async def check_cache_consistency(pool: Any, redis: Any, entity_type: str, entity_id: str) -> InvariantResult:
    cache_val = await get_cached_value(redis, f"{entity_type}:{entity_id}")

    if entity_type == "balance":
        pg_val = f"{await get_wallet_balance(pool, entity_id):.2f}"
    elif entity_type == "inventory":
        pg_val = str(await get_inventory_quantity(pool, entity_id))
    else:
        pg_val = None

    passed = cache_val is None or cache_val == pg_val
    return InvariantResult(
        name="cache_consistency",
        passed=passed,
        expected=pg_val,
        actual=cache_val if cache_val is not None else "(not cached)",
        discrepancy=f"Stale Cache Lag (PG={pg_val}, Redis={cache_val})" if not passed else None,
        details=(
            f"PostgreSQL={pg_val}, Redis={cache_val}"
            if cache_val is not None
            else f"No Redis cache entry for {entity_type}:{entity_id}; PostgreSQL={pg_val}."
        ),
    )


async def check_voucher_uniqueness(pool: Any, code: str) -> InvariantResult:
    count = await get_voucher_redemption_count(pool, code)
    passed = count <= 1
    return InvariantResult(
        name="voucher_uniqueness",
        passed=passed,
        expected="<= 1",
        actual=count,
        discrepancy=count - 1 if not passed else None,
        details=f"Voucher '{code}' recorded {count} redemption(s) in redemptions table.",
    )


async def check_inventory_invariant(pool: Any, item_id: str, initial_quantity: int) -> InvariantResult:
    current = await get_inventory_quantity(pool, item_id)
    reserved = await get_total_reserved(pool, item_id)
    raw_expected = initial_quantity - reserved
    expected_floor = max(0, raw_expected)
    oversold = max(0, -raw_expected)
    total_discrepancy = current - raw_expected

    passed = (current == raw_expected) and (current >= 0)
    extra = f", Oversold={oversold}" if oversold > 0 else ""
    return InvariantResult(
        name="inventory_invariant",
        passed=passed,
        expected=str(expected_floor),
        actual=str(current),
        discrepancy=total_discrepancy if not passed else None,
        details=f"Initial={initial_quantity}, Reserved={reserved}, Expected={expected_floor}, Actual DB={current}{extra}.",
    )


async def full_audit(
    pool: Any,
    redis: Any,
    user_id: str,
    initial_balance: Decimal,
    item_id: str,
    initial_quantity: int,
    voucher_code: str,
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

    financial_disc = Decimal(inv_ledger.discrepancy) if inv_ledger.discrepancy else Decimal("0")
    cache_mismatches = 1 if not inv_cache_bal.passed else 0
    double_spend_amount = max(Decimal("0"), financial_disc)

    return AuditReport(
        invariants=invariants,
        financial_discrepancy=financial_disc,
        double_spend_amount=double_spend_amount,
        cache_mismatches=cache_mismatches,
        orphaned_entries=0,
        timestamp=datetime.now(timezone.utc),
    )
