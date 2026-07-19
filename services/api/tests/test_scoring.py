import pytest

from lineageguard_api.domain import ChangeKind, EvidenceBundle, MigrationChange, TableRef
from lineageguard_api.scoring import score


def _change(kind: ChangeKind, *, nullable: bool | None = None) -> MigrationChange:
    return MigrationChange(
        kind=kind,
        table=TableRef(schema="commerce", name="orders"),
        column="customer_id",
        new_column="buyer_id" if kind is ChangeKind.RENAME_COLUMN else None,
        new_type="text" if kind is ChangeKind.ADD_COLUMN else None,
        nullable=nullable,
        source_sql="ALTER TABLE ...",
    )


def _evidence(**overrides: object) -> EvidenceBundle:
    values: dict[str, object] = {
        "target_urn": "urn:orders",
        "downstream_count": 0,
        "dashboard_count": 0,
        "ml_asset_count": 0,
        "critical_count": 0,
        "owner_coverage": 1.0,
        "quality_coverage": 1.0,
        "field_lineage_available": True,
    }
    values.update(overrides)
    return EvidenceBundle(**values)


def test_rename_with_business_consumers_is_high_risk() -> None:
    evidence = _evidence(
        downstream_count=7,
        dashboard_count=2,
        ml_asset_count=1,
        critical_count=1,
        owner_coverage=0.8,
        quality_coverage=0.5,
    )

    result = score(_change(ChangeKind.RENAME_COLUMN), evidence)

    assert result.risk_label == "high"
    assert result.risk_score >= 50
    assert "rename_column" in {factor.code for factor in result.risk_factors}


def test_missing_lineage_reduces_confidence_instead_of_claiming_low_risk() -> None:
    evidence = _evidence(
        owner_coverage=0.0,
        quality_coverage=0.0,
        field_lineage_available=False,
    )

    result = score(_change(ChangeKind.DROP_COLUMN), evidence)

    assert result.risk_label in {"high", "critical"}
    assert result.confidence_label == "low"
    assert "missing_lineage" in {factor.code for factor in result.risk_factors}


def test_nullable_addition_remains_low_risk_despite_many_consumers() -> None:
    evidence = _evidence(
        downstream_count=7,
        dashboard_count=2,
        ml_asset_count=1,
        critical_count=1,
        owner_coverage=0.8,
        quality_coverage=0.5,
    )

    result = score(_change(ChangeKind.ADD_COLUMN, nullable=True), evidence)

    assert result.risk_label == "low"


def test_all_factor_points_stay_within_the_design_category_budget() -> None:
    evidence = _evidence(
        downstream_count=99,
        dashboard_count=99,
        ml_asset_count=99,
        critical_count=99,
        owner_coverage=0.0,
        quality_coverage=0.0,
        field_lineage_available=False,
        prior_warning_count=99,
    )

    result = score(_change(ChangeKind.DROP_COLUMN), evidence)

    points = {factor.code: factor.points for factor in result.risk_factors}
    assert points["drop_column"] <= 40
    assert points["downstream_impact"] <= 25
    assert points["critical_assets"] <= 15
    assert points.get("governance_gap", 0) + points.get("missing_lineage", 0) <= 10
    assert points["history"] <= 10
    assert sum(points.values()) <= 100


@pytest.mark.parametrize(
    ("kind", "evidence", "expected_label"),
    [
        (ChangeKind.ADD_COLUMN, _evidence(), "low"),
        (ChangeKind.RENAME_COLUMN, _evidence(downstream_count=7), "medium"),
        (
            ChangeKind.RENAME_COLUMN,
            _evidence(downstream_count=7, dashboard_count=2, ml_asset_count=1),
            "medium",
        ),
        (
            ChangeKind.RENAME_COLUMN,
            _evidence(downstream_count=8, dashboard_count=2, ml_asset_count=1),
            "high",
        ),
        (
            ChangeKind.DROP_COLUMN,
            _evidence(
                downstream_count=7,
                dashboard_count=2,
                ml_asset_count=1,
                critical_count=3,
            ),
            "critical",
        ),
    ],
)
def test_risk_labels_follow_the_public_score_bands(
    kind: ChangeKind, evidence: EvidenceBundle, expected_label: str
) -> None:
    assert score(_change(kind, nullable=True), evidence).risk_label == expected_label
