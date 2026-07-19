import re

from lineageguard_api.domain import (
    ChangeKind,
    EvidenceBundle,
    MigrationChange,
    ScoreCard,
    ScoreFactor,
    TypeChangeClassification,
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
_DECIMAL_TYPE = re.compile(
    r"^(?:numeric|decimal)\s*(?:\(\s*(\d+)\s*(?:,\s*(\d+)\s*)?\))?$",
    re.IGNORECASE,
)
_INTEGER_WIDTHS = {
    "smallint": 16,
    "int2": 16,
    "integer": 32,
    "int": 32,
    "int4": 32,
    "bigint": 64,
    "int8": 64,
}


def _label(value: int, bands: tuple[tuple[int, str], ...]) -> str:
    return next(label for ceiling, label in bands if value <= ceiling)


def classify_type_change(
    change: MigrationChange, evidence: EvidenceBundle
) -> TypeChangeClassification | None:
    if change.kind is not ChangeKind.CHANGE_TYPE:
        return None
    target_field_type = evidence.target_field_type
    if (
        target_field_type is None
        or target_field_type.field_name.lower() != change.column.lower()
        or change.new_type is None
    ):
        return TypeChangeClassification.UNKNOWN
    return _classify_numeric_capacity(target_field_type.data_type, change.new_type)


def _classify_numeric_capacity(current_type: str, new_type: str) -> TypeChangeClassification:
    current_decimal = _decimal_capacity(current_type)
    new_decimal = _decimal_capacity(new_type)
    if current_decimal is not None and new_decimal is not None:
        return _compare_capacity(current_decimal, new_decimal)

    current_integer = _INTEGER_WIDTHS.get(current_type.strip().lower())
    new_integer = _INTEGER_WIDTHS.get(new_type.strip().lower())
    if current_integer is not None and new_integer is not None:
        if new_integer < current_integer:
            return TypeChangeClassification.NUMERIC_NARROWING
        if new_integer > current_integer:
            return TypeChangeClassification.NUMERIC_WIDENING
        return TypeChangeClassification.NUMERIC_UNCHANGED

    return TypeChangeClassification.UNKNOWN


def _decimal_capacity(value: str) -> tuple[int | None, int | None] | None:
    match = _DECIMAL_TYPE.fullmatch(value.strip())
    if match is None:
        return None
    precision = match.group(1)
    if precision is None:
        return (None, None)
    scale = int(match.group(2) or 0)
    return (int(precision) - scale, scale)


def _compare_capacity(
    current: tuple[int | None, int | None], new: tuple[int | None, int | None]
) -> TypeChangeClassification:
    if any(
        _is_narrower(new_value, current_value) for current_value, new_value in zip(current, new)
    ):
        return TypeChangeClassification.NUMERIC_NARROWING
    if any(_is_wider(new_value, current_value) for current_value, new_value in zip(current, new)):
        return TypeChangeClassification.NUMERIC_WIDENING
    return TypeChangeClassification.NUMERIC_UNCHANGED


def _is_narrower(new_value: int | None, current_value: int | None) -> bool:
    return (
        current_value is None
        and new_value is not None
        or (current_value is not None and new_value is not None and new_value < current_value)
    )


def _is_wider(new_value: int | None, current_value: int | None) -> bool:
    return (
        new_value is None
        and current_value is not None
        or (current_value is not None and new_value is not None and new_value > current_value)
    )


def _severity_factor(
    change: MigrationChange, classification: TypeChangeClassification | None
) -> ScoreFactor:
    if change.kind is ChangeKind.ADD_COLUMN:
        if change.nullable is True:
            return ScoreFactor(
                code="add_column_nullable",
                label="Change severity: nullable column addition",
                points=SEVERITY[ChangeKind.ADD_COLUMN],
            )
        return ScoreFactor(
            code="add_column_not_null",
            label="Change severity: required column addition",
            points=25,
        )
    if change.kind is ChangeKind.CHANGE_TYPE:
        if classification is TypeChangeClassification.NUMERIC_NARROWING:
            return ScoreFactor(
                code="numeric_narrowing",
                label="Change severity: numeric narrowing may truncate values",
                points=40,
            )
        if classification is TypeChangeClassification.NUMERIC_WIDENING:
            return ScoreFactor(
                code="numeric_widening",
                label="Change severity: numeric widening",
                points=15,
            )
        if classification is TypeChangeClassification.NUMERIC_UNCHANGED:
            return ScoreFactor(
                code="numeric_unchanged",
                label="Change severity: numeric capacity is unchanged",
                points=20,
            )
    return ScoreFactor(
        code=change.kind.value,
        label=f"Change severity: {change.kind.value}",
        points=SEVERITY[change.kind],
    )


def score(change: MigrationChange, evidence: EvidenceBundle) -> ScoreCard:
    classification = classify_type_change(change, evidence)
    factors = [_severity_factor(change, classification)]
    affected_assets = sorted(evidence.affected_assets, key=lambda asset: asset.urn)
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
                evidence_urns=[asset.urn for asset in affected_assets],
            )
        )
    if evidence.critical_count:
        critical_asset_urns = [asset.urn for asset in affected_assets if asset.critical]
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
        governance_gap_urns = [
            asset.urn
            for asset in affected_assets
            if not asset.owner_names or not asset.quality_checks
        ] or [evidence.target_urn]
        factors.append(
            ScoreFactor(
                code="governance_gap",
                label="Ownership or quality coverage is incomplete",
                points=governance_gap,
                evidence_urns=governance_gap_urns,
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
                    evidence_urns=[evidence.target_urn],
                )
            )
    if evidence.prior_warning_count:
        factors.append(
            ScoreFactor(
                code="history",
                label="Prior related warnings exist",
                points=min(MAX_HISTORY, evidence.prior_warning_count * 5),
                evidence_urns=sorted(evidence.prior_assessment_urns),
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
        type_change_classification=classification,
    )
