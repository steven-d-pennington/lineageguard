from uuid import uuid4

from lineageguard_api.domain import AnalyzeResult, Assessment, ChangeKind, TableRef
from lineageguard_api.assessment_repository import InMemoryAssessmentRepository
from lineageguard_api.errors import AssetNotFoundError, IntegrationUnavailableError
from lineageguard_api.gateway import DataHubGateway
from lineageguard_api.migration_parser import parse_migration
from lineageguard_api.report_generator import ReportGenerator
from lineageguard_api.scoring import score


class AnalysisOrchestrator:
    def __init__(
        self,
        gateway: DataHubGateway,
        reports: ReportGenerator,
        repository: InMemoryAssessmentRepository | None = None,
    ) -> None:
        self.gateway = gateway
        self.reports = reports
        self.repository = repository or InMemoryAssessmentRepository()

    async def analyze(self, sql: str, selected_urn: str | None) -> AnalyzeResult:
        [change] = parse_migration(sql)
        candidates = await self.gateway.search_assets(change.table)
        if selected_urn is None and not candidates:
            return AnalyzeResult(
                status="asset_not_found",
                message=f"No asset candidate matched {_table_name(change.table)}.",
            )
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
        resolved_change = change
        if change.kind is ChangeKind.CHANGE_TYPE and evidence.target_field_type is not None:
            if evidence.target_field_type.field_name.lower() != change.column.lower():
                raise IntegrationUnavailableError(
                    "Gateway target field type does not match requested column: "
                    f"expected {change.column}, got {evidence.target_field_type.field_name}."
                )
            resolved_change = change.model_copy(
                update={"old_type": evidence.target_field_type.data_type}
            )
        score_card = score(resolved_change, evidence)
        narrative = await self.reports.generate(resolved_change, evidence, score_card)
        assessment = Assessment(
            id=str(uuid4()),
            change=resolved_change,
            target_urn=target_urn,
            score=score_card,
            evidence=evidence,
            **narrative,
        )
        self.repository.save(assessment)
        return AnalyzeResult(status="complete", assessment=assessment)


def _table_name(table: TableRef) -> str:
    return ".".join(part for part in (table.database, table.schema_name, table.name) if part)
