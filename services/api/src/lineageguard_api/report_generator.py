from typing import Protocol

from lineageguard_api.domain import ChangeKind, EvidenceBundle, MigrationChange, ScoreCard


class ReportGenerator(Protocol):
    async def generate(
        self, change: MigrationChange, evidence: EvidenceBundle, score: ScoreCard
    ) -> dict[str, object]: ...


class DeterministicReportGenerator:
    async def generate(
        self, change: MigrationChange, evidence: EvidenceBundle, score: ScoreCard
    ) -> dict[str, object]:
        owners = sorted({owner for asset in evidence.affected_assets for owner in asset.owner_names})
        templates = {
            ChangeKind.ADD_COLUMN: {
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
            },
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
            ChangeKind.CHANGE_TYPE: {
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
        }[change.kind]
        return {
            "summary": (
                f"{score.risk_label.title()} risk: {change.kind.value} affects "
                f"{evidence.downstream_count} downstream assets."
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
