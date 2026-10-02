from __future__ import annotations
import streamlit as st
from dashboard.components.agent_log import render_agent_stream

st.set_page_config(page_title="Agent Reasoning Stream", page_icon="🧠", layout="wide")
st.title("🧠 Autonomous Agent Reasoning Stream & Code Patches")

state = st.session_state.get("swarm_state")
if not state:
    st.info("No active agent stream session. Start a hunt in the Swarm Control Panel.")
else:
    render_agent_stream(
        agent_logs=state.get("agent_log", []),
        hypotheses=state.get("hypotheses", []),
        patch_diff=state.get("patch_diff")
    )
