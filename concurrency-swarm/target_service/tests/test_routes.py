import pytest
from httpx import AsyncClient, ASGITransport
from target_service.app.main import app

@pytest.mark.asyncio
async def test_health_check():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

@pytest.mark.asyncio
async def test_openapi_schema_generated():
    schema = app.openapi()
    assert "paths" in schema
    assert "/wallet/debit" in schema["paths"]
    assert "/inventory/reserve" in schema["paths"]
    assert "/voucher/redeem" in schema["paths"]
