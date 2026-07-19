import httpx
import pytest

from lineageguard_api.app import create_app


@pytest.mark.asyncio
async def test_health_reports_service_ready() -> None:
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "lineageguard-api"}
