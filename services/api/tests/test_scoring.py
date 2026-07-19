import pytest
from pydantic import ValidationError

from lineageguard_api.domain import (
    AssetRef,
    ChangeKind,
    EvidenceBundle,
    FieldTypeEvidence,
    MigrationChange,
    ScoreFactor,
    TableRef,
    TypeChangeClassification,
)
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
    if "prior_assessment_urns" not in values:
        values["prior_assessment_urns"] = [
            f"urn:document:prior:{index}"
            for index in range(int(values.get("prior_warning_count", 0)))
        ]
    if "affected_assets" not in values:
        downstream_count = int(values["downstream_count"])
        dashboard_count = int(values["dashboard_count"])
        ml_asset_count = int(values["ml_asset_count"])
        critical_count = int(values["critical_count"])
        owner_count = round(float(values["owner_coverage"]) * downstream_count)
        quality_count = round(float(values["quality_coverage"]) * downstream_count)
        affected_assets = []
        for index in range(downstream_count):
            if index < dashboard_count:
                entity_type = "dashboard"
            elif index < dashboard_count + ml_asset_count:
                entity_type = "mlModel"
            else:
                entity_type = "dataset"
            affected_assets.append(
                AssetRef(
                    urn=f"urn:asset:{index}",
                    name=f"asset-{index}",
                    entity_type=entity_type,
                    owner_names=["owner"] if index < owner_count else [],
                    critical=index < critical_count,
                    quality_checks=["freshness"] if index < quality_count else [],
                )
            )
        values["affected_assets"] = affected_assets
        values["owner_coverage"] = owner_count / downstream_count if downstream_count else 0.0
        values["quality_coverage"] = quality_count / downstream_count if downstream_count else 0.0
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


def test_non_null_addition_with_unknown_evidence_is_not_low_risk() -> None:
    evidence = _evidence(
        owner_coverage=0.0,
        quality_coverage=0.0,
        field_lineage_available=False,
    )

    result = score(_change(ChangeKind.ADD_COLUMN, nullable=False), evidence)

    assert result.risk_label in {"medium", "high", "critical"}
    assert "add_column_not_null" in {factor.code for factor in result.risk_factors}


def test_numeric_type_narrowing_scores_higher_than_numeric_widening() -> None:
    evidence = _evidence(
        target_field_type=FieldTypeEvidence(
            field_name="order_total",
            data_type="numeric(12,2)",
            source_urn="urn:orders",
        )
    )
    narrowing = MigrationChange(
        kind=ChangeKind.CHANGE_TYPE,
        table=TableRef(schema="commerce", name="orders"),
        column="order_total",
        new_type="numeric(8,2)",
        source_sql="ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2)",
    )
    widening = narrowing.model_copy(update={"new_type": "numeric(16,2)"})

    narrowed_score = score(narrowing, evidence)
    widened_score = score(widening, evidence)

    assert narrowed_score.type_change_classification is TypeChangeClassification.NUMERIC_NARROWING
    assert widened_score.type_change_classification is TypeChangeClassification.NUMERIC_WIDENING
    assert narrowed_score.risk_score > widened_score.risk_score
    assert "numeric_narrowing" in {factor.code for factor in narrowed_score.risk_factors}
    assert "numeric_widening" in {factor.code for factor in widened_score.risk_factors}


