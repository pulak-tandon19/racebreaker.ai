import asyncio
import time
import httpx
from burst_engine.models import BurstRecipe, TimingRecord


async def burst_worker(
    worker_id: int,
    client: httpx.AsyncClient,
    barrier: asyncio.Barrier,
    recipe: BurstRecipe,
    base_url: str,
) -> TimingRecord:
    """Worker function that synchronizes at a barrier and fires an independent HTTP request."""
    url = f"{base_url.rstrip('/')}/{recipe.endpoint.lstrip('/')}"

    await barrier.wait()

    req = client.build_request(
        recipe.method,
        url,
        json=recipe.payload_template,
        headers={"Connection": "close"},
    )

    request_sent_ns = time.perf_counter_ns()
    ttfb_ns = 0
    response_complete_ns = 0

    try:
        response = await client.send(req)
        ttfb_ns = time.perf_counter_ns()
        await response.aread()
        response_complete_ns = time.perf_counter_ns()

        status_code = response.status_code
        try:
            response_body = response.json()
        except Exception:
            response_body = {"text": response.text}

        pod_name = response.headers.get("X-Pod-Name", "unknown")
        trace_id = response.headers.get("X-Trace-ID", "unknown")

    except Exception as e:
        response_complete_ns = time.perf_counter_ns()
        if ttfb_ns == 0:
            ttfb_ns = response_complete_ns
        status_code = 0
        response_body = {"transport_error": str(e)}
        pod_name = "unreachable"
        trace_id = "none"

    return TimingRecord(
        worker_id=worker_id,
        request_sent_ns=request_sent_ns,
        ttfb_ns=ttfb_ns,
        response_complete_ns=response_complete_ns,
        status_code=status_code,
        response_body=response_body,
        pod_name=pod_name,
        trace_id=trace_id,
    )
