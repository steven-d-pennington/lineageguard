from typing import Protocol, runtime_checkable

from lineageguard_api.domain import AssetCandidate, EvidenceBundle, MigrationChange, TableRef


@runtime_checkable
class DataHubGateway(Protocol):
    async def search_assets(self, table: TableRef) -> list[AssetCandidate]: ...

    async def collect_evidence(self, urn: str, change: MigrationChange) -> EvidenceBundle: ...
