from __future__ import annotations
import asyncio
import hashlib
import os
import shutil
import subprocess
from typing import Literal
import httpx
from langchain_core.messages import AIMessage
from langgraph.types import Command
from agents.state import SwarmState
from mcp_servers.patch_server import inspect_file_vulnerabilities, apply_ast_patch
from mcp_servers.audit_server import reset_baseline_state
from mcp_servers.chaos_server import restart_target_deployment


def _find_docker_bin() -> str:
    found = shutil.which("docker")
    if found:
        return found
    for candidate in (
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\docker.exe"),
        r"C:\Program Files\Docker\Docker\resources\bin\docker.exe",
    ):
        if os.path.exists(candidate):
            return candidate
    raise RuntimeError("Docker CLI ('docker') not found on PATH or standard Docker Desktop locations.")


def rebuild_target_image_sync(tag: str = "latest") -> str:
    """Rebuild target-service:<tag> Docker image from ./target_service."""
    docker_bin = _find_docker_bin()
    docker_dir = os.path.dirname(docker_bin)
    env = os.environ.copy()
    env["PATH"] = f"{docker_dir}{os.pathsep}{env.get('PATH', '')}"

    image_ref = f"target-service:{tag}"
    target_dir = os.path.abspath("target_service")
    proc = subprocess.run(
        [docker_bin, "build", "-t", image_ref, target_dir],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Docker image build failed for {image_ref}:\n{proc.stderr or proc.stdout}"
        )
    return image_ref


async def _wait_for_service_hash(route_filename: str, expected_hash: str, timeout_s: float = 20.0) -> None:
    """Poll running target_service /_meta/code-hashes until live instances serve the expected code hash."""
    env_urls = os.getenv("TARGET_BASE_URLS", "").strip()
    if env_urls:
        target_urls = [u.strip() for u in env_urls.split(",") if u.strip()]
    else:
        target_urls = [os.getenv("TARGET_BASE_URL", "http://localhost:8000")]

    deadline = asyncio.get_running_loop().time() + timeout_s
    async with httpx.AsyncClient(timeout=2.0) as client:
        while asyncio.get_running_loop().time() < deadline:
            # Make multiple probes so K8s load balancer hits pods with updated image
            all_updated = True
            for url in target_urls:
                for _ in range(3):
                    try:
                        resp = await client.get(
                            f"{url.rstrip('/')}/_meta/code-hashes",
                            headers={"Connection": "close"},
                        )
                        if resp.status_code != 200:
                            all_updated = False
                            break
                        live_hash = resp.json().get("code_hashes", {}).get(route_filename)
                        if live_hash != expected_hash:
                            all_updated = False
                            break
                    except Exception:
                        all_updated = False
                        break
                if not all_updated:
                    break
            if all_updated:
                return
            await asyncio.sleep(0.5)

    raise RuntimeError(
        f"Code update was written to '{route_filename}', but live target_service ({', '.join(target_urls)}) "
        "is still serving a different code hash. Ensure K8s rollout finished or uvicorn was started with '--reload'."
    )


async def patcher_node(state: SwarmState) -> Command[Literal["burst_engine", "conductor"]]:
    """Patch & Verification Agent: Applies libcst AST patch, rebuilds/reloads pods, and resets DB baseline."""
    target_endpoint = state.get("target_endpoint", "/wallet/debit")
    target_entity = state.get("target_entity_id", "user-001")
    require_k8s = bool(state.get("require_k8s", False))

    if "wallet" in target_endpoint:
        target_file = "target_service/app/routes/wallet.py"
    elif "inventory" in target_endpoint:
        target_file = "target_service/app/routes/inventory.py"
    else:
        target_file = "target_service/app/routes/voucher.py"

    vulns = inspect_file_vulnerabilities(file_path=target_file)

    patch_result = apply_ast_patch(
        file_path=target_file,
        strategy="for_update",
        write_to_disk=True,
    )

    with open(os.path.abspath(target_file), "rb") as f:
        new_hash = hashlib.sha256(f.read()).hexdigest()

    if require_k8s:
        image_ref = await asyncio.to_thread(rebuild_target_image_sync, new_hash[:12])
        ns = os.getenv("K8S_NAMESPACE", "default")
        dep = os.getenv("TARGET_DEPLOYMENT", "target-service")
        restart_res = await restart_target_deployment(deployment=dep, namespace=ns, image=image_ref)
        deploy_note = (
            f"built '{image_ref}' & completed Kubernetes rolling update (rev {restart_res.get('revision')})"
        )
    else:
        deploy_note = "verified live target_service reload"

    await _wait_for_service_hash(os.path.basename(target_file), new_hash, timeout_s=25.0)

    user_id = target_entity if "wallet" in target_endpoint else "user-001"
    item_id = target_entity if "inventory" in target_endpoint else "flash-sale-item-001"
    voucher_code = target_entity if "voucher" in target_endpoint else "WELCOME50"

    await reset_baseline_state(
        user_id=user_id,
        initial_balance=1000.0,
        item_id=item_id,
        initial_quantity=10,
        voucher_code=voucher_code,
    )

    diff = patch_result.get("diff") or ""
    patch_log = (
        f"[Patch Agent] Identified {len(vulns)} concurrency flaw(s) in {target_file}. "
        f"Applied libcst AST transformation to disk (conn.transaction() + SELECT ... FOR UPDATE), "
        f"{deploy_note}, and reset PostgreSQL/Redis baseline for regression verification."
    )

    return Command(
        goto="burst_engine",
        update={
            "phase": "patch",
            "patch_diff": diff,
            "initial_balance": 1000.0,
            "initial_quantity": 10,
            "agent_log": [patch_log],
            "messages": [AIMessage(content=patch_log)],
        },
    )
