from __future__ import annotations
from typing import Any, Dict
import streamlit as st

def render_invariant_cards(audit_report: Dict[str, Any] | None) -> None:
    """Render metric cards displaying financial discrepancies and cross-datastore invariant health."""
    if not audit_report:
        st.info("No audit report recorded. Execute a swarm hunt to inspect invariant states.")
        return

    invariants = audit_report.get("invariants", [])
    all_passed = all(inv.get("passed", False) for inv in invariants) if invariants else False
    disc = audit_report.get("financial_discrepancy", 0.0)
    race_delta = audit_report.get("race_window_us", 0)

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            label="Overall Invariant Status",
            value="PASSED" if all_passed else "VIOLATED",
            delta="Normal" if all_passed else "Critical Race",
            delta_color="normal" if all_passed else "inverse"
        )
    with col2:
        st.metric(
            label="Financial Discrepancy",
            value=f"${disc:.2f}",
            delta=f"-${disc:.2f}" if disc > 0 else "$0.00",
            delta_color="inverse" if disc > 0 else "normal"
        )
    with col3:
        st.metric(
            label="Race Window (Delta_t)",
            value=f"{race_delta} µs",
            delta="Active Overlap" if race_delta > 0 else "Zero Overlap",
            delta_color="inverse" if race_delta > 0 else "normal"
        )
    with col4:
        st.metric(
            label="Cache Mismatches",
            value=audit_report.get("cache_mismatches", 0),
            delta="Stale Lag" if audit_report.get("cache_mismatches", 0) > 0 else "In-Sync",
            delta_color="inverse" if audit_report.get("cache_mismatches", 0) > 0 else "normal"
        )

    st.subheader("Sub-Invariant Breakdown")
    for inv in invariants:
        name = inv.get("name", "Unknown").replace("_", " ").title()
        passed = inv.get("passed", False)
        status_icon = "🟢" if passed else "🔴"
        with st.expander(f"{status_icon} **{name}** — {'Holds' if passed else 'Violated'}", expanded=not passed):
            st.write(f"**Expected Value:** `{inv.get('expected')}`")
            st.write(f"**Actual Measured Value:** `{inv.get('actual')}`")
            if inv.get("discrepancy"):
                st.error(f"**Discrepancy:** {inv.get('discrepancy')}")
            if inv.get("details"):
                st.caption(f"Forensic details: {inv.get('details')}")
