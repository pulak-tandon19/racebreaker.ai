from __future__ import annotations
import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="Pod Distribution Matrix", page_icon="🧩", layout="wide")
st.title("🧩 Kubernetes Pod Traffic Distribution Matrix")

st.markdown("""
Visualizes Layer 4/7 round-robin traffic routing by the Kubernetes Service (`ClusterIP` / `kube-proxy`)
across ephemeral target pod replicas.
""")

state = st.session_state.get("swarm_state")
pod_dist = None
if state and state.get("burst_results"):
    pod_dist = state["burst_results"].get("pod_distribution")

if not pod_dist:
    # Default visual matrix representation
    pod_dist = {"target-service-pod-1": 4, "target-service-pod-2": 3, "target-service-pod-3": 3}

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
        title="Traffic Balance per Pod Replica",
        text_auto=True
    )
    st.plotly_chart(fig_bar, use_container_width=True)

with col2:
    fig_pie = px.pie(
        df,
        names="Pod Name",
        values="Requests Routed",
        title="Routing Distribution Share",
        hole=0.4
    )
    st.plotly_chart(fig_pie, use_container_width=True)

st.subheader("Pod Topology & Endpoint Health")
st.table(df)
