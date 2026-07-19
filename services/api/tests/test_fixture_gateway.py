from pathlib import Path

import pytest

from lineageguard_api.domain import ChangeKind, MigrationChange, TableRef
from lineageguard_api.errors import LineageGuardError
from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.gateway import DataHubGateway


FIXTURE_PATH = Path("tests/fixtures/northstar_context.json")
ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"


def orders_rename() -> MigrationChange:
    return MigrationChange(
        kind=ChangeKind.RENAME_COLUMN,
        table=TableRef(schema="commerce", name="orders"),
        column="customer_id",
        new_column="buyer_id",
        source_sql="ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id",
    )


def test_fixture_gateway_implements_datahub_gateway_contract() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)

    assert isinstance(gateway, DataHubGateway)


@pytest.mark.asyncio
async def test_fixture_gateway_returns_exact_orders_match_and_business_impact() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)

    candidates = await gateway.search_assets(TableRef(schema="commerce", name="orders"))
    evidence = await gateway.collect_evidence(candidates[0].urn, orders_rename())

    assert [candidate.urn for candidate in candidates] == [ORDERS_URN]
    assert candidates[0].exact_match is True
    assert evidence.dashboard_count == 2
    assert evidence.ml_asset_count == 1
    assert evidence.downstream_count == 7


@pytest.mark.asyncio
async def test_fixture_gateway_normalizes_coverage_history_and_field_lineage() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)

    evidence = await gateway.collect_evidence(ORDERS_URN, orders_rename())

    assert sum(bool(asset.owner_names) for asset in evidence.affected_assets) == 6
    assert evidence.owner_coverage == pytest.approx(6 / 7)
    assert evidence.quality_coverage == pytest.approx(4 / 7)
    assert evidence.field_lineage_available is True
    assert evidence.prior_warning_count == 1
    assert evidence.critical_count == 1
    assert sum(asset.critical for asset in evidence.affected_assets) == 1
    assert [asset.name for asset in evidence.affected_assets if asset.critical] == [
        "Executive Revenue Dashboard"
    ]


@pytest.mark.asyncio
async def test_fixture_gateway_matches_names_and_schema_case_insensitively() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)

    candidates = await gateway.search_assets(TableRef(schema="COMMERCE", name="ORDERS"))

    assert [candidate.urn for candidate in candidates] == [ORDERS_URN]


@pytest.mark.asyncio
async def test_fixture_gateway_requires_schema_when_search_is_ambiguous() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)

    candidates = await gateway.search_assets(TableRef(name="orders"))

    assert [candidate.qualified_name for candidate in candidates] == [
        "northstar.commerce.orders",
        "northstar.archive.orders",
    ]
    assert all(candidate.exact_match is False for candidate in candidates)


@pytest.mark.asyncio
async def test_fixture_gateway_reports_unknown_when_target_has_no_descendants() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)
    candidates = await gateway.search_assets(TableRef(schema="archive", name="orders"))

    evidence = await gateway.collect_evidence(candidates[0].urn, orders_rename())

    assert evidence.downstream_count == 0
    assert evidence.affected_assets == []
    assert evidence.unknowns == ["No downstream lineage was returned."]
    assert evidence.field_lineage_available is False


@pytest.mark.asyncio
async def test_fixture_gateway_rejects_an_unknown_selected_urn() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)
    missing_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.missing.orders,PROD)"

    with pytest.raises(LineageGuardError) as error:
        await gateway.collect_evidence(missing_urn, orders_rename())

    assert type(error.value).__name__ == "AssetNotFoundError"
    assert str(error.value) == f"Selected asset was not found: {missing_urn}"
