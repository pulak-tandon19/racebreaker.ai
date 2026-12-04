from __future__ import annotations
import os
from typing import Literal
from langchain_core.messages import AIMessage
from langgraph.types import Command
from agents.state import SwarmState
from burst_engine.executor import verify_target_health
from mcp_servers.chaos_server import scale_target_deployment, list_active_pods


async def chaos_controller_node(state: SwarmState) -> Command[Literal["burst_engine"]]:
    """Verify live target replicas (Kubernetes if enabled/required, or live HTTP workers directly)."""
    require_k8s = bool(state.get("require_k8s", False))

    if require_k8s:
        scale_res = await scale_target_deployment(deployment="target-service", replicas=3)
        pods = await list_active_pods(deployment="target-service")
        pod_names = [p.get("name", "unknown") for p in pods]
        chaos_log = (
            f"[Chaos Controller] Kubernetes deployment active across {len(pods)} pod replicas: "
            f"{', '.join(pod_names)}."
        )
        chaos_events = {"mode": "kubernetes", "scaling": scale_res, "active_pods": pods}
    else:
        env_urls = os.getenv("TARGET_BASE_URLS", "").strip()
        if env_urls:
            target_urls = [u.strip() for u in env_urls.split(",") if u.strip()]
        else:
            target_urls = [os.getenv("TARGET_BASE_URL", "http://localhost:8000")]

        live_instances = await verify_target_health(target_urls)
        instance_desc = ", ".join(
            f"{inst.get('pod_name', 'local')} ({inst['url']})" for inst in live_instances
        )
        chaos_log = (
            f"[Chaos Controller] Kubernetes not enabled; verified {len(live_instances)} live FastAPI "
            f"instance(s) directly: {instance_desc}."
        )
        chaos_events = {"mode": "local_http", "live_instances": live_instances}

    return Command(
        goto="burst_engine",
        update={
            "phase": "chaos",
            "chaos_events": chaos_events,
            "agent_log": [chaos_log],
            "messages": [AIMessage(content=chaos_log)],
        },
    )
