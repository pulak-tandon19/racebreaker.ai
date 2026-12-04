from __future__ import annotations
from typing import Any, Dict, List
import streamlit as st


def _find_invariant(report: Dict[str, Any] | None, name: str) -> Dict[str, Any] | None:
    if not report:
        return None
    for inv in report.get("invariants", []):
        if inv.get("name") == name:
            return inv
    return None


def _fmt_signed_usd(val: float) -> str:
    sign = "+" if val > 0 else ("-" if val < 0 else "")
    return f"{sign}${abs(val):,.2f}"


def _render_ledger_breakdown(prim: Dict[str, Any], fallback_initial: float) -> None:
    """Render an unambiguous HTML breakdown (avoids Streamlit's $...$ KaTeX parsing bug)."""
    meta = prim.get("metadata") or {}
    init_b = float(meta.get("initial_balance", fallback_initial))
    debits = float(meta.get("approved_debits", 0.0))
    actual_b = float(meta.get("actual_balance", prim.get("actual", 0.0)))
    exp_b = float(meta.get("expected_balance", max(0.0, float(prim.get("expected", 0.0)))))
    deducted = float(meta.get("actually_deducted", init_b - actual_b))
    overdraft = float(meta.get("overdraft", max(0.0, debits - init_b)))
    lost_ded = float(meta.get("lost_deductions", max(0.0, actual_b - exp_b)))
    total_disc = float(meta.get("total_discrepancy", debits - deducted))

    rows = [
        ("Starting Balance", f"${init_b:,.2f}"),
        ("Total Approved in Ledger", f"${debits:,.2f}"),
        ("Actually Deducted in DB", f"${deducted:,.2f} (${init_b:,.2f} &rarr; ${actual_b:,.2f})"),
        ("Expected Balance (Min $0.00)", f"${exp_b:,.2f}"),
        ("Actual Balance in PostgreSQL", f"${actual_b:,.2f}"),
    ]

    html_items = "".join(
        f"<li style='margin-bottom:4px;'><b>{label}:</b> <code>{val}</code></li>"
        for label, val in rows
    )
    st.markdown(
        f"<ul style='padding-left:18px; margin:8px 0; font-size:14px; color:#e2e8f0;'>{html_items}</ul>",
        unsafe_allow_html=True,
    )

    if total_disc > 0:
        parts = []
        if lost_ded > 0:
            parts.append(f"${lost_ded:,.2f} un-deducted in wallet")
        if overdraft > 0:
            parts.append(f"${overdraft:,.2f} overdraft past $0.00")
        breakdown_str = " + ".join(parts)
        st.markdown(
            f"<div style='background:#2b1d24; border-left:3px solid #ef4444; padding:8px 10px; "
            f"border-radius:6px; font-size:13px; color:#fecaca; margin-bottom:8px;'>"
            f"<b>Why {_fmt_signed_usd(total_disc)}?</b><br>"
            f"Approved <b>${debits:,.2f}</b> &minus; Deducted <b>${deducted:,.2f}</b> = "
            f"<b>${total_disc:,.2f}</b> free money ({breakdown_str})."
            f"</div>",
            unsafe_allow_html=True,
        )


