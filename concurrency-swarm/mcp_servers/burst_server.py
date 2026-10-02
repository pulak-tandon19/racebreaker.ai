from __future__ import annotations
from typing import Any, Dict
from fastmcp import FastMCP
from burst_engine.models import BurstRecipe, BurstResult
from burst_engine.executor import execute_burst, compute_race_window

burst_mcp = FastMCP(
    name="SynchronizedBurstEngine",
    instructions="Tools to execute sub-millisecond barrier-synchronized HTTP load bursts and compute race windows."
)

@burst_mcp.tool()
async def run_burst(
    endpoint: str,
    method: str = "POST",
    payload: Dict[str, Any] | None = None,
    concurrency: int = 10,
    target_entity_id: str = "user-001",
    base_url: str = "http://localhost:8000"
) -> Dict[str, Any]:
    """Execute a precision-timed barrier-synchronized load burst against the target microservice."""
    recipe = BurstRecipe(
        endpoint=endpoint,
        method=method,
        payload_template=payload or {},
        concurrency=concurrency,
        target_entity_id=target_entity_id
    )
    result: BurstResult = await execute_burst(recipe, base_url)
    return result.model_dump()

@burst_mcp.tool()
def analyze_timings(timings: list[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute microsecond race window delta, overlapping worker pairs, and traffic distribution."""
    from burst_engine.models import TimingRecord
    parsed = [TimingRecord(**t) for t in timings]
    return compute_race_window(parsed)
