import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from lineageguard_api.app import create_app
from lineageguard_api.domain import FieldTypeEvidence, TypeChangeClassification
from lineageguard_api.errors import AssetNotFoundError, IntegrationUnavailableError
from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.mcp_client import McpToolClient
from lineageguard_api.mcp_gateway import McpDataHubGateway
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.report_generator import DeterministicReportGenerator


FIXTURE_PATH = Path("tests/fixtures/northstar_context.json")
ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"
ARCHIVE_ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.archive.orders,PROD)"
MCP_FIXTURES = Path("tests/fixtures/mcp")


def service() -> AnalysisOrchestrator:
    return AnalysisOrchestrator(FixtureDataHubGateway(FIXTURE_PATH), DeterministicReportGenerator())


class MaliciousReportGenerator:
    def __init__(self, claim_urn: str) -> None:
        self.claim_urn = claim_urn

    async def generate(self, *args: object) -> dict[str, object]:
        return {
            "summary": "Untrusted report.",
            "claims": [{"text": "Untrusted claim.", "evidence_urns": [self.claim_urn]}],
            "rollout_steps": ["Deploy."],
            "validation_steps": ["Validate."],
            "rollback_conditions": ["Rollback."],
            "recommended_reviewers": [],
            "unknowns": [],
        }


class InconsistentFixtureGateway(FixtureDataHubGateway):
    async def collect_evidence(self, urn: str, *args: object):  # type: ignore[no-untyped-def]
        evidence = await super().collect_evidence(urn, *args)  # type: ignore[arg-type]
        return evidence.model_copy(update={"target_urn": "urn:li:dataset:unexpected"})


class WrongFieldTypeFixtureGateway(FixtureDataHubGateway):
    async def collect_evidence(self, urn: str, *args: object):  # type: ignore[no-untyped-def]
        evidence = await super().collect_evidence(urn, *args)  # type: ignore[arg-type]
        return evidence.model_copy(
            update={
                "target_field_type": FieldTypeEvidence(
                    field_name="customer_id",
                    data_type="uuid",
                    source_urn=urn,
                )
            }
        )


class MissingTypeFixtureGateway(FixtureDataHubGateway):
    async def collect_evidence(self, urn: str, *args: object):  # type: ignore[no-untyped-def]
        evidence = await super().collect_evidence(urn, *args)  # type: ignore[arg-type]
        return evidence.model_copy(update={"target_field_type": None})


class McpFixtureTools:
    def __init__(self, responses: dict[str, dict]) -> None:
        self.responses = responses

    def has_tool(self, name: str) -> bool:
        return name in self.responses

    async def call(self, name: str, _arguments: dict) -> dict:
        return self.responses[name]


def mcp_service(lineage: str, fields: str = "orders_fields.json") -> AnalysisOrchestrator:
    def read(name: str) -> dict:
        return json.loads((MCP_FIXTURES / name).read_text(encoding="utf-8"))

    search = read("search_orders.json")
    search["entities"] = [item for item in search["entities"] if item["urn"] == ORDERS_URN]
    entities = read("orders_entity.json")
    entities["entities"][0]["schemaMetadata"] = {"name": "northstar.commerce.orders"}

    return AnalysisOrchestrator(
        McpDataHubGateway(
            McpFixtureTools(
                {
                    "search": search,
                    "get_lineage": read(lineage),
                    "get_entities": entities,
                    "list_schema_fields": read(fields),
                    "search_documents": read("orders_history.json"),
                }
            )
        ),
        DeterministicReportGenerator(),
    )


@pytest.mark.asyncio
async def test_analyze_rename_returns_high_risk_expand_contract_plan() -> None:
    result = await service().analyze(
        "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;", selected_urn=None
    )

    assert result.status == "complete"
    assert result.assessment is not None
    assert result.assessment.target_urn == ORDERS_URN
    assert result.assessment.change.kind == "rename_column"
    assert result.assessment.score.risk_label == "high"
    assert any("retain" in step.lower() for step in result.assessment.rollout_steps)
    assert all(claim.evidence_urns for claim in result.assessment.claims)


@pytest.mark.asyncio
async def test_analyze_non_null_addition_requires_a_staged_plan_and_is_not_low_risk() -> None:
    result = await service().analyze(
        "ALTER TABLE commerce.orders ADD COLUMN required_note text NOT NULL;", selected_urn=None
    )

    assert result.status == "complete"
    assert result.assessment is not None
    assert result.assessment.change.nullable is False
    assert result.assessment.score.risk_label in {"medium", "high", "critical"}
    assert any("backfill" in step.lower() for step in result.assessment.rollout_steps)
    assert result.assessment.unknowns == [
        "Field-level lineage is unavailable for northstar.commerce.orders.required_note.",
        "Ownership metadata is incomplete for 1 of 7 affected assets.",
        "Quality metadata is incomplete for 3 of 7 affected assets.",
    ]