def test_all_factor_points_stay_within_the_design_category_budget() -> None:
    evidence = _evidence(
        downstream_count=198,
        dashboard_count=99,
        ml_asset_count=99,
        critical_count=3,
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


@pytest.mark.parametrize(
    "field_name",
    [
        "downstream_count",
        "dashboard_count",
        "ml_asset_count",
        "critical_count",
        "prior_warning_count",
    ],
)
def test_evidence_rejects_negative_semantic_counts(field_name: str) -> None:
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
    values[field_name] = -1

    with pytest.raises(ValidationError):
        EvidenceBundle(**values)


def test_asset_and_factor_reject_negative_count_like_values() -> None:
    with pytest.raises(ValidationError):
        AssetRef(urn="urn:asset", name="asset", entity_type="table", hop=-1)

    with pytest.raises(ValidationError):
        ScoreFactor(code="invalid", label="invalid", points=-1)


def test_evidence_rejects_an_ungrounded_critical_count() -> None:
    with pytest.raises(ValidationError):
        EvidenceBundle(
            target_urn="urn:orders",
            downstream_count=0,
            dashboard_count=0,
            ml_asset_count=0,
            critical_count=1,
            owner_coverage=0.0,
            quality_coverage=0.0,
            field_lineage_available=True,
        )


def test_critical_factor_maps_only_marked_critical_asset_urns() -> None:
    evidence = _evidence(
        downstream_count=3,
        dashboard_count=1,
        ml_asset_count=1,
        critical_count=2,
        affected_assets=[
            AssetRef(urn="urn:table:orders", name="orders", entity_type="table"),
            AssetRef(
                urn="urn:dashboard:revenue",
                name="revenue dashboard",
                entity_type="dashboard",
                critical=True,
            ),
            AssetRef(
                urn="urn:ml:forecast",
                name="forecast model",
                entity_type="mlModel",
                critical=True,
            ),
        ],
        owner_coverage=0.0,
        quality_coverage=0.0,
    )

    result = score(_change(ChangeKind.DROP_COLUMN), evidence)
    critical_factor = next(
        factor for factor in result.risk_factors if factor.code == "critical_assets"
    )

    assert critical_factor.evidence_urns == ["urn:dashboard:revenue", "urn:ml:forecast"]


@pytest.mark.parametrize(
    ("overrides", "field_name"),
    [
        ({"downstream_count": 1}, "downstream_count"),
        ({"dashboard_count": 0}, "dashboard_count"),
        ({"ml_asset_count": 0}, "ml_asset_count"),
        ({"owner_coverage": 0.0}, "owner_coverage"),
        ({"quality_coverage": 0.0}, "quality_coverage"),
    ],
)
def test_evidence_rejects_totals_inconsistent_with_canonical_assets(
    overrides: dict[str, object], field_name: str
) -> None:
    affected_assets = [
        AssetRef(
            urn="urn:dashboard:revenue",
            name="Revenue",
            entity_type="dashboard",
            owner_names=["Finance"],
            quality_checks=["freshness"],
        ),
        AssetRef(
            urn="urn:ml:forecast",
            name="Forecast",
            entity_type="mlModel",
        ),
    ]
    values: dict[str, object] = {
        "target_urn": "urn:orders",
        "affected_assets": affected_assets,
        "downstream_count": 2,
        "dashboard_count": 1,
        "ml_asset_count": 1,
        "critical_count": 0,
        "owner_coverage": 0.5,
        "quality_coverage": 0.5,
        "field_lineage_available": True,
    }
    values.update(overrides)

    with pytest.raises(ValidationError, match=field_name):
        EvidenceBundle(**values)


def test_evidence_preserves_per_asset_quality_provenance() -> None:
    evidence = _evidence(
        downstream_count=1,
        dashboard_count=1,
        owner_coverage=1.0,
        quality_coverage=1.0,
    )

    assert evidence.affected_assets[0].quality_checks == ["freshness"]


def test_evidence_rejects_duplicate_noncanonical_affected_assets() -> None:
    duplicated_asset = AssetRef(
        urn="urn:dashboard:revenue",
        name="Revenue",
        entity_type="dashboard",
        owner_names=["Finance"],
        quality_checks=["freshness"],
    )

    with pytest.raises(ValidationError, match="duplicate"):
        _evidence(
            downstream_count=2,
            dashboard_count=2,
            affected_assets=[duplicated_asset, duplicated_asset],
            owner_coverage=1.0,
            quality_coverage=1.0,
        )


@pytest.mark.parametrize(
    ("prior_warning_count", "prior_assessment_urns", "message"),
    [
        (1, [], "prior_warning_count"),
        (2, ["urn:document:prior", "urn:document:prior"], "unique"),
    ],
)
def test_evidence_validates_prior_assessment_provenance(
    prior_warning_count: int, prior_assessment_urns: list[str], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        _evidence(
            prior_warning_count=prior_warning_count,
            prior_assessment_urns=prior_assessment_urns,
        )


def test_risk_factors_include_their_governance_lineage_and_history_provenance() -> None:
    owner_gap = AssetRef(
        urn="urn:dashboard:revenue",
        name="Revenue",
        entity_type="dashboard",
        quality_checks=["freshness"],
    )
    quality_gap = AssetRef(
        urn="urn:ml:forecast",
        name="Forecast",
        entity_type="mlModel",
        owner_names=["Data Science"],
    )
    evidence = _evidence(
        target_urn="urn:orders",
        downstream_count=2,
        dashboard_count=1,
        ml_asset_count=1,
        affected_assets=[owner_gap, quality_gap],
        owner_coverage=0.5,
        quality_coverage=0.5,
        field_lineage_available=False,
        prior_warning_count=2,
        prior_assessment_urns=["urn:document:prior:one", "urn:document:prior:two"],
    )

    factors = {
        factor.code: factor
        for factor in score(_change(ChangeKind.DROP_COLUMN), evidence).risk_factors
    }

    assert factors["governance_gap"].evidence_urns == [
        "urn:dashboard:revenue",
        "urn:ml:forecast",
    ]
    assert factors["missing_lineage"].evidence_urns == ["urn:orders"]
    assert factors["history"].evidence_urns == [
        "urn:document:prior:one",
        "urn:document:prior:two",
    ]


def test_governance_gap_uses_the_target_when_no_affected_asset_can_supply_provenance() -> None:
    evidence = _evidence(
        target_urn="urn:orders",
        owner_coverage=0.0,
        quality_coverage=0.0,
    )

    factors = {
        factor.code: factor
        for factor in score(_change(ChangeKind.DROP_COLUMN), evidence).risk_factors
    }

    assert factors["governance_gap"].evidence_urns == ["urn:orders"]
