import json
from pathlib import Path

import pytest

from lineageguard_api.domain import ChangeKind, MigrationChange, TableRef
from lineageguard_api.errors import IntegrationUnavailableError, LineageGuardError
from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.gateway import DataHubGateway
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.report_generator import DeterministicReportGenerator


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


def orders_type_change(new_type: str) -> MigrationChange:
    return MigrationChange(
        kind=ChangeKind.CHANGE_TYPE,
        table=TableRef(schema="commerce", name="orders"),
        column="order_total",
        new_type=new_type,
        source_sql="ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric",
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
    assert candidates[0].database == "northstar"
    assert candidates[0].exact_match is False
    assert evidence.dashboard_count == 2
    assert evidence.ml_asset_count == 1
    assert evidence.downstream_count == 7


@pytest.mark.asyncio
async def test_fixture_gateway_filters_database_qualified_matches_before_selection(
    tmp_path: Path,
) -> None:
    fixture_path = tmp_path / "database-qualified-assets.json"
    fixture_path.write_text(
        json.dumps(
            {
                "assets": [
                    {
                        "urn": "urn:li:dataset:northstar-orders",
                        "name": "orders",
                        "platform": "postgres",
                        "database": "northstar",
                        "qualified_name": "northstar.commerce.orders",
                        "schema": "commerce",
                        "fields": [],
                    },
                    {
                        "urn": "urn:li:dataset:warehouse-orders",
                        "name": "orders",
                        "platform": "postgres",
                        "database": "warehouse",
                        "qualified_name": "warehouse.commerce.orders",
                        "schema": "commerce",
                        "fields": [],
                    },
                ],
                "lineage": {},
                "prior_assessments": [],
            }
        ),
        encoding="utf-8",
    )
    gateway = FixtureDataHubGateway(fixture_path)

    candidates = await gateway.search_assets(
        TableRef(database="northstar", schema="commerce", name="orders")
    )

    assert [(candidate.database, candidate.urn) for candidate in candidates] == [
        ("northstar", "urn:li:dataset:northstar-orders")
    ]
    assert candidates[0].exact_match is True


@pytest.mark.asyncio
async def test_fixture_gateway_does_not_mark_multiple_database_qualified_matches_exact() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)
    replica = dict(gateway.data["assets"][0])
    replica["urn"] = (
        "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders_replica,PROD)"
    )
    replica["platform"] = "postgres_replica"
    gateway.data["assets"].append(replica)

    candidates = await gateway.search_assets(
        TableRef(database="northstar", schema="commerce", name="orders")
    )

    assert len(candidates) == 2
    assert all(candidate.exact_match is False for candidate in candidates)


@pytest.mark.asyncio
async def test_fixture_gateway_normalizes_coverage_history_and_field_lineage() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)

    evidence = await gateway.collect_evidence(ORDERS_URN, orders_rename())

    assert sum(bool(asset.owner_names) for asset in evidence.affected_assets) == 6
    assert evidence.owner_coverage == pytest.approx(6 / 7)
    assert evidence.quality_coverage == pytest.approx(4 / 7)
    assert evidence.field_lineage_available is True
    assert evidence.prior_warning_count == 1
    assert evidence.prior_assessment_urns == ["urn:li:document:lineageguard-assessment-2026-07-01"]
    assert evidence.critical_count == 1
    assert sum(asset.critical for asset in evidence.affected_assets) == 1
    assert [asset.name for asset in evidence.affected_assets if asset.critical] == [
        "Executive Revenue Dashboard"
    ]


@pytest.mark.asyncio
async def test_fixture_gateway_preserves_per_asset_quality_provenance() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)

    evidence = await gateway.collect_evidence(ORDERS_URN, orders_rename())

    quality_assets = {
        asset.name: asset.quality_checks
        for asset in evidence.affected_assets
        if asset.quality_checks
    }
    assert quality_assets == {
        "Executive Revenue Dashboard": ["freshness_24h"],
        "customer_orders": ["unique_order_id"],
        "monthly_revenue": ["reconciliation"],
        "order_facts": ["not_null_customer_id"],
    }


@pytest.mark.asyncio
async def test_fixture_gateway_returns_target_field_type_with_target_asset_provenance() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)

    evidence = await gateway.collect_evidence(ORDERS_URN, orders_type_change("numeric(8,2)"))

    assert evidence.target_field_type is not None
    assert evidence.target_field_type.field_name == "order_total"
    assert evidence.target_field_type.data_type == "numeric(12,2)"
    assert evidence.target_field_type.source_urn == ORDERS_URN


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
        "northstar.archive.orders",
        "northstar.commerce.orders",
    ]
    assert all(candidate.exact_match is False for candidate in candidates)


