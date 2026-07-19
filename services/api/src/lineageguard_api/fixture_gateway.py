import json
from pathlib import Path

from lineageguard_api.domain import (
    AssetCandidate,
    AssetRef,
    EvidenceBundle,
    FieldTypeEvidence,
    MigrationChange,
    TableRef,
)
from lineageguard_api.errors import AssetNotFoundError


class FixtureDataHubGateway:
    def __init__(self, path: Path) -> None:
        self.data = json.loads(path.read_text(encoding="utf-8"))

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
        return [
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

    async def collect_evidence(self, urn: str, change: MigrationChange) -> EvidenceBundle:
        target = next((asset for asset in self.data["assets"] if asset["urn"] == urn), None)
        if target is None:
            raise AssetNotFoundError(f"Selected asset was not found: {urn}")

        descendants = self.data["lineage"].get(urn, [])
        assets = [AssetRef.model_validate(item) for item in descendants]
        owned = sum(bool(asset.owner_names) for asset in assets)
        quality = sum(bool(asset.quality_checks) for asset in assets)
        field_lineage_available = any(
            asset.matched_field is not None
            and asset.matched_field.lower() == change.column.lower()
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
            prior_warning_count=sum(
                urn in assessment["asset_urns"] for assessment in self.data["prior_assessments"]
            ),
            unknowns=_unknowns(
                target_name=target["qualified_name"],
                column=change.column,
                asset_count=len(assets),
                owned_count=owned,
                quality_count=quality,
                field_lineage_available=field_lineage_available,
            ),
        )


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
