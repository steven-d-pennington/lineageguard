import httpx
import pytest

from lineageguard_api.app import create_app
from lineageguard_api.domain import AssetCandidate, EvidenceBundle, MigrationChange, TableRef
from lineageguard_api.errors import IntegrationUnavailableError
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.report_generator import DeterministicReportGenerator


ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"


class UnavailableGateway:
    async def search_assets(self, table: TableRef) -> list[AssetCandidate]:
        return [
            AssetCandidate(
                urn=ORDERS_URN,
                name="orders",
                platform="postgres",
                database="northstar",
                qualified_name="northstar.commerce.orders",
                exact_match=True,
            )
        ]

    async def collect_evidence(self, urn: str, change: MigrationChange) -> EvidenceBundle:
        raise IntegrationUnavailableError("DataHub integration is unavailable.")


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
async def test_fixture_routes_publish_only_the_stored_preview_with_explicit_simulation() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        analyzed = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"},
        )
        assessment_id = analyzed.json()["assessment"]["id"]
        preview = await client.post(
            f"/api/assessments/{assessment_id}/publication-preview",
            json={"summary": "Reviewed for the release."},
        )
        published = await client.post(
            f"/api/assessments/{assessment_id}/publish",
            json={"preview_digest": preview.json()["digest"], "confirmed": True},
        )

    assert published.status_code == 200
    assert published.json()["status"] == "complete"
    assert published.json()["simulation"] is True


@pytest.mark.asyncio
async def test_publish_consumes_a_matching_preview_before_the_mutation_runs() -> None:
    app = create_app()
    calls: list[str] = []

    class FailingTools:
        simulation = False

        async def call(self, name: str, _arguments: dict[str, object]) -> dict[str, object]:
            calls.append(name)
            raise OSError("DataHub write failed")

    app.state.publication_tools = FailingTools()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        analyzed = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"},
        )
        assessment_id = analyzed.json()["assessment"]["id"]
        preview = await client.post(f"/api/assessments/{assessment_id}/publication-preview", json={})
        first = await client.post(
            f"/api/assessments/{assessment_id}/publish",
            json={"preview_digest": preview.json()["digest"], "confirmed": True},
        )
        retry = await client.post(
            f"/api/assessments/{assessment_id}/publish",
            json={"preview_digest": preview.json()["digest"], "confirmed": True},
        )

    assert first.status_code == 200
    assert first.json()["status"] == "failed"
    assert retry.status_code == 409
    assert retry.json()["code"] == "stale_publication_preview"
    assert calls == ["save_document"]


@pytest.mark.asyncio
async def test_publish_requires_strict_confirmation_before_preview_lookup() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/missing/publish",
            json={"preview_digest": "anything", "confirmed": False},
        )

    assert response.status_code == 422
    assert response.json()["code"] == "explicit_confirmation_required"


@pytest.mark.asyncio
async def test_publish_rejects_stale_preview_unknown_fields_and_missing_assessment() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        missing = await client.post("/api/assessments/missing/publication-preview", json={})
        analyzed = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"},
        )
        assessment_id = analyzed.json()["assessment"]["id"]
        malformed = await client.post(
            f"/api/assessments/{assessment_id}/publication-preview",
            json={"target_urn": "urn:li:dataset:tampered"},
        )
        first = await client.post(f"/api/assessments/{assessment_id}/publication-preview", json={})
        await client.post(
            f"/api/assessments/{assessment_id}/publication-preview",
            json={"summary": "fresh revision"},
        )
        stale = await client.post(
            f"/api/assessments/{assessment_id}/publish",
            json={"preview_digest": first.json()["digest"], "confirmed": True},
        )

    assert missing.status_code == 404
    assert missing.json()["code"] == "assessment_not_found"
    assert malformed.status_code == 422
    assert stale.status_code == 409
    assert stale.json()["code"] == "stale_publication_preview"


