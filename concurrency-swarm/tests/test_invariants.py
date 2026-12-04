from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
import pytest
from forensic_auditor.invariants import check_ledger_invariant
from forensic_auditor.models import InvariantResult, AuditReport


class _StubConn:
    def __init__(self, balance: Decimal, debits: Decimal, credits: Decimal = Decimal("0.00")):
        self._balance = balance
        self._debits = debits
        self._credits = credits

    async def fetchval(self, query: str, *args):
        q = query.upper()
        if "FROM WALLETS" in q:
            return self._balance
        if "'DEBIT'" in q:
            return self._debits
        return self._credits


class _StubPool:
    def __init__(self, balance: Decimal, debits: Decimal):
        self._conn = _StubConn(balance, debits)

    @asynccontextmanager
    async def acquire(self):
        yield self._conn


def test_ledger_invariant_model():
    res = InvariantResult(
        name="ledger_balance",
        passed=False,
        expected="0.00",
        actual="700.00",
        discrepancy="+700.00",
    )
    assert not res.passed
    assert res.discrepancy == "+700.00"


def test_audit_report_aggregation():
    report = AuditReport(
        invariants=[],
        financial_discrepancy=Decimal("700.00"),
        double_spend_amount=Decimal("700.00"),
        cache_mismatches=1,
        orphaned_entries=0,
        timestamp=datetime.now(timezone.utc),
    )
    assert report.financial_discrepancy == Decimal("700.00")
    assert report.cache_mismatches == 1


@pytest.mark.asyncio
async def test_ledger_expected_never_negative_on_overdraft():
    pool = _StubPool(balance=Decimal("800.00"), debits=Decimal("2100.00"))
    res = await check_ledger_invariant(pool, "user-001", Decimal("1000.00"))
    assert res.expected == "0.00"
    assert res.actual == "800.00"
    assert res.discrepancy == "+1900.00"
    assert not res.passed
    assert "Overdraft=$1100.00" in (res.details or "")


@pytest.mark.asyncio
async def test_ledger_overdraft_still_fails_even_if_balance_zero():
    pool = _StubPool(balance=Decimal("0.00"), debits=Decimal("1500.00"))
    res = await check_ledger_invariant(pool, "user-001", Decimal("1000.00"))
    assert res.expected == "0.00"
    assert res.actual == "0.00"
    assert res.discrepancy == "+500.00"
    assert not res.passed
