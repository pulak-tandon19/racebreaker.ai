import datetime
from pydantic import BaseModel
from chaos_controller.client import get_k8s_clients

class RestartResult(BaseModel):
    revision: str
    restarted_at: str

async def rolling_restart(name: str, namespace: str = 'default') -> RestartResult:
    """Perform a rolling restart on a deployment."""
    _, apps_api = await get_k8s_clients()
    
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    body = {
        "spec": {
            "template": {
                "metadata": {
                    "annotations": {
                        "kubectl.kubernetes.io/restartedAt": now
                    }
                }
            }
        }
    }
    
    dep = apps_api.patch_namespaced_deployment(name=name, namespace=namespace, body=body)
    revision = dep.metadata.annotations.get("deployment.kubernetes.io/revision", "unknown")
    
    return RestartResult(
        revision=revision,
        restarted_at=now
    )
