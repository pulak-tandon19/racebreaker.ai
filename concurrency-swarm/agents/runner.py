from __future__ import annotations
import asyncio
import os
from typing import Any, AsyncGenerator, Dict
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from agents.graph import swarm_app
from agents.state import SwarmState
from agents.nodes.conductor import conductor_node
from agents.nodes.chaos import chaos_controller_node
from agents.nodes.burst import burst_engine_node
from agents.nodes.auditor import forensic_auditor_node
from agents.nodes.patcher import patcher_node, rebuild_target_image_sync
from mcp_servers.audit_server import inspect_baseline_state, reset_baseline_state
from mcp_servers.chaos_server import restart_target_deployment
from mcp_servers.patch_server import restore_original_file

load_dotenv()


def _resolve_entities(target_endpoint: str, target_entity_id: str) -> tuple[str, str, str]:
    user_id = target_entity_id if "wallet" in target_endpoint else "user-001"
    item_id = target_entity_id if "inventory" in target_endpoint else "flash-sale-item-001"
    voucher_code = target_entity_id if "voucher" in target_endpoint else "WELCOME50"
    return user_id, item_id, voucher_code


async def _restore_and_redeploy_if_needed(require_k8s: bool) -> None:
    import hashlib
    import httpx

    route_files = (
        "target_service/app/routes/wallet.py",
        "target_service/app/routes/inventory.py",
        "target_service/app/routes/voucher.py",
    )
    restored_any = False
    for route_file in route_files:
        res = restore_original_file(route_file)
        if res.get("status") == "restored":
            restored_any = True

    if require_k8s:
        disk_hashes = {}
        combined = hashlib.sha256()
        for rf in route_files:
            with open(rf, "rb") as fp:
                data = fp.read()
                disk_hashes[os.path.basename(rf)] = hashlib.sha256(data).hexdigest()
                combined.update(data)

        needs_rollout = restored_any
        if not needs_rollout:
            base_url = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
            try:
                async with httpx.AsyncClient(timeout=3.0) as hc:
                    resp = await hc.get(f"{base_url}/_meta/code-hashes", headers={"Connection": "close"})
                    if resp.status_code == 200:
                        live_hashes = resp.json().get("code_hashes", {})
                        if live_hashes != disk_hashes:
                            needs_rollout = True
            except Exception:
                needs_rollout = True

        if needs_rollout:
            tag = f"orig-{combined.hexdigest()[:10]}"
            image_ref = await asyncio.to_thread(rebuild_target_image_sync, tag)
            await restart_target_deployment(
                deployment=os.getenv("TARGET_DEPLOYMENT", "target-service"),
                namespace=os.getenv("K8S_NAMESPACE", "default"),
                image=image_ref,
            )
    elif restored_any:
        await asyncio.sleep(1.0)


async def run_swarm_pipeline(
    target_endpoint: str = "/wallet/debit",
    target_entity_id: str = "user-001",
    concurrency: int = 10,
    max_iterations: int = 3,
    require_k8s: bool = True,
) -> Dict[str, Any]:
    """Execute the full autonomous Concurrency Swarm Council pipeline against real infrastructure."""
    user_id, item_id, voucher_code = _resolve_entities(target_endpoint, target_entity_id)

    await _restore_and_redeploy_if_needed(require_k8s=require_k8s)

    await reset_baseline_state(
        user_id=user_id,
        initial_balance=1000.0,
        item_id=item_id,
        initial_quantity=10,
        voucher_code=voucher_code,
    )

    initial_state: SwarmState = {
        "messages": [HumanMessage(content=f"Hunt and remediate distributed race conditions on {target_endpoint}")],
        "phase": "blueprint",
        "iteration": 0,
        "max_iterations": max_iterations,
        "target_endpoint": target_endpoint,
        "target_entity_id": target_entity_id,
        "concurrency": concurrency,
        "initial_balance": 1000.0,
        "initial_quantity": 10,
        "require_k8s": require_k8s,
        "burst_recipe": None,
        "burst_results": None,
        "chaos_events": None,
        "audit_report": None,
        "patch_diff": None,
        "invariant_holds": False,
        "agent_log": ["[Council] Swarm Council convened. Launching live organic hunt."],
        "hypotheses": [],
        "invariant_history": [],
    }

    final_state = await swarm_app.ainvoke(initial_state)
    return final_state


async def step_get_initial_balance(
    target_endpoint: str = "/wallet/debit",
    target_entity_id: str = "user-001",
) -> Dict[str, Any]:
    """Step 1: Inspect live baseline state in PostgreSQL and Redis (raises on connection failure)."""
    user_id, item_id, voucher_code = _resolve_entities(target_endpoint, target_entity_id)
    return await inspect_baseline_state(
        user_id=user_id,
        item_id=item_id,
        voucher_code=voucher_code,
    )