def render_lifecycle_comparison(state: Dict[str, Any] | None) -> None:
    """Render a 3-stage visual comparison backed strictly by real PostgreSQL & Redis measurements."""
    if not state:
        st.info("💡 Click **1️⃣ Baseline State** or **Launch Autonomous Swarm Council** to query live PostgreSQL & Redis.")
        return

    target_endpoint = state.get("target_endpoint") or "/wallet/debit"
    entity_id = state.get("target_entity_id") or "user-001"
    initial_balance = float(state.get("initial_balance") if state.get("initial_balance") is not None else 0.0)
    initial_quantity = int(state.get("initial_quantity") if state.get("initial_quantity") is not None else 0)

    history: List[Dict[str, Any]] = state.get("invariant_history") or []

    vulnerable_report = None
    verified_report = None

    for h in history:
        invs = h.get("invariants", [])
        if any(not inv.get("passed", False) for inv in invs):
            vulnerable_report = h
        elif invs and all(inv.get("passed", False) for inv in invs):
            verified_report = h

    curr_report = state.get("audit_report")
    if curr_report and not vulnerable_report and not verified_report:
        invs = curr_report.get("invariants", [])
        if any(not inv.get("passed", False) for inv in invs):
            vulnerable_report = curr_report
        elif invs:
            verified_report = curr_report

    if "inventory" in target_endpoint:
        primary_inv_name = "inventory_invariant"
    elif "voucher" in target_endpoint:
        primary_inv_name = "voucher_uniqueness"
    else:
        primary_inv_name = "ledger_balance"

    st.markdown("## 🔍 End-to-End Live Database & Remediation Lifecycle")
    st.markdown("Values below are measured directly from live PostgreSQL, Redis, and HTTP burst responses:")

    col1, col2, col3 = st.columns(3)

    # 1. Baseline Card
    with col1:
        st.markdown(
            """
            <div style="background-color: #1e222d; padding: 18px; border-radius: 10px; border-left: 5px solid #3b82f6;">
                <h4 style="margin: 0; color: #60a5fa;">1️⃣ Live DB Baseline (Pre-Attack)</h4>
                <p style="color: #94a3b8; font-size: 13px; margin: 4px 0 12px 0;">Queried directly from PostgreSQL before burst.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if "inventory" in target_endpoint:
            st.metric(label="Initial Stock Quantity", value=f"{initial_quantity} units")
        else:
            st.metric(label="Initial Wallet Balance", value=f"${initial_balance:,.2f}")

        chaos_events = state.get("chaos_events") or {}
        if chaos_events.get("mode") == "kubernetes":
            pods = chaos_events.get("active_pods", [])
            runtime_str = f"Kubernetes ({len(pods)} pods)"
        elif chaos_events.get("mode") == "local_http":
            insts = chaos_events.get("live_instances", [])
            runtime_str = f"Live FastAPI ({len(insts)} instance(s))"
        else:
            runtime_str = "Live PostgreSQL + Redis"

        st.markdown(
            f"<ul style='padding-left:18px; margin:8px 0; font-size:14px; color:#e2e8f0;'>"
            f"<li><b>Endpoint:</b> <code>{target_endpoint}</code></li>"
            f"<li><b>Target Entity:</b> <code>{entity_id}</code></li>"
            f"<li><b>Runtime:</b> <code>{runtime_str}</code></li>"
            f"</ul>",
            unsafe_allow_html=True,
        )

    # 2. Exploit / Attack Card
    with col2:
        has_attack = vulnerable_report is not None or (
            curr_report is not None and not state.get("patch_diff")
        )
        border_color = "#ef4444" if vulnerable_report else ("#10b981" if has_attack else "#475569")
        title_color = "#f87171" if vulnerable_report else ("#34d399" if has_attack else "#94a3b8")

        st.markdown(
            f"""
            <div style="background-color: #1e222d; padding: 18px; border-radius: 10px; border-left: 5px solid {border_color};">
                <h4 style="margin: 0; color: {title_color};">2️⃣ Concurrent Attack Burst</h4>
                <p style="color: #94a3b8; font-size: 13px; margin: 4px 0 12px 0;">Real barrier-synchronized HTTP burst result.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        active_attack_rep = vulnerable_report or (curr_report if not state.get("patch_diff") else None)
        if active_attack_rep:
            prim = _find_invariant(active_attack_rep, primary_inv_name)
            race_w = active_attack_rep.get("race_window_us", 0)
            if primary_inv_name == "ledger_balance":
                disc_val = float(active_attack_rep.get("financial_discrepancy", 0.0))
                st.metric(
                    label="Total Race Exploit (Free Money)",
                    value=_fmt_signed_usd(disc_val),
                    delta="RACE DETECTED" if not (prim and prim.get("passed")) else "CLEAN",
                    delta_color="inverse" if not (prim and prim.get("passed")) else "normal",
                )
                if prim:
                    _render_ledger_breakdown(prim, initial_balance)
            else:
                disc_raw = prim.get("discrepancy") if prim else None
                st.metric(
                    label=f"{primary_inv_name.replace('_', ' ').title()}",
                    value=str(prim.get("actual") if prim else "N/A"),
                    delta=f"Discrepancy: {disc_raw}" if disc_raw is not None else "CLEAN",
                    delta_color="inverse" if disc_raw is not None else "normal",
                )
                if prim:
                    st.markdown(
                        f"<ul style='padding-left:18px; margin:8px 0; font-size:14px; color:#e2e8f0;'>"
                        f"<li><b>Expected:</b> <code>{prim.get('expected')}</code></li>"
                        f"<li><b>Actual in PostgreSQL:</b> <code>{prim.get('actual')}</code></li>"
                        f"</ul>",
                        unsafe_allow_html=True,
                    )
                    st.text(prim.get("details", ""))

            if prim and not prim.get("passed", False):
                st.error(f"🚨 Race condition reproduced organically! Burst window: {race_w} µs.")
            else:
                st.warning(
                    f"No violation detected on this burst (window: {race_w} µs). "
                    "Note: real races are non-deterministic — try higher concurrency or re-running."
                )
        else:
            st.info("Awaiting live burst attack execution...")

    # 3. Remediated Card
    with col3:
        has_patch_run = state.get("patch_diff") is not None and verified_report is not None
        post_patch_failed = (
            state.get("patch_diff") is not None
            and curr_report is not None
            and curr_report is not vulnerable_report
            and any(not i.get("passed", False) for i in curr_report.get("invariants", []))
        )
        if has_patch_run:
            border_color, title_color = "#10b981", "#34d399"
        elif post_patch_failed:
            border_color, title_color = "#ef4444", "#f87171"
        else:
            border_color, title_color = "#475569", "#94a3b8"

        st.markdown(
            f"""
            <div style="background-color: #1e222d; padding: 18px; border-radius: 10px; border-left: 5px solid {border_color};">
                <h4 style="margin: 0; color: {title_color};">3️⃣ Remediated State (AST Patched)</h4>
                <p style="color: #94a3b8; font-size: 13px; margin: 4px 0 12px 0;">Real regression burst against patched service.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        post_report = verified_report or (curr_report if post_patch_failed else None)
        if post_report and state.get("patch_diff"):
            prim = _find_invariant(post_report, primary_inv_name)
            all_ok = all(i.get("passed", False) for i in post_report.get("invariants", []))
            if primary_inv_name == "ledger_balance":
                disc_val = float(post_report.get("financial_discrepancy", 0.0))
                st.metric(
                    label="Post-Patch Discrepancy",
                    value=_fmt_signed_usd(disc_val),
                    delta="VERIFIED CLEAN" if all_ok else "STILL VIOLATED",
                    delta_color="normal" if all_ok else "inverse",
                )
                st.markdown("• **Remediation:** `conn.transaction() + SELECT ... FOR UPDATE`")
                if prim:
                    _render_ledger_breakdown(prim, initial_balance)
            else:
                st.metric(
                    label="Post-Patch Status",
                    value="PASSED" if all_ok else "VIOLATED",
                    delta="VERIFIED CLEAN" if all_ok else "STILL VIOLATED",
                    delta_color="normal" if all_ok else "inverse",
                )
                st.markdown("• **Remediation:** `conn.transaction() + SELECT ... FOR UPDATE`")
                if prim:
                    st.markdown(
                        f"<ul style='padding-left:18px; margin:8px 0; font-size:14px; color:#e2e8f0;'>"
                        f"<li><b>Expected in PostgreSQL:</b> <code>{prim.get('expected')}</code></li>"
                        f"<li><b>Actual Measured in PostgreSQL:</b> <code>{prim.get('actual')}</code></li>"
                        f"</ul>",
                        unsafe_allow_html=True,
                    )
                    st.text(prim.get("details", ""))
            if all_ok:
                st.success("🟢 **Invariant Holds:** Real PostgreSQL row locks serialized concurrent requests!")
            else:
                st.error("🔴 **Invariant Still Violated:** Check sub-invariants below for exact mismatch.")
        else:
            st.info("Awaiting AST code patch & live regression verification...")

    st.markdown("---")


def render_invariant_cards(audit_report: Dict[str, Any] | None) -> None:
    """Render metric cards displaying real PostgreSQL & Redis invariant audit results."""
    if not audit_report:
        st.info("No audit report recorded. Execute a swarm hunt to inspect invariant states.")
        return

    invariants = audit_report.get("invariants", [])
    all_passed = all(inv.get("passed", False) for inv in invariants) if invariants else False
    disc = float(audit_report.get("financial_discrepancy", 0.0))
    race_delta = int(audit_report.get("race_window_us", 0))

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            label="Overall Invariant Status",
            value="PASSED" if all_passed else "VIOLATED",
            delta="Normal" if all_passed else "Invariant Broken",
            delta_color="normal" if all_passed else "inverse",
        )
    with col2:
        st.metric(
            label="Financial Discrepancy",
            value=_fmt_signed_usd(disc),
            delta=_fmt_signed_usd(disc) if disc != 0 else "$0.00",
            delta_color="inverse" if disc != 0 else "normal",
        )
    with col3:
        st.metric(
            label="Measured Burst Window",
            value=f"{race_delta} µs",
            delta="Real HTTP Window",
            delta_color="off",
        )
    with col4:
        mismatches = int(audit_report.get("cache_mismatches", 0))
        st.metric(
            label="Cache Mismatches",
            value=mismatches,
            delta="Stale Lag" if mismatches > 0 else "In-Sync",
            delta_color="inverse" if mismatches > 0 else "normal",
        )

    st.subheader("Sub-Invariant Breakdown")
    for inv in invariants:
        name = inv.get("name", "Unknown").replace("_", " ").title()
        passed = inv.get("passed", False)
        status_icon = "🟢" if passed else "🔴"
        with st.expander(f"{status_icon} **{name}** — {'Holds' if passed else 'Violated'}", expanded=not passed):
            st.markdown(
                f"<ul style='padding-left:18px; margin:4px 0; font-size:14px;'>"
                f"<li><b>Expected Value:</b> <code>{inv.get('expected')}</code></li>"
                f"<li><b>Actual Measured Value:</b> <code>{inv.get('actual')}</code></li>"
                f"</ul>",
                unsafe_allow_html=True,
            )
            if inv.get("discrepancy") is not None:
                st.error(f"Discrepancy: {inv.get('discrepancy')}")
            if inv.get("details"):
                st.text(f"Forensic details: {inv.get('details')}")
