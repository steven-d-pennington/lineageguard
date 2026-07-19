"""Opt-in acceptance coverage against the local open-source DataHub stack."""

import asyncio
import os
import uuid
from datetime import date
from typing import Any

import httpx
import pytest

from lineageguard_api.domain import ChangeKind, MigrationChange, TableRef
from lineageguard_api.mcp_client import McpProcessConfig, McpToolClient
from lineageguard_api.mcp_gateway import McpDataHubGateway


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("LINEAGEGUARD_LIVE_DATAHUB") != "1",
        reason="set LINEAGEGUARD_LIVE_DATAHUB=1",
    ),
]


@pytest.fixture
def live_tools() -> McpToolClient:
    gms_url = os.getenv("LINEAGEGUARD_DATAHUB_GMS_URL", "http://localhost:8080")
    parent_title = os.getenv(
        "LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE", "LineageGuard Assessments"
    )
    child_env = {
        "DATAHUB_GMS_URL": gms_url,
        "TOOLS_IS_MUTATION_ENABLED": "true",
        "SAVE_DOCUMENT_TOOL_ENABLED": "true",
        "SAVE_DOCUMENT_PARENT_TITLE": parent_title,
    }
    if token := os.getenv("LINEAGEGUARD_DATAHUB_GMS_TOKEN"):
        child_env["DATAHUB_GMS_TOKEN"] = token
    return McpToolClient(
        McpProcessConfig(
            command="uvx",
            args=["mcp-server-datahub@0.6.0"],
            env=child_env,
        )
    )


@pytest.fixture
def live_gateway(live_tools: McpToolClient) -> McpDataHubGateway:
    return McpDataHubGateway(live_tools)


async def _property_values_from_gms(
    *, gms_url: str, token: str | None, dataset_urn: str
) -> dict[str, list[str]]:
    query = """
    query Properties($urn: String!) {
      entity(urn: $urn) {
        ... on Dataset {
          structuredProperties {
            properties {
              structuredProperty { urn }
              values { ... on StringValue { stringValue } }
            }
          }
        }
      }
    }
    """
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.post(
            f"{gms_url.rstrip('/')}/api/graphql",
            json={"query": query, "variables": {"urn": dataset_urn}},
            headers=headers,
        )
    response.raise_for_status()
    payload: dict[str, Any] = response.json()
    assert not payload.get("errors"), payload.get("errors")
    entries = payload["data"]["entity"]["structuredProperties"]["properties"]
    return {
        entry["structuredProperty"]["urn"]: [
            value["stringValue"] for value in entry["values"] if "stringValue" in value
        ]
        for entry in entries
    }


async def _write_acceptance_mutations(
    tools: Any,
    *,
    acceptance_urn: str,
    artifact_id: str,
    assessment_date: str,
) -> None:
    document = await tools.call(
        "save_document",
        {
            "document_type": "Analysis",
            "title": f"LineageGuard MCP acceptance {artifact_id}",
            "content": f"Controlled live acceptance artifact {artifact_id}; safe to retain.",
            "related_assets": [acceptance_urn],
        },
    )
    if document.get("success") is False:
        raise AssertionError("save_document returned success:false")

    properties = await tools.call(
        "add_structured_properties",
        {
            "entity_urns": [acceptance_urn],
            "property_values": {
                "urn:li:structuredProperty:lineageguard.latestRisk": ["low"],
                "urn:li:structuredProperty:lineageguard.assessmentDate": [assessment_date],
                "urn:li:structuredProperty:lineageguard.assessmentId": [f"acceptance-{artifact_id}"],
            },
        },
    )
    if properties.get("success") is False:
        raise AssertionError("add_structured_properties returned success:false")


