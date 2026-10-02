import pytest
from burst_engine.models import BurstRecipe, TimingRecord, BurstResult
from burst_engine.executor import compute_race_window

def test_burst_recipe_creation():
    recipe = BurstRecipe(
        endpoint="/wallet/debit",
        method="POST",
        payload_template={"user_id": "user-001", "amount": 50.0},
        concurrency=5,
        target_entity_id="user-001"
    )
    assert recipe.endpoint == "/wallet/debit"
    assert recipe.concurrency == 5

def test_compute_race_window_with_overlaps():
    # 2 overlapping workers on different pods
    t1 = TimingRecord(
        worker_id=1,
        request_sent_ns=1000,
        ttfb_ns=500,
        response_complete_ns=2000,
        status_code=200,
        response_body={},
        pod_name="pod-1",
        trace_id="trc-1"
    )
    t2 = TimingRecord(
        worker_id=2,
        request_sent_ns=1200,
        ttfb_ns=400,
        response_complete_ns=1800,
        status_code=200,
        response_body={},
        pod_name="pod-2",
        trace_id="trc-2"
    )
    
    result = compute_race_window([t1, t2])
    assert result["overlapping_pairs"] == 1
    assert "pod-1" in result["pods_involved"]
    assert "pod-2" in result["pods_involved"]
