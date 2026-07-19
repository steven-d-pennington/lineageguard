"""Adapter from DataHub MCP tool payloads to the stable gateway contract.

The small decoding helpers deliberately keep MCP response-shape knowledge out of
the domain and orchestration layers.  Recorded fixtures cover the v0.6.0 shapes
used by LineageGuard; alternate key spellings here only make the boundary robust
to structured-content wrapping, never synthesize missing evidence.
"""

from collections.abc import Mapping
from typing import Any

from lineageguard_api.domain import (
    AssessmentHistoryItem,
    AssetCandidate,
    AssetRef,
    ChangeKind,
    EvidenceBundle,
    FieldTypeEvidence,
    MigrationChange,
    TableRef,
)
from lineageguard_api.errors import IntegrationUnavailableError
from lineageguard_api.gateway_canonicalizer import (
    canonicalize_affected_assets,
    sort_asset_candidates,
)


class McpDataHubGateway:
    """Read DataHub context exclusively through an already-discovered MCP client."""

    def __init__(self, tools: Any) -> None:
        self.tools = tools

    async def search_assets(self, table: TableRef) -> list[AssetCandidate]:
        payload = await self._call(
            "search",
            {
                "query": f"/q {table.name}",
                "filter": "platform = postgres AND entity_type = dataset",
            },
        )
        search_items = _search_items(payload)
        dataset_urns = sorted(
            _required_text(item, "urn", "search result")
            for item in search_items
            if _required_text(item, "urn", "search result").startswith("urn:li:dataset:")
        )
        details = _entities_by_urn(
            await self._call("get_entities", {"urns": dataset_urns})
        ) if dataset_urns else {}
        candidates = [
            candidate
            for item in search_items
            if (urn := _required_text(item, "urn", "search result")).startswith("urn:li:dataset:")
            if _candidate_matches_table(
                candidate := _candidate_from_search_result(item, _require_entity(details, urn)), table
            )
        ]
        exact_match = (
            table.database is not None and table.schema_name is not None and len(candidates) == 1
        )
        return sort_asset_candidates(
            [candidate.model_copy(update={"exact_match": exact_match}) for candidate in candidates]
        )

    async def collect_evidence(self, urn: str, change: MigrationChange) -> EvidenceBundle:
        lineage_arguments: dict[str, object] = {"urn": urn, "upstream": False, "max_hops": 3}
        lineage = await self._call("get_lineage", lineage_arguments)
        raw_descendants = _lineage_items(lineage)
        field_descendants: list[Mapping[str, object]] = []
        if change.kind is not ChangeKind.ADD_COLUMN:
            field_lineage = await self._call(
                "get_lineage", {**lineage_arguments, "column": change.column}
            )
            field_descendants = _lineage_items(field_lineage)
        entity_urns = sorted({_required_text(item, "urn", "lineage entity") for item in raw_descendants})
        entities = await self._call("get_entities", {"urns": [urn, *entity_urns]})
        details = _entities_by_urn(entities)
        target = _require_entity(details, urn)

        history: Mapping[str, object] = {"documents": []}
        if self.tools.has_tool("search_documents"):
            history = await self._call(
                "search_documents",
                {"query": f"LineageGuard {_database_qualified_identity(target)}"},
            )

        if change.kind is ChangeKind.CHANGE_TYPE:
            field_payload: Mapping[str, object] | None = await self._call(
                "list_schema_fields", {"urn": urn, "keywords": [change.column]}
            )
        elif change.kind in {ChangeKind.RENAME_COLUMN, ChangeKind.DROP_COLUMN}:
            field_payload = _optional_schema_field_payload(target)
        else:
            field_payload = None

        assets = canonicalize_affected_assets(
            _asset_ref_from_mcp(
                _without_field_lineage(item),
                _require_entity(details, _required_text(item, "urn", "lineage entity")),
            )
            for item in raw_descendants
        )
        affected_urns = {asset.urn for asset in assets}
        assets = _merge_field_lineage(
            assets,
            canonicalize_affected_assets(
                _asset_ref_from_mcp(
                    item,
                    _require_entity(details, _required_text(item, "urn", "lineage entity")),
                )
                for item in field_descendants
                if _required_text(item, "urn", "lineage entity") in affected_urns
            ),
        )
        target_field_type = _target_field_type(field_payload, change, urn)
        prior_assessment_urns = _related_document_urns(history, urn, target)
        owned = sum(bool(asset.owner_names) for asset in assets)
        quality = sum(bool(asset.quality_checks) for asset in assets)
        field_lineage_available = any(
            asset.matched_field is not None
            and asset.matched_field.casefold() == change.column.casefold()
            for asset in assets
        )
        target_name = _entity_name(target)
        return EvidenceBundle(
            target_urn=urn,
            target_name=target_name,
            target_field_type=target_field_type,
            affected_assets=assets,
            downstream_count=len(assets),
            dashboard_count=sum(asset.entity_type == "dashboard" for asset in assets),
            ml_asset_count=sum(asset.entity_type == "mlModel" for asset in assets),
            critical_count=sum(asset.critical for asset in assets),
            owner_coverage=owned / len(assets) if assets else 0.0,
            quality_coverage=quality / len(assets) if assets else 0.0,
            field_lineage_available=field_lineage_available,
            prior_warning_count=len(prior_assessment_urns),
            prior_assessment_urns=prior_assessment_urns,
            unknowns=_unknowns(
                target_name=target_name,
                column=change.column,
                assets=assets,
                field_lineage_available=field_lineage_available,
            ),
        )

    async def assessment_history(self, asset_urn: str) -> list[AssessmentHistoryItem]:
        """Return live document records only; an MCP failure is never simulated."""
        if not self.tools.has_tool("search_documents"):
            return []
        details = _entities_by_urn(await self._call("get_entities", {"urns": [asset_urn]}))
        target = _require_entity(details, asset_urn)
        payload = await self._call(
            "search_documents",
            {"query": f"LineageGuard {_database_qualified_identity(target)}"},
        )
        return _assessment_history_items(payload, asset_urn, target)

    async def _call(self, name: str, arguments: dict[str, object]) -> Mapping[str, object]:
        try:
            payload = await self.tools.call(name, arguments)
        except IntegrationUnavailableError:
            raise
        except Exception as exc:
            raise IntegrationUnavailableError(f"DataHub MCP {name} read failed: {exc}") from exc
        if not isinstance(payload, Mapping):
            raise IntegrationUnavailableError(f"DataHub MCP {name} returned a non-object payload.")
        return payload