@pytest.mark.asyncio
async def test_fixture_gateway_reports_unknown_when_target_has_no_descendants() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)
    candidates = await gateway.search_assets(TableRef(schema="archive", name="orders"))

    evidence = await gateway.collect_evidence(candidates[0].urn, orders_rename())

    assert evidence.downstream_count == 0
    assert evidence.affected_assets == []
    assert evidence.unknowns == [
        "No downstream lineage was returned.",
        "Field-level lineage is unavailable for northstar.archive.orders.customer_id.",
        "Ownership metadata coverage is unavailable because no downstream assets were returned.",
        "Quality metadata coverage is unavailable because no downstream assets were returned.",
    ]
    assert evidence.field_lineage_available is False


@pytest.mark.asyncio
async def test_fixture_gateway_lists_field_lineage_and_metadata_gaps_deterministically() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)
    required_addition = MigrationChange(
        kind=ChangeKind.ADD_COLUMN,
        table=TableRef(schema="commerce", name="orders"),
        column="required_note",
        new_type="text",
        nullable=False,
        source_sql="ALTER TABLE commerce.orders ADD COLUMN required_note text NOT NULL",
    )

    evidence = await gateway.collect_evidence(ORDERS_URN, required_addition)

    assert evidence.unknowns == [
        "Field-level lineage is unavailable for northstar.commerce.orders.required_note.",
        "Ownership metadata is incomplete for 1 of 7 affected assets.",
        "Quality metadata is incomplete for 3 of 7 affected assets.",
    ]


@pytest.mark.asyncio
async def test_fixture_gateway_rejects_an_unknown_selected_urn() -> None:
    gateway = FixtureDataHubGateway(FIXTURE_PATH)
    missing_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.missing.orders,PROD)"

    with pytest.raises(LineageGuardError) as error:
        await gateway.collect_evidence(missing_urn, orders_rename())

    assert type(error.value).__name__ == "AssetNotFoundError"
    assert str(error.value) == f"Selected asset was not found: {missing_urn}"


@pytest.mark.asyncio
async def test_fixture_gateway_canonicalizes_duplicate_and_permuted_descendants(
    tmp_path: Path,
) -> None:
    fixture_data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    descendants = fixture_data["lineage"][ORDERS_URN]
    duplicate = {
        **descendants[0],
        "hop": 3,
        "owner_names": ["Data Platform", "Analytics Engineering"],
        "quality_checks": ["volume_check", "not_null_customer_id"],
        "critical": True,
    }

    first_fixture = tmp_path / "duplicate-first.json"
    first_fixture.write_text(
        json.dumps(
            {
                **fixture_data,
                "lineage": {ORDERS_URN: [*descendants, duplicate]},
            }
        ),
        encoding="utf-8",
    )
    second_fixture = tmp_path / "duplicate-second.json"
    second_fixture.write_text(
        json.dumps(
            {
                **fixture_data,
                "lineage": {ORDERS_URN: list(reversed([*descendants, duplicate]))},
            }
        ),
        encoding="utf-8",
    )

    first = await AnalysisOrchestrator(
        FixtureDataHubGateway(first_fixture), DeterministicReportGenerator()
    ).analyze("ALTER TABLE commerce.orders DROP COLUMN customer_id;", selected_urn=None)
    second = await AnalysisOrchestrator(
        FixtureDataHubGateway(second_fixture), DeterministicReportGenerator()
    ).analyze("ALTER TABLE commerce.orders DROP COLUMN customer_id;", selected_urn=None)

    assert first.assessment.evidence.affected_assets == second.assessment.evidence.affected_assets
    assert first.assessment.evidence.downstream_count == 7
    assert first.assessment.score == second.assessment.score
    assert first.assessment.claims == second.assessment.claims

    order_facts = next(
        asset
        for asset in first.assessment.evidence.affected_assets
        if asset.urn
        == "urn:li:dataset:(urn:li:dataPlatform:dbt,northstar.analytics.order_facts,PROD)"
    )
    assert order_facts.hop == 1
    assert order_facts.critical is True
    assert order_facts.owner_names == ["Analytics Engineering", "Data Platform"]
    assert order_facts.quality_checks == ["not_null_customer_id", "volume_check"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("duplicate_patch", "error_message"),
    [
        ({"name": "conflicting_order_facts"}, "Conflicting identity for affected asset"),
        ({"entity_type": "mlModel"}, "Conflicting identity for affected asset"),
        ({"matched_field": "conflicting_field"}, "Conflicting field lineage for affected asset"),
    ],
)
async def test_fixture_gateway_rejects_irreconcilable_duplicate_descendants(
    tmp_path: Path, duplicate_patch: dict[str, object], error_message: str
) -> None:
    fixture_data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    descendants = fixture_data["lineage"][ORDERS_URN]
    duplicate = {**descendants[0], **duplicate_patch}
    fixture_path = tmp_path / "conflicting-duplicate.json"
    fixture_path.write_text(
        json.dumps(
            {
                **fixture_data,
                "lineage": {ORDERS_URN: [*descendants, duplicate]},
            }
        ),
        encoding="utf-8",
    )

    gateway = FixtureDataHubGateway(fixture_path)

    with pytest.raises(IntegrationUnavailableError, match=error_message):
        await gateway.collect_evidence(ORDERS_URN, orders_type_change("numeric(8,2)"))
