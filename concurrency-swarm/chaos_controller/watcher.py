import asyncio
from typing import Callable, List
from pydantic import BaseModel
from kubernetes import watch
from chaos_controller.client import get_k8s_clients

class PodInfo(BaseModel):
    name: str
    ip: str
    status: str
    node: str
    ready: bool
    age_seconds: int

async def watch_pods(deployment: str, namespace: str, callback: Callable) -> None:
    """Watch pod events for a given deployment."""
    core_api, _ = await get_k8s_clients()
    w = watch.Watch()
    
    # Run watch in thread to not block async event loop (simplified for async example)
    for event in w.stream(core_api.list_namespaced_pod, namespace=namespace, label_selector=f"app={deployment}"):
        pod = event['object']
        await callback(event['type'], pod.metadata.name, pod.status.phase)

async def list_pods(deployment: str, namespace: str) -> List[PodInfo]:
    """List pod information for a deployment."""
    core_api, _ = await get_k8s_clients()
    
    pods = core_api.list_namespaced_pod(namespace=namespace, label_selector=f"app={deployment}", _request_timeout=2)
    
    results = []
    for pod in pods.items:
        ready = False
        if pod.status.container_statuses:
            ready = all(cs.ready for cs in pod.status.container_statuses)
            
        import datetime
        now = datetime.datetime.now(datetime.timezone.utc)
        age = (now - pod.metadata.creation_timestamp).total_seconds() if pod.metadata.creation_timestamp else 0
        
        results.append(PodInfo(
            name=pod.metadata.name,
            ip=pod.status.pod_ip or "",
            status=pod.status.phase or "",
            node=pod.spec.node_name or "",
            ready=ready,
            age_seconds=int(age)
        ))
        
    return results
