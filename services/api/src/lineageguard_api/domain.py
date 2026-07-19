from enum import StrEnum

from pydantic import BaseModel, Field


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
    hop: int = 0
    owner_names: list[str] = Field(default_factory=list)
    critical: bool = False
    matched_field: str | None = None


class EvidenceBundle(BaseModel):
    target_urn: str
    target_name: str = ""
    affected_assets: list[AssetRef] = Field(default_factory=list)
    downstream_count: int
    dashboard_count: int
    ml_asset_count: int
    critical_count: int
    owner_coverage: float = Field(ge=0, le=1)
    quality_coverage: float = Field(ge=0, le=1)
    field_lineage_available: bool
    prior_warning_count: int = 0
    unknowns: list[str] = Field(default_factory=list)


class ScoreFactor(BaseModel):
    code: str
    label: str
    points: int
    evidence_urns: list[str] = Field(default_factory=list)


class ScoreCard(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    risk_label: str
    confidence_score: int = Field(ge=0, le=100)
    confidence_label: str
    risk_factors: list[ScoreFactor]