@pytest.mark.asyncio
async def test_live_orders_graph_and_controlled_write(
    live_gateway: McpDataHubGateway, live_tools: McpToolClient
) -> None:
    available = await live_tools.refresh_tools()
    required = McpToolClient.required_tools(
        mutation_enabled=True, save_document_enabled=True, document_exists=False
    )
    assert required <= available
    if not live_tools.has_tool("search_documents"):
        discovery_id = uuid.uuid4().hex
        discovery_seed = await live_tools.call(
            "save_document",
            {
                "document_type": "Analysis",
                "title": f"LineageGuard MCP discovery seed {discovery_id}",
                "content": "Enables document-search discovery for live acceptance; retained intentionally.",
            },
        )
        assert discovery_seed.get("success") is not False
        print(f"Retained DataHub discovery seed: {discovery_id}")
        for attempt in range(5):
            await live_tools.refresh_tools()
            if live_tools.has_tool("search_documents"):
                break
            if attempt == 4:
                raise AssertionError("search_documents was not advertised after document seed")
            await asyncio.sleep(1)

    candidates = await live_gateway.search_assets(
        TableRef(database="northstar", schema="commerce", name="orders")
    )
    assert len(candidates) == 1
    assert candidates[0].database == "northstar"
    assert candidates[0].exact_match is True

    evidence = await live_gateway.collect_evidence(
        candidates[0].urn,
        MigrationChange(
            kind=ChangeKind.RENAME_COLUMN,
            table=TableRef(database="northstar", schema="commerce", name="orders"),
            column="customer_id",
            new_column="buyer_id",
            source_sql="ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id",
        ),
    )
    assert evidence.downstream_count >= 4
    assert evidence.downstream_count == len(evidence.affected_assets)
    assert evidence.dashboard_count == 2
    assert evidence.ml_asset_count == 1
    assert evidence.field_lineage_available is True
    if evidence.target_field_type is not None:
        assert evidence.target_field_type.field_name.casefold() == "customer_id"
        assert evidence.target_field_type.source_urn == candidates[0].urn
        assert evidence.target_field_type.data_type
    assert [asset.urn for asset in evidence.affected_assets] == sorted(
        {asset.urn for asset in evidence.affected_assets}
    )
    assert any(asset.owner_names for asset in evidence.affected_assets)
    assert all(not asset.quality_checks for asset in evidence.affected_assets)
    assert evidence.quality_coverage == 0.0
    assert any("Quality metadata is incomplete" in unknown for unknown in evidence.unknowns)
    assert evidence.prior_warning_count == len(evidence.prior_assessment_urns)
    assert evidence.prior_assessment_urns == sorted(set(evidence.prior_assessment_urns))

    acceptance = await live_gateway.search_assets(
        TableRef(
            database="northstar",
            schema="analytics",
            name="lineageguard_acceptance_target",
        )
    )
    assert len(acceptance) == 1
    assert acceptance[0].database == "northstar"
    assert acceptance[0].exact_match is True
    artifact_id = uuid.uuid4().hex
    assessment_date = date.today().isoformat()
    expected_title = f"LineageGuard MCP acceptance {artifact_id}"
    await _write_acceptance_mutations(
        live_tools,
        acceptance_urn=acceptance[0].urn,
        artifact_id=artifact_id,
        assessment_date=assessment_date,
    )
    found = await live_tools.call("search_documents", {"query": expected_title})
    assert any(
        isinstance(item.get("entity"), dict)
        and (
            item["entity"].get("name") == expected_title
            or item["entity"].get("title") == expected_title
            or item["entity"].get("info", {}).get("title") == expected_title
        )
        for item in found.get("searchResults", [])
    )

    property_values = await _property_values_from_gms(
        gms_url=os.getenv("LINEAGEGUARD_DATAHUB_GMS_URL", "http://localhost:8080"),
        token=os.getenv("LINEAGEGUARD_DATAHUB_GMS_TOKEN"),
        dataset_urn=acceptance[0].urn,
    )
    assert property_values["urn:li:structuredProperty:lineageguard.latestRisk"] == ["low"]
    assert property_values["urn:li:structuredProperty:lineageguard.assessmentDate"] == [assessment_date]
    assert property_values["urn:li:structuredProperty:lineageguard.assessmentId"] == [
        f"acceptance-{artifact_id}"
    ]
    print(f"Retained DataHub acceptance artifact: {artifact_id}")
