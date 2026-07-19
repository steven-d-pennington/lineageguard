import json
from collections import defaultdict
from pathlib import Path

import pytest

from lineageguard_api.domain import (
    ChangeKind,
    FieldTypeEvidence,
    MigrationChange,
    TableRef,
    TypeChangeClassification,
)
from lineageguard_api.errors import IntegrationUnavailableError
from lineageguard_api.mcp_gateway import McpDataHubGateway, _asset_ref_from_mcp, _entity_name
from lineageguard_api.scoring import score


FIXTURES = Path(__file__).parent / "fixtures" / "mcp"
TARGET_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"
ACCEPTANCE_TARGET_URN = (
    "urn:li:dataset:(urn:li:dataPlatform:postgres,"
    "northstar.analytics.lineageguard_acceptance_target,PROD)"
)


class RecordingTools:
    def __init__(
        self, responses: dict[str, dict | list[dict]], available_tools: set[str] | None = None
    ) -> None:
        self.responses = {
            name: response if isinstance(response, list) else [response]
            for name, response in responses.items()
        }
        self._repeatable_responses = {
            name for name, response in responses.items() if not isinstance(response, list)
        }
        self.available_tools = available_tools or set(self.responses)
        self.calls: list[tuple[str, dict]] = []
        self._response_indexes: defaultdict[str, int] = defaultdict(int)

    def has_tool(self, name: str) -> bool:
        return name in self.available_tools

    async def call(self, name: str, arguments: dict) -> dict:
        self.calls.append((name, arguments))
        index = self._response_indexes[name]
        responses = self.responses[name]
        if index >= len(responses):
            if name not in self._repeatable_responses:
                raise AssertionError(f"No recorded {name} response remains for call {index + 1}.")
            index = len(responses) - 1
        self._response_indexes[name] += 1
        response = responses[index]
        structured_content = response.get("structuredContent")
        return structured_content if isinstance(structured_content, dict) else response


