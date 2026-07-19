import asyncio
from datetime import date
from pathlib import Path

import pytest

from lineageguard_api.assessment_repository import InMemoryAssessmentRepository
from lineageguard_api.domain import Assessment
from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.fixture_publication import FixturePublicationTools
from lineageguard_api.mcp_gateway import McpDataHubGateway
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.publication import (
    build_mutation_plan,
    create_preview,
    execute_mutation_plan,
    refresh_document_search,
)
from lineageguard_api.report_generator import DeterministicReportGenerator
from lineageguard_api.errors import IntegrationUnavailableError


FIXTURE_PATH = Path("tests/fixtures/northstar_context.json")


@pytest.fixture
def hero_assessment() -> Assessment:
    result = asyncio.run(
        AnalysisOrchestrator(
            FixtureDataHubGateway(FIXTURE_PATH), DeterministicReportGenerator()
        ).analyze(
            "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;", None
        )
    )
    assert result.assessment is not None
    return result.assessment


def test_plan_uses_core_16_mcp_payloads_in_document_first_order(
    hero_assessment: Assessment,
) -> None:
    plan = build_mutation_plan(hero_assessment, date(2026, 7, 18))

    assert [item.tool for item in plan.items] == ["save_document", "add_structured_properties"]
    assert plan.items[0].arguments == {
        "document_type": "Analysis",
        "title": "LineageGuard: orders rename_column",
        "content": plan.items[0].arguments["content"],
        "related_assets": [hero_assessment.target_urn],
    }
    assert "customer_id" in plan.items[0].arguments["content"]
    assert plan.items[1].arguments == {
        "entity_urns": [hero_assessment.target_urn],
        "property_values": {
            "urn:li:structuredProperty:lineageguard.latestRisk": [
                hero_assessment.score.risk_label
            ],
            "urn:li:structuredProperty:lineageguard.assessmentDate": ["2026-07-18"],
            "urn:li:structuredProperty:lineageguard.assessmentId": [hero_assessment.id],
        },
    }


def test_preview_digest_is_deterministic_and_snapshot_is_deeply_immutable(
    hero_assessment: Assessment,
) -> None:
    first = create_preview(hero_assessment, {}, date(2026, 7, 18))
    second = create_preview(hero_assessment, {}, date(2026, 7, 18))
    repository = InMemoryAssessmentRepository()
    repository.save(hero_assessment)
    repository.save_preview(hero_assessment.id, first)

    first.reviewed_assessment.rollout_steps.append("MUTATED")
    first.plan.items[0].arguments["related_assets"].append("urn:li:dataset:bad")
    stored = repository.get_preview(hero_assessment.id)

    assert first.digest == second.digest
    assert "MUTATED" not in stored.reviewed_assessment.rollout_steps
    assert stored.plan.items[0].arguments["related_assets"] == [hero_assessment.target_urn]


@pytest.mark.parametrize(
    "forbidden_field, forbidden_value",
    [
        ("id", "tampered-id"),
        ("target_urn", "urn:li:dataset:tampered"),
        ("claims", []),
        ("evidence", {}),
        ("score", {}),
        ("change", {}),
        ("unexpected", "value"),
    ],
)
def test_preview_factory_rejects_non_narrative_mapping_fields(
    hero_assessment: Assessment, forbidden_field: str, forbidden_value: object
) -> None:
    with pytest.raises(ValueError, match="Extra inputs are not permitted"):
        create_preview(hero_assessment, {forbidden_field: forbidden_value}, date(2026, 7, 18))


def test_preview_factory_allows_every_documented_narrative_edit(hero_assessment: Assessment) -> None:
    edits = {
        "summary": "Reviewed rollout summary.",
        "rollout_steps": ["Deploy after approval."],
        "validation_steps": ["Verify consumer queries."],
        "rollback_conditions": ["Rollback on error budget breach."],
        "recommended_reviewers": ["data-platform"],
        "unknowns": ["Verify the delayed dashboard refresh."],
    }

    preview = create_preview(hero_assessment, edits, date(2026, 7, 18))

    for field_name, value in edits.items():
        assert getattr(preview.reviewed_assessment, field_name) == value


