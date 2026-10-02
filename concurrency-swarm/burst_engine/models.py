from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Optional, Dict, List

class BurstRecipe(BaseModel):
    endpoint: str
    method: str = 'POST'
    payload_template: dict
    concurrency: int = 10
    target_entity_id: str
    expected_invariant_name: str = 'ledger_balance'

class TimingRecord(BaseModel):
    worker_id: int
    request_sent_ns: int
    ttfb_ns: int
    response_complete_ns: int
    status_code: int
    response_body: dict
    pod_name: str
    trace_id: str

class BurstResult(BaseModel):
    recipe: BurstRecipe
    timings: List[TimingRecord]
    wall_clock_us: int
    race_detected: bool = False
    pod_distribution: Optional[Dict[str, int]] = None