def payload(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def change_type_orders() -> MigrationChange:
    return MigrationChange(
        kind=ChangeKind.CHANGE_TYPE,
        table=TableRef(database="northstar", schema="commerce", name="orders"),
        column="order_total",
        new_type="numeric(8,2)",
        source_sql="ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2)",
    )


def recorded_payloads(*, lineage: str, fields: str = "orders_fields.json") -> dict[str, dict]:
    return {
        "search": payload("search_orders.json"),
        "get_lineage": payload(lineage),
        "get_entities": payload("orders_entity.json"),
        "list_schema_fields": payload(fields),
        "search_documents": payload("orders_history.json"),
    }


@pytest.mark.asyncio
async def test_search_preserves_database_exactness_and_deterministic_order() -> None:
    gateway = McpDataHubGateway(
        RecordingTools(
            {
                "search": payload("search_orders.json"),
                "get_entities": {
                    "entities": [
                        {
                            "urn": TARGET_URN,
                            "name": "orders",
                            "platform": "postgres",
                            "schemaMetadata": {"name": "northstar.commerce.orders"},
                        },
                        {
                            "urn": "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.archive.orders,PROD)",
                            "name": "orders",
                            "platform": "postgres",
                            "schemaMetadata": {"name": "northstar.archive.orders"},
                        },
                    ]
                },
            }
        )
    )

    ambiguous = await gateway.search_assets(TableRef(name="orders"))
    exact = await gateway.search_assets(
        TableRef(database="northstar", schema="commerce", name="orders")
    )

    assert [candidate.qualified_name for candidate in ambiguous] == [
        "northstar.archive.orders",
        "northstar.commerce.orders",
    ]
    assert all(candidate.exact_match is False for candidate in ambiguous)
    assert len(exact) == 1
    assert exact[0].urn == TARGET_URN
    assert exact[0].database == "northstar"
    assert exact[0].qualified_name == "northstar.commerce.orders"
    assert exact[0].exact_match is True
    assert gateway.tools.calls == [
        ("search", {"query": "/q orders", "filter": "platform = postgres AND entity_type = dataset"}),
        ("get_entities", {"urns": ["urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.archive.orders,PROD)", TARGET_URN]}),
        ("search", {"query": "/q orders", "filter": "platform = postgres AND entity_type = dataset"}),
        ("get_entities", {"urns": ["urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.archive.orders,PROD)", TARGET_URN]}),
    ]


@pytest.mark.asyncio
async def test_search_decodes_urn_only_core_v160_acceptance_target_from_fetched_entity() -> None:
    gateway = McpDataHubGateway(
        RecordingTools(
            {
                "search": {"searchResults": [{"entity": {"urn": ACCEPTANCE_TARGET_URN}}]},
                "get_entities": {
                    "entities": [
                        {
                            "urn": ACCEPTANCE_TARGET_URN,
                            "name": "northstar.analytics.lineageguard_acceptance_target",
                            "platform": {"name": "postgres"},
                        }
                    ]
                },
            }
        )
    )

    candidates = await gateway.search_assets(
        TableRef(database="northstar", schema="analytics", name="lineageguard_acceptance_target")
    )

    assert [(candidate.name, candidate.database, candidate.qualified_name) for candidate in candidates] == [
        ("lineageguard_acceptance_target", "northstar", "northstar.analytics.lineageguard_acceptance_target")
    ]
    assert candidates[0].platform == "postgres"
    assert candidates[0].exact_match is True


@pytest.mark.asyncio
async def test_search_accepts_case_insensitive_inline_platform_that_matches_fetched_entity() -> None:
    gateway = McpDataHubGateway(
        RecordingTools(
            {
                "search": {
                    "searchResults": [{"entity": {"urn": ACCEPTANCE_TARGET_URN, "platform": "POSTGRES"}}]
                },
                "get_entities": {
                    "entities": [
                        {
                            "urn": ACCEPTANCE_TARGET_URN,
                            "name": "northstar.analytics.lineageguard_acceptance_target",
                            "platform": {"name": "postgres"},
                        }
                    ]
                },
            }
        )
    )

    candidates = await gateway.search_assets(TableRef(name="lineageguard_acceptance_target"))

    assert candidates[0].platform == "postgres"


@pytest.mark.asyncio
async def test_search_rejects_inline_platform_that_contradicts_fetched_entity() -> None:
    gateway = McpDataHubGateway(
        RecordingTools(
            {
                "search": {
                    "searchResults": [{"entity": {"urn": ACCEPTANCE_TARGET_URN, "platform": "mysql"}}]
                },
                "get_entities": {
                    "entities": [
                        {
                            "urn": ACCEPTANCE_TARGET_URN,
                            "name": "northstar.analytics.lineageguard_acceptance_target",
                            "platform": {"name": "postgres"},
                        }
                    ]
                },
            }
        )
    )

    with pytest.raises(IntegrationUnavailableError, match="platform identity"):
        await gateway.search_assets(TableRef(name="lineageguard_acceptance_target"))


@pytest.mark.asyncio
async def test_search_rejects_inline_summary_that_contradicts_fetched_candidate_identity() -> None:
    gateway = McpDataHubGateway(
        RecordingTools(
            {
                "search": {
                    "searchResults": [
                        {"entity": {"urn": ACCEPTANCE_TARGET_URN, "properties": {"name": "archive_target"}}}
                    ]
                },
                "get_entities": {
                    "entities": [
                        {
                            "urn": ACCEPTANCE_TARGET_URN,
                            "name": "northstar.analytics.lineageguard_acceptance_target",
                            "platform": {"name": "postgres"},
                        }
                    ]
                },
            }
        )
    )

    with pytest.raises(IntegrationUnavailableError, match="search candidate identity"):
        await gateway.search_assets(TableRef(name="lineageguard_acceptance_target"))


@pytest.mark.asyncio
async def test_search_rejects_fetched_candidate_without_database_qualified_identity() -> None:
    gateway = McpDataHubGateway(
        RecordingTools(
            {
                "search": {"searchResults": [{"entity": {"urn": ACCEPTANCE_TARGET_URN}}]},
                "get_entities": {
                    "entities": [
                        {
                            "urn": ACCEPTANCE_TARGET_URN,
                            "name": "lineageguard_acceptance_target",
                            "platform": {"name": "postgres"},
                        }
                    ]
                },
            }
        )
    )

    with pytest.raises(IntegrationUnavailableError, match="candidate identity is incomplete"):
        await gateway.search_assets(TableRef(name="lineageguard_acceptance_target"))


@pytest.mark.asyncio
async def test_collect_evidence_canonicalizes_and_preserves_phase_one_provenance() -> None:
    change = change_type_orders()
    gateway = McpDataHubGateway(
        RecordingTools(recorded_payloads(lineage="orders_lineage_duplicate.json"))
    )
    permuted_gateway = McpDataHubGateway(
        RecordingTools(recorded_payloads(lineage="orders_lineage.json"))
    )

    evidence = await gateway.collect_evidence(TARGET_URN, change)
    permuted = await permuted_gateway.collect_evidence(TARGET_URN, change)

    assert [asset.urn for asset in evidence.affected_assets] == sorted(
        {asset.urn for asset in evidence.affected_assets}
    )
    assert evidence.affected_assets == permuted.affected_assets
    assert evidence.downstream_count == permuted.downstream_count == 3
    order_facts = next(asset for asset in evidence.affected_assets if asset.name == "order_facts")
    assert order_facts.hop == 1
    assert order_facts.critical is True
    assert order_facts.owner_names == ["Analytics Engineering", "Data Platform"]
    assert order_facts.quality_checks == ["not_null_order_total", "volume_check"]
    assert order_facts.matched_field == "order_total"
    assert evidence.dashboard_count == sum(
        asset.entity_type == "dashboard" for asset in evidence.affected_assets
    )
    assert evidence.ml_asset_count == sum(
        asset.entity_type == "mlModel" for asset in evidence.affected_assets
    )
    assert evidence.critical_count == sum(asset.critical for asset in evidence.affected_assets)
    assert evidence.owner_coverage == pytest.approx(
        sum(bool(asset.owner_names) for asset in evidence.affected_assets) / evidence.downstream_count
    )
    assert evidence.quality_coverage == pytest.approx(
        sum(bool(asset.quality_checks) for asset in evidence.affected_assets)
        / evidence.downstream_count
    )
    assert evidence.target_field_type == FieldTypeEvidence(
        field_name="order_total", data_type="numeric(12,2)", source_urn=TARGET_URN
    )
    assert evidence.prior_warning_count == len(evidence.prior_assessment_urns)
    assert evidence.prior_assessment_urns == ["urn:li:document:lineageguard-assessment-1"]
    assert ("get_lineage", {"urn": TARGET_URN, "upstream": False, "max_hops": 3, "column": "order_total"}) in gateway.tools.calls
    assert ("get_entities", {"urns": [TARGET_URN, *sorted(asset.urn for asset in evidence.affected_assets)]}) in gateway.tools.calls
    assert (
        "search_documents",
        {"query": "LineageGuard northstar.commerce.orders"},
    ) in gateway.tools.calls


@pytest.mark.asyncio
async def test_add_column_does_not_require_a_pre_migration_target_field() -> None:
    change = MigrationChange(
        kind=ChangeKind.ADD_COLUMN,
        table=TableRef(database="northstar", schema="commerce", name="orders"),
        column="delivery_note",
        new_type="text",
        nullable=True,
        source_sql="ALTER TABLE commerce.orders ADD COLUMN delivery_note text",
    )
    tools = RecordingTools(
        recorded_payloads(
            lineage="orders_lineage.json", fields="orders_fields_add_column_missing.json"
        )
    )

    evidence = await McpDataHubGateway(tools).collect_evidence(TARGET_URN, change)

    assert evidence.target_field_type is None
    assert "list_schema_fields" not in [name for name, _arguments in tools.calls]


@pytest.mark.asyncio
async def test_change_type_without_requested_field_evidence_is_unknown_not_unavailable() -> None:
    change = change_type_orders()
    tools = RecordingTools(
        recorded_payloads(
            lineage="orders_lineage.json", fields="orders_fields_missing_type.json"
        )
    )

    evidence = await McpDataHubGateway(tools).collect_evidence(TARGET_URN, change)

    assert evidence.target_field_type is None
    assert score(change, evidence).type_change_classification is TypeChangeClassification.UNKNOWN
    assert ("list_schema_fields", {"urn": TARGET_URN, "keywords": ["order_total"]}) in tools.calls


@pytest.mark.asyncio
async def test_collect_evidence_rejects_conflicting_duplicate_lineage() -> None:
    gateway = McpDataHubGateway(
        RecordingTools(recorded_payloads(lineage="orders_lineage_conflict.json"))
    )

    with pytest.raises(IntegrationUnavailableError, match="Conflicting"):
        await gateway.collect_evidence(TARGET_URN, change_type_orders())


@pytest.mark.asyncio
async def test_collect_evidence_rejects_contradictory_type_field_payload() -> None:
    gateway = McpDataHubGateway(
        RecordingTools(
            recorded_payloads(
                lineage="orders_lineage.json", fields="orders_fields_wrong_field.json"
            )
        )
    )

    with pytest.raises(IntegrationUnavailableError, match="target field type"):
        await gateway.collect_evidence(TARGET_URN, change_type_orders())


@pytest.mark.asyncio
async def test_history_is_empty_when_document_search_is_not_discovered() -> None:
    tools = RecordingTools(
        recorded_payloads(lineage="orders_lineage.json"),
        available_tools={"search", "get_lineage", "get_entities", "list_schema_fields"},
    )

    evidence = await McpDataHubGateway(tools).collect_evidence(TARGET_URN, change_type_orders())

    assert evidence.prior_assessment_urns == []
    assert "search_documents" not in [name for name, _arguments in tools.calls]


@pytest.mark.asyncio
async def test_decodes_recorded_v060_structured_response_wrappers() -> None:
    tools = RecordingTools(payload("orders_v060_wrappers.json"))

    candidates = await McpDataHubGateway(tools).search_assets(
        TableRef(database="northstar", schema="commerce", name="orders")
    )
    evidence = await McpDataHubGateway(tools).collect_evidence(TARGET_URN, change_type_orders())

    assert [candidate.urn for candidate in candidates] == [TARGET_URN]
    assert evidence.downstream_count == 3
    assert evidence.target_field_type == FieldTypeEvidence(
        field_name="order_total", data_type="numeric(12,2)", source_urn=TARGET_URN
    )
    assert evidence.prior_assessment_urns == ["urn:li:document:lineageguard-assessment-1"]


@pytest.mark.asyncio
async def test_live_core_v160_mcp_v060_payloads_preserve_real_northstar_evidence() -> None:
    live = payload("northstar_live_mcp.json")
    live["responses"]["get_lineage"] *= 2
    tools = RecordingTools(live["responses"])
    gateway = McpDataHubGateway(tools)

    candidates = await gateway.search_assets(
        TableRef(database="northstar", schema="commerce", name="orders")
    )
    evidence = await gateway.collect_evidence(TARGET_URN, change_type_orders())

    assert [candidate.qualified_name for candidate in candidates] == ["northstar.commerce.orders"]
    assert candidates[0].exact_match is True
    assert [asset.urn for asset in evidence.affected_assets] == [
        "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.analytics.order_facts,PROD)",
        "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.analytics.order_metrics,PROD)",
    ]
    assert [asset.name for asset in evidence.affected_assets] == [
        "northstar.analytics.order_facts",
        "northstar.analytics.order_metrics",
    ]
    assert evidence.affected_assets[0].owner_names == ["analytics-engineering"]
    assert evidence.affected_assets[0].critical is True
    assert all(asset.matched_field == "order_total" for asset in evidence.affected_assets)
    assert all(asset.quality_checks == [] for asset in evidence.affected_assets)
    assert evidence.quality_coverage == 0
    assert evidence.target_name == "northstar.commerce.orders"
    assert evidence.prior_assessment_urns == [
        "urn:li:document:shared-f6098f0e-ba26-408b-bb0c-2163cfddf0a8"
    ]
    expected_calls = [(call["tool"], call["arguments"]) for call in live["calls"]]
    expected_calls.insert(
        2,
        ("get_lineage", {"urn": TARGET_URN, "upstream": False, "max_hops": 3}),
    )
    assert tools.calls == expected_calls
    assert live["full_urn_history_miss"] == {
        "arguments": {"query": f"LineageGuard {TARGET_URN}"},
        "response": {
            "structuredContent": {
                "start": 0,
                "count": 10,
                "total": 0,
                "facets": [
                    {
                        "field": "_entityType",
                        "displayName": "Type",
                        "aggregations": [{"value": "DOCUMENT", "count": 0}],
                    },
                    {
                        "field": "removed",
                        "displayName": "removed",
                        "aggregations": [{"value": "true", "count": 0}],
                    },
                    {
                        "field": "entity",
                        "displayName": "Type",
                        "aggregations": [{"value": "DOCUMENT", "count": 0}],
                    },
                ],
            }
        },
    }
    assert live["responses"]["search_documents"][0]["structuredContent"]["total"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "invalid_payload"),
    [
        ("search", {"entities": "not-a-list"}),
        ("get_lineage", {"downstreams": {"searchResults": "not-a-list"}}),
        ("get_entities", {"result": "not-a-list"}),
        ("list_schema_fields", {"fields": "not-a-list"}),
        ("search_documents", {"searchResults": "not-a-list"}),
    ],
)
async def test_malformed_required_response_containers_fail_closed(
    tool: str, invalid_payload: dict
) -> None:
    responses = recorded_payloads(lineage="orders_lineage.json")
    responses[tool] = invalid_payload
    gateway = McpDataHubGateway(RecordingTools(responses))

    with pytest.raises(IntegrationUnavailableError, match="container"):
        if tool == "search":
            await gateway.search_assets(TableRef(name="orders"))
        else:
            await gateway.collect_evidence(TARGET_URN, change_type_orders())


