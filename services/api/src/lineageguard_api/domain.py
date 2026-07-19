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
