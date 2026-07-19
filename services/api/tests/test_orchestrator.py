from pathlib import Path

import pytest

from lineageguard_api.errors import AssetNotFoundError
from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.report_generator import DeterministicReportGenerator


FIXTURE_PATH = Path("tests/fixtures/northstar_context.json")
ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"
ARCHIVE_ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.archive.orders,PROD)"


def service() -> AnalysisOrchestrator:
    return AnalysisOrchestrator(FixtureDataHubGateway(FIXTURE_PATH), DeterministicReportGenerator())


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
async def test_analyze_requires_confirmation_for_ambiguous_candidates() -> None:
    result = await service().analyze(
        "ALTER TABLE orders RENAME COLUMN customer_id TO buyer_id;", selected_urn=None
    )

    assert result.status == "needs_asset_confirmation"
    assert result.assessment is None
    assert [candidate.urn for candidate in result.candidates] == [ORDERS_URN, ARCHIVE_ORDERS_URN]


@pytest.mark.asyncio
async def test_analyze_requires_confirmation_when_no_candidates_are_found() -> None:
    result = await service().analyze(
        "ALTER TABLE commerce.missing ADD COLUMN buyer_id text;", selected_urn=None
    )

    assert result.status == "needs_asset_confirmation"
    assert result.candidates == []
    assert result.assessment is None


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
