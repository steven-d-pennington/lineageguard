from datetime import date

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, StrictBool

from lineageguard_api.domain import AnalyzeResult, AssessmentHistoryItem, PublicationPreview, PublishResult
from lineageguard_api.errors import ExplicitConfirmationRequiredError, StalePublicationPreviewError
from lineageguard_api.publication import (
    NarrativeEdits,
    create_preview,
    execute_mutation_plan,
    refresh_document_search,
)

router = APIRouter(prefix="/api/assessments")


class AnalyzeRequest(BaseModel):
    sql: str
    selected_urn: str | None = None


class PublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preview_digest: str
    confirmed: StrictBool


@router.post("/analyze", response_model=AnalyzeResult, response_model_exclude_none=True)
async def analyze(payload: AnalyzeRequest, request: Request) -> AnalyzeResult:
    return await request.app.state.orchestrator.analyze(payload.sql, payload.selected_urn)


@router.post("/{assessment_id}/publication-preview", response_model=PublicationPreview)
async def publication_preview(
    assessment_id: str, payload: NarrativeEdits, request: Request
) -> PublicationPreview:
    repository = request.app.state.assessment_repository
    assessment = repository.get(assessment_id)
    preview = create_preview(assessment, payload, date.today())
    repository.save_preview(assessment_id, preview)
    return preview.model_copy(deep=True)


@router.post("/{assessment_id}/publish", response_model=PublishResult)
async def publish(assessment_id: str, payload: PublishRequest, request: Request) -> PublishResult:
    if payload.confirmed is not True:
        raise ExplicitConfirmationRequiredError("Publication requires confirmed=true.")
    preview = request.app.state.assessment_repository.get_preview(assessment_id)
    if payload.preview_digest != preview.digest:
        raise StalePublicationPreviewError("Publication preview is missing, stale, or does not match.")
    result = await execute_mutation_plan(preview.plan.model_copy(deep=True), request.app.state.publication_tools)
    if (
        not result.simulation
        and result.results
        and result.results[0].tool == "save_document"
        and result.results[0].success
    ):
        await refresh_document_search(request.app.state.publication_tools)
    return result


@router.get("/history", response_model=list[AssessmentHistoryItem])
async def assessment_history(asset_urn: str, request: Request) -> list[AssessmentHistoryItem]:
    return await request.app.state.gateway.assessment_history(asset_urn)
