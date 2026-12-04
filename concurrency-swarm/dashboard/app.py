from __future__ import annotations
import asyncio
import os
from dotenv import load_dotenv
import httpx
import streamlit as st

load_dotenv()
from agents.runner import (
    run_swarm_pipeline,
    step_get_initial_balance,
    step_reset_environment,
    step_run_vulnerable_burst,
    step_apply_code_patch,
    step_verify_remediated_burst,
)
from mcp_servers.audit_server import _get_pg_pool, _get_redis
from mcp_servers.chaos_server import list_active_pods
from dashboard.components.cards import render_invariant_cards, render_lifecycle_comparison
from dashboard.components.gantt import render_gantt_waterfall
from dashboard.components.agent_log import render_agent_stream

st.set_page_config(
    page_title="Concurrency Swarm & Race-Condition Hunter",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "swarm_state" not in st.session_state:
    st.session_state.swarm_state = None
if "step_stage" not in st.session_state:
    st.session_state.step_stage = 0

st.title("⚡ Cloud-Native Concurrency Swarm & Race-Condition Hunter")
st.markdown(
    "Live multi-agent race-condition hunter running strictly against real **PostgreSQL**, **Redis**, "
    "and **FastAPI** — zero mocks, zero simulated numbers."
)


async def _check_live_infra() -> dict:
    status = {}
    # 1. PostgreSQL
    try:
        pool = await _get_pg_pool()
        await pool.close()
        status["postgres"] = (True, "Connected")
    except Exception as e:
        status["postgres"] = (False, str(e))

    # 2. Redis
    try:
        r = await _get_redis()
        await r.aclose()
        status["redis"] = (True, "Connected")
    except Exception as e:
        status["redis"] = (False, str(e))

    # 3. Target FastAPI service
    base_url = os.getenv("TARGET_BASE_URL", "http://localhost:8000")
    try:
        async with httpx.AsyncClient(timeout=2.0) as hc:
            resp = await hc.get(f"{base_url.rstrip('/')}/health")
            if resp.status_code == 200:
                meta = await hc.get(f"{base_url.rstrip('/')}/_meta/code-hashes")
                pod = meta.json().get("pod_name", "local") if meta.status_code == 200 else "local"
                status["target_service"] = (True, f"Healthy at {base_url} (pod={pod})")
            else:
                status["target_service"] = (False, f"HTTP {resp.status_code} from {base_url}/health")
    except Exception as e:
        status["target_service"] = (False, f"Not reachable at {base_url}: {e}")

    # 4. Kubernetes (optional unless enabled)
    try:
        pods = await list_active_pods("target-service", os.getenv("K8S_NAMESPACE", "default"))
        status["kubernetes"] = (True, f"Connected ({len(pods)} pods)", pods)
    except Exception as e:
        status["kubernetes"] = (False, str(e), [])

    return status


# Top-level controls
col_a, col_b, col_c = st.columns([1.2, 1, 1.3])
with col_a:
    target_endpoint = st.selectbox(
        "Target Mutation Endpoint:",
        ["/wallet/debit", "/inventory/reserve", "/voucher/redeem"],
        help="Select stateful mutation endpoint operating on shared rows in PostgreSQL",
    )
default_entity = (
    "user-001"
    if "wallet" in target_endpoint
    else ("flash-sale-item-001" if "inventory" in target_endpoint else "WELCOME50")
)
with col_b:
    target_entity_id = st.text_input("Target Entity ID / Code:", value=default_entity)
with col_c:
    concurrency_count = st.slider(
        "Burst Concurrency Level (Async Workers):", min_value=2, max_value=50, value=15
    )

require_k8s = st.checkbox(
    "Require Kubernetes Cluster (scale/restart 3 pods in K8s & fail if cluster is unreachable)",
    value=True,
)

st.markdown("---")

exec_mode = st.radio(
    "Choose Execution Mode:",
    [
        "👣 Interactive Step-by-Step Walkthrough",
        "⚡ Full Autonomous Swarm Council (1-Click Run)",
    ],
    horizontal=True,
)

if "Interactive Step-by-Step" in exec_mode:
    st.markdown("### 👣 Step-by-Step Organic Concurrency Lifecycle")
    st.caption(
        "Each step hits real PostgreSQL, Redis, and FastAPI. Start with Reset if you want a clean $1,000.00 baseline & unpatched code."
    )

    b0, b1, b2, b3, b4 = st.columns(5)
    with b0:
        reset_btn = st.button("🔄 Reset DB & Code", use_container_width=True)
    with b1:
        step1_btn = st.button("1️⃣ Baseline State", use_container_width=True)
    with b2:
        step2_btn = st.button(
            "2️⃣ Fire Attack Burst 💥",
            type="primary" if st.session_state.step_stage == 1 else "secondary",
            use_container_width=True,
        )
    with b3:
        step3_btn = st.button(
            "3️⃣ Synthesize Gemini Patch 🛠️",
            type="primary" if st.session_state.step_stage == 2 else "secondary",
            use_container_width=True,
        )
    with b4:
        step4_btn = st.button(
            "4️⃣ Verify Patched Fix 🟢",
            type="primary" if st.session_state.step_stage == 3 else "secondary",
            use_container_width=True,
        )

    if reset_btn:
        try:
            with st.spinner("Restoring original route code, rolling back K8s pods if needed, & resetting PostgreSQL + Redis..."):
                asyncio.run(step_reset_environment(target_endpoint, target_entity_id, require_k8s=require_k8s))
            st.session_state.step_stage = 0
            st.session_state.swarm_state = None
            st.success("Environment reset: route files restored to vulnerable state and PostgreSQL/Redis reset to seed baseline.")
        except Exception as e:
            st.error(f"Reset failed: {e}")

    elif step1_btn:
        try:
            base_info = asyncio.run(step_get_initial_balance(target_endpoint, target_entity_id))
            st.session_state.step_stage = 1
            st.session_state.swarm_state = {
                "phase": "blueprint",
                "target_endpoint": target_endpoint,
                "target_entity_id": target_entity_id,
                "concurrency": concurrency_count,
                "initial_balance": base_info["initial_balance"],
                "initial_quantity": base_info["initial_quantity"],
                "require_k8s": require_k8s,
                "agent_log": [
                    f"[Conductor] Live PostgreSQL baseline queried: wallet=${base_info['initial_balance']:,.2f}, "
                    f"inventory={base_info['initial_quantity']}, ledger_entries={base_info['ledger_entries']}."
                ],
                "invariant_history": [],
                "burst_results": None,
                "audit_report": None,
                "patch_diff": None,
            }
            st.success(
                f"Step 1 Complete (Live DB): Wallet balance = ${base_info['initial_balance']:,.2f}, "
                f"Inventory = {base_info['initial_quantity']}, Ledger rows = {base_info['ledger_entries']}."
            )
            if base_info["ledger_entries"] > 0:
                st.warning("Ledger already has rows from an earlier run. Click '🔄 Reset DB & Code' before attacking if you want a clean slate.")
        except Exception as e:
            st.error(f"Step 1 Failed — Cannot read live baseline: {e}")

    elif step2_btn:
        try:
            with st.spinner(f"Firing {concurrency_count} real concurrent HTTP requests against live target_service..."):
                vuln_state = asyncio.run(
                    step_run_vulnerable_burst(
                        target_endpoint=target_endpoint,
                        target_entity_id=target_entity_id,
                        concurrency=concurrency_count,
                        require_k8s=require_k8s,
                    )
                )
            st.session_state.step_stage = 2
            st.session_state.swarm_state = vuln_state
            if vuln_state.get("invariant_holds"):
                st.warning("Step 2 Complete: Burst ran cleanly and no invariant broke on this attempt (races are stochastic!).")
            else:
                disc = float((vuln_state.get("audit_report") or {}).get("financial_discrepancy", 0.0))
                sign = "+" if disc > 0 else ("-" if disc < 0 else "")
                st.error(f"Step 2 Complete: Real Race Condition Triggered! Live DB discrepancy = {sign}${abs(disc):,.2f}.")
        except Exception as e:
            st.error(f"Step 2 Failed — Live burst/audit could not run: {e}")

    elif step3_btn:
        curr_state = st.session_state.swarm_state
        if not curr_state:
            st.error("Run Step 1 and Step 2 first before applying a patch.")
        else:
            try:
                with st.spinner("Calling Gemini 3.8 Flash to diagnose & synthesize patch, rebuilding Docker image, & rolling out 3 K8s pods..."):
                    patched_state = asyncio.run(step_apply_code_patch(curr_state))
                st.session_state.step_stage = 3
                st.session_state.swarm_state = patched_state
                st.info("Step 3 Complete: Gemini synthesized fix, rolled out across K8s pods, and reset DB for verification!")
            except Exception as e:
                st.error(f"Step 3 Failed — Patch/reload failed: {e}")

    elif step4_btn:
        curr_state = st.session_state.swarm_state
        if not curr_state:
            st.error("Run Steps 1–3 first before verifying the patched service.")
        else:
            try:
                with st.spinner(f"Firing {concurrency_count} real regression requests against patched target_service..."):
                    verified_state = asyncio.run(step_verify_remediated_burst(curr_state))
                st.session_state.step_stage = 4
                st.session_state.swarm_state = verified_state
                if verified_state.get("invariant_holds"):
                    st.success("Step 4 Complete: Real regression burst passed! Zero discrepancy in PostgreSQL & Redis.")
                else:
                    st.error("Step 4 Complete: Invariant STILL violated in PostgreSQL after patch! Inspect details below.")
            except Exception as e:
                st.error(f"Step 4 Failed — Verification burst/audit failed: {e}")

else:
    st.markdown("### ⚡ Full Autonomous Swarm Council")
    st.caption(
        "Automatically resets seed baseline, fires real HTTP burst, audits PostgreSQL/Redis, writes AST patch to disk, waits for server reload, and verifies fix."
    )

    run_all_btn = st.button("🚀 Launch Autonomous Swarm Council", type="primary", use_container_width=True)
    if run_all_btn:
        try:
            with st.spinner(f"Swarm council running live organic hunt ({concurrency_count} workers)..."):
                result = asyncio.run(
                    run_swarm_pipeline(
                        target_endpoint=target_endpoint,
                        target_entity_id=target_entity_id,
                        concurrency=concurrency_count,
                        require_k8s=require_k8s,
                    )
                )
            st.session_state.swarm_state = result
            st.session_state.step_stage = 4
            if result.get("invariant_holds"):
                st.success("Autonomous hunt, live AST remediation, and PostgreSQL verification succeeded!")
            else:
                st.warning("Autonomous swarm finished, but invariant still did not hold. Check logs & audit report.")
        except Exception as e:
            st.error(f"Autonomous Swarm Failed — Required infrastructure missing or error occurred: {e}")

state = st.session_state.swarm_state

st.markdown("---")

tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Invariant Audit & Financial Health",
    "📈 Microsecond Interleaving Waterfall",
    "🤖 Agent Council Reasoning",
    "🔌 Live Infrastructure Status",
])

