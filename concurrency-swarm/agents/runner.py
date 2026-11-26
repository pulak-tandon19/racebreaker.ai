from __future__ import annotations
import asyncio
from typing import Any, AsyncGenerator, Dict
from langchain_core.messages import HumanMessage
from agents.graph import swarm_app
from agents.state import SwarmState

async def run_swarm_pipeline(
    target_endpoint: str = "/wallet/debit",
    target_entity_id: str = "user-001",
    concurrency: int = 10,
    max_iterations: int = 3
) -> Dict[str, Any]:
    """Execute the full autonomous Concurrency Swarm Council pipeline."""
    initial_state: SwarmState = {
        "messages": [HumanMessage(content=f"Hunt and remediate distributed race conditions on {target_endpoint}")],
        "phase": "blueprint",
        "iteration": 0,
        "max_iterations": max_iterations,
        "target_endpoint": target_endpoint,
        "target_entity_id": target_entity_id,
        "concurrency": concurrency,
        "burst_recipe": None,
        "burst_results": None,
        "chaos_events": None,
        "audit_report": None,
        "patch_diff": None,
        "invariant_holds": False,
        "agent_log": ["[Council] Swarm Council convened. Launching autonomous hunt."],
        "hypotheses": [],
        "invariant_history": []
    }
    
    final_state = await swarm_app.ainvoke(initial_state)
    return final_state

async def stream_swarm_pipeline(
    target_endpoint: str = "/wallet/debit",
    target_entity_id: str = "user-001",
    concurrency: int = 10
) -> AsyncGenerator[Dict[str, Any], None]:
    """Stream state updates and agent reasoning live as the graph executes."""
    initial_state: SwarmState = {
        "messages": [HumanMessage(content=f"Stream race condition verification on {target_endpoint}")],
        "phase": "blueprint",
        "iteration": 0,
        "max_iterations": 3,
        "target_endpoint": target_endpoint,
        "target_entity_id": target_entity_id,
        "concurrency": concurrency,
        "burst_recipe": None,
        "burst_results": None,
        "chaos_events": None,
        "audit_report": None,
        "patch_diff": None,
        "invariant_holds": False,
        "agent_log": ["[Council] Initializing live event stream."],
        "hypotheses": [],
        "invariant_history": []
    }
    
    async for event in swarm_app.astream(initial_state):
        yield event

if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        
    async def main():
        print("Starting Concurrency Swarm hunt...")
        result = await run_swarm_pipeline()
        print("\n=== Agent Log Stream ===")
        for log in result.get("agent_log", []):
            print(log)
        print("\n=== Final Status ===")
        print("Invariant holds:", result.get("invariant_holds"))
        if result.get("patch_diff"):
            print("\n=== Patch Diff ===")
            print(result.get("patch_diff"))
            
    asyncio.run(main())