async def step_reset_environment(
    target_endpoint: str = "/wallet/debit",
    target_entity_id: str = "user-001",
    require_k8s: bool = True,
) -> Dict[str, Any]:
    """Restore vulnerable route source code (.bak -> .py), redeploy K8s pods if enabled, and reset PG & Redis."""
    await _restore_and_redeploy_if_needed(require_k8s=require_k8s)
    user_id, item_id, voucher_code = _resolve_entities(target_endpoint, target_entity_id)
    return await reset_baseline_state(
        user_id=user_id,
        initial_balance=1000.0,
        item_id=item_id,
        initial_quantity=10,
        voucher_code=voucher_code,
    )


async def step_run_vulnerable_burst(
    target_endpoint: str = "/wallet/debit",
    target_entity_id: str = "user-001",
    concurrency: int = 15,
    require_k8s: bool = True,
) -> Dict[str, Any]:
    """Step 2: Fire real concurrent HTTP burst against live unpatched microservice and audit PostgreSQL/Redis."""
    state: SwarmState = {
        "messages": [HumanMessage(content="Trigger vulnerable attack burst")],
        "phase": "blueprint",
        "iteration": 0,
        "max_iterations": 3,
        "target_endpoint": target_endpoint,
        "target_entity_id": target_entity_id,
        "concurrency": concurrency,
        "initial_balance": 1000.0,
        "initial_quantity": 10,
        "require_k8s": require_k8s,
        "burst_recipe": None,
        "burst_results": None,
        "chaos_events": None,
        "audit_report": None,
        "patch_diff": None,
        "invariant_holds": False,
        "agent_log": ["[Council] Firing live attack burst against target_service."],
        "hypotheses": [],
        "invariant_history": [],
    }

    cmd1 = await conductor_node(state)
    state.update(cmd1.update)

    cmd2 = await chaos_controller_node(state)
    state.update(cmd2.update)

    cmd3 = await burst_engine_node(state)
    state.update(cmd3.update)

    cmd4 = await forensic_auditor_node(state)
    state.update(cmd4.update)

    return state


async def step_apply_code_patch(state: Dict[str, Any]) -> Dict[str, Any]:
    """Step 3: Apply libcst AST patch to disk, rebuild & roll out K8s pods (or reload uvicorn), and reset DB."""
    cmd = await patcher_node(state)  # type: ignore
    new_state = dict(state)
    for k, v in cmd.update.items():
        if k in ("agent_log", "hypotheses", "invariant_history", "messages") and isinstance(v, list):
            new_state[k] = list(new_state.get(k) or []) + v
        else:
            new_state[k] = v
    return new_state


async def step_verify_remediated_burst(state: Dict[str, Any]) -> Dict[str, Any]:
    """Step 4: Re-fire real HTTP burst against patched pods and audit PostgreSQL/Redis."""
    new_state = dict(state)
    cmd_burst = await burst_engine_node(new_state)  # type: ignore
    for k, v in cmd_burst.update.items():
        if k in ("agent_log", "hypotheses", "invariant_history", "messages") and isinstance(v, list):
            new_state[k] = list(new_state.get(k) or []) + v
        else:
            new_state[k] = v

    cmd_audit = await forensic_auditor_node(new_state)  # type: ignore
    for k, v in cmd_audit.update.items():
        if k in ("agent_log", "hypotheses", "invariant_history", "messages") and isinstance(v, list):
            new_state[k] = list(new_state.get(k) or []) + v
        else:
            new_state[k] = v

    return new_state


async def stream_swarm_pipeline(
    target_endpoint: str = "/wallet/debit",
    target_entity_id: str = "user-001",
    concurrency: int = 10,
    require_k8s: bool = True,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Stream state updates and agent reasoning live as the graph executes."""
    initial_state: SwarmState = {
        "messages": [HumanMessage(content=f"Stream race condition verification on {target_endpoint}")],
        "phase": "blueprint",
        "iteration": 0,
        "max_iterations": 3,
        "target_endpoint": target_endpoint,
        "target_entity_id": target_entity_id,
        "concurrency": concurrency,
        "initial_balance": 1000.0,
        "initial_quantity": 10,
        "require_k8s": require_k8s,
        "burst_recipe": None,
        "burst_results": None,
        "chaos_events": None,
        "audit_report": None,
        "patch_diff": None,
        "invariant_holds": False,
        "agent_log": ["[Council] Initializing live event stream."],
        "hypotheses": [],
        "invariant_history": [],
    }

    async for event in swarm_app.astream(initial_state):
        yield event
