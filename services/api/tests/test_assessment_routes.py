import httpx
import pytest

from lineageguard_api.app import create_app


ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"


@pytest.mark.asyncio
async def test_analyze_route_returns_complete_high_risk_assessment() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"},
        )

    payload = response.json()
    assert response.status_code == 200
    assert payload["status"] == "complete"
    assert payload["assessment"]["score"]["risk_label"] == "high"
    assert len(payload["assessment"]["evidence"]["affected_assets"]) == 7


@pytest.mark.asyncio
async def test_analyze_route_rejects_data_change_sql() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze", json={"sql": "DELETE FROM commerce.orders;"}
        )

    assert response.status_code == 422
    assert response.json() == {
        "code": "unsupported_migration",
        "message": "Only ALTER TABLE schema changes are supported.",
    }


@pytest.mark.asyncio
async def test_analyze_route_rejects_multiple_changes_precisely() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={
                "sql": (
                    "ALTER TABLE commerce.orders ADD COLUMN notes text; "
                    "ALTER TABLE commerce.orders DROP COLUMN customer_id;"
                )
            },
        )

    assert response.status_code == 422
    assert response.json() == {
        "code": "unsupported_migration",
        "message": "Exactly one schema change is supported per assessment.",
    }


@pytest.mark.asyncio
async def test_analyze_route_returns_candidates_for_ambiguous_asset() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE orders RENAME COLUMN customer_id TO buyer_id;"},
        )

    assert response.status_code == 200
    assert response.json()["status"] == "needs_asset_confirmation"
    assert len(response.json()["candidates"]) == 2


@pytest.mark.asyncio
async def test_analyze_route_uses_selected_candidate() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={
                "sql": "ALTER TABLE orders RENAME COLUMN customer_id TO buyer_id;",
                "selected_urn": ORDERS_URN,
            },
        )

    assert response.status_code == 200
    assert response.json()["assessment"]["target_urn"] == ORDERS_URN


@pytest.mark.asyncio
async def test_analyze_route_rejects_unknown_selected_asset() -> None:
    missing_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.missing.orders,PROD)"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(), raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={
                "sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;",
                "selected_urn": missing_urn,
            },
        )

    assert response.status_code == 422
    assert response.json() == {
        "code": "asset_not_found",
        "message": f"Selected asset was not found: {missing_urn}",
    }


@pytest.mark.asyncio
async def test_analyze_route_rejects_malformed_request() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post("/api/assessments/analyze", json={"selected_urn": ORDERS_URN})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "sql"]


def test_create_app_rejects_unsupported_gateway_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LINEAGEGUARD_GATEWAY_MODE", "datahub")

    with pytest.raises(ValueError, match="Unsupported LINEAGEGUARD_GATEWAY_MODE: datahub"):
        create_app()
