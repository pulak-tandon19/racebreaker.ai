from __future__ import annotations
import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="Pod Distribution Matrix", page_icon="🧩", layout="wide")
st.title("🧩 Pod / Worker Traffic Distribution Matrix")

st.markdown(
    "Visualizes live HTTP routing across target instances recorded from `X-Pod-Name` response headers."
)

state = st.session_state.get("swarm_state")
pod_dist = None
if state and state.get("burst_results"):
    pod_dist = state["burst_results"].get("pod_distribution")

if not pod_dist:
    st.info("No live burst telemetry recorded yet. Run a burst from the main dashboard first.")
    st.stop()

df = pd.DataFrame([
    {"Pod Name": pod, "Requests Routed": count}
    for pod, count in pod_dist.items()
])

col1, col2 = st.columns([1, 1])
with col1:
    fig_bar = px.bar(
        df,
        x="Pod Name",
        y="Requests Routed",
        color="Pod Name",
        title="Traffic Balance per Instance",
        text_auto=True,
    )
    st.plotly_chart(fig_bar, use_container_width=True)

with col2:
    fig_pie = px.pie(
        df,
        names="Pod Name",
        values="Requests Routed",
        title="Routing Distribution Share",
        hole=0.4,
    )
    st.plotly_chart(fig_pie, use_container_width=True)

st.subheader("Live Instance Distribution")
st.table(df)
