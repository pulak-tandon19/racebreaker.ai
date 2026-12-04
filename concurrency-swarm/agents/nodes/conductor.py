from __future__ import annotations
from typing import Literal
from langchain_core.messages import AIMessage
from langgraph.types import Command
from agents.state import SwarmState
from mcp_servers.schema_server import (
    identify_mutation_endpoints,
    inspect_database_schema,
    formulate_burst_recipe,
)
from mcp_servers.audit_server import inspect_baseline_state


async def conductor_node(state: SwarmState) -> Command[Literal["chaos_controller", "burst_engine", "__end__"]]:
    """Conductor Agent: Ingests contracts, reads real DB baseline, blueprints invariants, and routes execution."""
    iteration = state.get("iteration", 0)
    max_iter = state.get("max_iterations", 3)

    if state.get("invariant_holds", False) and state.get("phase") == "verified":
        msg = "[Conductor Council] Verification succeeded: All PostgreSQL & Redis invariants hold organically after AST patch remediation."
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
    inspect_database_schema()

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

    hypothesis = (
        f"[Hypothesis] Endpoint {target_endpoint} mutates shared entity '{target_entity}' "
        f"without transaction-scoped row locks. Firing {concurrency} barrier-synchronized requests "
        f"will expose real read-modify-write lost updates in PostgreSQL."
    )

    conductor_log = (
        f"[Conductor] Blueprinting complete. Discovered {len(mutations)} state-mutating endpoints. "
        f"Queried live PostgreSQL baseline: wallet balance=${initial_balance:.2f}, inventory={initial_quantity}. "
        f"Formulated burst recipe targeting {target_endpoint} with concurrency={concurrency} on '{target_entity}'."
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
