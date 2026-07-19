from fastapi import APIRouter, Request
from pydantic import BaseModel

from lineageguard_api.domain import AnalyzeResult

router = APIRouter(prefix="/api/assessments")


class AnalyzeRequest(BaseModel):
    sql: str
    selected_urn: str | None = None


@router.post("/analyze", response_model=AnalyzeResult, response_model_exclude_none=True)
async def analyze(payload: AnalyzeRequest, request: Request) -> AnalyzeResult:
    return await request.app.state.orchestrator.analyze(payload.sql, payload.selected_urn)
