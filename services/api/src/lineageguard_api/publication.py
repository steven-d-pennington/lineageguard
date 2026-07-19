import asyncio
import hashlib
import json
from collections.abc import Mapping
from datetime import date
from typing import Any, Awaitable, Callable, Protocol

from pydantic import BaseModel, ConfigDict

from lineageguard_api.domain import (
    Assessment,
    MutationItem,
    MutationPlan,
    MutationResult,
    PublicationPreview,
    PublishResult,
)
from lineageguard_api.errors import IntegrationUnavailableError


class NarrativeEdits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str | None = None
    rollout_steps: list[str] | None = None
    validation_steps: list[str] | None = None
    rollback_conditions: list[str] | None = None
    recommended_reviewers: list[str] | None = None
    unknowns: list[str] | None = None


class MutationTools(Protocol):
    simulation: bool

    async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]: ...


class McpDiscoveryTools(Protocol):
    simulation: bool

    async def refresh_tools(self) -> set[str]: ...

    def has_tool(self, name: str) -> bool: ...


def build_mutation_plan(assessment: Assessment, publication_date: date) -> MutationPlan:
    content = _render_document(assessment)
    return MutationPlan(
        items=[
            MutationItem(
                tool="save_document",
                description="Save the approved assessment",
                arguments={
                    "document_type": "Analysis",
                    "title": f"LineageGuard: {assessment.change.table.name} {assessment.change.kind.value}",
                    "content": content,
                    "related_assets": [assessment.target_urn],
                },
            ),
            MutationItem(
                tool="add_structured_properties",
                description="Update latest assessed risk",
                arguments={
                    "entity_urns": [assessment.target_urn],
                    "property_values": {
                        "urn:li:structuredProperty:lineageguard.latestRisk": [
                            assessment.score.risk_label
                        ],
                        "urn:li:structuredProperty:lineageguard.assessmentDate": [
                            publication_date.isoformat()
                        ],
                        "urn:li:structuredProperty:lineageguard.assessmentId": [assessment.id],
                    },
                },
            ),
        ]
    )


def create_preview(
    assessment: Assessment, edits: NarrativeEdits | Mapping[str, object], publication_date: date
) -> PublicationPreview:
    normalized_edits = (
        edits if isinstance(edits, NarrativeEdits) else NarrativeEdits.model_validate(edits)
    )
    values = normalized_edits.model_dump(exclude_none=True)
    reviewed = Assessment.model_validate({**assessment.model_dump(), **values})
    plan = build_mutation_plan(reviewed, publication_date)
    digest = _digest({"assessment": reviewed.model_dump(mode="json"), "plan": plan.model_dump(mode="json")})
    return PublicationPreview(digest=digest, plan=plan, reviewed_assessment=reviewed)


async def execute_mutation_plan(plan: MutationPlan, tools: MutationTools) -> PublishResult:
    results: list[MutationResult] = []
    for item in plan.items:
        try:
            payload = await tools.call(item.tool, item.arguments)
            if payload.get("success") is False:
                results.append(MutationResult(tool=item.tool, success=False, error=str(payload)))
                if item.tool == "save_document":
                    results.append(_skipped_property_result())
                    break
            else:
                results.append(MutationResult(tool=item.tool, success=True, response=dict(payload)))
        except Exception as exc:
            results.append(MutationResult(tool=item.tool, success=False, error=str(exc)))
            if item.tool == "save_document":
                results.append(_skipped_property_result())
                break
    succeeded = sum(result.success for result in results)
    return PublishResult(
        status="complete" if succeeded == len(results) else "failed" if succeeded == 0 else "partial",
        results=results,
        simulation=bool(getattr(tools, "simulation", False)),
    )


async def refresh_document_search(
    tools: McpDiscoveryTools,
    *,
    attempts: int = 5,
    retry_delay_seconds: float = 1,
    sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> None:
    """Refresh dynamic MCP discovery after a real document write.

    DataHub advertises ``search_documents`` only after documents exist.  A
    successful save is durable even when the following discovery cannot see the
    tool yet, so the raised error says exactly that rather than implying the
    mutation was rolled back.
    """
    if bool(getattr(tools, "simulation", False)):
        return
    if attempts < 1:
        raise ValueError("attempts must be at least one")
    for attempt in range(attempts):
        try:
            await tools.refresh_tools()
        except Exception as exc:
            raise IntegrationUnavailableError(
                "Assessment document was saved, but DataHub history discovery is unavailable: "
                f"MCP refresh failed: {exc}"
            ) from exc
        if tools.has_tool("search_documents"):
            return
        if attempt < attempts - 1:
            await sleep(retry_delay_seconds)
    raise IntegrationUnavailableError(
        "Assessment document was saved, but DataHub history discovery is unavailable: "
        f"search_documents was not advertised after {attempts} refresh attempts."
    )


def _render_document(assessment: Assessment) -> str:
    return "\n".join(
        [
            f"# LineageGuard Assessment {assessment.id}",
            "",
            f"**Target:** `{assessment.target_urn}`",
            f"**Risk:** {assessment.score.risk_label.title()} ({assessment.score.risk_score}/100)",
            f"**Confidence:** {assessment.score.confidence_label.title()} ({assessment.score.confidence_score}/100)",
            "",
            assessment.summary,
            "",
            "## Rollout plan",
            *(f"- {step}" for step in assessment.rollout_steps),
            "",
            "## Validation",
            *(f"- {step}" for step in assessment.validation_steps),
            "",
            "## Rollback conditions",
            *(f"- {condition}" for condition in assessment.rollback_conditions),
            "",
            "## Affected assets",
            *(f"- `{asset.urn}`" for asset in assessment.evidence.affected_assets),
        ]
    )


def _digest(value: dict[str, Any]) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _skipped_property_result() -> MutationResult:
    return MutationResult(
        tool="add_structured_properties",
        success=False,
        skipped=True,
        error="Skipped because document publication failed.",
    )
