import asyncio
import time
from typing import List, Dict, Any
from burst_engine.models import BurstRecipe, BurstResult, TimingRecord
from burst_engine.pool import create_warmed_client
from burst_engine.barrier import burst_worker

def compute_race_window(timings: List[TimingRecord]) -> Dict[str, Any]:
    """Find overlapping request windows across different pods."""
    if not timings:
        return {"race_window_us": 0, "overlapping_pairs": 0, "pods_involved": []}
        
    min_start = min(t.request_sent_ns for t in timings)
    max_end = max(t.response_complete_ns for t in timings)
    
    race_window_us = (max_end - min_start) // 1000
    pods = list(set(t.pod_name for t in timings))
    
    overlaps = 0
    for i in range(len(timings)):
        for j in range(i + 1, len(timings)):
            t1, t2 = timings[i], timings[j]
            # Check overlap
            if max(t1.request_sent_ns, t2.request_sent_ns) < min(t1.response_complete_ns, t2.response_complete_ns):
                if t1.pod_name != t2.pod_name:
                    overlaps += 1
                    
    return {
        "race_window_us": race_window_us,
        "overlapping_pairs": overlaps,
        "pods_involved": pods
    }

async def execute_burst(recipe: BurstRecipe, base_url: str) -> BurstResult:
    """Execute a burst of requests to trigger race conditions."""
    client = create_warmed_client(base_url, recipe.concurrency)
    barrier = asyncio.Barrier(recipe.concurrency)
    
    start_time = time.perf_counter_ns()
    
    try:
        async with asyncio.TaskGroup() as tg:
            tasks = []
            for i in range(recipe.concurrency):
                task = tg.create_task(burst_worker(i, client, barrier, recipe, base_url))
                tasks.append(task)
                
        timings = [t.result() for t in tasks]
    finally:
        await client.aclose()
        
    end_time = time.perf_counter_ns()
    wall_clock_us = (end_time - start_time) // 1000
    
    pod_dist: Dict[str, int] = {}
    for t in timings:
        pod_dist[t.pod_name] = pod_dist.get(t.pod_name, 0) + 1
        
    race_info = compute_race_window(timings)
    race_detected = race_info["overlapping_pairs"] > 0
    
    return BurstResult(
        recipe=recipe,
        timings=timings,
        wall_clock_us=wall_clock_us,
        race_detected=race_detected,
        pod_distribution=pod_dist
    )
