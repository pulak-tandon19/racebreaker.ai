from decimal import Decimal
import pytest
from forensic_auditor.models import InvariantResult, AuditReport

def test_ledger_invariant_model():
    res = InvariantResult(
        name="ledger_balance",
        passed=False,
        expected="0.00",
        actual="700.00",
        discrepancy="+700.00"
    )
    assert not res.passed
    assert res.discrepancy == "+700.00"

def test_audit_report_aggregation():
    from datetime import datetime, timezone
    report = AuditReport(
        invariants=[],
        financial_discrepancy=Decimal("700.00"),
        double_spend_amount=Decimal("700.00"),
        cache_mismatches=1,
        orphaned_entries=0,
        timestamp=datetime.now(timezone.utc)
    )
    assert report.financial_discrepancy == Decimal("700.00")
    assert report.cache_mismatches == 1
