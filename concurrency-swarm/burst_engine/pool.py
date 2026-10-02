import httpx

def create_warmed_client(base_url: str, max_connections: int = 100) -> httpx.AsyncClient:
    """Create a warmed HTTPX async client."""
    limits = httpx.Limits(max_keepalive_connections=max_connections, max_connections=max_connections)
    client = httpx.AsyncClient(base_url=base_url, http2=True, limits=limits)
    return client

async def warm_connection(client: httpx.AsyncClient, url: str) -> None:
    """Send an OPTIONS request to warm up the connection."""
    try:
        await client.options(url)
    except Exception:
        pass