def _search_items(payload: Mapping[str, object]) -> list[Mapping[str, object]]:
    if "searchResults" in payload:
        return _search_result_entities(payload["searchResults"], "search")
    return _required_object_list(payload, "search", "entities", "results")


def _lineage_items(payload: Mapping[str, object]) -> list[Mapping[str, object]]:
    if "downstreams" in payload:
        downstreams = payload["downstreams"]
        if not isinstance(downstreams, Mapping):
            raise IntegrationUnavailableError("DataHub MCP lineage container is invalid.")
        items: list[Mapping[str, object]] = []
        for result in _required_object_list(downstreams, "lineage", "searchResults"):
            entity = result.get("entity")
            if not isinstance(entity, Mapping):
                raise IntegrationUnavailableError("DataHub MCP lineage item is invalid.")
            item = dict(entity)
            if "degree" in result:
                item["hop"] = result["degree"]
            for key in (
                "ownerNames",
                "owner_names",
                "qualityChecks",
                "quality_checks",
                "critical",
                "lineageColumns",
            ):
                if key in result:
                    item[key] = result[key]
            items.append(item)
        return items
    return _required_object_list(payload, "lineage", "lineage", "entities", "results")


def _optional_object_list(payload: Mapping[str, object], *keys: str) -> list[Mapping[str, object]]:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, Mapping)]
        if isinstance(value, Mapping):
            return [item for item in value.values() if isinstance(item, Mapping)]
    return []