@pytest.mark.asyncio
async def test_malformed_search_candidate_identity_fails_closed() -> None:
    gateway = McpDataHubGateway(
        RecordingTools({"search": {"entities": [{"urn": "urn:li:dataset:missing-identity"}]}, "get_entities": {"entities": [{"urn": "urn:li:dataset:missing-identity"}]}})
    )

    with pytest.raises(IntegrationUnavailableError, match="candidate identity"):
        await gateway.search_assets(TableRef(name="orders"))


@pytest.mark.asyncio
@pytest.mark.parametrize("reverse", [False, True])
async def test_duplicate_requested_field_type_conflicts_fail_closed_independent_of_order(
    reverse: bool,
) -> None:
    fields = [
        {"name": "order_total", "type": "numeric(12,2)", "sourceUrn": TARGET_URN},
        {"name": "ORDER_TOTAL", "type": "numeric(8,2)", "sourceUrn": TARGET_URN},
    ]
    if reverse:
        fields.reverse()
    responses = recorded_payloads(lineage="orders_lineage.json")
    responses["list_schema_fields"] = {"fields": fields}

    with pytest.raises(IntegrationUnavailableError, match="target field type"):
        await McpDataHubGateway(RecordingTools(responses)).collect_evidence(
            TARGET_URN, change_type_orders()
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [ChangeKind.RENAME_COLUMN, ChangeKind.DROP_COLUMN])
@pytest.mark.parametrize("fields", ["not-a-list", ["not-an-object"]])
async def test_rename_and_drop_reject_malformed_optional_schema_field_evidence(
    kind: ChangeKind, fields: object
) -> None:
    change = MigrationChange(
        kind=kind,
        table=TableRef(database="northstar", schema="commerce", name="orders"),
        column="order_total",
        new_column="renamed_total" if kind is ChangeKind.RENAME_COLUMN else None,
        source_sql="ALTER TABLE commerce.orders RENAME COLUMN order_total TO renamed_total",
    )
    responses = recorded_payloads(lineage="orders_lineage.json")
    responses["get_entities"] = payload("orders_entity.json")
    responses["get_entities"]["entities"][0]["fields"] = fields

    with pytest.raises(IntegrationUnavailableError, match="optional schema fields container"):
        await McpDataHubGateway(RecordingTools(responses)).collect_evidence(TARGET_URN, change)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [ChangeKind.RENAME_COLUMN, ChangeKind.DROP_COLUMN])
