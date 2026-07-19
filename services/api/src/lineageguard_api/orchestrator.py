from uuid import uuid4

from lineageguard_api.domain import AnalyzeResult, Assessment
from lineageguard_api.errors import AssetNotFoundError, IntegrationUnavailableError
from lineageguard_api.gateway import DataHubGateway
from lineageguard_api.migration_parser import parse_migration
from lineageguard_api.report_generator import ReportGenerator
from lineageguard_api.scoring import score


class AnalysisOrchestrator:
    def __init__(self, gateway: DataHubGateway, reports: ReportGenerator) -> None:
        self.gateway = gateway
        self.reports = reports

    async def analyze(self, sql: str, selected_urn: str | None) -> AnalyzeResult:
        [change] = parse_migration(sql)
        candidates = await self.gateway.search_assets(change.table)
        if selected_urn is None and len(candidates) != 1:
            return AnalyzeResult(status="needs_asset_confirmation", candidates=candidates)

        candidate_urns = {candidate.urn for candidate in candidates}
        if selected_urn is not None and selected_urn not in candidate_urns:
            raise AssetNotFoundError(f"Selected asset was not found: {selected_urn}")

        target_urn = selected_urn or candidates[0].urn
        evidence = await self.gateway.collect_evidence(target_urn, change)
        if evidence.target_urn != target_urn:
            raise IntegrationUnavailableError(
                "Gateway evidence target URN does not match authorized target: "
                f"expected {target_urn}, got {evidence.target_urn}"
            )
        score_card = score(change, evidence)
        narrative = await self.reports.generate(change, evidence, score_card)
        assessment = Assessment(
            id=str(uuid4()),
            change=change,
            target_urn=target_urn,
            score=score_card,
            evidence=evidence,
            **narrative,
        )
        return AnalyzeResult(status="complete", assessment=assessment)
