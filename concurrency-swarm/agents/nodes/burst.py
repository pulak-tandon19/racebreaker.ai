from __future__ import annotations
import os
from typing import Literal
from langchain_core.messages import AIMessage
from langgraph.types import Command
from agents.state import SwarmState
from mcp_servers.burst_server import run_burst, analyze_timings


async def burst_engine_node(state: SwarmState) -> Command[Literal["forensic_auditor"]]:
    """Synchronized Burst Engine: Fires real barrier-synchronized HTTP requests and records live telemetry."""
    concurrency = state.get("concurrency") or 10
    target_endpoint = state.get("target_endpoint") or "/wallet/debit"
    target_entity = state.get("target_entity_id") or "user-001"

    recipe = state.get("burst_recipe") or {
        "endpoint": target_endpoint,
        "method": "POST",
        "payload_template": {"user_id": target_entity, "amount": 100.0},
        "concurrency": concurrency,
        "target_entity_id": target_entity,
    }

    recipe["concurrency"] = recipe.get("concurrency") or concurrency
    base_url = os.getenv("TARGET_BASE_URL", "http://localhost:8000")

    burst_res = await run_burst(
        endpoint=recipe["endpoint"],
        method=recipe.get("method", "POST"),
        payload=recipe.get("payload_template"),
        concurrency=recipe["concurrency"],
        target_entity_id=recipe.get("target_entity_id", target_entity),
        base_url=base_url,
    )

    analysis = analyze_timings(burst_res["timings"])
    ok_count = sum(1 for t in burst_res["timings"] if t.get("response_body", {}).get("status") == "success")
    err_count = len(burst_res["timings"]) - ok_count

    burst_log = (
        f"[Burst Engine] Real HTTP burst completed! Concurrency={recipe.get('concurrency')}. "
        f"Responses: {ok_count} succeeded, {err_count} rejected/errored. "
        f"Wall-clock duration: {burst_res.get('wall_clock_us', 0)} µs. "
        f"Race window: {analysis.get('race_window_us', 0)} µs ({analysis.get('concurrent_overlaps', 0)} overlapping request pairs). "
        f"Pod distribution: {burst_res.get('pod_distribution')}."
    )

    return Command(
        goto="forensic_auditor",
        update={
            "phase": "burst",
            "burst_results": burst_res,
            "agent_log": [burst_log],
            "messages": [AIMessage(content=burst_log)],
        },
    )
