from __future__ import annotations
from typing import Literal
from langchain_core.messages import AIMessage
from langgraph.types import Command
from agents.state import SwarmState
from mcp_servers.audit_server import audit_all_invariants
from mcp_servers.burst_server import analyze_timings


async def forensic_auditor_node(state: SwarmState) -> Command[Literal["patcher", "conductor"]]:
    """Forensic Auditor Agent: Directly queries PostgreSQL & Redis to verify mathematical invariants."""
    target_endpoint = state.get("target_endpoint") or "/wallet/debit"
    target_entity = state.get("target_entity_id") or "user-001"
    concurrency = state.get("concurrency") or 10

    user_id = target_entity if "wallet" in target_endpoint else "user-001"
    item_id = target_entity if "inventory" in target_endpoint else "flash-sale-item-001"
    voucher_code = target_entity if "voucher" in target_endpoint else "WELCOME50"

    initial_balance = float(state.get("initial_balance") if state.get("initial_balance") is not None else 1000.0)
    initial_quantity = int(state.get("initial_quantity") if state.get("initial_quantity") is not None else 10)

    report = await audit_all_invariants(
        user_id=user_id,
        initial_balance=initial_balance,
        item_id=item_id,
        initial_quantity=initial_quantity,
        voucher_code=voucher_code,
    )

    # Convert Decimal fields to float for clean UI/JSON handling
    report["financial_discrepancy"] = float(report.get("financial_discrepancy", 0.0))
    report["double_spend_amount"] = float(report.get("double_spend_amount", 0.0))

    # Attach real measured race window from burst timings
    burst_results = state.get("burst_results") or {}
    timings = burst_results.get("timings") or []
    analysis = analyze_timings(timings) if timings else {}
    race_window = int(analysis.get("race_window_us", 0))
    report["race_window_us"] = race_window

    invariants = report.get("invariants", [])
    invariant_holds = all(inv.get("passed", False) for inv in invariants) if invariants else False

    if invariant_holds:
        log_msg = (
            f"[Forensic Auditor] PASSED: All PostgreSQL & Redis invariants satisfied! "
            f"Financial discrepancy: ${report['financial_discrepancy']:.2f}, "
            f"Cache mismatches: {report.get('cache_mismatches', 0)}."
        )
        return Command(
            goto="conductor",
            update={
                "phase": "verified",
                "invariant_holds": True,
                "audit_report": report,
                "invariant_history": [report],
                "agent_log": [log_msg],
                "messages": [AIMessage(content=log_msg)],
            },
        )
    else:
        failed_names = [inv["name"] for inv in invariants if not inv.get("passed", False)]
        disc = report["financial_discrepancy"]
        log_msg = (
            f"[Forensic Auditor] CRITICAL INVARIANT VIOLATION DETECTED ({', '.join(failed_names)})! "
            f"Live DB Financial Discrepancy: ${disc:+.2f}. Measured Burst Window: {race_window} µs. "
            f"Handoff to Patch Agent for real AST remediation."
        )
        return Command(
            goto="patcher",
            update={
                "phase": "audit",
                "invariant_holds": False,
                "audit_report": report,
                "invariant_history": [report],
                "agent_log": [log_msg],
                "messages": [AIMessage(content=log_msg)],
            },
        )
