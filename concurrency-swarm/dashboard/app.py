from __future__ import annotations
import streamlit as st
import asyncio
from agents.runner import run_swarm_pipeline
from dashboard.components.cards import render_invariant_cards
from dashboard.components.gantt import render_gantt_waterfall
from dashboard.components.agent_log import render_agent_stream

st.set_page_config(
    page_title="Concurrency Swarm & Race-Condition Hunter",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state variables
if "swarm_state" not in st.session_state:
    st.session_state.swarm_state = None
if "is_running" not in st.session_state:
    st.session_state.is_running = False

st.title("⚡ Cloud-Native Concurrency Swarm & Race-Condition Hunter")
st.markdown("""
Autonomous multi-agent verification and chaos engineering platform designed to identify, reproduce,
audit, and remediate distributed race conditions in Kubernetes-orchestrated microservices.
""")

# Top-level action banner
col_a, col_b, col_c = st.columns([2, 1, 1])
with col_a:
    target_endpoint = st.selectbox(
        "Target Mutation Endpoint:",
        ["/wallet/debit", "/inventory/reserve", "/voucher/redeem"],
        help="Select stateful mutation endpoint operating on shared resources across pods"
    )
with col_b:
    concurrency_count = st.slider("Burst Concurrency:", min_value=2, max_value=50, value=10)
with col_c:
    st.write("")
    st.write("")
    run_btn = st.button("🚀 Trigger Swarm Council", type="primary", use_container_width=True)

if run_btn:
    st.session_state.is_running = True
    with st.spinner("Council convened: orchestrating synchronized bursts and invariant checks..."):
        result = asyncio.run(run_swarm_pipeline(
            target_endpoint=target_endpoint,
            target_entity_id="user-001",
            concurrency=concurrency_count
        ))
        st.session_state.swarm_state = result
    st.session_state.is_running = False
    st.success("Autonomous hunt and verification completed!")

state = st.session_state.swarm_state

# Main Overview Dashboard Tabs
tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Invariant Audit & Financial Health",
    "📈 Microsecond Interleaving Waterfall",
    "🤖 Agent Council Reasoning",
    "☸️ Kubernetes Cluster Arena"
])

with tab1:
    if state and state.get("audit_report"):
        render_invariant_cards(state.get("audit_report"))
    else:
        st.info("Trigger a swarm hunt above to inspect live invariant reconciliation.")

with tab2:
    if state and state.get("burst_results"):
        fig = render_gantt_waterfall(state.get("burst_results"))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No burst telemetry available yet. Launch a run above.")

with tab3:
    if state:
        render_agent_stream(
            agent_logs=state.get("agent_log", []),
            hypotheses=state.get("hypotheses", []),
            patch_diff=state.get("patch_diff")
        )
    else:
        st.info("Awaiting Council invocation.")

with tab4:
    st.subheader("Kubernetes Cluster Environment")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("**Target Workload Replicas:**")
        st.code("""
NAME                             READY   STATUS    IP
target-service-7f64bf5c9-9kx4z   1/1     Running   10.42.0.11
target-service-7f64bf5c9-x8m2q   1/1     Running   10.42.0.12
target-service-7f64bf5c9-q7p1w   1/1     Running   10.42.0.13
        """)
    with col2:
        st.markdown("**Stateful Shared Stores:**")
        st.code("""
NAME        READY   STATUS    TYPE
postgres-0  1/1     Running   StatefulSet (ACID Ledger)
redis-0     1/1     Running   StatefulSet (Cache/Locks)
        """)
    with col3:
        st.markdown("**Routing Ingress:**")
        st.code("""
NAME             TYPE        CLUSTER-IP    PORT(S)
target-service   ClusterIP   10.43.0.84    80/TCP
        """)
