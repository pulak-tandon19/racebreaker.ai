import asyncio
from pydantic import BaseModel
from typing import List
from chaos_controller.client import get_k8s_clients

class ScaleResult(BaseModel):
    ready: int
    total: int
    pod_names: List[str]

async def scale_deployment(name: str, replicas: int, namespace: str = 'default') -> ScaleResult:
    """Scale a deployment to a given number of replicas and wait for readiness."""
    core_api, apps_api = await get_k8s_clients()
    
    # Patch the deployment
    body = {"spec": {"replicas": replicas}}
    apps_api.patch_namespaced_deployment(name=name, namespace=namespace, body=body)
    
    # Poll until ready
    while True:
        dep = apps_api.read_namespaced_deployment(name=name, namespace=namespace)
        ready = dep.status.ready_replicas or 0
        total = dep.spec.replicas or 0
        if ready == replicas:
            break
        await asyncio.sleep(1)
        
    # Get pod names
    label_selector = f"app={name}"
    pods = core_api.list_namespaced_pod(namespace=namespace, label_selector=label_selector)
    pod_names = [pod.metadata.name for pod in pods.items]
    
    return ScaleResult(
        ready=ready,
        total=total,
        pod_names=pod_names
    )
