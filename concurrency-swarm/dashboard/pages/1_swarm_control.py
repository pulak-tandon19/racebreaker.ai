from __future__ import annotations
import streamlit as st
import asyncio
from agents.runner import run_swarm_pipeline

st.set_page_config(page_title="Swarm Control Panel", page_icon="🎛️", layout="wide")
st.title("🎛️ Autonomous Swarm Control Panel")

st.markdown("Configure high-resolution burst parameters and trigger chaos engineering experiments.")

with st.form("swarm_config_form"):
    col1, col2 = st.columns(2)
    with col1:
        endpoint = st.selectbox(
            "Target Microservice Endpoint",
            ["/wallet/debit", "/inventory/reserve", "/voucher/redeem"],
            index=0
        )
        target_entity = st.text_input("Shared Target Entity ID", value="user-001")
        concurrency = st.slider("Burst Concurrency Level (Async Workers)", 2, 50, 15)
        
    with col2:
        max_iters = st.number_input("Maximum Self-Healing Iterations", min_value=1, max_value=10, value=3)
        inject_chaos = st.checkbox("Inject Rolling Pod Restarts during Burst", value=True)
        scale_replicas = st.slider("Target Deployment Scale (Replicas)", 1, 10, 3)

    submitted = st.form_submit_button("⚡ Launch Swarm Hunt", type="primary")

if submitted:
    with st.spinner("Swarm council active: barrier synchronization in progress..."):
        result = asyncio.run(run_swarm_pipeline(
            target_endpoint=endpoint,
            target_entity_id=target_entity,
            concurrency=concurrency,
            max_iterations=max_iters
        ))
        st.session_state.swarm_state = result
        st.success("Burst execution and invariant verification completed!")
        
        st.json({
            "phase": result.get("phase"),
            "iteration": result.get("iteration"),
            "invariant_holds": result.get("invariant_holds"),
            "race_detected": result.get("burst_results", {}).get("race_detected"),
            "wall_clock_us": result.get("burst_results", {}).get("wall_clock_us")
        })
