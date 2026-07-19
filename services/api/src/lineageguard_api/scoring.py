from lineageguard_api.domain import (
    ChangeKind,
    EvidenceBundle,
    MigrationChange,
    ScoreCard,
    ScoreFactor,
)

SEVERITY = {
    ChangeKind.ADD_COLUMN: 5,
    ChangeKind.RENAME_COLUMN: 25,
    ChangeKind.DROP_COLUMN: 40,
    ChangeKind.CHANGE_TYPE: 30,
}
MAX_DOWNSTREAM_IMPACT = 25
MAX_CRITICALITY = 15
MAX_GOVERNANCE_AND_UNCERTAINTY = 10
MAX_HISTORY = 10


def _label(value: int, bands: tuple[tuple[int, str], ...]) -> str:
    return next(label for ceiling, label in bands if value <= ceiling)


def score(change: MigrationChange, evidence: EvidenceBundle) -> ScoreCard:
    factors = [
        ScoreFactor(
            code=change.kind.value,
            label=f"Change severity: {change.kind.value}",
            points=SEVERITY[change.kind],
        )
    ]
    raw_impact = (
        min(15, evidence.downstream_count * 2)
        + min(6, evidence.dashboard_count * 3)
        + min(4, evidence.ml_asset_count * 4)
    )
    impact_multiplier = (
        0.2 if change.kind is ChangeKind.ADD_COLUMN and change.nullable is True else 1.0
    )
    impact = min(MAX_DOWNSTREAM_IMPACT, round(raw_impact * impact_multiplier))
    if impact:
        factors.append(
            ScoreFactor(
                code="downstream_impact",
                label="Downstream business impact",
                points=impact,
                evidence_urns=[asset.urn for asset in evidence.affected_assets],
            )
        )
    if evidence.critical_count:
        critical_asset_urns = [asset.urn for asset in evidence.affected_assets if asset.critical]
        factors.append(
            ScoreFactor(
                code="critical_assets",
                label="Business-critical assets affected",
                points=min(MAX_CRITICALITY, evidence.critical_count * 5),
                evidence_urns=critical_asset_urns,
            )
        )
    governance_gap = min(
        6,
        round((1 - evidence.owner_coverage) * 3 + (1 - evidence.quality_coverage) * 3),
    )
    if governance_gap:
        factors.append(
            ScoreFactor(
                code="governance_gap",
                label="Ownership or quality coverage is incomplete",
                points=governance_gap,
            )
        )
    if not evidence.field_lineage_available:
        lineage_uncertainty = min(4, MAX_GOVERNANCE_AND_UNCERTAINTY - governance_gap)
        if lineage_uncertainty:
            factors.append(
                ScoreFactor(
                    code="missing_lineage",
                    label="Field-level lineage is unavailable",
                    points=lineage_uncertainty,
                )
            )
    if evidence.prior_warning_count:
        factors.append(
            ScoreFactor(
                code="history",
                label="Prior related warnings exist",
                points=min(MAX_HISTORY, evidence.prior_warning_count * 5),
            )
        )
    risk = sum(factor.points for factor in factors)
    confidence = (
        30
        + (25 if evidence.field_lineage_available else 0)
        + round(evidence.owner_coverage * 20)
        + round(evidence.quality_coverage * 15)
        + (10 if evidence.target_urn else 0)
    )
    confidence = min(100, confidence)
    return ScoreCard(
        risk_score=risk,
        risk_label=_label(risk, ((24, "low"), (49, "medium"), (74, "high"), (100, "critical"))),
        confidence_score=confidence,
        confidence_label=_label(confidence, ((49, "low"), (74, "medium"), (100, "high"))),
        risk_factors=factors,
    )
