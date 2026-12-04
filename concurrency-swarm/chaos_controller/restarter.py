import asyncio
import datetime
from typing import Optional
from pydantic import BaseModel
from chaos_controller.client import get_k8s_clients


class RestartResult(BaseModel):
    revision: str
    restarted_at: str
    image: Optional[str] = None


async def rolling_restart(
    name: str,
    namespace: str = "default",
    image: Optional[str] = None,
) -> RestartResult:
    """Perform a rolling restart (and optional image tag update) on a Kubernetes deployment."""
    core_api, apps_api = await get_k8s_clients()

    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    template_spec: dict = {}
    if image:
        cur_dep = apps_api.read_namespaced_deployment(name=name, namespace=namespace)
        container_name = cur_dep.spec.template.spec.containers[0].name
        template_spec = {
            "spec": {
                "containers": [
                    {
                        "name": container_name,
                        "image": image,
                    }
                ]
            }
        }

    body = {
        "spec": {
            "template": {
                "metadata": {
                    "annotations": {
                        "kubectl.kubernetes.io/restartedAt": now
                    }
                },
                **template_spec,
            }
        }
    }

    dep = apps_api.patch_namespaced_deployment(name=name, namespace=namespace, body=body)
    target_gen = dep.metadata.generation
    desired = dep.spec.replicas or 1

    deadline = asyncio.get_running_loop().time() + 120.0
    while asyncio.get_running_loop().time() < deadline:
        cur = apps_api.read_namespaced_deployment(name=name, namespace=namespace)
        status = cur.status
        pods = core_api.list_namespaced_pod(namespace=namespace, label_selector=f"app={name}")
        running_ready = [
            p
            for p in pods.items
            if p.metadata.deletion_timestamp is None
            and p.status.phase == "Running"
            and p.status.container_statuses
            and all(cs.ready for cs in p.status.container_statuses)
        ]
        if (
            (status.observed_generation or 0) >= (target_gen or 0)
            and (status.updated_replicas or 0) == desired
            and (status.ready_replicas or 0) == desired
            and (status.available_replicas or 0) == desired
            and len(pods.items) == desired
            and len(running_ready) == desired
        ):
            revision = (cur.metadata.annotations or {}).get("deployment.kubernetes.io/revision", "unknown")
            return RestartResult(revision=revision, restarted_at=now, image=image)
        await asyncio.sleep(1.0)

    raise RuntimeError(
        f"Kubernetes rollout for deployment '{name}' in namespace '{namespace}' did not complete within 120s."
    )