@pytest.mark.parametrize("field_container", [None, []])
async def test_rename_and_drop_accept_absent_or_empty_optional_schema_field_evidence(
    kind: ChangeKind, field_container: list[object] | None
) -> None:
    change = MigrationChange(
        kind=kind,
        table=TableRef(database="northstar", schema="commerce", name="orders"),
        column="order_total",
        new_column="renamed_total" if kind is ChangeKind.RENAME_COLUMN else None,
        source_sql="ALTER TABLE commerce.orders RENAME COLUMN order_total TO renamed_total",
    )
    responses = recorded_payloads(lineage="orders_lineage.json")
    responses["get_entities"] = payload("orders_entity.json")
    if field_container is not None:
        responses["get_entities"]["entities"][0]["fields"] = field_container

    evidence = await McpDataHubGateway(RecordingTools(responses)).collect_evidence(TARGET_URN, change)

    assert evidence.target_field_type is None


def hero_graph_responses() -> dict[str, dict | list[dict]]:
    dataset_urns = [
        f"urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.analytics.asset_{index},PROD)"
        for index in range(12)
    ]
    dashboard_urns = [
        "urn:li:dashboard:(looker,northstar.executive_revenue)",
        "urn:li:dashboard:(looker,northstar.customer_insights)",
    ]
    model_urn = "urn:li:mlModel:(urn:li:dataPlatform:mlflow,northstar.customer-segmentation,PROD)"
    field_only_urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.analytics.field_only,PROD)"
    unfiltered = [
        *({"urn": urn, "entityType": "dataset", "hop": 1} for urn in dataset_urns),
        *({"urn": urn, "entityType": "dashboard", "hop": 2} for urn in dashboard_urns),
        {"urn": model_urn, "entityType": "mlModel", "hop": 3},
    ]
    entities = [
        {
            "urn": TARGET_URN,
            "properties": {"name": "orders"},
            "schemaMetadata": {"name": "northstar.commerce.orders"},
        },
        *(
            {
                "urn": urn,
                "entityType": "dataset",
                "properties": {"name": f"asset_{index}"},
                "ownership": {
                    "owners": [
                        {
                            "owner": {
                                "urn": "urn:li:corpGroup:revenue-operations",
                                "properties": {"displayName": "Revenue Operations"},
                            }
                        }
                    ]
                },
            }
            for index, urn in enumerate(dataset_urns)
        ),
        *(
            {
                "urn": urn,
                "entityType": "dashboard",
                "properties": {"name": urn.rsplit(",", 1)[-1].rstrip(")")},
            }
            for urn in dashboard_urns
        ),
        {
            "urn": model_urn,
            "entityType": "mlModel",
            "properties": {"name": "customer-segmentation"},
        },
    ]
    return {
        "get_lineage": [
            {"lineage": unfiltered},
            {
                "lineage": [
                    {**unfiltered[0], "lineageColumns": ["order_total"]},
                    {"urn": field_only_urn, "entityType": "dataset", "hop": 1, "lineageColumns": ["order_total"]},
                ]
            },
        ],
        "get_entities": {"entities": entities},
        "list_schema_fields": {
            "fields": [
                {"fieldPath": "order_total", "nativeDataType": "numeric(12,2)"}
            ]
        },
    }