class RecordingTools:
    simulation = False

    def __init__(self, responses: list[object]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        self.calls.append((name, arguments))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        assert isinstance(response, dict)
        return response


@pytest.mark.asyncio
@pytest.mark.parametrize("document_response", [{"success": False}, RuntimeError("write failed")])
async def test_document_failure_skips_properties_and_never_claims_success(
    hero_assessment: Assessment, document_response: object
) -> None:
    tools = RecordingTools([document_response])
    result = await execute_mutation_plan(
        build_mutation_plan(hero_assessment, date(2026, 7, 18)), tools
    )

    assert result.status == "failed"
    assert [item.tool for item in result.results] == ["save_document", "add_structured_properties"]
    assert result.results[0].success is False
    assert result.results[1].skipped is True
    assert [call[0] for call in tools.calls] == ["save_document"]


@pytest.mark.asyncio
async def test_property_failure_is_partial_not_false_success(hero_assessment: Assessment) -> None:
    tools = RecordingTools([{"success": True}, {"success": False, "error": "denied"}])
    result = await execute_mutation_plan(
        build_mutation_plan(hero_assessment, date(2026, 7, 18)), tools
    )

    assert result.status == "partial"
    assert [item.success for item in result.results] == [True, False]
    assert result.simulation is False


@pytest.mark.asyncio
async def test_fixture_publication_is_explicit_local_simulation(hero_assessment: Assessment) -> None:
    tools = FixturePublicationTools()
    result = await execute_mutation_plan(
        build_mutation_plan(hero_assessment, date(2026, 7, 18)), tools
    )

    assert result.status == "complete"
    assert result.simulation is True
    assert all(item.response and item.response["simulation"] is True for item in result.results)
    assert len(tools.documents) == 1
    assert tools.properties[hero_assessment.target_urn][
        "urn:li:structuredProperty:lineageguard.assessmentId"
    ] == [hero_assessment.id]


class HistoryTools:
    simulation = False

    def __init__(self, target_urn: str) -> None:
        self.target_urn = target_urn

    def has_tool(self, name: str) -> bool:
        return name == "search_documents"

    async def call(self, name: str, _arguments: dict[str, object]) -> dict[str, object]:
        if name == "get_entities":
            return {
                "entities": [
                    {
                        "urn": self.target_urn,
                        "schemaMetadata": {"name": "northstar.commerce.orders"},
                        "relatedDocuments": {"documents": [{"urn": "urn:li:document:related"}]},
                    }
                ]
            }
        if name == "search_documents":
            return {
                "searchResults": [
                    {
                        "entity": {
                            "urn": "urn:li:document:zeta",
                            "title": "Zeta",
                            "relatedAssets": [{"entity": {"urn": self.target_urn}}],
                            "info": {"lastModified": {"time": 1720000000000}},
                        }
                    },
                    {
                        "entity": {
                            "urn": "urn:li:document:related",
                            "title": "Related through target",
                            "info": {"lastModified": {"time": 1710000000000}},
                        }
                    },
                    {
                        "entity": {
                            "urn": "urn:li:document:zeta",
                            "title": "Zeta",
                            "relatedAssets": [{"entity": {"urn": self.target_urn}}],
                            "info": {"lastModified": {"time": 1720000000000}},
                        }
                    },
                    {
                        "entity": {
                            "urn": "urn:li:document:unrelated",
                            "title": "Ignore me",
                            "relatedAssets": [{"entity": {"urn": "urn:li:dataset:other"}}],
                            "info": {"lastModified": {"time": 1730000000000}},
                        }
                    },
                ]
            }
        raise AssertionError(name)


@pytest.mark.asyncio
async def test_mcp_history_decodes_v060_search_results_and_sorts_unique_related_documents() -> None:
    target_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"
    history = await McpDataHubGateway(HistoryTools(target_urn)).assessment_history(target_urn)

    assert [item.model_dump() for item in history] == [
        {
            "urn": "urn:li:document:related",
            "title": "Related through target",
            "modified_at": "1710000000000",
        },
        {"urn": "urn:li:document:zeta", "title": "Zeta", "modified_at": "1720000000000"},
    ]


@pytest.mark.asyncio
async def test_mcp_history_propagates_live_failure_without_fixture_fallback() -> None:
    class FailingHistoryTools(HistoryTools):
        async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
            if name == "search_documents":
                raise OSError("MCP unavailable")
            return await super().call(name, arguments)

    target_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"
    with pytest.raises(IntegrationUnavailableError, match="search_documents read failed"):
        await McpDataHubGateway(FailingHistoryTools(target_urn)).assessment_history(target_urn)


@pytest.mark.asyncio
async def test_mcp_history_uses_v060_document_info_title() -> None:
    target_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"

    class V060HistoryTools(HistoryTools):
        async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
            if name == "search_documents":
                return {
                    "searchResults": [
                        {
                            "entity": {
                                "urn": "urn:li:document:core-160",
                                "info": {
                                    "title": "Core 1.6 document",
                                    "lastModified": {"time": 1720000000000},
                                },
                                "relatedAssets": [{"entity": {"urn": target_urn}}],
                            }
                        }
                    ]
                }
            return await super().call(name, arguments)

    history = await McpDataHubGateway(V060HistoryTools(target_urn)).assessment_history(target_urn)

    assert [item.model_dump() for item in history] == [
        {
            "urn": "urn:li:document:core-160",
            "title": "Core 1.6 document",
            "modified_at": "1720000000000",
        }
    ]


@pytest.mark.asyncio
async def test_refresh_document_search_retries_until_mcp_advertises_history_tool() -> None:
    class RefreshingTools:
        simulation = False

        def __init__(self) -> None:
            self.refreshes = 0

        def has_tool(self, name: str) -> bool:
            return name == "search_documents" and self.refreshes == 2

        async def refresh_tools(self) -> set[str]:
            self.refreshes += 1
            return {"search_documents"} if self.refreshes == 2 else set()

    tools = RefreshingTools()
    await refresh_document_search(tools, retry_delay_seconds=0)

    assert tools.refreshes == 2


@pytest.mark.asyncio
async def test_refresh_document_search_reports_saved_document_when_discovery_fails() -> None:
    class BrokenRefreshTools:
        simulation = False

        async def refresh_tools(self) -> set[str]:
            raise OSError("stdio unavailable")

        def has_tool(self, _name: str) -> bool:
            return False

    with pytest.raises(
        IntegrationUnavailableError,
        match="Assessment document was saved, but DataHub history discovery is unavailable",
    ):
        await refresh_document_search(BrokenRefreshTools(), retry_delay_seconds=0)


@pytest.mark.asyncio
async def test_refresh_document_search_reports_saved_document_when_tool_never_appears() -> None:
    class MissingToolRefreshTools:
        simulation = False

        async def refresh_tools(self) -> set[str]:
            return set()

        def has_tool(self, _name: str) -> bool:
            return False

    with pytest.raises(
        IntegrationUnavailableError,
        match="search_documents was not advertised after 2 refresh attempts",
    ):
        await refresh_document_search(
            MissingToolRefreshTools(), attempts=2, retry_delay_seconds=0
        )


@pytest.mark.asyncio
async def test_mcp_history_returns_honest_empty_without_call_when_document_search_is_hidden() -> None:
    class HiddenHistoryTools(HistoryTools):
        def has_tool(self, _name: str) -> bool:
            return False

        async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
            raise AssertionError(f"history must not call hidden tool: {name} {arguments}")

    target_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"
    assert await McpDataHubGateway(HiddenHistoryTools(target_urn)).assessment_history(target_urn) == []


@pytest.mark.asyncio
async def test_mcp_history_rejects_malformed_advertised_document_search_payload() -> None:
    class MalformedHistoryTools(HistoryTools):
        async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
            if name == "search_documents":
                return {"documents": []}
            return await super().call(name, arguments)

    target_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"
    with pytest.raises(IntegrationUnavailableError, match="search_documents container is missing"):
        await McpDataHubGateway(MalformedHistoryTools(target_urn)).assessment_history(target_urn)
