from __future__ import annotations
import streamlit as st
from dashboard.components.cards import render_invariant_cards

st.set_page_config(page_title="Invariant Status Cards", page_icon="🛡️", layout="wide")
st.title("🛡️ Cross-Datastore Invariant Verification Status")

state = st.session_state.get("swarm_state")
if not state or not state.get("audit_report"):
    st.info("No active audit report found. Launch a swarm hunt in the Swarm Control Panel to view invariant health.")
else:
    render_invariant_cards(state.get("audit_report"))
    
    st.subheader("Historical Invariant Reconciliation Log")
    history = state.get("invariant_history", [])
    if history:
        for idx, item in enumerate(history):
            st.write(f"**Audit Check #{idx + 1}** — Discrepancy: `${item.get('financial_discrepancy', 0.0):.2f}` | Race Window: `{item.get('race_window_us', 0)} µs`")
            st.json(item)