@pytest.mark.asyncio
async def test_collect_evidence_uses_full_graph_for_blast_radius_and_filtered_graph_for_provenance() -> None:
    tools = RecordingTools(hero_graph_responses())

    evidence = await McpDataHubGateway(tools).collect_evidence(TARGET_URN, change_type_orders())

    assert [arguments for name, arguments in tools.calls if name == "get_lineage"] == [
        {"urn": TARGET_URN, "upstream": False, "max_hops": 3},
        {"urn": TARGET_URN, "upstream": False, "max_hops": 3, "column": "order_total"},
    ]
    assert evidence.downstream_count == 15
    assert evidence.dashboard_count == 2
    assert evidence.ml_asset_count == 1
    first_asset = next(asset for asset in evidence.affected_assets if asset.name == "asset_0")
    assert first_asset.owner_names == ["Revenue Operations"]
    assert first_asset.matched_field == "order_total"
    assert all("field_only" not in asset.urn for asset in evidence.affected_assets)


@pytest.mark.asyncio
async def test_add_column_uses_only_full_graph_lineage() -> None:
    responses = hero_graph_responses()
    responses["get_lineage"] = responses["get_lineage"][0]  # type: ignore[index]
    tools = RecordingTools(responses)
    change = MigrationChange(
        kind=ChangeKind.ADD_COLUMN,
        table=TableRef(database="northstar", schema="commerce", name="orders"),
        column="delivery_note",
        new_type="text",
        nullable=True,
        source_sql="ALTER TABLE commerce.orders ADD COLUMN delivery_note text",
    )

    evidence = await McpDataHubGateway(tools).collect_evidence(TARGET_URN, change)

    assert evidence.downstream_count == 15
    assert [arguments for name, arguments in tools.calls if name == "get_lineage"] == [
        {"urn": TARGET_URN, "upstream": False, "max_hops": 3}
    ]


