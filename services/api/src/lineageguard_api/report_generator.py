from typing import Protocol

from lineageguard_api.domain import (
    ChangeKind,
    EvidenceBundle,
    MigrationChange,
    ScoreCard,
    TypeChangeClassification,
)


class ReportGenerator(Protocol):
    async def generate(
        self, change: MigrationChange, evidence: EvidenceBundle, score: ScoreCard
    ) -> dict[str, object]: ...


class DeterministicReportGenerator:
    async def generate(
        self, change: MigrationChange, evidence: EvidenceBundle, score: ScoreCard
    ) -> dict[str, object]:
        owners = sorted({owner for asset in evidence.affected_assets for owner in asset.owner_names})
        add_column_template = (
            {
                "rollout_steps": [
                    "Deploy the nullable column without changing existing writers.",
                    "Update consumers that need the new value in a compatible release.",
                ],
                "validation_steps": [
                    "Confirm the new column is nullable and existing writes continue."
                ],
                "rollback_conditions": [
                    "Rollback if the deployment changes existing write behavior."
                ],
            }
            if change.nullable is True
            else {
                "rollout_steps": [
                    "Stage the new column as nullable before enforcing NOT NULL.",
                    "Backfill the new column for every existing row.",
                    "Update writers and consumers before enforcing NOT NULL in a later release.",
                ],
                "validation_steps": [
                    "Confirm the backfill leaves no null values before enforcing NOT NULL.",
                    "Verify existing writes and downstream consumers continue to work.",
                ],
                "rollback_conditions": [
                    "Rollback the staged change if backfill or consumer validation fails."
                ],
            }
        )
        type_change_template = {
            TypeChangeClassification.NUMERIC_NARROWING: {
                "rollout_steps": [
                    "Stage the numeric narrowing behind compatibility validation.",
                    "Backfill or remediate values that do not fit before the type change.",
                    "Deploy the narrowed type only after every consumer is validated.",
                ],
                "validation_steps": [
                    "Check for numeric truncation, overflow, and rounding before deployment.",
                    "Validate downstream query results after the narrowed conversion.",
                ],
                "rollback_conditions": [
                    "Rollback if numeric conversion truncates values or consumer validation fails."
                ],
            },
            TypeChangeClassification.NUMERIC_WIDENING: {
                "rollout_steps": [
                    "Deploy the numeric widening in a compatible release.",
                    "Validate writers and dependent consumers against the wider numeric range.",
                ],
                "validation_steps": [
                    "Verify existing values and downstream query results after the widening.",
                ],
                "rollback_conditions": [
                    "Rollback if writers or downstream consumers reject the wider numeric type."
                ],
            },
        }.get(
            score.type_change_classification,
            {
                "rollout_steps": [
                    "Validate existing values against the target type before changing it.",
                    "Deploy a compatible conversion and update dependent consumers.",
                ],
                "validation_steps": [
                    "Check conversion errors, truncation, and downstream query results."
                ],
                "rollback_conditions": [
                    "Rollback if conversion loses values or consumer validation fails."
                ],
            },
        )
        templates = {
            ChangeKind.ADD_COLUMN: add_column_template,
            ChangeKind.RENAME_COLUMN: {
                "rollout_steps": [
                    "Add the replacement column while retaining the original column.",
                    "Backfill and synchronize both columns.",
                    "Update and validate downstream consumers.",
                    "Remove the original column in a later migration.",
                ],
                "validation_steps": [
                    "Compare row counts before and after the change.",
                    "Validate null rates and customer joins.",
                    "Verify affected dashboard totals.",
                ],
                "rollback_conditions": [
                    "Rollback if downstream validation fails or totals diverge."
                ],
            },
            ChangeKind.DROP_COLUMN: {
                "rollout_steps": [
                    "Deprecate the column and remove every confirmed consumer before dropping it.",
                    "Drop the column only in a later approved release.",
                ],
                "validation_steps": [
                    "Prove no consumer still references the column before removal."
                ],
                "rollback_conditions": [
                    "Restore the column or halt if a consumer reference is detected."
                ],
            },
            ChangeKind.CHANGE_TYPE: type_change_template,
        }[change.kind]
        return {
            "summary": (
                f"{score.risk_label.title()} risk: {_describe_change(change)} It affects "
                f"{evidence.downstream_count} downstream "
                f"{'asset' if evidence.downstream_count == 1 else 'assets'}."
            ),
            "claims": [
                {
                    "text": f"{asset.name} is {asset.hop} hop(s) downstream.",
                    "evidence_urns": [asset.urn],
                }
                for asset in sorted(evidence.affected_assets, key=lambda asset: asset.urn)
            ],
            **templates,
            "recommended_reviewers": owners,
            "unknowns": evidence.unknowns,
        }


def _describe_change(change: MigrationChange) -> str:
    table_name = ".".join(
        part for part in (change.table.database, change.table.schema_name, change.table.name) if part
    )
    if change.kind is ChangeKind.ADD_COLUMN:
        nullability = "nullable" if change.nullable is True else "required"
        return (
            f"Add {nullability} column {change.column} of type "
            f"{change.new_type or 'the requested type'} to table {table_name}."
        )
    if change.kind is ChangeKind.RENAME_COLUMN:
        return (
            f"Rename column {change.column} to {change.new_column or 'the replacement column'} "
            f"on table {table_name}."
        )
    if change.kind is ChangeKind.DROP_COLUMN:
        return f"Drop column {change.column} from table {table_name}."
    if change.old_type is not None:
        return (
            f"Change column {change.column} on table {table_name} from type {change.old_type} "
            f"to {change.new_type or 'the requested type'}."
        )
    return (
        f"Change column {change.column} on table {table_name} to type "
        f"{change.new_type or 'the requested type'}."
    )