def _required_object_list(
    payload: Mapping[str, object], container_name: str, *keys: str
) -> list[Mapping[str, object]]:
    for key in keys:
        if key not in payload:
            continue
        value = payload[key]
        if isinstance(value, list):
            if all(isinstance(item, Mapping) for item in value):
                return list(value)
        elif isinstance(value, Mapping):
            if all(isinstance(item, Mapping) for item in value.values()):
                return list(value.values())
        raise IntegrationUnavailableError(f"DataHub MCP {container_name} container is invalid.")
    raise IntegrationUnavailableError(f"DataHub MCP {container_name} container is missing.")


def _search_result_entities(value: object, container_name: str) -> list[Mapping[str, object]]:
    if not isinstance(value, list):
        raise IntegrationUnavailableError(f"DataHub MCP {container_name} container is invalid.")
    entities: list[Mapping[str, object]] = []
    for result in value:
        if not isinstance(result, Mapping) or not isinstance(entity := result.get("entity"), Mapping):
            raise IntegrationUnavailableError(f"DataHub MCP {container_name} item is invalid.")
        entities.append(entity)
    return entities


def _candidate_from_search_result(
    item: Mapping[str, object], entity: Mapping[str, object]
) -> AssetCandidate:
    urn = _required_text(item, "urn", "search result")
    platform = _entity_platform_name(entity) or _platform_from_urn(urn)
    qualified_name = _database_qualified_entity_name(entity)
    if qualified_name is None or platform is None:
        raise IntegrationUnavailableError("DataHub MCP search candidate identity is incomplete.")
    summary_platform = _entity_platform_name(item)
    if summary_platform is not None and summary_platform.casefold() != platform.casefold():
        raise IntegrationUnavailableError(
            f"Conflicting search candidate platform identity for fetched entity {urn}."
        )
    qualified_parts = qualified_name.split(".")
    name = qualified_parts[-1]
    database = qualified_parts[0]
    for summary_name in _search_summary_names(item):
        if not _equivalent_candidate_names(summary_name, qualified_name):
            raise IntegrationUnavailableError(
                f"Conflicting search candidate identity for fetched entity {urn}: name differs."
            )
    return AssetCandidate(
        urn=urn,
        name=name,
        platform=platform,
        database=database,
        qualified_name=qualified_name,
        exact_match=False,
    )


def _entity_platform_name(item: Mapping[str, object]) -> str | None:
    platform = item.get("platform")
    if isinstance(platform, Mapping):
        return _text(platform, "name")
    return _text(item, "platform")


def _database_qualified_entity_name(entity: Mapping[str, object]) -> str | None:
    schema_metadata = entity.get("schemaMetadata")
    candidates = (
        _text(schema_metadata, "name") if isinstance(schema_metadata, Mapping) else None,
        _text(entity, "qualifiedName", "qualified_name"),
        _text(entity, "name"),
    )
    for candidate in candidates:
        if candidate is not None and len(candidate.split(".")) >= 3:
            return candidate
    return None


def _search_summary_names(item: Mapping[str, object]) -> list[str]:
    properties = item.get("properties")
    names = [
        _text(item, "name"),
        _text(item, "qualifiedName", "qualified_name"),
        _text(properties, "name", "qualifiedName", "qualified_name")
        if isinstance(properties, Mapping)
        else None,
    ]
    return [name for name in names if name is not None]


def _equivalent_candidate_names(summary_name: str, qualified_name: str) -> bool:
    if summary_name.casefold() == qualified_name.casefold():
        return True
    return "." not in summary_name and summary_name.casefold() == qualified_name.rsplit(".", 1)[-1].casefold()


def _candidate_matches_table(candidate: AssetCandidate, table: TableRef) -> bool:
    parts = candidate.qualified_name.split(".")
    schema = parts[-2] if len(parts) >= 3 else None
    return (
        candidate.name.casefold() == table.name.casefold()
        and (table.database is None or candidate.database.casefold() == table.database.casefold())
        and (table.schema_name is None or schema is not None and schema.casefold() == table.schema_name.casefold())
    )


