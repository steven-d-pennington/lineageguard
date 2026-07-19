import pytest
from pydantic import ValidationError

from lineageguard_api.domain import (
    AssetRef,
    ChangeKind,
    EvidenceBundle,
    EvidenceClaim,
    MigrationChange,
    ScoreCard,
    TableRef,
)
from lineageguard_api.report_generator import DeterministicReportGenerator


def change(kind: ChangeKind) -> MigrationChange:
    return MigrationChange(
        kind=kind,
        table=TableRef(schema="commerce", name="orders"),
        column="customer_id",
        new_column="buyer_id" if kind is ChangeKind.RENAME_COLUMN else None,
        new_type="text" if kind is ChangeKind.CHANGE_TYPE else None,
        nullable=True if kind is ChangeKind.ADD_COLUMN else None,
        source_sql="test SQL",
    )


def evidence() -> EvidenceBundle:
    return EvidenceBundle(
        target_urn="urn:li:dataset:orders",
        affected_assets=[
            AssetRef(
                urn="urn:li:dashboard:revenue",
                name="Revenue",
                entity_type="dashboard",
                hop=2,
                owner_names=["Finance"],
            )
        ],
        downstream_count=1,
        dashboard_count=1,
        ml_asset_count=0,
        critical_count=0,
        owner_coverage=1,
        quality_coverage=1,
        field_lineage_available=True,
    )


def score() -> ScoreCard:
    return ScoreCard(
        risk_score=50,
        risk_label="medium",
        confidence_score=80,
        confidence_label="high",
        risk_factors=[],
    )


def test_evidence_claim_rejects_an_ungrounded_claim() -> None:
    with pytest.raises(ValidationError, match="at least 1 item"):
        EvidenceClaim(text="Revenue is downstream.", evidence_urns=[])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kind", "expected_action"),
    [
        (ChangeKind.ADD_COLUMN, "nullable column"),
        (ChangeKind.RENAME_COLUMN, "retaining the original column"),
        (ChangeKind.DROP_COLUMN, "remove every confirmed consumer"),
        (ChangeKind.CHANGE_TYPE, "target type"),
    ],
)
async def test_generator_uses_operation_specific_templates(
    kind: ChangeKind, expected_action: str
) -> None:
    narrative = await DeterministicReportGenerator().generate(change(kind), evidence(), score())
    rollout = narrative["rollout_steps"]

    assert any(expected_action in step for step in rollout)
    assert all("retaining the original column" not in step for step in rollout) == (
        kind is not ChangeKind.RENAME_COLUMN
    )
    assert narrative["validation_steps"]
    assert narrative["rollback_conditions"]


@pytest.mark.asyncio
async def test_generator_is_deterministic_and_claims_are_grounded() -> None:
    generator = DeterministicReportGenerator()

    first = await generator.generate(change(ChangeKind.RENAME_COLUMN), evidence(), score())
    second = await generator.generate(change(ChangeKind.RENAME_COLUMN), evidence(), score())

    assert first == second
    assert all(claim["evidence_urns"] for claim in first["claims"])
