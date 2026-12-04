import asyncio
import os
import time
from typing import List, Dict, Any
import httpx
from burst_engine.models import BurstRecipe, BurstResult, TimingRecord
from burst_engine.pool import create_warmed_client
from burst_engine.barrier import burst_worker


def compute_race_window(timings: List[TimingRecord]) -> Dict[str, Any]:
    """Find overlapping request windows across pods or concurrent workers."""
    if not timings:
        return {"race_window_us": 0, "overlapping_pairs": 0, "cross_pod_overlaps": 0, "pods_involved": []}

    min_start = min(t.request_sent_ns for t in timings)
    max_end = max(t.response_complete_ns for t in timings)

    race_window_us = (max_end - min_start) // 1000
    pods = sorted(set(t.pod_name for t in timings))

    all_overlaps = 0
    cross_pod_overlaps = 0
    for i in range(len(timings)):
        for j in range(i + 1, len(timings)):
            t1, t2 = timings[i], timings[j]
            if max(t1.request_sent_ns, t2.request_sent_ns) < min(t1.response_complete_ns, t2.response_complete_ns):
                all_overlaps += 1
                if t1.pod_name != t2.pod_name:
                    cross_pod_overlaps += 1

    # Keep overlapping_pairs semantic: cross-pod when >1 pod, otherwise concurrent worker overlaps
    effective_overlaps = cross_pod_overlaps if len(pods) > 1 else all_overlaps
    return {
        "race_window_us": race_window_us,
        "overlapping_pairs": effective_overlaps,
        "cross_pod_overlaps": cross_pod_overlaps,
        "concurrent_overlaps": all_overlaps,
        "pods_involved": pods,
    }


async def verify_target_health(target_urls: List[str]) -> List[Dict[str, Any]]:
    """Verify every target service URL is live and healthy before running a burst."""
    statuses: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=3.0) as hc:
        for url in target_urls:
            health_url = f"{url.rstrip('/')}/health"
            try:
                resp = await hc.get(health_url)
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"Target service at {health_url} returned HTTP {resp.status_code}: {resp.text}"
                    )
                meta = {}
                try:
                    mresp = await hc.get(f"{url.rstrip('/')}/_meta/code-hashes")
                    if mresp.status_code == 200:
                        meta = mresp.json()
                except Exception:
                    pass
                statuses.append({"url": url, "health": resp.json(), **meta})
            except httpx.RequestError as e:
                raise RuntimeError(
                    f"Target microservice at '{url}' is NOT running or unreachable ({e}). "
                    "Start it with: uvicorn target_service.app.main:app --host 127.0.0.1 --port 8000 --reload"
                ) from e
    return statuses


async def execute_burst(recipe: BurstRecipe, base_url: str) -> BurstResult:
    """Execute a burst of real HTTP requests to trigger race conditions."""
    env_urls = os.getenv("TARGET_BASE_URLS", "").strip()
    if env_urls:
        target_urls = [u.strip() for u in env_urls.split(",") if u.strip()]
    else:
        target_urls = [base_url]

    await verify_target_health(target_urls)

    # Create one warmed HTTP client per target URL so round-robin hits independent instances
    clients = [create_warmed_client(u, recipe.concurrency) for u in target_urls]
    barrier = asyncio.Barrier(recipe.concurrency)

    start_time = time.perf_counter_ns()

    try:
        async with asyncio.TaskGroup() as tg:
            tasks = []
            for i in range(recipe.concurrency):
                idx = i % len(target_urls)
                task = tg.create_task(
                    burst_worker(i, clients[idx], barrier, recipe, target_urls[idx])
                )
                tasks.append(task)

        timings = [t.result() for t in tasks]
    finally:
        for c in clients:
            await c.aclose()

    end_time = time.perf_counter_ns()
    wall_clock_us = (end_time - start_time) // 1000

    transport_errors = [t for t in timings if t.status_code == 0]
    if transport_errors:
        sample_err = transport_errors[0].response_body.get("transport_error", "unknown transport error")
        raise RuntimeError(
            f"{len(transport_errors)}/{len(timings)} burst requests failed at transport layer "
            f"(first error: {sample_err}). Check that target_service is running cleanly."
        )

    server_errors = [t for t in timings if t.status_code >= 500]
    if server_errors:
        raise RuntimeError(
            f"Target service returned HTTP {server_errors[0].status_code} during burst: "
            f"{server_errors[0].response_body}. Check target_service terminal logs (e.g. DB schema / Redis)."
        )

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
        pod_distribution=pod_dist,
    )
