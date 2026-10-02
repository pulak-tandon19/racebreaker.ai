from __future__ import annotations
from langgraph.graph import StateGraph, START, END
from agents.state import SwarmState
from agents.nodes.conductor import conductor_node
from agents.nodes.chaos import chaos_controller_node
from agents.nodes.burst import burst_engine_node
from agents.nodes.auditor import forensic_auditor_node
from agents.nodes.patcher import patcher_node

def build_swarm_graph() -> StateGraph:
    """Build the autonomous Council StateGraph utilizing Command-based atomic handoffs."""
    builder = StateGraph(SwarmState)
    
    # Register council agent nodes
    builder.add_node("conductor", conductor_node)
    builder.add_node("chaos_controller", chaos_controller_node)
    builder.add_node("burst_engine", burst_engine_node)
    builder.add_node("forensic_auditor", forensic_auditor_node)
    builder.add_node("patcher", patcher_node)
    
    # Graph entrypoint
    builder.add_edge(START, "conductor")
    
    # Hand-offs between nodes are driven dynamically by Command(goto=...)
    return builder.compile()

swarm_app = build_swarm_graph()
