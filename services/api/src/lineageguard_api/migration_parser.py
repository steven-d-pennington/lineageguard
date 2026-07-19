from pglast import ast, parse_sql
from pglast.enums import AlterTableType, ConstrType, ObjectType
from pglast.stream import RawStream

from lineageguard_api.domain import ChangeKind, MigrationChange, TableRef
from lineageguard_api.errors import UnsupportedMigrationError


_ONE_CHANGE_ERROR = "Exactly one schema change is supported per assessment."
_SUPPORTED_COMMANDS = {
    AlterTableType.AT_AddColumn,
    AlterTableType.AT_DropColumn,
    AlterTableType.AT_AlterColumnType,
}


def _table(relation: ast.RangeVar) -> TableRef:
    return TableRef(
        database=relation.catalogname,
        schema=relation.schemaname,
        name=relation.relname,
    )


def parse_migration(sql: str) -> list[MigrationChange]:
    try:
        statements = parse_sql(sql)
    except Exception as exc:
        raise UnsupportedMigrationError(f"PostgreSQL could not parse the migration: {exc}") from exc

    if len(statements) != 1:
        raise UnsupportedMigrationError(_ONE_CHANGE_ERROR)

    raw = statements[0]
    node = raw.stmt
    source_sql = sql[raw.stmt_location : raw.stmt_location + raw.stmt_len] if raw.stmt_len else sql

    if isinstance(node, ast.RenameStmt):
        if (
            node.renameType != ObjectType.OBJECT_COLUMN
            or node.relationType != ObjectType.OBJECT_TABLE
        ):
            raise UnsupportedMigrationError("Only ALTER TABLE schema changes are supported.")
        return [
            MigrationChange(
                kind=ChangeKind.RENAME_COLUMN,
                table=_table(node.relation),
                column=node.subname,
                new_column=node.newname,
                source_sql=source_sql,
            )
        ]

    if not isinstance(node, ast.AlterTableStmt):
        raise UnsupportedMigrationError("Only ALTER TABLE schema changes are supported.")
    if node.objtype != ObjectType.OBJECT_TABLE:
        raise UnsupportedMigrationError("Only ALTER TABLE schema changes are supported.")
    for command in node.cmds:
        if command.subtype not in _SUPPORTED_COMMANDS:
            raise UnsupportedMigrationError(
                f"Unsupported ALTER TABLE operation: {command.subtype.name}"
            )
    if len(node.cmds) != 1:
        raise UnsupportedMigrationError(_ONE_CHANGE_ERROR)

    command = node.cmds[0]
    if command.subtype == AlterTableType.AT_AddColumn:
        definition = command.def_
        return [
            MigrationChange(
                kind=ChangeKind.ADD_COLUMN,
                table=_table(node.relation),
                column=definition.colname,
                new_type=RawStream()(definition.typeName),
                nullable=not any(
                    constraint.contype is ConstrType.CONSTR_NOTNULL
                    for constraint in (definition.constraints or ())
                ),
                source_sql=source_sql,
            )
        ]
    if command.subtype == AlterTableType.AT_DropColumn:
        return [
            MigrationChange(
                kind=ChangeKind.DROP_COLUMN,
                table=_table(node.relation),
                column=command.name,
                source_sql=source_sql,
            )
        ]
    if command.subtype == AlterTableType.AT_AlterColumnType:
        return [
            MigrationChange(
                kind=ChangeKind.CHANGE_TYPE,
                table=_table(node.relation),
                column=command.name,
                new_type=RawStream()(command.def_.typeName),
                source_sql=source_sql,
            )
        ]

    raise UnsupportedMigrationError(f"Unsupported ALTER TABLE operation: {command.subtype.name}")
