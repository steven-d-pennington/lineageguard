import httpx
import pytest

from lineageguard_api.app import create_app


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("origin", "expected_origin"),
    [
        ("http://localhost:3000", "http://localhost:3000"),
        ("http://evil.example", None),
    ],
)
async def test_cors_post_allows_only_configured_origins(
    origin: str, expected_origin: str | None
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            headers={"Origin": origin},
            json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"},
        )

    assert response.headers.get("access-control-allow-origin") == expected_origin


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("origin", "expected_status", "expected_origin"),
    [
        ("http://127.0.0.1:3000", 200, "http://127.0.0.1:3000"),
        ("http://evil.example", 400, None),
    ],
)
async def test_cors_preflight_allows_only_configured_origins(
    origin: str, expected_status: int, expected_origin: str | None
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.options(
            "/api/assessments/analyze",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

    assert response.status_code == expected_status
    assert response.headers.get("access-control-allow-origin") == expected_origin
