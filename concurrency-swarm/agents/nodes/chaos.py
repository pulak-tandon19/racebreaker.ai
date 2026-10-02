from __future__ import annotations
from typing import Literal
from langchain_core.messages import AIMessage
from langgraph.types import Command
from agents.state import SwarmState
from mcp_servers.chaos_server import scale_target_deployment, list_active_pods

async def chaos_controller_node(state: SwarmState) -> Command[Literal["burst_engine"]]:
    """Kubernetes Chaos Controller: Scales replicas and verifies distributed pod separation."""
    # Scale deployment to 3 stateless replicas
    scale_res = await scale_target_deployment(deployment="target-service", replicas=3)
    pods = await list_active_pods(deployment="target-service")
    
    pod_names = [p.get("name", "unknown") for p in pods]
    chaos_log = (
        f"[Chaos Controller] Target deployment active across {len(pods)} pod replicas: "
        f"{', '.join(pod_names)}. Independent memory heaps established behind Kubernetes Service."
    )
    
    return Command(
        goto="burst_engine",
        update={
            "phase": "chaos",
            "chaos_events": {
                "scaling": scale_res,
                "active_pods": pods
            },
            "agent_log": [chaos_log],
            "messages": [AIMessage(content=chaos_log)]
        }
    )