@pytest.mark.asyncio
async def test_analyze_numeric_type_change_uses_fixture_type_evidence() -> None:
    result = await service().analyze(
        "ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2);",
        selected_urn=None,
    )

    assert result.status == "complete"
    assert result.assessment is not None
    assert result.assessment.change.old_type == "numeric(12,2)"
    assert (
        result.assessment.score.type_change_classification
        is TypeChangeClassification.NUMERIC_NARROWING
    )
    assert any("narrow" in step.lower() for step in result.assessment.rollout_steps)


@pytest.mark.asyncio
async def test_analyze_missing_type_evidence_remains_unknown_without_copying_old_type() -> None:
    orchestrator = AnalysisOrchestrator(
        MissingTypeFixtureGateway(FIXTURE_PATH), DeterministicReportGenerator()
    )

    result = await orchestrator.analyze(
        "ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2);",
        selected_urn=None,
    )

    assert result.status == "complete"
    assert result.assessment is not None
    assert result.assessment.change.old_type is None
    assert result.assessment.score.type_change_classification is TypeChangeClassification.UNKNOWN


@pytest.mark.asyncio
async def test_mcp_duplicate_and_permuted_lineage_produce_identical_score_inputs_and_claims() -> None:
    sql = "ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2);"
    duplicate = await mcp_service("orders_lineage_duplicate.json").analyze(sql, selected_urn=None)
    permuted = await mcp_service("orders_lineage.json").analyze(sql, selected_urn=None)

    assert duplicate.assessment is not None
    assert permuted.assessment is not None
    assert duplicate.assessment.evidence == permuted.assessment.evidence
    assert duplicate.assessment.score == permuted.assessment.score
    assert duplicate.assessment.claims == permuted.assessment.claims


@pytest.mark.asyncio
async def test_mcp_missing_type_evidence_completes_over_the_route_without_503() -> None:
    app = create_app()
    app.state.orchestrator = mcp_service(
        "orders_lineage.json", fields="orders_fields_missing_type.json"
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/assessments/analyze",
            json={"sql": "ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2);"},
        )

    assert response.status_code == 200
    payload = response.json()["assessment"]
    assert "old_type" not in payload["change"]
    assert payload["score"]["type_change_classification"] == "unknown"


def test_create_app_mcp_mode_never_constructs_the_fixture_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lineageguard_api import app as app_module

    class FakeMcpToolClient:
        def __init__(self, config: object) -> None:
            self.config = config

        def has_tool(self, _name: str) -> bool:
            return False

    monkeypatch.setenv("LINEAGEGUARD_GATEWAY_MODE", "mcp")
    monkeypatch.setattr(app_module, "McpToolClient", FakeMcpToolClient, raising=False)

    app = app_module.create_app()

    assert isinstance(app.state.orchestrator.gateway, McpDataHubGateway)
    assert isinstance(app.state.orchestrator.gateway.tools, FakeMcpToolClient)
    assert app.state.orchestrator.gateway.tools.config.env["TOOLS_IS_MUTATION_ENABLED"] == "true"
    assert app.state.orchestrator.gateway.tools.config.env["SAVE_DOCUMENT_TOOL_ENABLED"] == "true"


@pytest.mark.asyncio
async def test_mcp_lifespan_discovers_and_requires_core_and_enabled_mutation_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lineageguard_api import app as app_module

    class FakeMcpToolClient:
        instances: list["FakeMcpToolClient"] = []

        def __init__(self, config: object) -> None:
            self.config = config
            self.refresh_calls = 0
            self.available = McpToolClient.CORE_READ_TOOLS | McpToolClient.MUTATION_TOOLS
            self.__class__.instances.append(self)

        async def refresh_tools(self) -> set[str]:
            self.refresh_calls += 1
            return self.available

        def has_tool(self, name: str) -> bool:
            return name in self.available

    monkeypatch.setenv("LINEAGEGUARD_GATEWAY_MODE", "mcp")
    monkeypatch.setattr(app_module, "McpToolClient", FakeMcpToolClient)
    app = app_module.create_app()

    async with app.router.lifespan_context(app):
        assert FakeMcpToolClient.instances[0].refresh_calls == 1


@pytest.mark.asyncio
async def test_mcp_lifespan_rejects_missing_required_or_unavailable_discovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lineageguard_api import app as app_module

    class FakeMcpToolClient:
        available: set[str] = set()
        fail: Exception | None = None

        def __init__(self, config: object) -> None:
            self.config = config

        async def refresh_tools(self) -> set[str]:
            if self.__class__.fail is not None:
                raise self.__class__.fail
            return self.__class__.available

        def has_tool(self, name: str) -> bool:
            return name in self.available

    monkeypatch.setenv("LINEAGEGUARD_GATEWAY_MODE", "mcp")
    monkeypatch.setattr(app_module, "McpToolClient", FakeMcpToolClient)
    FakeMcpToolClient.available = set(McpToolClient.CORE_READ_TOOLS)
    app = app_module.create_app()

    with pytest.raises(IntegrationUnavailableError, match="missing required tools"):
        async with app.router.lifespan_context(app):
            pass

    FakeMcpToolClient.available = McpToolClient.CORE_READ_TOOLS | McpToolClient.MUTATION_TOOLS
    FakeMcpToolClient.fail = OSError("stdio unavailable")
    app = app_module.create_app()
    with pytest.raises(IntegrationUnavailableError, match="discovery failed"):
        async with app.router.lifespan_context(app):
            pass


