from __future__ import annotations
from typing import List
import streamlit as st

def render_agent_stream(agent_logs: List[str], hypotheses: List[str] | None = None, patch_diff: str | None = None) -> None:
    """Render the autonomous Council agent reasoning stream, hypotheses, and AST code diffs."""
    if hypotheses:
        st.subheader("Autonomous Council Hypotheses")
        for h in hypotheses:
            st.info(h)

    st.subheader("Agent Reasoning & Handoff Stream")
    if not agent_logs:
        st.caption("No agent activity recorded yet.")
        return

    for idx, log in enumerate(agent_logs):
        if "[Conductor]" in log or "[Conductor Council]" in log:
            icon = "🎼"
            role = "Conductor Agent"
        elif "[Chaos Controller]" in log:
            icon = "⚡"
            role = "Chaos Controller Agent"
        elif "[Burst Engine]" in log:
            icon = "🚀"
            role = "Synchronized Burst Controller"
        elif "[Forensic Auditor]" in log:
            icon = "🔍"
            role = "Forensic Auditor Agent"
        elif "[Patch Agent]" in log:
            icon = "🛠️"
            role = "Patch & Verification Agent"
        else:
            icon = "🤖"
            role = "Swarm Council"

        with st.chat_message(name=role, avatar=icon):
            st.markdown(f"**{role}**: {log}")

    if patch_diff:
        st.subheader("Synthesized AST Patch Diff")
        st.code(patch_diff, language="diff")
