from __future__ import annotations
import json
from typing import Literal
from pydantic import BaseModel, Field
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.types import Command
from agents.llm import FAST_GEMINI_MODEL, get_llm
from agents.state import SwarmState
from mcp_servers.schema_server import (
    identify_mutation_endpoints,
    inspect_database_schema,
    formulate_burst_recipe,
)
from mcp_servers.audit_server import inspect_baseline_state


class ConductorHypothesis(BaseModel):
    risk_level: str = Field(description="critical, high, or medium")
    race_mechanism: str = Field(description="Short technical name such as TOCTOU Lost-Update or Dual-Write Cache Lag")
    hypothesis_summary: str = Field(
        description="2-3 sentence technical hypothesis explaining how concurrent replicas will break invariants."
    )


async def conductor_node(state: SwarmState) -> Command[Literal["chaos_controller", "burst_engine", "__end__"]]:
    """Conductor Agent: Uses Gemini to analyze contracts/schemas, reads real DB baseline, and blueprints burst."""
    iteration = state.get("iteration", 0)
    max_iter = state.get("max_iterations", 3)

    if state.get("invariant_holds", False) and state.get("phase") == "verified":
        msg = "[Conductor Council] Verification succeeded: All PostgreSQL & Redis invariants hold organically after Gemini remediation."
        return Command(
            goto="__end__",
            update={
                "phase": "completed",
                "messages": [AIMessage(content=msg)],
                "agent_log": [msg],
            },
        )

    if iteration >= max_iter:
        msg = f"[Conductor Council] Execution budget reached ({max_iter} iterations). Halting swarm."
        return Command(
            goto="__end__",
            update={
                "phase": "completed",
                "messages": [AIMessage(content=msg)],
                "agent_log": [msg],
            },
        )

    mutations = identify_mutation_endpoints()
    schema_info = inspect_database_schema()

    target_endpoint = state.get("target_endpoint") or "/wallet/debit"
    target_entity = state.get("target_entity_id") or "user-001"
    concurrency = state.get("concurrency") or 10

    user_id = target_entity if "wallet" in target_endpoint else "user-001"
    item_id = target_entity if "inventory" in target_endpoint else "flash-sale-item-001"
    voucher_code = target_entity if "voucher" in target_endpoint else "WELCOME50"

    baseline = await inspect_baseline_state(
        user_id=user_id,
        item_id=item_id,
        voucher_code=voucher_code,
    )
    initial_balance = baseline["initial_balance"]
    initial_quantity = baseline["initial_quantity"]

    recipe = formulate_burst_recipe(
        endpoint=target_endpoint,
        method="POST",
        concurrency=concurrency,
        target_entity_id=target_entity,
    )

    # Scope prompt tightly and use fast Flash-Lite + minimal thinking so Step 2 fires quickly
    endpoint_meta = next((m for m in mutations if m.get("path") == target_endpoint), {"path": target_endpoint})
    llm = get_llm(model=FAST_GEMINI_MODEL, thinking_level="minimal").with_structured_output(ConductorHypothesis)
    analysis: ConductorHypothesis = await llm.ainvoke(
        [
            SystemMessage(
                content=(
                    "You are the Conductor Agent of a distributed concurrency testing swarm. "
                    "Analyze the target endpoint contract and PostgreSQL schema, then formulate a concise race hypothesis."
                )
            ),
            HumanMessage(
                content=(
                    f"Target Endpoint: {json.dumps(endpoint_meta)}\n"
                    f"Database Tables: {json.dumps(schema_info.get('tables', {}))}\n"
                    f"Burst Concurrency: {concurrency} parallel requests on entity '{target_entity}'\n"
                    f"Live Baseline: wallet_balance=${initial_balance:.2f}, inventory={initial_quantity}"
                )
            ),
        ]
    )

    hypothesis = (
        f"[Gemini Hypothesis | {analysis.risk_level.upper()} | {analysis.race_mechanism}] "
        f"{analysis.hypothesis_summary}"
    )

    conductor_log = (
        f"[Conductor] Gemini blueprint complete ({analysis.race_mechanism}). "
        f"Discovered {len(mutations)} state-mutating endpoints. "
        f"Live PostgreSQL baseline: wallet=${initial_balance:.2f}, inventory={initial_quantity}. "
        f"Dispatching concurrency={concurrency} burst on {target_endpoint}."
    )

    return Command(
        goto="chaos_controller",
        update={
            "phase": "blueprint",
            "iteration": iteration + 1,
            "burst_recipe": recipe,
            "target_endpoint": target_endpoint,
            "target_entity_id": target_entity,
            "concurrency": concurrency,
            "initial_balance": initial_balance,
            "initial_quantity": initial_quantity,
            "hypotheses": [hypothesis],
            "agent_log": [conductor_log],
            "messages": [AIMessage(content=conductor_log)],
        },
    )
