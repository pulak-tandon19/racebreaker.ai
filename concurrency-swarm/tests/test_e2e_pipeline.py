import pytest
from agents.runner import run_swarm_pipeline

@pytest.mark.asyncio
async def test_swarm_pipeline_e2e():
    """Verify that the autonomous Council executes end-to-end and discovers & remediates race conditions."""
    result = await run_swarm_pipeline(
        target_endpoint="/wallet/debit",
        target_entity_id="user-001",
        concurrency=5,
        max_iterations=3
    )
    assert result is not None
    assert result.get("phase") in ["verified", "completed"]
    assert len(result.get("agent_log", [])) >= 4
    assert result.get("invariant_holds") is True
    assert result.get("patch_diff") is not None
