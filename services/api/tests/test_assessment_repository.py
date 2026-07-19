import asyncio
from datetime import date
from pathlib import Path

import pytest

from lineageguard_api.assessment_repository import InMemoryAssessmentRepository
from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.publication import create_preview
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.report_generator import DeterministicReportGenerator
from lineageguard_api.errors import StalePublicationPreviewError


def test_consume_preview_returns_it_once_and_removes_it() -> None:
    assessment = asyncio.run(
        AnalysisOrchestrator(
            FixtureDataHubGateway(Path("tests/fixtures/northstar_context.json")), DeterministicReportGenerator()
        ).analyze("ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;", None)
    ).assessment
    assert assessment is not None
    repository = InMemoryAssessmentRepository()
    repository.save(assessment)
    preview = create_preview(assessment, {}, date(2026, 7, 18))
    repository.save_preview(assessment.id, preview)

    assert repository.consume_preview(assessment.id, preview.digest).digest == preview.digest
    with pytest.raises(StalePublicationPreviewError):
        repository.consume_preview(assessment.id, preview.digest)


def test_mismatched_digest_preserves_the_current_preview_for_a_matching_consumer() -> None:
    assessment = asyncio.run(
        AnalysisOrchestrator(
            FixtureDataHubGateway(Path("tests/fixtures/northstar_context.json")), DeterministicReportGenerator()
        ).analyze("ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;", None)
    ).assessment
    assert assessment is not None
    repository = InMemoryAssessmentRepository()
    repository.save(assessment)
    preview = create_preview(assessment, {}, date(2026, 7, 18))
    repository.save_preview(assessment.id, preview)

    with pytest.raises(StalePublicationPreviewError):
        repository.consume_preview(assessment.id, "wrong-digest")
    assert repository.consume_preview(assessment.id, preview.digest).digest == preview.digest
    with pytest.raises(StalePublicationPreviewError):
        repository.consume_preview(assessment.id, preview.digest)
