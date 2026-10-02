from kubernetes import client, config
from typing import Tuple

async def get_k8s_clients() -> Tuple[client.CoreV1Api, client.AppsV1Api]:
    """Load kubeconfig and return CoreV1Api and AppsV1Api clients."""
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
        
    core_api = client.CoreV1Api()
    apps_api = client.AppsV1Api()
    
    return core_api, apps_api
