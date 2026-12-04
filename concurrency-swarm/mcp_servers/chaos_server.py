from __future__ import annotations
from typing import Any, Dict, List
from fastmcp import FastMCP
from chaos_controller.scaler import scale_deployment
from chaos_controller.restarter import rolling_restart
from chaos_controller.watcher import list_pods

chaos_mcp = FastMCP(
    name="KubernetesChaosController",
    instructions="Tools to orchestrate Kubernetes pod scaling, rolling restarts, and observe pod lifecycles.",
)


@chaos_mcp.tool()
async def scale_target_deployment(
    deployment: str = "target-service",
    replicas: int = 3,
    namespace: str = "default",
) -> Dict[str, Any]:
    """Scale a target deployment to N replicas and await rollout status."""
    try:
        res = await scale_deployment(deployment, replicas, namespace)
        return res.model_dump()
    except Exception as e:
        raise RuntimeError(
            f"Kubernetes cluster unavailable while scaling deployment '{deployment}' in namespace '{namespace}': {e}"
        ) from e


@chaos_mcp.tool()
async def restart_target_deployment(
    deployment: str = "target-service",
    namespace: str = "default",
    image: str | None = None,
) -> Dict[str, Any]:
    """Trigger a Kubernetes rolling restart (with optional new image tag) of target pods."""
    try:
        res = await rolling_restart(deployment, namespace, image=image)
        return res.model_dump()
    except Exception as e:
        raise RuntimeError(
            f"Kubernetes cluster unavailable while restarting deployment '{deployment}' in namespace '{namespace}': {e}"
        ) from e


@chaos_mcp.tool()
async def list_active_pods(
    deployment: str = "target-service",
    namespace: str = "default",
) -> List[Dict[str, Any]]:
    """List active pod replicas, container readiness, and pod IP addresses."""
    try:
        pods = await list_pods(deployment, namespace)
        return [p.model_dump() for p in pods]
    except Exception as e:
        raise RuntimeError(
            f"Kubernetes cluster unavailable while listing pods for '{deployment}' in namespace '{namespace}': {e}"
        ) from e
