import json
from pathlib import Path

from lineageguard_api.domain import (
    AssetCandidate,
    AssetRef,
    EvidenceBundle,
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
        ]
        exact_match = table.schema_name is not None and len(matches) == 1
        return [
            AssetCandidate(
                urn=asset["urn"],
                name=asset["name"],
                platform=asset["platform"],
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
        quality = sum(bool(item.get("quality_checks")) for item in descendants)
        return EvidenceBundle(
            target_urn=urn,
            target_name=target["qualified_name"],
            affected_assets=assets,
            downstream_count=len(assets),
            dashboard_count=sum(asset.entity_type == "dashboard" for asset in assets),
            ml_asset_count=sum(asset.entity_type == "mlModel" for asset in assets),
            critical_count=sum(asset.critical for asset in assets),
            owner_coverage=owned / len(assets) if assets else 0,
            quality_coverage=quality / len(assets) if assets else 0,
            field_lineage_available=any(
                item.get("matched_field") == change.column for item in descendants
            ),
            prior_warning_count=sum(
                urn in assessment["asset_urns"] for assessment in self.data["prior_assessments"]
            ),
            unknowns=[] if descendants else ["No downstream lineage was returned."],
        )
