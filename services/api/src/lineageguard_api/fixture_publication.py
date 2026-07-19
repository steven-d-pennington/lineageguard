from collections.abc import Mapping
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from lineageguard_api.domain import AssessmentHistoryItem


class FixturePublicationTools:
    """Explicitly local write simulator used only in fixture gateway mode."""

    simulation = True

    def __init__(self) -> None:
        self.documents: dict[str, dict[str, Any]] = {}
        self.properties: dict[str, dict[str, list[str]]] = {}

    async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        if name == "save_document":
            return self._save_document(arguments)
        if name == "add_structured_properties":
            return self._add_properties(arguments)
        raise ValueError(f"Fixture publication does not support {name}.")

    async def assessment_history(self, asset_urn: str) -> list[AssessmentHistoryItem]:
        records = [
            AssessmentHistoryItem(
                urn=urn,
                title=str(document["title"]),
                modified_at=str(document["modified_at"]),
            )
            for urn, document in self.documents.items()
            if asset_urn in document["related_assets"]
        ]
        return sorted(records, key=lambda record: record.urn)

    def _save_document(self, arguments: Mapping[str, object]) -> dict[str, object]:
        required = ("document_type", "title", "content", "related_assets")
        if any(key not in arguments for key in required):
            return {"success": False, "simulation": True, "error": "invalid document payload"}
        urn = f"urn:li:document:fixture-{uuid4()}"
        self.documents[urn] = {
            "title": arguments["title"],
            "content": arguments["content"],
            "related_assets": deepcopy(arguments["related_assets"]),
            "modified_at": datetime.now(timezone.utc).isoformat(),
        }
        return {"success": True, "simulation": True, "urn": urn}

    def _add_properties(self, arguments: Mapping[str, object]) -> dict[str, object]:
        entity_urns = arguments.get("entity_urns")
        property_values = arguments.get("property_values")
        if not isinstance(entity_urns, list) or not isinstance(property_values, Mapping):
            return {"success": False, "simulation": True, "error": "invalid property payload"}
        for urn in entity_urns:
            if not isinstance(urn, str):
                return {"success": False, "simulation": True, "error": "invalid entity URN"}
            self.properties[urn] = deepcopy(dict(property_values))
        return {"success": True, "simulation": True}