def _entities_by_urn(payload: Mapping[str, object]) -> dict[str, Mapping[str, object]]:
    entities: dict[str, Mapping[str, object]] = {}
    for entity in _required_object_list(payload, "get_entities", "entities", "results", "result", "data"):
        urn = _text(entity, "urn")
        if urn:
            entities[urn] = entity
    return entities


def _require_entity(
    entities: Mapping[str, Mapping[str, object]], urn: str
) -> Mapping[str, object]:
    entity = entities.get(urn)
    if entity is None:
        raise IntegrationUnavailableError(f"DataHub MCP get_entities omitted required entity {urn}.")
    return entity


def _asset_ref_from_mcp(raw: Mapping[str, object], entity: Mapping[str, object]) -> AssetRef:
    urn = _required_text(raw, "urn", "lineage entity")
    name = _entity_name(entity)
    raw_name = _summary_entity_name(raw)
    if raw_name is not None and not _equivalent_entity_names(raw_name, name):
        raise IntegrationUnavailableError(
            f"Conflicting lineage identity for fetched entity {urn}: name differs."
        )
    entity_type = _normalize_entity_type(
        _text(entity, "entityType", "entity_type", "type") or _entity_type_from_urn(urn)
    )
    raw_entity_type = _text(raw, "entityType", "entity_type", "type")
    if raw_entity_type is not None and not _equivalent_entity_types(raw_entity_type, entity_type):
        raise IntegrationUnavailableError(
            f"Conflicting lineage identity for fetched entity {urn}: type differs."
        )
    hop = _integer(raw.get("hop", raw.get("hops", 0)), "lineage hop")
    return AssetRef(
        urn=urn,
        name=name,
        entity_type=entity_type,
        hop=hop,
        owner_names=_owner_names(raw) or _owner_names(entity),
        quality_checks=_text_list(raw, "qualityChecks", "quality_checks")
        or _text_list(entity, "qualityChecks", "quality_checks"),
        critical=_boolean(raw.get("critical", entity.get("critical", False)))
        or _has_critical_tag(raw)
        or _has_critical_tag(entity),
        matched_field=_text(raw, "matchedField", "matched_field") or _matched_lineage_field(raw),
    )


def _summary_entity_name(item: Mapping[str, object]) -> str | None:
    properties = item.get("properties")
    return _text(item, "name", "qualifiedName", "qualified_name") or (
        _text(properties, "name") if isinstance(properties, Mapping) else None
    )


def _equivalent_entity_names(left: str, right: str) -> bool:
    if left.casefold() == right.casefold():
        return True
    left_parts = left.split(".")
    right_parts = right.split(".")
    return (
        len(left_parts) > 1 and left_parts[-1].casefold() == right.casefold()
    ) or (
        len(right_parts) > 1 and right_parts[-1].casefold() == left.casefold()
    )


def _equivalent_entity_types(left: str, right: str) -> bool:
    return left.casefold().replace("_", "") == right.casefold().replace("_", "")


def _without_field_lineage(item: Mapping[str, object]) -> Mapping[str, object]:
    """Keep unfiltered lineage strictly about asset reachability and impact."""
    return {
        key: value
        for key, value in item.items()
        if key not in {"lineageColumns", "matchedField", "matched_field"}
    }


def _merge_field_lineage(
    assets: list[AssetRef], field_assets: list[AssetRef]
) -> list[AssetRef]:
    """Attach column provenance without permitting it to add blast-radius assets."""
    field_by_urn = {asset.urn: asset for asset in field_assets}
    merged: list[AssetRef] = []
    for asset in assets:
        field_asset = field_by_urn.get(asset.urn)
        if field_asset is None:
            merged.append(asset)
            continue
        if (
            asset.name.casefold() != field_asset.name.casefold()
            or asset.entity_type != field_asset.entity_type
        ):
            raise IntegrationUnavailableError(
                f"Conflicting identity for affected asset {asset.urn}: field lineage differs."
            )
        if field_asset.matched_field is None:
            merged.append(asset)
            continue
        merged.append(asset.model_copy(update={"matched_field": field_asset.matched_field}))
    return merged


