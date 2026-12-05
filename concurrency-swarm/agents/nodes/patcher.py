from __future__ import annotations
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
from typing import Literal
import httpx
from pydantic import BaseModel, Field
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.types import Command
from agents.llm import get_llm
from agents.state import SwarmState
from mcp_servers.patch_server import inspect_file_vulnerabilities, write_validated_patch
from mcp_servers.audit_server import reset_baseline_state
from mcp_servers.chaos_server import restart_target_deployment
from mcp_servers.schema_server import inspect_database_schema


class RemediationPatch(BaseModel):
    root_cause: str = Field(description="Concise technical explanation of the concurrency bug observed in code + audit.")
    strategy: str = Field(description="Short strategy identifier, e.g. transaction_select_for_update or atomic_sql.")
    patched_code: str = Field(
        description="Complete, valid Python source code for the target route file with the concurrency flaw fixed."
    )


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


async def _wait_for_service_hash(route_filename: str, expected_hash: str, timeout_s: float = 25.0) -> None:
    """Poll running target_service /_meta/code-hashes until live instances serve the expected code hash."""
    env_urls = os.getenv("TARGET_BASE_URLS", "").strip()
    if env_urls:
        target_urls = [u.strip() for u in env_urls.split(",") if u.strip()]
    else:
        target_urls = [os.getenv("TARGET_BASE_URL", "http://localhost:8000")]

    deadline = asyncio.get_running_loop().time() + timeout_s
    async with httpx.AsyncClient(timeout=3.0) as client:
        while asyncio.get_running_loop().time() < deadline:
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


async def _synthesize_patch_with_llm(
    target_file: str,
    source_code: str,
    vulns: list,
    audit_summary: dict,
    tables: dict,
) -> RemediationPatch:
    """Call Gemini with strictly scoped file + summarized audit context to synthesize a verified fix."""
    llm = get_llm(thinking_level="low").with_structured_output(RemediationPatch)

    system_msg = SystemMessage(
        content=(
            "You are a senior distributed-systems Python/PostgreSQL engineer fixing concurrency race conditions "
            "in a FastAPI microservice running across 3 Kubernetes pods sharing PostgreSQL (asyncpg) and Redis.\n"
            "Rules:\n"
            "1. Return the COMPLETE, valid Python file content in `patched_code` (not a partial snippet).\n"
            "2. Preserve all existing imports, APIRouter prefix/route paths, Pydantic request/response models, "
            "Depends(get_pool), Depends(get_redis), settings.POD_NAME, request.state.trace_id, and all "
            "ledger / reservations / redemptions / Redis cache updates.\n"
            "3. Remember `asyncpg` pool.acquire() runs in autocommit mode unless wrapped in `async with conn.transaction():`. "
            "`SELECT ... FOR UPDATE` MUST sit inside `async with conn.transaction():` to actually hold row locks across "
            "the read, check, UPDATE, INSERT, and cache update.\n"
            "4. For voucher redemption, do NOT let an unlocked Redis `cache_get` bypass or race ahead of the "
            "database `SELECT ... FOR UPDATE` inside `conn.transaction()`."
        )
    )

    user_prompt = (
        f"Target file: {target_file}\n\n"
        f"--- CURRENT SOURCE CODE ---\n{source_code}\n--- END SOURCE CODE ---\n\n"
        f"Static CST findings: {json.dumps(vulns)}\n"
        f"Summarized Live Audit Failure: {json.dumps(audit_summary)}\n"
        f"PostgreSQL Tables: {json.dumps(tables)}\n\n"
        "Diagnose the root cause and output the complete fixed Python module."
    )

    patch: RemediationPatch = await llm.ainvoke([system_msg, HumanMessage(content=user_prompt)])

    # Syntax validation retry loop if Gemini makes a minor syntax mistake
    try:
        compile(patch.patched_code, target_file, "exec")
    except SyntaxError as err:
        retry_msg = HumanMessage(
            content=(
                f"Your `patched_code` failed Python `compile()` with SyntaxError: {err}. "
                "Fix the syntax error and return the complete valid Python file."
            )
        )
        patch = await llm.ainvoke([system_msg, HumanMessage(content=user_prompt), retry_msg])
        compile(patch.patched_code, target_file, "exec")

    if "APIRouter" not in patch.patched_code or "@router." not in patch.patched_code:
        raise RuntimeError(
            "LLM synthesized code omitted required FastAPI APIRouter/@router decorator; aborting unsafe patch."
        )

    return patch


async def patcher_node(state: SwarmState) -> Command[Literal["burst_engine", "conductor"]]:
    """Patch & Verification Agent: Calls Gemini to synthesize fix, validates & writes to disk, rolls out K8s pods."""
    target_endpoint = state.get("target_endpoint", "/wallet/debit")
    target_entity = state.get("target_entity_id", "user-001")
    require_k8s = bool(state.get("require_k8s", False))

    if "wallet" in target_endpoint:
        target_file = "target_service/app/routes/wallet.py"
    elif "inventory" in target_endpoint:
        target_file = "target_service/app/routes/inventory.py"
    else:
        target_file = "target_service/app/routes/voucher.py"

    abs_file = os.path.abspath(target_file)
    with open(abs_file, "r", encoding="utf-8") as f:
        source_code = f.read()

    vulns = inspect_file_vulnerabilities(file_path=target_file)
    schema_info = inspect_database_schema()

    # Summarize audit report cleanly (no raw worker timing dumps)
    raw_audit = state.get("audit_report") or {}
    audit_summary = {
        "financial_discrepancy": raw_audit.get("financial_discrepancy"),
        "cache_mismatches": raw_audit.get("cache_mismatches"),
        "race_window_us": raw_audit.get("race_window_us"),
        "failed_invariants": [
            {
                "name": inv.get("name"),
                "expected": inv.get("expected"),
                "actual": inv.get("actual"),
                "discrepancy": inv.get("discrepancy"),
                "details": inv.get("details"),
            }
            for inv in raw_audit.get("invariants", [])
            if not inv.get("passed", False)
        ],
    }

    remediation = await _synthesize_patch_with_llm(
        target_file=target_file,
        source_code=source_code,
        vulns=vulns,
        audit_summary=audit_summary,
        tables=schema_info.get("tables", {}),
    )

    patch_result = write_validated_patch(
        file_path=target_file,
        patched_code=remediation.patched_code,
        strategy=remediation.strategy,
    )

    with open(abs_file, "rb") as f:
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
        f"[Patch Agent | Gemini 3.8 Flash] Root cause: {remediation.root_cause} "
        f"Applied LLM-synthesized fix ({remediation.strategy}) to {target_file}, "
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