@pytest.mark.parametrize(
    ("urn", "expected_name"),
    [
        (
            "urn:li:dataProcessInstance:lineageguard-customer-segmentation-training",
            "lineageguard-customer-segmentation-training",
        ),
        (
            "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)",
            "urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD",
        ),
    ],
)
def test_entity_name_uses_a_stable_identifier_for_unnamed_technical_entities(
    urn: str, expected_name: str
) -> None:
    assert _entity_name({"urn": urn}) == expected_name


@pytest.mark.parametrize(
    "urn",
    ["", "not-a-datahub-urn", "urn:li:dataProcessInstance:", "urn:li:dataset:( )"],
)
def test_entity_name_rejects_unnamed_entities_with_invalid_urns(urn: str) -> None:
    with pytest.raises(IntegrationUnavailableError, match="stable name"):
        _entity_name({"urn": urn})


def test_lineage_identity_uses_authoritative_qualified_entity_name() -> None:
    urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"

    asset = _asset_ref_from_mcp(
        {"urn": urn, "name": "orders", "entityType": "DATASET", "hop": 1},
        {"urn": urn, "name": "northstar.commerce.orders", "entityType": "dataset"},
    )

    assert asset.name == "northstar.commerce.orders"
    assert asset.entity_type == "dataset"


@pytest.mark.parametrize(
    "raw",
    [
        {"name": "archive_orders", "entityType": "dataset"},
        {"name": "orders", "entityType": "dashboard"},
    ],
)
def test_lineage_identity_rejects_raw_summary_that_contradicts_fetched_entity(
    raw: dict[str, str],
) -> None:
    urn = "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"

    with pytest.raises(IntegrationUnavailableError, match="lineage identity"):
        _asset_ref_from_mcp(
            {"urn": urn, "hop": 1, **raw},
            {"urn": urn, "name": "northstar.commerce.orders", "entityType": "dataset"},
        )
