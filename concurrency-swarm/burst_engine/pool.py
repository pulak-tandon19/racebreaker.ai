import httpx


def create_warmed_client(base_url: str, max_connections: int = 100) -> httpx.AsyncClient:
    """Create an HTTP/1.1 client with fresh connections per request so Kubernetes kube-proxy load-balances across pods."""
    limits = httpx.Limits(
        max_keepalive_connections=0,
        max_connections=max(max_connections * 2, 100),
    )
    return httpx.AsyncClient(base_url=base_url, http2=False, limits=limits, timeout=10.0)


async def warm_connection(client: httpx.AsyncClient, url: str) -> None:
    """Send an OPTIONS request to warm up DNS/route."""
    try:
        await client.options(url)
    except Exception:
        pass