@pytest.mark.asyncio
async def test_publish_refreshes_hidden_mcp_history_before_the_history_route_queries_it() -> None:
    class PublishingMcpTools:
        simulation = False

        def __init__(self) -> None:
            self.history_advertised = False
            self.refresh_calls = 0
            self.calls: list[str] = []

        def has_tool(self, name: str) -> bool:
            return name == "search_documents" and self.history_advertised

        async def refresh_tools(self) -> set[str]:
            self.refresh_calls += 1
            self.history_advertised = True
            return {"search_documents"}

        async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
            self.calls.append(name)
            if name == "save_document":
                return {"success": True, "urn": "urn:li:document:published"}
            if name == "add_structured_properties":
                return {"success": False, "error": "property write denied"}
            if name == "get_entities":
                return {
                    "entities": [
                        {
                            "urn": arguments["urns"][0],
                            "schemaMetadata": {"name": "northstar.commerce.orders"},
                            "relatedDocuments": {"documents": [{"urn": "urn:li:document:published"}]},
                        }
                    ]
                }
            if name == "search_documents":
                return {
                    "searchResults": [
                        {
                            "entity": {
                                "urn": "urn:li:document:published",
                                "info": {
                                    "title": "Published assessment",
                                    "lastModified": {"time": 1720000000000},
                                },
                            }
                        }
                    ]
                }
            raise AssertionError(name)

    from lineageguard_api.mcp_gateway import McpDataHubGateway

    app = create_app()
    tools = PublishingMcpTools()
    app.state.publication_tools = tools
    app.state.gateway = McpDataHubGateway(tools)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        analyzed = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"},
        )
        assessment = analyzed.json()["assessment"]
        preview = await client.post(f"/api/assessments/{assessment['id']}/publication-preview", json={})
        published = await client.post(
            f"/api/assessments/{assessment['id']}/publish",
            json={"preview_digest": preview.json()["digest"], "confirmed": True},
        )
        history = await client.get("/api/assessments/history", params={"asset_urn": assessment["target_urn"]})

    assert published.status_code == 200
    assert published.json()["status"] == "partial"
    assert tools.refresh_calls == 1
    assert history.json() == [
        {
            "urn": "urn:li:document:published",
            "title": "Published assessment",
            "modified_at": "1720000000000",
        }
    ]
    assert tools.calls[-2:] == ["get_entities", "search_documents"]


@pytest.mark.asyncio
async def test_publish_reports_typed_503_when_post_save_history_discovery_fails() -> None:
    class DiscoveryFailureTools:
        simulation = False

        def has_tool(self, _name: str) -> bool:
            return False

        async def refresh_tools(self) -> set[str]:
            raise OSError("stdio unavailable")

        async def call(self, name: str, _arguments: dict[str, object]) -> dict[str, object]:
            if name in {"save_document", "add_structured_properties"}:
                return {"success": True}
            raise AssertionError(name)

    app = create_app()
    app.state.publication_tools = DiscoveryFailureTools()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        analyzed = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"},
        )
        assessment_id = analyzed.json()["assessment"]["id"]
        preview = await client.post(f"/api/assessments/{assessment_id}/publication-preview", json={})
        response = await client.post(
            f"/api/assessments/{assessment_id}/publish",
            json={"preview_digest": preview.json()["digest"], "confirmed": True},
        )

    assert response.status_code == 503
    assert response.json()["code"] == "integration_unavailable"
    assert "Assessment document was saved" in response.json()["message"]


@pytest.mark.asyncio
async def test_analyze_route_stages_non_null_additions_and_never_labels_them_low_risk() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={
                "sql": "ALTER TABLE commerce.orders ADD COLUMN required_note text NOT NULL;"
            },
        )

    payload = response.json()
    assert response.status_code == 200
    assert payload["assessment"]["change"]["nullable"] is False
    assert payload["assessment"]["score"]["risk_label"] in {"medium", "high", "critical"}
    assert any("backfill" in step.lower() for step in payload["assessment"]["rollout_steps"])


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
async def test_analyze_route_maps_an_unavailable_integration_to_a_typed_503() -> None:
    app = create_app()
    app.state.orchestrator = AnalysisOrchestrator(UnavailableGateway(), DeterministicReportGenerator())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"},
        )

    assert response.status_code == 503
    assert response.json() == {
        "code": "integration_unavailable",
        "message": "DataHub integration is unavailable.",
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
async def test_analyze_route_returns_a_typed_no_match_outcome() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE warehouse.commerce.orders ADD COLUMN buyer_id text;"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "status": "asset_not_found",
        "candidates": [],
        "message": "No asset candidate matched warehouse.commerce.orders.",
    }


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
