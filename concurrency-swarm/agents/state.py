from __future__ import annotations
from typing import Annotated, Any, Dict, List, Optional, TypedDict
import operator
from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages


class SwarmState(TypedDict):
    # Chat / Thought Stream
    messages: Annotated[List[BaseMessage], add_messages]

    # State tracking
    phase: str  # "blueprint", "burst", "chaos", "audit", "patch", "verified", "completed"
    iteration: int
    max_iterations: int

    # Domain data
    target_endpoint: str
    target_entity_id: str
    concurrency: int
    initial_balance: float
    initial_quantity: int
    require_k8s: bool
    burst_recipe: Optional[Dict[str, Any]]
    burst_results: Optional[Dict[str, Any]]
    chaos_events: Optional[Dict[str, Any]]
    audit_report: Optional[Dict[str, Any]]
    patch_diff: Optional[str]
    invariant_holds: bool

    # Live log stream accumulated across agents
    agent_log: Annotated[List[str], operator.add]
    hypotheses: Annotated[List[str], operator.add]
    invariant_history: Annotated[List[Dict[str, Any]], operator.add]
