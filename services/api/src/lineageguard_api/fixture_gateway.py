import json
from pathlib import Path

from lineageguard_api.domain import (
    AssessmentHistoryItem,
    AssetCandidate,
    AssetRef,
    EvidenceBundle,
    FieldTypeEvidence,
    MigrationChange,
    TableRef,
)
from lineageguard_api.errors import AssetNotFoundError, IntegrationUnavailableError
from lineageguard_api.gateway_canonicalizer import (
    canonicalize_affected_assets,
    sort_asset_candidates,
)


class FixtureDataHubGateway:
    def __init__(self, path: Path, publication_tools: object | None = None) -> None:
        self.data = json.loads(path.read_text(encoding="utf-8"))
        self.publication_tools = publication_tools

    async def search_assets(self, table: TableRef) -> list[AssetCandidate]:
        matches = [
            asset
            for asset in self.data["assets"]
            if asset["name"].lower() == table.name.lower()
            and (table.schema_name is None or asset["schema"].lower() == table.schema_name.lower())
            and (table.database is None or asset["database"].lower() == table.database.lower())
        ]
        exact_match = (
            table.database is not None and table.schema_name is not None and len(matches) == 1
        )
        return sort_asset_candidates(
            [
                AssetCandidate(
                    urn=asset["urn"],
                    name=asset["name"],
                    platform=asset["platform"],
                    database=asset["database"],
                    qualified_name=asset["qualified_name"],
                    exact_match=exact_match,
                )
                for asset in matches
            ]
        )

    async def collect_evidence(self, urn: str, change: MigrationChange) -> EvidenceBundle:
        target = next((asset for asset in self.data["assets"] if asset["urn"] == urn), None)
        if target is None:
            raise AssetNotFoundError(f"Selected asset was not found: {urn}")

        descendants = self.data["lineage"].get(urn, [])
        assets = canonicalize_affected_assets(AssetRef.model_validate(item) for item in descendants)
        owned = sum(bool(asset.owner_names) for asset in assets)
        quality = sum(bool(asset.quality_checks) for asset in assets)
        field_lineage_available = any(
            asset.matched_field is not None and asset.matched_field.lower() == change.column.lower()
            for asset in assets
        )
        target_field_type = next(
            (
                FieldTypeEvidence(
                    field_name=field["name"],
                    data_type=field["data_type"],
                    source_urn=urn,
                )
                for field in target.get("fields", [])
                if isinstance(field, dict) and field["name"].lower() == change.column.lower()
            ),
            None,
        )
        prior_assessment_urns = _related_prior_assessment_urns(self.data["prior_assessments"], urn)
        return EvidenceBundle(
            target_urn=urn,
            target_name=target["qualified_name"],
            target_field_type=target_field_type,
            affected_assets=assets,
            downstream_count=len(assets),
            dashboard_count=sum(asset.entity_type == "dashboard" for asset in assets),
            ml_asset_count=sum(asset.entity_type == "mlModel" for asset in assets),
            critical_count=sum(asset.critical for asset in assets),
            owner_coverage=owned / len(assets) if assets else 0,
            quality_coverage=quality / len(assets) if assets else 0,
            field_lineage_available=field_lineage_available,
            prior_warning_count=len(prior_assessment_urns),
            prior_assessment_urns=prior_assessment_urns,
            unknowns=_unknowns(
                target_name=target["qualified_name"],
                column=change.column,
                asset_count=len(assets),
                owned_count=owned,
                quality_count=quality,
                field_lineage_available=field_lineage_available,
            ),
        )

    async def assessment_history(self, asset_urn: str) -> list[AssessmentHistoryItem]:
        if self.publication_tools is None:
            return []
        history = getattr(self.publication_tools, "assessment_history", None)
        if history is None:
            return []
        return await history(asset_urn)


def _related_prior_assessment_urns(assessments: list[object], target_urn: str) -> list[str]:
    related_urns: set[str] = set()
    for assessment in assessments:
        if not isinstance(assessment, dict) or target_urn not in assessment.get("asset_urns", []):
            continue
        assessment_urn = assessment.get("urn")
        if not isinstance(assessment_urn, str) or not assessment_urn.strip():
            raise IntegrationUnavailableError(
                "Related prior assessment evidence is missing a document URN."
            )
        related_urns.add(assessment_urn)
    return sorted(related_urns)


def _unknowns(
    *,
    target_name: str,
    column: str,
    asset_count: int,
    owned_count: int,
    quality_count: int,
    field_lineage_available: bool,
) -> list[str]:
    unknowns: list[str] = []
    if asset_count == 0:
        unknowns.append("No downstream lineage was returned.")
    if not field_lineage_available:
        unknowns.append(f"Field-level lineage is unavailable for {target_name}.{column}.")
    if asset_count == 0:
        unknowns.append(
            "Ownership metadata coverage is unavailable because no downstream assets were returned."
        )
        unknowns.append(
            "Quality metadata coverage is unavailable because no downstream assets were returned."
        )
        return unknowns
    if owned_count != asset_count:
        unknowns.append(
            f"Ownership metadata is incomplete for {asset_count - owned_count} of {asset_count} "
            "affected assets."
        )
    if quality_count != asset_count:
        unknowns.append(
            f"Quality metadata is incomplete for {asset_count - quality_count} of {asset_count} "
            "affected assets."
        )
    return unknowns