@pytest.mark.asyncio
async def test_fixture_lifespan_does_not_construct_or_discover_mcp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from lineageguard_api import app as app_module

    class UnexpectedMcpToolClient:
        def __init__(self, _config: object) -> None:
            raise AssertionError("fixture mode must not construct MCP")

    monkeypatch.setenv("LINEAGEGUARD_GATEWAY_MODE", "fixture")
    monkeypatch.setattr(app_module, "McpToolClient", UnexpectedMcpToolClient)
    app = app_module.create_app()

    async with app.router.lifespan_context(app):
        assert isinstance(app.state.orchestrator.gateway, FixtureDataHubGateway)


@pytest.mark.asyncio
async def test_analyze_rejects_type_evidence_for_a_different_field() -> None:
    orchestrator = AnalysisOrchestrator(
        WrongFieldTypeFixtureGateway(FIXTURE_PATH), DeterministicReportGenerator()
    )

    with pytest.raises(
        IntegrationUnavailableError,
        match=(
            r"^Gateway target field type does not match requested column: "
            r"expected order_total, got customer_id\.$"
        ),
    ):
        await orchestrator.analyze(
            "ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2);",
            selected_urn=None,
        )


@pytest.mark.asyncio
async def test_analyze_requires_confirmation_for_ambiguous_candidates() -> None:
    result = await service().analyze(
        "ALTER TABLE orders RENAME COLUMN customer_id TO buyer_id;", selected_urn=None
    )

    assert result.status == "needs_asset_confirmation"
    assert result.assessment is None
    assert [candidate.urn for candidate in result.candidates] == [ARCHIVE_ORDERS_URN, ORDERS_URN]


@pytest.mark.asyncio
async def test_analyze_returns_a_typed_asset_not_found_outcome_when_no_candidates_are_found() -> (
    None
):
    result = await service().analyze(
        "ALTER TABLE commerce.missing ADD COLUMN buyer_id text;", selected_urn=None
    )

    assert result.status == "asset_not_found"
    assert result.candidates == []
    assert result.assessment is None
    assert result.message == "No asset candidate matched commerce.missing."


@pytest.mark.asyncio
async def test_analyze_does_not_use_northstar_evidence_for_a_different_database() -> None:
    result = await service().analyze(
        "ALTER TABLE warehouse.commerce.orders ADD COLUMN buyer_id text;", selected_urn=None
    )

    assert result.status == "asset_not_found"
    assert result.candidates == []
    assert result.assessment is None
    assert result.message == "No asset candidate matched warehouse.commerce.orders."


@pytest.mark.asyncio
async def test_analyze_uses_selected_candidate_after_ambiguous_search() -> None:
    result = await service().analyze(
        "ALTER TABLE orders RENAME COLUMN customer_id TO buyer_id;", selected_urn=ORDERS_URN
    )

    assert result.status == "complete"
    assert result.assessment is not None
    assert result.assessment.target_urn == ORDERS_URN


@pytest.mark.asyncio
async def test_analyze_rejects_selected_asset_outside_candidate_set() -> None:
    with pytest.raises(AssetNotFoundError, match="Selected asset was not found"):
        await service().analyze(
            "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;",
            selected_urn=ARCHIVE_ORDERS_URN,
        )


@pytest.mark.asyncio
async def test_analyze_preserves_gateway_not_found_for_unknown_selection() -> None:
    missing_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.missing.orders,PROD)"

    with pytest.raises(AssetNotFoundError) as error:
        await service().analyze(
            "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;",
            selected_urn=missing_urn,
        )

    assert str(error.value) == f"Selected asset was not found: {missing_urn}"


@pytest.mark.asyncio
@pytest.mark.parametrize("claim_urn", ["", "urn:li:dataset:unrelated"])
async def test_analyze_rejects_ungrounded_report_generator_claims(claim_urn: str) -> None:
    orchestrator = AnalysisOrchestrator(
        FixtureDataHubGateway(FIXTURE_PATH), MaliciousReportGenerator(claim_urn)
    )

    with pytest.raises(ValidationError, match="claim evidence URNs"):
        await orchestrator.analyze(
            "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;", selected_urn=None
        )


@pytest.mark.asyncio
async def test_analyze_rejects_evidence_for_a_different_target() -> None:
    orchestrator = AnalysisOrchestrator(
        InconsistentFixtureGateway(FIXTURE_PATH), DeterministicReportGenerator()
    )

    with pytest.raises(
        IntegrationUnavailableError,
        match="Gateway evidence target URN does not match authorized target",
    ):
        await orchestrator.analyze(
            "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;", selected_urn=None
        )