with tab1:
    render_lifecycle_comparison(state)

    if state and state.get("audit_report"):
        st.subheader("📋 Active PostgreSQL & Redis Audit Telemetry")
        render_invariant_cards(state.get("audit_report"))
    else:
        st.info("💡 Run the walkthrough or swarm hunt above to inspect live invariant reconciliation.")

with tab2:
    if state and state.get("burst_results"):
        st.subheader(
            f"⏱️ Microsecond Interleaving Waterfall ({len(state['burst_results'].get('timings', []))} Live Workers)"
        )
        fig = render_gantt_waterfall(state.get("burst_results"))
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No burst telemetry available yet. Launch a real burst above.")

with tab3:
    if state:
        render_agent_stream(
            agent_logs=state.get("agent_log", []),
            hypotheses=state.get("hypotheses", []),
            patch_diff=state.get("patch_diff"),
        )
    else:
        st.info("Awaiting Council invocation.")

with tab4:
    st.subheader("Live Infrastructure Connectivity Check")
    if st.button("🔄 Refresh Infrastructure Status"):
        pass
    infra = asyncio.run(_check_live_infra())

    c1, c2 = st.columns(2)
    with c1:
        ok, msg = infra["postgres"]
        if ok:
            st.success(f"**PostgreSQL:** {msg}")
        else:
            st.error(f"**PostgreSQL:** {msg}")

        ok, msg = infra["redis"]
        if ok:
            st.success(f"**Redis:** {msg}")
        else:
            st.error(f"**Redis:** {msg}")

    with c2:
        ok, msg = infra["target_service"]
        if ok:
            st.success(f"**Target Microservice (FastAPI):** {msg}")
        else:
            st.error(f"**Target Microservice (FastAPI):** {msg}")

        k_ok, k_msg, k_pods = infra["kubernetes"]
        if k_ok:
            st.success(f"**Kubernetes Cluster:** {k_msg}")
            if k_pods:
                st.dataframe(k_pods)
        else:
            st.warning(f"**Kubernetes Cluster (Optional in Local Mode):** {k_msg}")
