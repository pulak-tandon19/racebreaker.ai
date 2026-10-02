from __future__ import annotations
import streamlit as st
from dashboard.components.gantt import render_gantt_waterfall

st.set_page_config(page_title="Microsecond Waterfall", page_icon="⏱️", layout="wide")
st.title("⏱️ Microsecond Interleaving Waterfall Chart")

st.markdown("""
Gantt timeline mapping each asynchronous worker's request departure, time-to-first-byte (TTFB),
and response completion. Requests are tagged with container pod headers (`X-Pod-Name`) to visualize cross-pod overlap.
""")

state = st.session_state.get("swarm_state")
if not state or not state.get("burst_results"):
    st.info("No burst telemetry recorded. Please run a burst in the Swarm Control Panel.")
else:
    burst_res = state["burst_results"]
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Wall-Clock Window", f"{burst_res.get('wall_clock_us', 0)} µs")
    with col2:
        st.metric("Concurrency Pool", len(burst_res.get("timings", [])))
    with col3:
        st.metric("Race Window Overlap", "Detected" if burst_res.get("race_detected") else "None")

    fig = render_gantt_waterfall(burst_res)
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("Raw High-Resolution Worker Timings"):
        st.dataframe(burst_res.get("timings", []))