def _normalize_entity_type(entity_type: str) -> str:
    normalized = entity_type.casefold()
    if normalized in {"dataset", "dashboard"}:
        return normalized
    if normalized in {"mlmodel", "ml_model"}:
        return "mlModel"
    return entity_type


def _target_field_type(
    payload: Mapping[str, object] | None, change: MigrationChange, urn: str
) -> FieldTypeEvidence | None:
    if change.kind is ChangeKind.ADD_COLUMN or payload is None:
        return None
    fields = _required_object_list(payload, "schema fields", "fields", "schemaFields", "results")
    if not fields:
        return None
    requested = [
        field
        for field in fields
        if (_text(field, "name", "fieldName", "fieldPath") or "").casefold()
        == change.column.casefold()
    ]
    if not requested:
        raise IntegrationUnavailableError("DataHub MCP target field type contradicted the requested field.")
    evidence: list[tuple[str, str, str]] = []
    for field in requested:
        field_name = _text(field, "name", "fieldName", "fieldPath")
        data_type = _text(field, "type", "dataType", "data_type", "nativeDataType")
        supplied_source = _text(field, "sourceUrn", "source_urn") or urn
        if field_name is None or data_type is None or supplied_source != urn:
            raise IntegrationUnavailableError("DataHub MCP target field type evidence is contradictory.")
        evidence.append((field_name, data_type, supplied_source))
    identities = {(name.casefold(), data_type.casefold(), source) for name, data_type, source in evidence}
    if len(identities) != 1:
        raise IntegrationUnavailableError("DataHub MCP target field type evidence is contradictory.")
    return FieldTypeEvidence(
        field_name=change.column,
        data_type=min((data_type for _name, data_type, _source in evidence), key=str.casefold),
        source_urn=urn,
    )


def _optional_schema_field_payload(entity: Mapping[str, object]) -> Mapping[str, object] | None:
    supplied = False
    fields: list[Mapping[str, object]] = []
    for key in ("fields", "schemaFields"):
        if key not in entity:
            continue
        supplied = True
        value = entity[key]
        if isinstance(value, list) and all(isinstance(item, Mapping) for item in value):
            fields.extend(value)
            continue
        if isinstance(value, Mapping) and all(isinstance(item, Mapping) for item in value.values()):
            fields.extend(value.values())
            continue
        raise IntegrationUnavailableError("DataHub MCP optional schema fields container is invalid.")
    if not supplied or not fields:
        return None
    return {"fields": fields}


def _related_document_urns(
    payload: Mapping[str, object], target_urn: str, target: Mapping[str, object]
) -> list[str]:
    related_urns: set[str] = set()
    target_related_documents = target.get("relatedDocuments")
    related_to_target = {
        urn
        for document in (
            _optional_object_list(target_related_documents, "documents")
            if isinstance(target_related_documents, Mapping)
            else []
        )
        if (urn := _text(document, "urn", "documentUrn", "document_urn")) is not None
    }
    if "searchResults" in payload:
        documents = _search_result_entities(payload["searchResults"], "search_documents")
    else:
        documents = _required_object_list(payload, "search_documents", "documents", "results", "entities")
    for document in documents:
        related = _text_list(
            document,
            "assetUrns",
            "asset_urns",
            "relatedUrns",
            "related_urns",
            "relatedAssets",
            "related_assets",
        )
        urn = _text(document, "urn", "documentUrn", "document_urn")
        if target_urn not in related and (urn is None or urn not in related_to_target):
            continue
        if urn is None:
            raise IntegrationUnavailableError("Related prior assessment evidence is missing a document URN.")
        related_urns.add(urn)
    return sorted(related_urns)


