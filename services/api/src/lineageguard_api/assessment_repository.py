from lineageguard_api.domain import Assessment, PublicationPreview
from lineageguard_api.errors import AssessmentNotFoundError, StalePublicationPreviewError


class InMemoryAssessmentRepository:
    """Process-local reviewed drafts, with copies at every ownership boundary."""

    def __init__(self) -> None:
        self._items: dict[str, Assessment] = {}
        self._previews: dict[str, PublicationPreview] = {}

    def save(self, assessment: Assessment) -> None:
        self._items[assessment.id] = assessment.model_copy(deep=True)

    def get(self, assessment_id: str) -> Assessment:
        try:
            return self._items[assessment_id].model_copy(deep=True)
        except KeyError as exc:
            raise AssessmentNotFoundError(f"Assessment was not found: {assessment_id}") from exc

    def save_preview(self, assessment_id: str, preview: PublicationPreview) -> None:
        self.get(assessment_id)
        self._previews[assessment_id] = preview.model_copy(deep=True)

    def get_preview(self, assessment_id: str) -> PublicationPreview:
        self.get(assessment_id)
        try:
            return self._previews[assessment_id].model_copy(deep=True)
        except KeyError as exc:
            raise StalePublicationPreviewError("No current publication preview exists.") from exc

    def consume_preview(self, assessment_id: str, digest: str) -> PublicationPreview:
        """Return a matching preview exactly once before a write can begin."""
        self.get(assessment_id)
        try:
            preview = self._previews[assessment_id]
        except KeyError as exc:
            raise StalePublicationPreviewError("No current publication preview exists.") from exc
        if preview.digest != digest:
            raise StalePublicationPreviewError(
                "Publication preview is missing, stale, or does not match."
            )
        return self._previews.pop(assessment_id).model_copy(deep=True)
