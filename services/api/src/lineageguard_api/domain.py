from enum import StrEnum
from math import isclose
from typing import Any, Literal, Self

from pydantic import BaseModel, Field, model_validator


class ChangeKind(StrEnum):
    ADD_COLUMN = "add_column"
    RENAME_COLUMN = "rename_column"
    DROP_COLUMN = "drop_column"
    CHANGE_TYPE = "change_type"


class TypeChangeClassification(StrEnum):
    NUMERIC_NARROWING = "numeric_narrowing"
    NUMERIC_WIDENING = "numeric_widening"
    NUMERIC_UNCHANGED = "numeric_unchanged"
    UNKNOWN = "unknown"


class TableRef(BaseModel):
    database: str | None = None
    schema_name: str | None = Field(default=None, alias="schema")
    name: str

    model_config = {"populate_by_name": True}


class MigrationChange(BaseModel):
    kind: ChangeKind
    table: TableRef
    column: str
    new_column: str | None = None
    old_type: str | None = None
    new_type: str | None = None
    nullable: bool | None = None
    source_sql: str


class AssetRef(BaseModel):
    urn: str
    name: str
    entity_type: str
    hop: int = Field(default=0, ge=0)
    owner_names: list[str] = Field(default_factory=list)
    quality_checks: list[str] = Field(default_factory=list)
    critical: bool = False
    matched_field: str | None = None


class AssetCandidate(BaseModel):
    urn: str
    name: str
    platform: str
    database: str
    qualified_name: str
    exact_match: bool


class FieldTypeEvidence(BaseModel):
    field_name: str = Field(min_length=1)
    data_type: str = Field(min_length=1)
    source_urn: str = Field(min_length=1)


class EvidenceBundle(BaseModel):
    target_urn: str
    target_name: str = ""
    target_field_type: FieldTypeEvidence | None = None
    affected_assets: list[AssetRef] = Field(default_factory=list)
    downstream_count: int = Field(ge=0)
    dashboard_count: int = Field(ge=0)
    ml_asset_count: int = Field(ge=0)
    critical_count: int = Field(ge=0)
    owner_coverage: float = Field(ge=0, le=1)
    quality_coverage: float = Field(ge=0, le=1)
    field_lineage_available: bool
    prior_warning_count: int = Field(default=0, ge=0)
    prior_assessment_urns: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def totals_match_canonical_affected_assets(self) -> Self:
        if (
            self.target_field_type is not None
            and self.target_field_type.source_urn != self.target_urn
        ):
            raise ValueError("target_field_type must be sourced from the target asset")

        assets = self.affected_assets
        if len({asset.urn for asset in assets}) != len(assets):
            raise ValueError(
                "affected_assets must not contain duplicate URNs; canonicalize gateway evidence first"
            )
        asset_count = len(assets)
        expected_counts = {
            "downstream_count": asset_count,
            "dashboard_count": sum(asset.entity_type == "dashboard" for asset in assets),
            "ml_asset_count": sum(asset.entity_type == "mlModel" for asset in assets),
            "critical_count": sum(asset.critical for asset in assets),
        }
        for field_name, expected in expected_counts.items():
            if getattr(self, field_name) != expected:
                raise ValueError(f"{field_name} must match canonical affected_assets")

        expected_owner_coverage = (
            sum(bool(asset.owner_names) for asset in assets) / asset_count if assets else 0.0
        )
        if not isclose(self.owner_coverage, expected_owner_coverage, abs_tol=1e-9):
            raise ValueError("owner_coverage must match canonical affected_assets")

        expected_quality_coverage = (
            sum(bool(asset.quality_checks) for asset in assets) / asset_count if assets else 0.0
        )
        if not isclose(self.quality_coverage, expected_quality_coverage, abs_tol=1e-9):
            raise ValueError("quality_coverage must match canonical affected_assets")

        prior_assessment_urns = self.prior_assessment_urns
        if any(not assessment_urn.strip() for assessment_urn in prior_assessment_urns):
            raise ValueError("prior_assessment_urns must be nonblank")
        if len(set(prior_assessment_urns)) != len(prior_assessment_urns):
            raise ValueError("prior_assessment_urns must be unique")
        if self.prior_warning_count != len(prior_assessment_urns):
            raise ValueError("prior_warning_count must match prior_assessment_urns")
        return self


class ScoreFactor(BaseModel):
    code: str
    label: str
    points: int = Field(ge=0)
    evidence_urns: list[str] = Field(default_factory=list)


class ScoreCard(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    risk_label: str
    confidence_score: int = Field(ge=0, le=100)
    confidence_label: str
    risk_factors: list[ScoreFactor]
    type_change_classification: TypeChangeClassification | None = None


class EvidenceClaim(BaseModel):
    text: str
    evidence_urns: list[str] = Field(min_length=1)


class Assessment(BaseModel):
    id: str
    change: MigrationChange
    target_urn: str
    score: ScoreCard
    summary: str
    claims: list[EvidenceClaim]
    rollout_steps: list[str]
    validation_steps: list[str]
    rollback_conditions: list[str]
    recommended_reviewers: list[str]
    unknowns: list[str]
    evidence: EvidenceBundle

    @model_validator(mode="after")
    def claims_reference_collected_evidence(self) -> Self:
        allowed_urns = {self.target_urn, *(asset.urn for asset in self.evidence.affected_assets)}
        for claim in self.claims:
            for evidence_urn in claim.evidence_urns:
                if not evidence_urn.strip() or evidence_urn not in allowed_urns:
                    raise ValueError(
                        "claim evidence URNs must be nonblank and reference the target "
                        "or an affected asset"
                    )
        return self


class MutationItem(BaseModel):
    tool: str
    arguments: dict[str, Any]
    description: str


class MutationPlan(BaseModel):
    items: list[MutationItem]


class PublicationPreview(BaseModel):
    digest: str
    plan: MutationPlan
    reviewed_assessment: Assessment


class MutationResult(BaseModel):
    tool: str
    success: bool
    skipped: bool = False
    response: dict[str, Any] | None = None
    error: str | None = None


class PublishResult(BaseModel):
    status: Literal["complete", "partial", "failed"]
    results: list[MutationResult]
    simulation: bool = False


class AssessmentHistoryItem(BaseModel):
    urn: str = Field(min_length=1)
    title: str = Field(min_length=1)
    modified_at: str | None = None


class AnalyzeResult(BaseModel):
    status: Literal["complete", "needs_asset_confirmation", "asset_not_found"]
    candidates: list[AssetCandidate] = Field(default_factory=list)
    assessment: Assessment | None = None
    message: str | None = None

    @model_validator(mode="after")
    def result_shape_matches_status(self) -> Self:
        if self.status == "complete":
            if self.assessment is None:
                raise ValueError("complete results require an assessment")
            if self.candidates:
                raise ValueError("complete results cannot include candidates")
            if self.message is not None:
                raise ValueError("complete results cannot include a message")
        elif self.status == "needs_asset_confirmation":
            if self.assessment is not None:
                raise ValueError("needs_asset_confirmation results cannot include an assessment")
            if len(self.candidates) < 2:
                raise ValueError("needs_asset_confirmation results require viable candidates")
            if self.message is not None:
                raise ValueError("needs_asset_confirmation results cannot include a message")
        else:
            if self.assessment is not None:
                raise ValueError("asset_not_found results cannot include an assessment")
            if self.candidates:
                raise ValueError("asset_not_found results cannot include candidates")
            if not self.message or not self.message.strip():
                raise ValueError("asset_not_found results require a message")
        return self