def _assessment_history_items(
    payload: Mapping[str, object], target_urn: str, target: Mapping[str, object]
) -> list[AssessmentHistoryItem]:
    """Decode the Core 1.6 / MCP 0.6 document-search shape deterministically."""
    if "searchResults" not in payload:
        raise IntegrationUnavailableError("DataHub MCP search_documents container is missing.")
    related_document_urns = _target_related_document_urns(target)
    records: dict[str, AssessmentHistoryItem] = {}
    for document in _search_result_entities(payload["searchResults"], "search_documents"):
        urn = _text(document, "urn", "documentUrn", "document_urn")
        related_assets = _related_asset_urns(document)
        if target_urn not in related_assets and (urn is None or urn not in related_document_urns):
            continue
        if urn is None:
            raise IntegrationUnavailableError("Related assessment history is missing a document URN.")
        info = document.get("info")
        title = _text(document, "title", "name") or (
            _text(info, "title") if isinstance(info, Mapping) else None
        )
        if title is None:
            raise IntegrationUnavailableError("Related assessment history is missing a document title.")
        last_modified = info.get("lastModified") if isinstance(info, Mapping) else None
        modified_at = last_modified.get("time") if isinstance(last_modified, Mapping) else None
        if modified_at is not None and not isinstance(modified_at, (str, int, float)):
            raise IntegrationUnavailableError("Related assessment history has an invalid modified time.")
        record = AssessmentHistoryItem(
            urn=urn,
            title=title,
            modified_at=str(modified_at) if modified_at is not None else None,
        )
        previous = records.get(urn)
        if previous is not None and previous != record:
            raise IntegrationUnavailableError("Related assessment history has conflicting document records.")
        records[urn] = record
    return [records[urn] for urn in sorted(records)]


def _target_related_document_urns(target: Mapping[str, object]) -> set[str]:
    related = target.get("relatedDocuments")
    documents = _optional_object_list(related, "documents") if isinstance(related, Mapping) else []
    return {
        urn
        for document in documents
        if (urn := _text(document, "urn", "documentUrn", "document_urn")) is not None
    }


def _related_asset_urns(document: Mapping[str, object]) -> set[str]:
    urns = set(
        _text_list(
            document,
            "assetUrns",
            "asset_urns",
            "relatedUrns",
            "related_urns",
            "relatedAssets",
            "related_assets",
        )
    )
    for key in ("relatedAssets", "related_assets"):
        values = document.get(key)
        if isinstance(values, list):
            urns.update(
                urn
                for value in values
                if isinstance(value, Mapping)
                if (
                    urn := _text(value, "urn", "entityUrn", "assetUrn")
                    or (
                        _text(value["entity"], "urn", "entityUrn", "assetUrn")
                        if isinstance(value.get("entity"), Mapping)
                        else None
                    )
                )
                is not None
            )
    return urns


def _unknowns(
    *, target_name: str, column: str, assets: list[AssetRef], field_lineage_available: bool
) -> list[str]:
    asset_count = len(assets)
    owned = sum(bool(asset.owner_names) for asset in assets)
    quality = sum(bool(asset.quality_checks) for asset in assets)
    unknowns: list[str] = []
    if asset_count == 0:
        unknowns.append("No downstream lineage was returned.")
    if not field_lineage_available:
        unknowns.append(f"Field-level lineage is unavailable for {target_name}.{column}.")
    if asset_count == 0:
        return unknowns + [
            "Ownership metadata coverage is unavailable because no downstream assets were returned.",
            "Quality metadata coverage is unavailable because no downstream assets were returned.",
        ]
    if owned != asset_count:
        unknowns.append(
            f"Ownership metadata is incomplete for {asset_count - owned} of {asset_count} affected assets."
        )
    if quality != asset_count:
        unknowns.append(
            f"Quality metadata is incomplete for {asset_count - quality} of {asset_count} affected assets."
        )
    return unknowns


def _text(item: Mapping[str, object], *keys: str) -> str | None:
    for key in keys:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _required_text(item: Mapping[str, object], key: str, label: str) -> str:
    value = _text(item, key)
    if value is None:
        raise IntegrationUnavailableError(f"DataHub MCP {label} is missing {key}.")
    return value


def _text_list(item: Mapping[str, object], *keys: str) -> list[str]:
    for key in keys:
        values = item.get(key)
        if isinstance(values, list):
            return sorted({value.strip() for value in values if isinstance(value, str) and value.strip()})
    return []


