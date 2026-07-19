from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator


class ChangeKind(StrEnum):
    ADD_COLUMN = "add_column"
    RENAME_COLUMN = "rename_column"
    DROP_COLUMN = "drop_column"
    CHANGE_TYPE = "change_type"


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
    critical: bool = False
    matched_field: str | None = None


class AssetCandidate(BaseModel):
    urn: str
    name: str
    platform: str
    qualified_name: str
    exact_match: bool


class EvidenceBundle(BaseModel):
    target_urn: str
    target_name: str = ""
    affected_assets: list[AssetRef] = Field(default_factory=list)
    downstream_count: int = Field(ge=0)
    dashboard_count: int = Field(ge=0)
    ml_asset_count: int = Field(ge=0)
    critical_count: int = Field(ge=0)
    owner_coverage: float = Field(ge=0, le=1)
    quality_coverage: float = Field(ge=0, le=1)
    field_lineage_available: bool
    prior_warning_count: int = Field(default=0, ge=0)
    unknowns: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def critical_count_matches_affected_assets(self) -> Self:
        critical_asset_count = sum(asset.critical for asset in self.affected_assets)
        if self.critical_count != critical_asset_count:
            raise ValueError("critical_count must match the number of critical affected_assets")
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


class AnalyzeResult(BaseModel):
    status: Literal["complete", "needs_asset_confirmation"]
    candidates: list[AssetCandidate] = Field(default_factory=list)
    assessment: Assessment | None = None

    @model_validator(mode="after")
    def result_shape_matches_status(self) -> Self:
        if self.status == "complete":
            if self.assessment is None:
                raise ValueError("complete results require an assessment")
            if self.candidates:
                raise ValueError("complete results cannot include candidates")
        elif self.assessment is not None:
            raise ValueError("needs_asset_confirmation results cannot include an assessment")
        return self
