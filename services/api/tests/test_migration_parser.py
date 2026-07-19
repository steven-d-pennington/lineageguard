import pytest

from lineageguard_api.domain import ChangeKind
from lineageguard_api.errors import UnsupportedMigrationError
from lineageguard_api.migration_parser import parse_migration


@pytest.mark.parametrize(
    ("sql", "kind", "column", "new_column"),
    [
        (
            "ALTER TABLE commerce.orders ADD COLUMN notes text;",
            ChangeKind.ADD_COLUMN,
            "notes",
            None,
        ),
        (
            "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;",
            ChangeKind.RENAME_COLUMN,
            "customer_id",
            "buyer_id",
        ),
        (
            "ALTER TABLE commerce.orders DROP COLUMN customer_id;",
            ChangeKind.DROP_COLUMN,
            "customer_id",
            None,
        ),
        (
            "ALTER TABLE commerce.orders ALTER COLUMN total TYPE integer;",
            ChangeKind.CHANGE_TYPE,
            "total",
            None,
        ),
    ],
)
def test_parse_supported_change(
    sql: str, kind: ChangeKind, column: str, new_column: str | None
) -> None:
    [change] = parse_migration(sql)

    assert change.kind is kind
    assert change.table.schema_name == "commerce"
    assert change.table.name == "orders"
    assert change.column == column
    assert change.new_column == new_column


def test_change_type_renders_ast_type_name() -> None:
    [change] = parse_migration("ALTER TABLE commerce.orders ALTER COLUMN total TYPE integer;")

    assert change.new_type == "integer"


def test_parse_not_null_addition_records_a_non_nullable_change() -> None:
    [change] = parse_migration(
        "ALTER TABLE commerce.orders ADD COLUMN required_note text NOT NULL;"
    )

    assert change.kind is ChangeKind.ADD_COLUMN
    assert change.column == "required_note"
    assert change.new_type == "text"
    assert change.nullable is False


def test_parse_nullable_addition_handles_an_absent_constraint_list() -> None:
    [change] = parse_migration("ALTER TABLE commerce.orders ADD COLUMN optional_note text;")

    assert change.kind is ChangeKind.ADD_COLUMN
    assert change.nullable is True


def test_rejects_data_mutation_sql() -> None:
    with pytest.raises(UnsupportedMigrationError, match="Only ALTER TABLE schema changes"):
        parse_migration("DELETE FROM commerce.orders;")


@pytest.mark.parametrize(
    "sql",
    [
        "ALTER VIEW commerce.orders RENAME COLUMN customer_id TO buyer_id;",
        "ALTER MATERIALIZED VIEW commerce.orders RENAME COLUMN customer_id TO buyer_id;",
    ],
)
def test_rejects_column_renames_on_non_table_relations(sql: str) -> None:
    with pytest.raises(
        UnsupportedMigrationError,
        match=r"^Only ALTER TABLE schema changes are supported\.$",
    ):
        parse_migration(sql)


def test_rejects_foreign_table_changes() -> None:
    with pytest.raises(
        UnsupportedMigrationError,
        match=r"^Only ALTER TABLE schema changes are supported\.$",
    ):
        parse_migration("ALTER FOREIGN TABLE commerce.orders ADD COLUMN notes text;")


def test_rejects_unsupported_command_before_counting_supported_changes() -> None:
    with pytest.raises(
        UnsupportedMigrationError,
        match=r"^Unsupported ALTER TABLE operation: AT_AddConstraint$",
    ):
        parse_migration(
            "ALTER TABLE commerce.orders ADD COLUMN notes text, "
            "ADD CONSTRAINT orders_notes_check CHECK (notes IS NOT NULL);"
        )


def test_rejects_multiple_statements_with_a_precise_message() -> None:
    with pytest.raises(
        UnsupportedMigrationError,
        match=r"^Exactly one schema change is supported per assessment\.$",
    ):
        parse_migration(
            "ALTER TABLE commerce.orders ADD COLUMN notes text; "
            "ALTER TABLE commerce.orders DROP COLUMN customer_id;"
        )


def test_rejects_multiple_supported_commands_with_a_precise_message() -> None:
    with pytest.raises(
        UnsupportedMigrationError,
        match=r"^Exactly one schema change is supported per assessment\.$",
    ):
        parse_migration(
            "ALTER TABLE commerce.orders "
            "ADD COLUMN notes text, DROP COLUMN customer_id;"
        )