def _integer(value: object, label: str) -> int:
    if isinstance(value, int) and value >= 0:
        return value
    raise IntegrationUnavailableError(f"DataHub MCP {label} is invalid.")


def _boolean(value: object) -> bool:
    return value if isinstance(value, bool) else False


def _entity_name(entity: Mapping[str, object]) -> str:
    schema_metadata = entity.get("schemaMetadata")
    properties = entity.get("properties")
    name = (
        _text(schema_metadata, "name") if isinstance(schema_metadata, Mapping) else None
    ) or _text(entity, "name", "qualifiedName", "qualified_name") or (
        _text(properties, "name") if isinstance(properties, Mapping) else None
    ) or _stable_identifier_from_urn(_text(entity, "urn"))
    if name is None:
        raise IntegrationUnavailableError("DataHub MCP entity is missing a stable name.")
    return name


def _stable_identifier_from_urn(urn: str | None) -> str | None:
    if urn is None:
        return None
    parts = urn.split(":", 3)
    if len(parts) != 4 or parts[0] != "urn" or parts[1] != "li" or not parts[2].strip():
        return None
    identifier = parts[3].strip()
    if identifier.startswith("("):
        if not identifier.endswith(")"):
            return None
        identifier = identifier[1:-1].strip()
    return identifier or None


def _database_qualified_identity(entity: Mapping[str, object]) -> str:
    schema_metadata = entity.get("schemaMetadata")
    candidates = (
        _text(schema_metadata, "name") if isinstance(schema_metadata, Mapping) else None,
        _text(entity, "qualifiedName", "qualified_name"),
        _text(entity, "name"),
    )
    for candidate in candidates:
        if candidate is not None and len(candidate.split(".")) >= 3:
            return candidate
    raise IntegrationUnavailableError(
        "DataHub MCP target is missing a database-qualified identity for history search."
    )


def _entity_type_from_urn(urn: str) -> str:
    parts = urn.split(":")
    return parts[2] if len(parts) > 2 else "dataset"


def _platform_from_urn(urn: str | None) -> str | None:
    if urn is None:
        return None
    marker = "dataPlatform:"
    if marker not in urn:
        return None
    return urn.split(marker, 1)[1].split(",", 1)[0].rstrip(")") or None


def _owner_names(item: Mapping[str, object]) -> list[str]:
    direct = _text_list(item, "ownerNames", "owner_names")
    if direct:
        return direct
    ownership = item.get("ownership")
    if not isinstance(ownership, Mapping):
        return []
    owners = ownership.get("owners")
    if not isinstance(owners, list):
        return []
    names = [_owner_name(entry) for entry in owners if isinstance(entry, Mapping)]
    return sorted({name for name in names if name is not None})


def _owner_name(entry: Mapping[str, object]) -> str | None:
    owner = entry.get("owner")
    if isinstance(owner, str) and owner.strip():
        return owner.strip()
    if not isinstance(owner, Mapping):
        return None
    properties = owner.get("properties")
    return (
        _text(properties, "displayName", "name") if isinstance(properties, Mapping) else None
    ) or _text(owner, "displayName", "name", "urn")


def _has_critical_tag(item: Mapping[str, object]) -> bool:
    tags = item.get("tags")
    if not isinstance(tags, Mapping) or not isinstance(tag_entries := tags.get("tags"), list):
        return False
    return any(
        isinstance(entry, Mapping)
        and isinstance(tag := entry.get("tag"), Mapping)
        and _text(tag, "urn") == "urn:li:tag:Critical"
        for entry in tag_entries
    )


def _matched_lineage_field(item: Mapping[str, object]) -> str | None:
    values = item.get("lineageColumns")
    if not isinstance(values, list):
        return None
    fields = sorted({value.strip() for value in values if isinstance(value, str) and value.strip()})
    if len(fields) == 1:
        return fields[0]
    if len(fields) > 1:
        raise IntegrationUnavailableError("DataHub MCP lineage field evidence is contradictory.")
    return None
