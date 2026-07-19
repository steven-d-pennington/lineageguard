# LineageGuard DataHub and Northstar Demo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace fixture analysis with the official DataHub MCP Server, create the Northstar Commerce metadata graph in open-source DataHub, and implement reviewed document and risk-metadata write-back plus history retrieval.

**Architecture:** A small MCP client adapter starts the official self-hosted `mcp-server-datahub` process through `uvx`, discovers its tools, and maps tool results into the Phase 1 `DataHubGateway` contract. Northstar's source data runs in PostgreSQL, dbt creates transformation metadata, and the DataHub Python SDK adds dashboard, ML, ownership, quality, and lineage context that is awkward to manufacture through external products.

**Tech Stack:** DataHub Core 1.6.x, DataHub MCP Server 0.6.x, Docker Desktop, PostgreSQL 17, dbt-core/dbt-postgres, DataHub Python SDK, Python MCP SDK, pytest

## Global Constraints

- Complete the Analysis Core plan before this plan.
- Use open-source DataHub and the official DataHub MCP Server as the live metadata path.
- Allocate at least 2 CPUs, 8 GB RAM, 2 GB swap, and 13 GB disk to Docker, matching the current DataHub quickstart guidance.
- Set `TOOLS_IS_MUTATION_ENABLED=true` and `SAVE_DOCUMENT_TOOL_ENABLED=true` only for the MCP process used by LineageGuard. In upstream v0.6.0, `save_document` defaults to enabled once mutations are enabled; LineageGuard nevertheless sets and requires `true` for deterministic configuration, while `false` disables that tool.
- Never commit DataHub tokens, database passwords, `.env` files, or generated dbt target artifacts.
- Preserve the Phase 1 `DataHubGateway` public method signatures.
- Read and write failures must remain distinguishable; no fixture fallback is allowed when `gateway_mode=mcp`.
- Preserve the Phase 1 canonical-evidence boundary in MCP mode: candidates retain
  database-qualified identity and stable ordering, raw lineage is normalized only
  through the shared canonicalizer, and all evidence aggregates are derived from
  canonical assets rather than MCP-provided summary counts.
- Publishing requires an explicit API request after review and returns per-mutation results.
- Every Docker Compose command run from the repository root must include `-f demo/compose.yaml`, including `up`, `exec`, `ps`, and `down` invocations in scripts and verification instructions.
- Use the DataHub MCP server's `save_document` for durable assessments and `add_structured_properties` for the three committed LineageGuard property definitions.
- Run live integration tests separately from unit tests and mark them `integration`.

---

## File Structure

```text
services/api/
  pyproject.toml
  src/lineageguard_api/
    mcp_client.py                       MCP stdio session and tool invocation
    mcp_gateway.py                      Live DataHubGateway mapping
    gateway_canonicalizer.py            Existing Phase 1 lineage/candidate normalization reused by MCP
    publication.py                      Assessment document rendering and mutation plan
    assessment_repository.py            Draft storage and publish integrity checks
    fixture_publication.py              Explicit non-live publication simulator for browser tests
    routes/assessments.py               Publish and history endpoints
  tests/
    fixtures/mcp/                       Recorded MCP tool payloads
    test_mcp_gateway.py                 Tool call and normalization tests
    test_publication.py                 Preview, publish, and partial-failure tests
    test_fixture_publication.py         Fixture-mode simulation and truthful labeling tests
    integration/test_datahub_live.py    Live open-source DataHub contract
demo/
  compose.yaml                          Northstar PostgreSQL service
  .env.example                          Non-secret demo defaults
  postgres/init.sql                     Source schemas and deterministic seed data
  dbt/dbt_project.yml                   Northstar transformation project
  dbt/profiles.example.yml              Local PostgreSQL profile template
  dbt/models/staging/stg_orders.sql
  dbt/models/marts/daily_revenue.sql
  dbt/models/marts/customer_lifetime_value.sql
  dbt/models/schema.yml                  Model descriptions, fields, and tests
  datahub/postgres.yml                   PostgreSQL ingestion recipe
  datahub/dbt.yml                        dbt artifact ingestion recipe
  datahub/structured_properties.yml      Latest risk/date/assessment property definitions
  datahub/seed_context.py                Dashboard, ML, ownership, and extra lineage seed
scripts/
  check-datahub-prereqs.ps1              Safe readiness checks
  start-datahub.ps1                      Start Core and verify GMS/UI
  load-northstar.ps1                     Start Postgres, build dbt, ingest, enrich
  verify-northstar.ps1                   MCP-based graph assertions
```

### Task 1: Add an MCP tool client and verify tool discovery

**Files:**
- Modify: `services/api/pyproject.toml`
- Create: `services/api/src/lineageguard_api/mcp_client.py`
- Create: `services/api/tests/test_mcp_client.py`
- Modify: `services/api/.env.example`

**Interfaces:**
- Consumes: `McpProcessConfig(command, args, env)`.
- Produces: `McpToolClient.list_tools() -> set[str]`, `refresh_tools() -> set[str]`, `has_tool(name: str) -> bool`; and `call(name: str, arguments: dict[str, object]) -> dict[str, object]`.
- Defines `CORE_READ_TOOLS = {"search", "get_entities", "list_schema_fields", "get_lineage"}`, `MUTATION_TOOLS = {"save_document", "add_structured_properties"}`, and `DOCUMENT_SEARCH_TOOLS = {"search_documents"}`. There is deliberately no single unconditional `REQUIRED_TOOLS` set: core reads are always required; mutation tools require `TOOLS_IS_MUTATION_ENABLED=true`; LineageGuard explicitly requires `SAVE_DOCUMENT_TOOL_ENABLED=true` for deterministic `save_document` availability; and document search is catalog-state dependent.
- Uses the verified MCP Python v1 API: `ClientSession`, `StdioServerParameters`, and `stdio_client`; preserve the v1 camel-case `result.structuredContent` and `result.isError` fields.

- [ ] **Step 1: Add the MCP dependency and failing client test**

Add `"mcp>=1.27,<2"` to runtime dependencies (the verified current v1 API is 1.28.1; do not select MCP 2.x).

```python
# services/api/tests/test_mcp_client.py
import pytest

from lineageguard_api.mcp_client import McpProcessConfig, McpToolClient


def test_config_requires_gms_url() -> None:
    with pytest.raises(ValueError, match="DATAHUB_GMS_URL"):
        McpProcessConfig(command="uvx", args=["mcp-server-datahub@0.6.0"], env={})


def test_core_read_tools_are_unconditional() -> None:
    assert McpToolClient.CORE_READ_TOOLS == {
        "search", "get_entities", "list_schema_fields", "get_lineage",
    }


def test_discovery_policy_reflects_flags_and_catalog_state() -> None:
    assert McpToolClient.required_tools(
        mutation_enabled=False,
        save_document_enabled=False,
        document_exists=False,
    ) == McpToolClient.CORE_READ_TOOLS
    assert McpToolClient.required_tools(
        mutation_enabled=True,
        save_document_enabled=False,
        document_exists=False,
    ) == McpToolClient.CORE_READ_TOOLS | {"add_structured_properties"}
    assert McpToolClient.required_tools(
        mutation_enabled=True,
        save_document_enabled=True,
        document_exists=True,
    ) == (
        McpToolClient.CORE_READ_TOOLS
        | McpToolClient.MUTATION_TOOLS
        | McpToolClient.DOCUMENT_SEARCH_TOOLS
    )
```

- [ ] **Step 2: Run the tests and verify failure**

Run: `uv run pytest tests/test_mcp_client.py -v`

Expected: import failure for `mcp_client`.

- [ ] **Step 3: Implement an isolated stdio MCP client**

```python
# services/api/src/lineageguard_api/mcp_client.py
from dataclasses import dataclass
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@dataclass(frozen=True)
class McpProcessConfig:
    command: str
    args: list[str]
    env: dict[str, str]

    def __post_init__(self) -> None:
        if not self.env.get("DATAHUB_GMS_URL"):
            raise ValueError("DATAHUB_GMS_URL is required")


class McpToolClient:
    CORE_READ_TOOLS = {"search", "get_entities", "list_schema_fields", "get_lineage"}
    MUTATION_TOOLS = {"save_document", "add_structured_properties"}
    DOCUMENT_SEARCH_TOOLS = {"search_documents"}

    def __init__(self, config: McpProcessConfig) -> None:
        self.config = config
        self._available_tools: set[str] = set()

    @classmethod
    def required_tools(
        cls,
        *,
        mutation_enabled: bool,
        save_document_enabled: bool,
        document_exists: bool,
    ) -> set[str]:
        required = set(cls.CORE_READ_TOOLS)
        if mutation_enabled:
            required.add("add_structured_properties")
            if save_document_enabled:
                required.add("save_document")
        if document_exists:
            required.add("search_documents")
        return required

    def has_tool(self, name: str) -> bool:
        return name in self._available_tools

    async def refresh_tools(self) -> set[str]:
        self._available_tools = await self.list_tools()
        return set(self._available_tools)

    async def list_tools(self) -> set[str]:
        # On Windows, accept either a PATH-resolved `uvx` command or an absolute
        # path to `uvx.exe`; unit tests use a fake transport and never start it.
        params = StdioServerParameters(command=self.config.command, args=self.config.args, env=self.config.env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                return {tool.name for tool in result.tools}

    async def call(self, name: str, arguments: dict[str, object]) -> dict[str, Any]:
        params = StdioServerParameters(command=self.config.command, args=self.config.args, env=self.config.env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments)
                if result.isError:
                    message = " ".join(block.text for block in result.content if hasattr(block, "text"))
                    raise RuntimeError(f"DataHub MCP tool {name} failed: {message}")
                if result.structuredContent is not None:
                    return dict(result.structuredContent)
                return {"content": [block.text for block in result.content if hasattr(block, "text")]}
```

- [ ] **Step 4: Document the self-hosted MCP process configuration**

```dotenv
LINEAGEGUARD_GATEWAY_MODE=mcp
LINEAGEGUARD_DATAHUB_GMS_URL=http://localhost:8080
LINEAGEGUARD_DATAHUB_GMS_TOKEN=
# On Windows: `uvx` resolved from PATH, or an absolute path such as C:\\Tools\\uvx.exe
LINEAGEGUARD_DATAHUB_MCP_COMMAND=uvx
LINEAGEGUARD_DATAHUB_MCP_PACKAGE=mcp-server-datahub@0.6.0
LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE=LineageGuard Assessments
```

The application settings prefix is `LINEAGEGUARD_`; app construction translates these settings into the MCP child's unprefixed `DATAHUB_GMS_URL`, optional `DATAHUB_GMS_TOKEN`, `TOOLS_IS_MUTATION_ENABLED=true`, `SAVE_DOCUMENT_TOOL_ENABLED=true`, and `SAVE_DOCUMENT_PARENT_TITLE`. At startup, discover tools and require only `CORE_READ_TOOLS` for a fresh catalog. Require `MUTATION_TOOLS` only when the mutation flag is enabled; although upstream defaults `save_document` on in that state, LineageGuard sets and requires its explicit flag to be `true` for deterministic behavior (`false` disables it). `search_documents` is dynamically hidden until at least one DataHub Document exists, so discovery must not reject a fresh catalog for its absence; after the integration gate seeds a document, refresh discovery before requiring it for history verification. Unit tests inject a fake transport and must never spawn `uvx`/`uvx.exe`.

- [ ] **Step 5: Run unit verification and commit**

Run: `uv run pytest tests/test_mcp_client.py -v && uv run ruff check src tests`

Expected: tests pass without starting a live MCP server.

```powershell
git add services/api
git commit -m "feat: add DataHub MCP tool client"
```

### Task 2: Map DataHub search and lineage tools into the gateway

**Files:**
- Create: `services/api/src/lineageguard_api/mcp_gateway.py`
- Create: `services/api/tests/fixtures/mcp/search_orders.json`
- Create: `services/api/tests/fixtures/mcp/orders_entity.json`
- Create: `services/api/tests/fixtures/mcp/orders_lineage.json`
- Create: `services/api/tests/fixtures/mcp/orders_lineage_duplicate.json`
- Create: `services/api/tests/fixtures/mcp/orders_lineage_conflict.json`
- Create: `services/api/tests/fixtures/mcp/orders_fields.json`
- Create: `services/api/tests/fixtures/mcp/orders_fields_add_column_missing.json`
- Create: `services/api/tests/fixtures/mcp/orders_fields_missing_type.json`
- Create: `services/api/tests/fixtures/mcp/orders_fields_wrong_field.json`
- Create: `services/api/tests/fixtures/mcp/orders_history.json`
- Create: `services/api/tests/test_mcp_gateway.py`
- Modify: `services/api/tests/test_orchestrator.py`
- Modify: `services/api/src/lineageguard_api/app.py`
- Modify: `services/api/src/lineageguard_api/settings.py`

**Interfaces:**
- Consumes: `McpToolClient` and Phase 1 gateway calls.
- Produces: `McpDataHubGateway.search_assets(table: TableRef) -> list[AssetCandidate]`
  and `collect_evidence(urn: str, change: MigrationChange) -> EvidenceBundle` with
  the exact Phase 1 contracts. The adapter may change MCP-private request/response
  mappings after tool-schema discovery, but it may not add a fallback signature or
  weaken the Phase 1 evidence invariants. `target_field_type` is operation-scoped:
  ADD COLUMN legitimately returns `None` before its new field exists, CHANGE_TYPE
  validates available current-field evidence, and rename/drop evidence is optional
  but validated if supplied.

- [ ] **Step 1: Write failing gateway tests with a recording tool caller**

```python
# services/api/tests/test_mcp_gateway.py
import pytest

from lineageguard_api.domain import (
    ChangeKind,
    FieldTypeEvidence,
    MigrationChange,
    TableRef,
    TypeChangeClassification,
)
from lineageguard_api.errors import IntegrationUnavailableError
from lineageguard_api.mcp_gateway import McpDataHubGateway
from lineageguard_api.scoring import score


class RecordingTools:
    def __init__(self, responses: dict[str, dict]) -> None:
        self.responses = responses
        self.calls: list[tuple[str, dict]] = []

    async def call(self, name: str, arguments: dict) -> dict:
        self.calls.append((name, arguments))
        return self.responses[name]


def change_type_orders() -> MigrationChange:
    return MigrationChange(
        kind=ChangeKind.CHANGE_TYPE,
        table=TableRef(database="northstar", schema="commerce", name="orders"),
        column="order_total",
        new_type="numeric(8,2)",
        source_sql="ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2)",
    )


@pytest.mark.asyncio
async def test_search_preserves_database_exactness_and_deterministic_order() -> None:
    tools = RecordingTools(
        {
            "search": {
                "entities": [
                    {
                        "urn": "urn:archive-orders",
                        "name": "orders",
                        "platform": "postgres",
                        "database": "northstar",
                        "qualifiedName": "northstar.archive.orders",
                    },
                    {
                        "urn": "urn:commerce-orders",
                        "name": "orders",
                        "platform": "postgres",
                        "database": "northstar",
                        "qualifiedName": "northstar.commerce.orders",
                    },
                ]
            }
        }
    )
    gateway = McpDataHubGateway(tools)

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
    assert exact[0].urn == "urn:commerce-orders"
    assert exact[0].database == "northstar"
    assert exact[0].qualified_name == "northstar.commerce.orders"
    assert exact[0].exact_match is True


@pytest.mark.asyncio
async def test_collect_evidence_canonicalizes_and_preserves_phase_one_provenance() -> None:
    change = MigrationChange(
        kind=ChangeKind.CHANGE_TYPE,
        table=TableRef(database="northstar", schema="commerce", name="orders"),
        column="order_total",
        new_type="numeric(8,2)",
        source_sql="ALTER TABLE commerce.orders ALTER COLUMN order_total TYPE numeric(8,2)",
    )
    gateway = McpDataHubGateway(RecordingTools(recorded_duplicate_lineage_payloads()))
    permuted_gateway = McpDataHubGateway(
        RecordingTools(recorded_permuted_duplicate_lineage_payloads())
    )

    evidence = await gateway.collect_evidence("urn:commerce-orders", change)
    permuted = await permuted_gateway.collect_evidence("urn:commerce-orders", change)

    assert [asset.urn for asset in evidence.affected_assets] == sorted(
        {asset.urn for asset in evidence.affected_assets}
    )
    assert evidence.affected_assets == permuted.affected_assets
    assert evidence.downstream_count == permuted.downstream_count
    order_facts = next(asset for asset in evidence.affected_assets if asset.urn == "urn:order-facts")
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
        sum(bool(asset.owner_names) for asset in evidence.affected_assets)
        / evidence.downstream_count
    )
    assert evidence.quality_coverage == pytest.approx(
        sum(bool(asset.quality_checks) for asset in evidence.affected_assets)
        / evidence.downstream_count
    )
    assert evidence.target_field_type == FieldTypeEvidence(
        field_name="order_total",
        data_type="numeric(12,2)",
        source_urn="urn:commerce-orders",
    )
    assert evidence.prior_warning_count == len(evidence.prior_assessment_urns)
    assert evidence.prior_assessment_urns == sorted(set(evidence.prior_assessment_urns))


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
    tools = RecordingTools(recorded_add_column_without_field_payloads())
    gateway = McpDataHubGateway(tools)

    evidence = await gateway.collect_evidence("urn:commerce-orders", change)

    assert evidence.target_field_type is None
    assert "list_schema_fields" not in [name for name, _arguments in tools.calls]


@pytest.mark.asyncio
async def test_change_type_without_requested_field_evidence_is_unknown_not_unavailable() -> None:
    change = change_type_orders()
    tools = RecordingTools(recorded_missing_type_field_payloads())
    gateway = McpDataHubGateway(tools)

    evidence = await gateway.collect_evidence("urn:commerce-orders", change)

    assert evidence.target_field_type is None
    assert score(change, evidence).type_change_classification is TypeChangeClassification.UNKNOWN
    assert (
        "list_schema_fields",
        {"urn": "urn:commerce-orders", "query": "order_total"},
    ) in tools.calls


@pytest.mark.asyncio
async def test_collect_evidence_rejects_conflicting_duplicate_lineage() -> None:
    gateway = McpDataHubGateway(RecordingTools(recorded_conflicting_lineage_payloads()))

    with pytest.raises(IntegrationUnavailableError, match="Conflicting"):
        await gateway.collect_evidence("urn:commerce-orders", change_type_orders())


@pytest.mark.asyncio
async def test_collect_evidence_rejects_contradictory_type_field_payload() -> None:
    gateway = McpDataHubGateway(RecordingTools(recorded_wrong_type_field_payloads()))

    with pytest.raises(IntegrationUnavailableError, match="target field type"):
        await gateway.collect_evidence("urn:commerce-orders", change_type_orders())
```

The recorded payload suite must also cover duplicate and permuted tool results,
database-qualified search filtering, per-asset owner/quality/hop/critical/matched-field
provenance, target field type provenance, and unique sorted history document URNs.
They must also prove that an ADD COLUMN whose requested field is absent from the
pre-migration schema succeeds with `target_field_type=None`; a type change with
missing requested-field evidence remains a deterministic `UNKNOWN` type
classification; and contradictory supplied type data fails closed. Add an
orchestrator regression confirming the missing-evidence type change does not
copy `old_type` or return HTTP 503.
The required candidate behavior is its explicit database, qualified name, exactness,
and deterministic ordering. `recorded_duplicate_lineage_payloads`,
`recorded_permuted_duplicate_lineage_payloads`, and
`recorded_conflicting_lineage_payloads`—along with the add-column, missing-type,
and wrong-type-field loaders used above—are small fixture-loader helpers over the
named JSON files in this task; keep the payload variation in fixtures rather than
manufacturing it inside the adapter.

- [ ] **Step 2: Run the test and verify failure**

Run: `uv run pytest tests/test_mcp_gateway.py -v`

Expected: import failure for `mcp_gateway`.

- [ ] **Step 3: Implement search, entity, field, lineage, and history collection**

`McpDataHubGateway` must call:

1. `search` using the table name and optional platform filter.
2. `get_entities` for the selected target and lineage entities.
3. `list_schema_fields` for the current requested field only when the change is
   `CHANGE_TYPE`.
4. `get_lineage` with downstream direction and three hops.
5. `search_documents` for `LineageGuard` plus the target URN only after discovery reports that a DataHub Document exists. On a fresh catalog its absence is normal and history is an empty, sourceable result rather than an MCP construction failure.

```python
# services/api/src/lineageguard_api/mcp_gateway.py
from lineageguard_api.domain import (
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
    def __init__(self, tools) -> None:
        self.tools = tools

    async def search_assets(self, table: TableRef) -> list[AssetCandidate]:
        query = f"/q {table.name} AND platform:postgres"
        payload = await self.tools.call("search", {"query": query, "entity_types": ["dataset"]})
        candidates = []
        for item in _search_items(payload):
            candidate = _candidate_from_search_result(item)
            if _candidate_matches_table(candidate, table):
                candidates.append(candidate)
        exact_match = (
            table.database is not None
            and table.schema_name is not None
            and len(candidates) == 1
        )
        return sort_asset_candidates(
            [candidate.model_copy(update={"exact_match": exact_match}) for candidate in candidates]
        )

    async def collect_evidence(self, urn: str, change: MigrationChange) -> EvidenceBundle:
        lineage = await self.tools.call("get_lineage", {"urn": urn, "direction": "downstream", "max_hops": 3})
        raw_descendants = _lineage_items(lineage)
        entity_urns = sorted({item["urn"] for item in raw_descendants})
        entities = await self.tools.call("get_entities", {"urns": [urn, *entity_urns]})
        history = (
            await self.tools.call("search_documents", {"query": f"LineageGuard {urn}"})
            if self.tools.has_tool("search_documents")
            else {"documents": []}
        )
        details = _entities_by_urn(entities)
        target = _require_entity(details, urn)
        if change.kind is ChangeKind.CHANGE_TYPE:
            field_payload = await self.tools.call(
                "list_schema_fields", {"urn": urn, "query": change.column}
            )
        elif change.kind in {ChangeKind.RENAME_COLUMN, ChangeKind.DROP_COLUMN}:
            field_payload = _optional_schema_field_payload(target)
        else:
            field_payload = None
        assets = canonicalize_affected_assets(
            _asset_ref_from_mcp(item, _require_entity(details, item["urn"]), change.column)
            for item in raw_descendants
        )
        target_field_type = _target_field_type(field_payload, change, urn)
        prior_assessment_urns = _related_document_urns(history, urn)
        owned = sum(bool(asset.owner_names) for asset in assets)
        quality = sum(bool(asset.quality_checks) for asset in assets)
        field_lineage_available = any(
            asset.matched_field is not None
            and asset.matched_field.casefold() == change.column.casefold()
            for asset in assets
        )
        return EvidenceBundle(
            target_urn=urn,
            target_name=target["name"],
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
            unknowns=_unknowns_from_canonical_assets(
                target_name=target["name"],
                column=change.column,
                assets=assets,
                field_lineage_available=field_lineage_available,
            ),
        )
```

`_candidate_from_search_result` must construct every `AssetCandidate` with a
non-empty `database` and `qualified_name`, using the verified v0.6.0 response
field or a documented adapter-private parse of the database-qualified name.
`_candidate_matches_table` compares database, schema, and table name
case-insensitively. Only a database-**and**-schema-qualified request with one
viable candidate is `exact_match=True`; schema-only matches remain suggestions.

`_asset_ref_from_mcp` must normalize MCP entity types to the Phase 1 strings and
retain `owner_names`, `quality_checks` as assertion/check names, `hop`,
`critical`, and the actual matched field. It must not infer a matched field from
the mere existence of a column-lineage section.

`_target_field_type(field_payload, change, urn)` is explicitly change-kind
scoped:

- For `ADD_COLUMN`, it returns `None` without treating the absent new column in
  the pre-migration target schema as unavailable. No schema-field lookup is
  required for that path.
- For `CHANGE_TYPE`, it validates supplied evidence against the requested current
  field case-insensitively, requires a nonblank type and `source_urn=urn`, and
  returns `FieldTypeEvidence` only when those facts agree. If the requested field
  is absent, it returns `None`; Phase 1 scoring then classifies the type change as
  `UNKNOWN`, and the orchestrator must not copy `old_type` or return 503 merely
  because the evidence is absent.
- For rename/drop operations, type evidence is optional. If an MCP entity or
  optional schema payload supplies it, it receives the same target-URN,
  requested-existing-field, and nonblank-type validation; otherwise it remains
  `None`.

Any contradictory supplied field/type/source payload fails closed with
`IntegrationUnavailableError`; the adapter must never borrow a different field's
type to make the score more specific.

Raw descendants must enter `canonicalize_affected_assets` before *any* counts,
coverage, unknowns, score inputs, or report inputs are derived. The shared helper
sorts URNs and coalesces duplicate records by minimum hop, merged deterministic
owners/quality checks, and preserved criticality; identity or matched-field
conflicts raise `IntegrationUnavailableError`. `_related_document_urns` filters
history to documents explicitly related to the target, rejects a related record
without a stable document URN, and returns a unique sorted list. Never trust MCP
summary counts as parallel evidence.

- [ ] **Step 4: Capture real tool schemas and lock canonical recorded payloads**

Run the MCP server's `list_tools()` against the local instance and save JSON schemas under `docs/research/datahub-mcp-tool-schemas.json`, adjusting only adapter-private request/response keys to match v0.6.0. The capture must distinguish: the four unconditional core reads; mutation tools revealed with `TOOLS_IS_MUTATION_ENABLED=true` (with LineageGuard explicitly setting `SAVE_DOCUMENT_TOOL_ENABLED=true` even though upstream defaults it on); and document-search tools only after a seed document exists and `refresh_tools()` has observed it. Keep all Phase 1 domain contracts and tests unchanged. Record payloads for a database-qualified target; an ADD COLUMN whose new field is absent pre-migration; valid, missing, and contradictory CHANGE_TYPE field evidence; optional rename/drop evidence; per-asset owners/assertions/criticality/field lineage; duplicate and permuted descendants; conflict cases; and prior assessment documents.

Expected: the saved file records the core/mutation/document groups and the flags/catalog state used for each capture; a fresh catalog is valid without `search_documents`. The adapter's recorded fixtures mirror actual tool responses with URNs anonymized only where secrets could appear. Gateway tests prove duplicate/permuted responses give identical canonical assets and aggregates; an orchestrator regression using those two MCP fixture gateways proves identical score inputs and report claims. ADD COLUMN without a pre-existing requested field succeeds with `target_field_type=None`; missing CHANGE_TYPE evidence remains `UNKNOWN`; and contradictory field/type/source evidence, plus irreconcilable identity or matched-field duplicates, produces `IntegrationUnavailableError`.

- [ ] **Step 5: Switch application construction by gateway mode**

For this step, `datahub_mcp_command` accepts a PATH-resolved command (`uvx`) or an absolute Windows `uvx.exe` path. Apply the Task 1 discovery policy rather than a single all-tools assertion: missing required core reads, or enabled mutation capabilities, is an integration failure; an absent `search_documents` tool in a fresh catalog is not. Once a document is seeded, rediscovery may require it for history flows.

Extend `Settings` with `datahub_gms_url`, `datahub_gms_token`, `datahub_mcp_command`, and `datahub_mcp_package`. In `create_app()`, construct `McpToolClient` and `McpDataHubGateway` only when `gateway_mode == "mcp"`; retain `FixtureDataHubGateway` only for explicit fixture mode. If MCP construction, discovery, or reads fail in MCP mode, surface the typed integration failure and its HTTP 503 mapping—never instantiate, retry through, or synthesize evidence from the fixture gateway.

- [ ] **Step 6: Run unit tests and commit**

Run: `uv run pytest tests/test_mcp_gateway.py -v && uv run pytest -q -W error && uv run ruff check src tests`

Expected: all tests pass without network access. The MCP tests explicitly cover
database-qualified matching/exactness and sorted candidates; canonical duplicate
and permutation behavior; conflict rejection; quality, target-type, and matched
field provenance; canonical aggregate derivation; unique sorted history document
URNs; ADD COLUMN's `target_field_type=None` path; missing CHANGE_TYPE evidence
as `UNKNOWN`; contradictory supplied type evidence as unavailable; and the
no-fixture-fallback MCP construction path.

```powershell
git add services/api docs/research/datahub-mcp-tool-schemas.json
git commit -m "feat: read DataHub context through MCP"
```

### Task 3: Build the Northstar PostgreSQL and dbt data estate

**Files:**
- Modify: `.gitignore`
- Create: `demo/compose.yaml`
- Create: `demo/.env.example`
- Create: `demo/postgres/init.sql`
- Create: `demo/dbt/dbt_project.yml`
- Create: `demo/dbt/profiles.example.yml`
- Create: `demo/dbt/models/staging/stg_orders.sql`
- Create: `demo/dbt/models/marts/daily_revenue.sql`
- Create: `demo/dbt/models/marts/customer_lifetime_value.sql`
- Create: `demo/dbt/models/schema.yml`
- Create: `demo/tests/test_seed.sql`

**Interfaces:**
- Consumes: Docker and local port 5434.
- Produces: `northstar` PostgreSQL database; dbt manifest/catalog/run-results artifacts; deterministic source and mart row counts.

- [ ] **Step 1: Write the database smoke test before the schema exists**

```sql
-- demo/tests/test_seed.sql
DO $$
BEGIN
  IF (SELECT count(*) FROM commerce.orders) <> 12 THEN
    RAISE EXCEPTION 'Expected 12 seeded orders';
  END IF;
  IF (SELECT count(*) FROM commerce.customers) <> 6 THEN
    RAISE EXCEPTION 'Expected 6 seeded customers';
  END IF;
END $$;
```

- [ ] **Step 2: Add the isolated PostgreSQL service and verify the smoke test fails**

```yaml
# demo/compose.yaml
services:
  postgres:
    image: postgres:17-alpine
    environment:
      POSTGRES_DB: northstar
      POSTGRES_USER: northstar
      POSTGRES_PASSWORD: northstar_dev_only
    ports: ["5434:5432"]
    volumes:
      - ./postgres/init.sql:/docker-entrypoint-initdb.d/001-init.sql:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U northstar -d northstar"]
      interval: 3s
      timeout: 3s
      retries: 20
```

Run: `docker compose -f demo/compose.yaml up -d postgres` followed by the smoke SQL through `docker compose -f demo/compose.yaml exec -T postgres psql`.

Expected: failure because `commerce.orders` does not exist.

- [ ] **Step 3: Create the source schema and deterministic seed**

`init.sql` must create `commerce.customers`, `products`, `orders`, `payments`, and `shipments`; use primary and foreign keys; make `orders.customer_id bigint NOT NULL`; make `orders.order_total numeric(12,2) NOT NULL`; and insert exactly six customers and twelve orders spanning at least three dates. Do not generate random values.

- [ ] **Step 4: Add the three dbt models and tests**

```sql
-- demo/dbt/models/staging/stg_orders.sql
select order_id, customer_id, order_total, status, created_at
from {{ source('commerce', 'orders') }}
```

```sql
-- demo/dbt/models/marts/daily_revenue.sql
select created_at::date as order_date, sum(order_total) as revenue, count(*) as order_count
from {{ ref('stg_orders') }}
group by 1
```

```sql
-- demo/dbt/models/marts/customer_lifetime_value.sql
select customer_id, sum(order_total) as lifetime_value, count(*) as order_count
from {{ ref('stg_orders') }}
group by 1
```

`schema.yml` must declare the `commerce.orders` source, descriptions for `customer_id` and `order_total`, uniqueness/not-null tests for identifiers, and not-null tests for mart metrics.

- [ ] **Step 5: Build and test dbt**

Run from `demo/dbt` with `profiles.example.yml` copied locally to the ignored
`profiles.yml`, then build and generate the documentation catalog:

```powershell
uvx --from "dbt-core==1.10.*" --with "dbt-postgres==1.9.*" dbt build --profiles-dir .
uvx --from "dbt-core==1.10.*" --with "dbt-postgres==1.9.*" dbt docs generate --profiles-dir .
```

Expected: all three models and declared tests pass; ignored local state includes
`profiles.yml`, `target/`, and `logs/`; `target/manifest.json`, `catalog.json`, and
`run_results.json` exist without entering the commit.

- [ ] **Step 6: Commit the testable data estate**

```powershell
git add demo
git commit -m "feat: add Northstar Commerce demo data estate"
```

### Task 4: Ingest and enrich Northstar metadata in DataHub

**Files:**
- Create: `demo/datahub/postgres.yml`
- Create: `demo/datahub/dbt.yml`
- Create: `demo/datahub/seed_context.py`
- Create: `demo/datahub/structured_properties.yml`
- Create: `demo/datahub/test_seed_context.py`
- Create: `services/api/tests/fixtures/mcp/northstar_hero_graph.json`

**Interfaces:**
- Consumes: running DataHub GMS, Northstar PostgreSQL, dbt artifacts.
- Produces: source/model lineage, two dashboards, one ML model, owners, criticality
  tags, real quality assertions, and descriptions visible in DataHub. Core 1.6 with
  MCP 0.6 cannot discover assertion names per asset, so MCP quality coverage remains
  explicitly unknown rather than being synthesized.

- [ ] **Step 1: Write a failing manifest test for exact hero assets**

```python
# demo/datahub/test_seed_context.py
from seed_context import build_entities


def test_seed_contains_required_business_assets() -> None:
    entities = build_entities()
    names = {entity.name for entity in entities}

    assert {"Executive Revenue Dashboard", "Customer Insights Dashboard", "Customer Segmentation Model"} <= names
    assert sum(entity.kind == "dashboard" for entity in entities) == 2
    assert sum(entity.kind == "mlModel" for entity in entities) == 1
```

- [ ] **Step 2: Add ingestion recipes**

```yaml
# demo/datahub/postgres.yml
source:
  type: postgres
  config:
    host_port: localhost:5434
    database: northstar
    username: northstar
    password: northstar_dev_only
    include_tables: true
    include_views: true
    schema_pattern:
      allow: ["commerce", "analytics"]
sink:
  type: datahub-rest
  config:
    server: http://localhost:8080
```

```yaml
# demo/datahub/dbt.yml
source:
  type: dbt
  config:
    manifest_path: demo/dbt/target/manifest.json
    catalog_path: demo/dbt/target/catalog.json
    run_results_paths: [demo/dbt/target/run_results.json]
    target_platform: postgres
    env: PROD
sink:
  type: datahub-rest
  config:
    server: http://localhost:8080
```

Create the three properties before any MCP write attempts:

```yaml
# demo/datahub/structured_properties.yml
- id: lineageguard.latestRisk
  qualified_name: lineageguard.latestRisk
  type: string
  cardinality: SINGLE
  display_name: Latest LineageGuard Risk
  entity_types: [dataset]
  allowed_values:
    - value: low
    - value: medium
    - value: high
    - value: critical
- id: lineageguard.assessmentDate
  qualified_name: lineageguard.assessmentDate
  type: date
  cardinality: SINGLE
  display_name: Latest LineageGuard Assessment Date
  entity_types: [dataset]
- id: lineageguard.assessmentId
  qualified_name: lineageguard.assessmentId
  type: string
  cardinality: SINGLE
  display_name: Latest LineageGuard Assessment ID
  entity_types: [dataset]
```

The setup must run `datahub properties upsert -f demo/datahub/structured_properties.yml` and verify all three URNs with `datahub properties list --no-details`.

- [ ] **Step 3: Implement entity construction with the current SDK v2**

Use `DataHubClient.from_env()`, `Dashboard`, `Chart`, `MLModelGroup`, and `MLModel`. `build_entities()` must remain pure for tests; `emit()` performs network writes.

```python
# core of demo/datahub/seed_context.py
from dataclasses import dataclass

from datahub.sdk import Chart, Dashboard, DataHubClient, Dataset
from datahub.sdk.mlmodel import MLModel
from datahub.sdk.mlmodelgroup import MLModelGroup
from datahub.metadata.urns import DataProcessInstanceUrn
from datahub.metadata.schema_classes import DataProcessInstanceInputClass, EdgeClass


@dataclass(frozen=True)
class SeedEntity:
    name: str
    kind: str


def build_entities() -> list[SeedEntity]:
    return [
        SeedEntity("Executive Revenue Dashboard", "dashboard"),
        SeedEntity("Customer Insights Dashboard", "dashboard"),
        SeedEntity("Customer Segmentation Model", "mlModel"),
    ]


def emit() -> None:
    client = DataHubClient.from_env()
    revenue = Dataset(name="northstar.analytics.daily_revenue", platform="postgres")
    ltv = Dataset(name="northstar.analytics.customer_lifetime_value", platform="postgres")
    revenue_chart = Chart(name="northstar_revenue", platform="looker", description="Daily Northstar revenue", input_datasets=[revenue.urn])
    revenue_dashboard = Dashboard(name="executive_revenue", platform="looker", description="Executive Revenue Dashboard", charts=[revenue_chart.urn], input_datasets=[revenue.urn])
    insights_dashboard = Dashboard(name="customer_insights", platform="looker", description="Customer Insights Dashboard", input_datasets=[ltv.urn])
    model_group = MLModelGroup(id="northstar-customer-models", name="Northstar Customer Models", platform="mlflow", description="Customer analytics models")
    training_run = DataProcessInstanceUrn("lineageguard-customer-segmentation-training")
    model = MLModel(id="customer-segmentation", name="Customer Segmentation Model", platform="mlflow", model_group=model_group.urn, training_jobs=[training_run])
    acceptance_target = Dataset(name="northstar.analytics.lineageguard_acceptance_target", platform="postgres", description="Isolated target for LineageGuard live MCP mutation acceptance only")
    for entity in [revenue_chart, revenue_dashboard, insights_dashboard, model_group, model, acceptance_target]:
        client.entities.upsert(entity)


if __name__ == "__main__":
    emit()
```

`MLModel` in `acryl-datahub==1.6.0` has no `input_datasets` parameter. Emit the
model-input relationship through a real training process instead:

```python
emitter.emit(
    MetadataChangeProposalWrapper(
        entityUrn=str(training_run),
        aspect=DataProcessInstanceInputClass(
            inputs=[str(ltv.urn)],
            inputEdges=[EdgeClass(destinationUrn=str(ltv.urn))],
        ),
    )
)
```

This creates the supported `customer_lifetime_value -> training run -> Customer
Segmentation Model` path through `DataProcessInstanceConsumes` and `TrainedBy`
relationships. The seed test must assert that deterministic training-run identity.

Emit governance deterministically with metadata change proposals:

```python
from datahub.emitter.mce_builder import make_tag_urn, make_user_urn
from datahub.emitter.mcp import MetadataChangeProposalWrapper
from datahub.metadata.schema_classes import GlobalTagsClass, OwnershipClass, OwnerClass, OwnershipTypeClass, TagAssociationClass

def emit_governance(emitter, urn: str, owners: list[str], critical: bool) -> None:
    aspects = [OwnershipClass(owners=[OwnerClass(owner=make_user_urn(owner), type=OwnershipTypeClass.DATAOWNER) for owner in owners])]
    if critical:
        aspects.append(GlobalTagsClass(tags=[TagAssociationClass(tag=make_tag_urn("Critical"))]))
    for aspect in aspects:
        emitter.emit(MetadataChangeProposalWrapper(entityUrn=urn, aspect=aspect))
```

Apply owners to at least six of the seven affected assets and the adapter-supported
`Critical` tag to
the Executive Revenue Dashboard. Seed named, real DataHub quality assertions for
the intended assets using the proven `AssertionKeyClass` / `AssertionInfoClass`
dataset-column pattern. Core MCP 0.6 cannot search assertions or expose a usable
assertion display name from asset reads, and its optional quality tool is incompatible
with Core 1.6; therefore do not populate `AssetRef.quality_checks` from invented data.
Verify known assertion URNs with `get_entities`, retain MCP `quality_checks=[]` and
quality coverage `0`, and keep the resulting quality unknown explicit. Seed the
model input through the training-process path above and add a pure seed test plus
live MCP lineage assertion for the two-hop path. Also seed a dedicated, non-hero
`northstar.analytics.lineageguard_acceptance_target` dataset for live mutation
acceptance; no demo business asset may be used for this test-only property write.
The MCP gateway maps the critical tag to `AssetRef.critical=True`; the final live
test asserts per-asset ownership and criticality while documenting the verified
quality-provenance limitation.

- [ ] **Step 4: Run ingestion and enrichment**

```powershell
$env:DATAHUB_GMS_URL='http://localhost:8080'
uvx --from "acryl-datahub[postgres,dbt]==1.6.0" datahub ingest run -c demo/datahub/postgres.yml
uvx --from "acryl-datahub[postgres,dbt]==1.6.0" datahub ingest run -c demo/datahub/dbt.yml
uvx --from "acryl-datahub==1.6.0" datahub properties upsert -f demo/datahub/structured_properties.yml
uv run --with "acryl-datahub==1.6.0" -- python demo/datahub/seed_context.py
```

Expected: all ingestion runs report success; DataHub search returns the source tables, dbt models, two dashboards, and ML model.

- [ ] **Step 5: Verify the hero graph through MCP and commit**

Use MCP `search` for dataset/dashboard assets and `get_entities` with known URNs
for the ML model and quality assertions, because MCP 0.6 search excludes those
entity types. Use upstream `get_lineage` on dashboards to assert their chart/dataset
edges and on the model with two hops to assert the training-run/input-dataset path.
Use downstream lineage from `orders` to assert `daily_revenue` and
`customer_lifetime_value`. Save sanitized responses under
`services/api/tests/fixtures/mcp/`, including the honest assertion-search limitation.

```powershell
git add demo services/api/tests/fixtures/mcp
git commit -m "feat: seed Northstar metadata graph"
```

### Task 5: Preview, publish, and retrieve assessments

**Files:**
- Extend: `services/api/src/lineageguard_api/domain.py`
- Create: `services/api/src/lineageguard_api/publication.py`
- Create: `services/api/src/lineageguard_api/assessment_repository.py`
- Modify: `services/api/src/lineageguard_api/gateway.py`
- Modify: `services/api/src/lineageguard_api/mcp_gateway.py`
- Modify: `services/api/src/lineageguard_api/routes/assessments.py`
- Create: `services/api/tests/test_publication.py`

**Interfaces:**
- Consumes: reviewed `Assessment` plus editable narrative fields.
- Produces: `POST /api/assessments/{id}/publication-preview`; `POST /api/assessments/{id}/publish`; `GET /api/assessments/history?asset_urn=...`. A preview response includes an immutable revision digest; publish accepts only that exact digest plus server-validated confirmation.

- [ ] **Step 1: Write failing preview, confirmation, stale-preview, and partial-failure tests**

```python
# services/api/tests/test_publication.py
from datetime import date

import pytest

from lineageguard_api.publication import build_mutation_plan, execute_mutation_plan


def test_preview_contains_document_and_risk_property(hero_assessment) -> None:
    plan = build_mutation_plan(hero_assessment, date(2026, 7, 18))

    assert [item.tool for item in plan.items] == ["save_document", "add_structured_properties"]
    assert "customer_id" in plan.items[0].arguments["content"]
    assert plan.items[0].arguments["document_type"] == "Analysis"
    assert plan.items[0].arguments["related_assets"] == [hero_assessment.target_urn]
    assert plan.items[1].arguments["entity_urns"] == [hero_assessment.target_urn]
    assert plan.items[1].arguments["property_values"]["urn:li:structuredProperty:lineageguard.latestRisk"] == [hero_assessment.score.risk_label]


@pytest.mark.asyncio
async def test_partial_publish_reports_each_mutation(hero_assessment, failing_second_tool) -> None:
    result = await execute_mutation_plan(build_mutation_plan(hero_assessment, date(2026, 7, 18)), failing_second_tool)

    assert result.status == "partial"
    assert result.results[0].success is True
    assert result.results[1].success is False


def test_direct_publish_without_confirmation_is_rejected(client, hero_assessment) -> None:
    preview = client.post(f"/api/assessments/{hero_assessment.id}/publication-preview", json={}).json()
    response = client.post(f"/api/assessments/{hero_assessment.id}/publish", json={"preview_digest": preview["digest"], "confirmed": False})

    assert response.status_code == 422
    assert response.json()["code"] == "explicit_confirmation_required"


def test_stale_preview_is_rejected_after_narrative_edits(client, hero_assessment) -> None:
    original = client.post(f"/api/assessments/{hero_assessment.id}/publication-preview", json={}).json()
    client.post(f"/api/assessments/{hero_assessment.id}/publication-preview", json={"summary": "Reviewed, revised narrative."})
    response = client.post(f"/api/assessments/{hero_assessment.id}/publish", json={"preview_digest": original["digest"], "confirmed": True})

    assert response.status_code == 409
    assert response.json()["code"] == "stale_publication_preview"
```

- [ ] **Step 2: Add publication contracts, immutable preview revision, and Markdown rendering**

Add `MutationItem(tool, arguments, description)`, `MutationPlan`, `PublicationPreview(digest, plan, reviewed_assessment)`, `MutationResult`, and `PublishResult` to `domain.py`. Preview accepts only the explicit narrative allowlist (`summary`, `rollout_steps`, `validation_steps`, `rollback_conditions`, `recommended_reviewers`, and `unknowns`) with extra fields forbidden, applies them to a deep copy, renders the exact plan, canonicalizes the reviewed assessment plus plan with sorted compact JSON, and returns a SHA-256 digest. Capture the publication date once while building the preview. Store deeply copied immutable snapshots; do not rely on shallow Pydantic freezing around nested lists or dictionaries. `build_mutation_plan()` must produce exactly two mutations in order: save the Markdown document, then add `lineageguard.latestRisk`, `lineageguard.assessmentDate`, and `lineageguard.assessmentId` properties to the target URN.

- [ ] **Step 3: Implement sequential execution without false success**

```python
# services/api/src/lineageguard_api/publication.py
from datetime import date

from lineageguard_api.domain import Assessment, MutationItem, MutationPlan, MutationResult, PublishResult


def build_mutation_plan(assessment: Assessment, publication_date: date) -> MutationPlan:
    content = "\n".join([f"# LineageGuard Assessment {assessment.id}", "", f"**Target:** `{assessment.target_urn}`", f"**Risk:** {assessment.score.risk_label.title()} ({assessment.score.risk_score}/100)", f"**Confidence:** {assessment.score.confidence_label.title()} ({assessment.score.confidence_score}/100)", "", assessment.summary, "", "## Rollout plan", *[f"- {step}" for step in assessment.rollout_steps], "", "## Affected assets", *[f"- `{asset.urn}`" for asset in assessment.evidence.affected_assets]])
    return MutationPlan(items=[
        MutationItem(tool="save_document", description="Save the approved assessment", arguments={"document_type": "Analysis", "title": f"LineageGuard: {assessment.change.table.name} {assessment.change.kind.value}", "content": content, "related_assets": [assessment.target_urn]}),
        MutationItem(tool="add_structured_properties", description="Update latest assessed risk", arguments={"entity_urns": [assessment.target_urn], "property_values": {"urn:li:structuredProperty:lineageguard.latestRisk": [assessment.score.risk_label], "urn:li:structuredProperty:lineageguard.assessmentDate": [publication_date.isoformat()], "urn:li:structuredProperty:lineageguard.assessmentId": [assessment.id]}}),
    ])


async def execute_mutation_plan(plan: MutationPlan, tools) -> PublishResult:
    results = []
    for item in plan.items:
        try:
            payload = await tools.call(item.tool, item.arguments)
            if payload.get("success") is False:
                results.append(MutationResult(tool=item.tool, success=False, error=str(payload)))
                if item.tool == "save_document":
                    results.append(MutationResult(tool="add_structured_properties", success=False, skipped=True, error="Skipped because document publication failed."))
                    break
            else:
                results.append(MutationResult(tool=item.tool, success=True, response=payload))
        except Exception as exc:
            results.append(MutationResult(tool=item.tool, success=False, error=str(exc)))
            if item.tool == "save_document":
                results.append(MutationResult(tool="add_structured_properties", success=False, skipped=True, error="Skipped because document publication failed."))
                break
    succeeded = sum(item.success for item in results)
    return PublishResult(status="complete" if succeeded == len(results) else "failed" if succeeded == 0 else "partial", results=results, simulation=bool(getattr(tools, "simulation", False)))
```

An exception or explicit `{success: false}` from `save_document` stops execution and records the property mutation as skipped; no risk property may be written without the durable assessment document. A successful document followed by a failed property write is `partial`. `PublishResult.simulation` defaults to `False`. `FixturePublicationTools.simulation` is `True`; the MCP tool client exposes no simulation flag. The simulator's `save_document` and `add_structured_properties` methods store only local test state and return payloads explicitly labeled `simulation: true`.

- [ ] **Step 4: Add preview, confirmed publish, fixture simulation, and history routes**

Use an explicit repository so preview and publication reference the same reviewed draft:

```python
# services/api/src/lineageguard_api/assessment_repository.py
from lineageguard_api.domain import Assessment

class AssessmentNotFoundError(KeyError):
    pass

class InMemoryAssessmentRepository:
    def __init__(self) -> None:
        self._items: dict[str, Assessment] = {}

    def save(self, assessment: Assessment) -> None:
        self._items[assessment.id] = assessment.model_copy(deep=True)

    def get(self, assessment_id: str) -> Assessment:
        try:
            return self._items[assessment_id].model_copy(deep=True)
        except KeyError as exc:
            raise AssessmentNotFoundError(assessment_id) from exc
```

The orchestrator saves each completed assessment. `POST .../publication-preview` loads it without mutation, accepts only the editable narrative allowlist with `extra="forbid"`, and records a deep-copied immutable `PublicationPreview` as the latest revision for that assessment. `POST .../publish` accepts `{preview_digest, confirmed}` only, with `confirmed` a strict boolean: check confirmation first and reject `confirmed is not True` server-side with `422 explicit_confirmation_required`; reject a missing or mismatched latest preview with `409 stale_publication_preview`; execute the stored frozen plan, never a client-supplied narrative or rebuilt plan. Any narrative edit requires a new preview and digest. Continue rejecting changes to ID, target URN, normalized change, deterministic score, claims/evidence bundle, or any unknown request field.

For `gateway_mode=fixture`, wire a `FixturePublicationTools` simulator with an in-memory document/property store. It may return mutation results marked `simulation: true` and support fixture history, but it must never claim a DataHub write, synthesize live evidence, or be selected in MCP mode. Add a fixture-mode route test proving the complete preview/confirmed-publish path works without DataHub and returns the explicit simulation marker. In MCP mode, history is exposed through a gateway method rather than raw route-level MCP handling. It calls live `search_documents` only when discovery advertises it; before any DataHub Document is seeded, its absence yields empty live history rather than a failed fresh-catalog discovery. The live v0.6 response uses `searchResults[].entity`, and `modified_at` is sourced from `info.lastModified.time`. Normalize to unique URN-sorted records containing URN, title, and modified date, intersected with the target's related documents/related assets. The gateway's assessment-history normalization requires stable URNs and does not substitute fixture history after a live failure.

- [ ] **Step 5: Verify real write-back and the isolated acceptance target**

Run the hero assessment, call preview, confirm no document with this assessment-specific title or ID exists yet, and call confirmed publish. The local catalog may already contain unrelated or earlier target-related documents. Immediately after the first confirmed `save_document` result, refresh the cached MCP discovery with bounded readiness retry before requiring document search; do not rely on the fresh-catalog discovery performed at construction:

```python
import asyncio

assert publish_result.results[0].tool == "save_document"
assert publish_result.results[0].success is True
for attempt in range(5):
    await client.refresh_tools()
    if client.has_tool("search_documents"):
        break
    if attempt == 4:
        raise AssertionError("search_documents was not advertised after document seed")
    await asyncio.sleep(1)

history = await client.call("search_documents", {"query": f"LineageGuard {target_qualified_name}"})
assert history.get("searchResults")
```

Confirm `lineageguard.latestRisk`, `lineageguard.assessmentDate`, and `lineageguard.assessmentId` through a read-only GraphQL or DataHub CLI structured-property query using the definitions loaded in Task 4; Core 1.6 MCP `get_entities` does not expose dataset structured-property assignments reliably. Also retain the separate controlled live acceptance write described in Task 6; it must not alter the hero target.

- [ ] **Step 6: Run tests and commit**

Run: `uv run pytest tests/test_publication.py tests/test_assessment_routes.py -v && uv run pytest -q`

Expected: preview, direct-API confirmation rejection, stale-preview rejection, fixture simulation, full success, partial success, and history cases pass.

```powershell
git add services/api
git commit -m "feat: publish reviewed assessments to DataHub"
```

### Task 6: Automate local setup and live acceptance verification

**Files:**
- Create: `scripts/check-datahub-prereqs.ps1`
- Create: `scripts/start-datahub.ps1`
- Create: `scripts/load-northstar.ps1`
- Create: `scripts/verify-northstar.ps1`
- Create: `services/api/tests/integration/test_datahub_live.py`
- Modify: `services/api/pyproject.toml`
- Modify: `services/api/.env.example`

**Interfaces:**
- Consumes: Docker Desktop and environment variables.
- Produces: one-command repeatable local demo setup and an integration test proving live MCP read/write behavior.

- [ ] **Step 1: Write the skipped-by-default live test**

```python
# services/api/tests/integration/test_datahub_live.py
import asyncio
import os
import uuid
from datetime import date

import pytest

from lineageguard_api.domain import ChangeKind, MigrationChange, TableRef
from lineageguard_api.mcp_client import McpToolClient
from lineageguard_api.mcp_gateway import McpDataHubGateway

pytestmark = pytest.mark.skipif(os.getenv("LINEAGEGUARD_LIVE_DATAHUB") != "1", reason="set LINEAGEGUARD_LIVE_DATAHUB=1")


@pytest.mark.asyncio
async def test_live_orders_graph_and_controlled_write(live_gateway: McpDataHubGateway, live_tools) -> None:
    # Initial discovery requires core reads and enabled mutations, never
    # search_documents. Seed a unique, explicitly retained DataHub Document only
    # when that catalog-dependent tool is absent.
    available = await live_tools.refresh_tools()
    assert McpToolClient.required_tools(mutation_enabled=True, save_document_enabled=True, document_exists=False) <= available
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
    document = await live_tools.call("save_document", {"document_type": "Analysis", "title": f"LineageGuard MCP acceptance {artifact_id}", "content": f"Controlled live acceptance artifact {artifact_id}; safe to retain.", "related_assets": [acceptance[0].urn]})
    properties = await live_tools.call("add_structured_properties", {"entity_urns": [acceptance[0].urn], "property_values": {"urn:li:structuredProperty:lineageguard.latestRisk": ["low"], "urn:li:structuredProperty:lineageguard.assessmentDate": [assessment_date], "urn:li:structuredProperty:lineageguard.assessmentId": [f"acceptance-{artifact_id}"]}})

    assert document.get("success") is not False
    assert properties.get("success") is not False
    found = await live_tools.call("search_documents", {"query": f"LineageGuard MCP acceptance {artifact_id}"})
    expected_title = f"LineageGuard MCP acceptance {artifact_id}"
    assert any(
        isinstance(item.get("entity"), dict)
        and (item["entity"].get("name") == expected_title or item["entity"].get("title") == expected_title)
        for item in found.get("searchResults", [])
    )
```

Define `live_tools` and `live_gateway` in this integration module. They construct
`McpToolClient` with `uvx`, the sole package argument
`mcp-server-datahub@0.6.0`, GMS URL/token, and explicit mutation/save-document
flags. No global test fixture currently supplies them. After the property mutation,
query GMS at `http://localhost:8080/api/graphql` (optionally with the configured
bearer token), not the UI GraphQL endpoint on port 9002, and assert all three
property URNs and values on the isolated acceptance dataset.

- [ ] **Step 2: Implement read-only prerequisite checks**

`check-datahub-prereqs.ps1` must verify Docker is running, Docker Compose is available, `uv`/`uvx` exist, ports 5434/8080/9002 are free or owned by the expected containers, and Docker reports at least 8 GB available memory. Determine occupied-port ownership from `docker ps` published-port mappings because Windows reports Docker Desktop rather than the individual container PID. It must make no changes and exit nonzero with a specific message for each failure.

- [ ] **Step 3: Implement idempotent start and load scripts**

Every script sets `$ErrorActionPreference = 'Stop'` and uses a helper that checks
`$LASTEXITCODE` after each native command; PowerShell must not continue after a
failed Docker, uvx, dbt, ingestion, or test command. `start-datahub.ps1` first runs
the prerequisite check. If expected Core 1.6.0 GMS/frontend containers are already
healthy, it prints the URLs and skips quickstart. Otherwise it runs exact
`uvx --from "acryl-datahub==1.6.0" datahub docker quickstart --version v1.6.0`, polls
`http://localhost:8080/health` and the frontend for up to five minutes, and prints
the UI URL. It must never run `down`, `rm`, a reset, or volume deletion.

`load-northstar.ps1` starts only the demo PostgreSQL service with
`docker compose -f demo/compose.yaml up -d postgres`, waits for health, runs from
`demo/dbt` both `uvx --from "dbt-core==1.10.*" --with "dbt-postgres==1.9.*" dbt build --profiles-dir .`
and `dbt docs generate --profiles-dir .`, then from the repository root runs both
ingestions with `acryl-datahub[postgres,dbt]==1.6.0`, properties upsert with
`acryl-datahub==1.6.0`, and `seed_context.py` with exact 1.6.0. It stops immediately
on failure and never deletes generated artifacts or database/catalog state. Any
Compose inspection also uses `docker compose -f demo/compose.yaml ...` from the
repository root.

- [ ] **Step 4: Implement MCP graph and controlled-write verification**

`verify-northstar.ps1` sets `LINEAGEGUARD_LIVE_DATAHUB=1` only for the child test process so the opt-in cannot leak to later shell commands. The integration fixture itself supplies `DATAHUB_GMS_URL`, optional token, `TOOLS_IS_MUTATION_ENABLED=true`, `SAVE_DOCUMENT_TOOL_ENABLED=true`, and the configured parent title to the MCP child process. It first performs discovery with the Task 1 policy, accepts `search_documents` whether already present or absent, conditionally saves the unique seed shown above, then retries `refresh_tools()` up to five times before requiring document search.

```powershell
Push-Location services/api
cmd /d /s /c "set LINEAGEGUARD_LIVE_DATAHUB=1&& uv run pytest tests/integration/test_datahub_live.py -v -s -m integration"
Pop-Location
```

Register the `integration` marker in `pyproject.toml`. Correct `.env.example` to
use the settings prefix for application configuration:
`LINEAGEGUARD_DATAHUB_GMS_URL`, `LINEAGEGUARD_DATAHUB_GMS_TOKEN`,
`LINEAGEGUARD_DATAHUB_MCP_COMMAND`, and `LINEAGEGUARD_DATAHUB_MCP_PACKAGE`.
The MCP child environment remains the unprefixed `DATAHUB_GMS_*` contract.

- [ ] **Step 5: Run the complete live acceptance gate**

Run:

```powershell
.\scripts\check-datahub-prereqs.ps1
.\scripts\start-datahub.ps1
.\scripts\load-northstar.ps1
.\scripts\verify-northstar.ps1
```

Expected: the DataHub UI is available, ingestion succeeds, and the live test finds the database-qualified hero candidate, typed target field, canonical sorted evidence, per-asset ownership, the honest Core 1.6 quality limitation, and the model-input lineage edge. Initial discovery accepts a fresh catalog without `search_documents`; the test conditionally saves a unique document seed only when necessary and retries discovery refresh before requiring document search. It then performs a controlled real `save_document` plus structured-property write only against the isolated acceptance target and reads those values back through GMS GraphQL. The uniquely titled document is safely retained (DataHub document deletion is not assumed); the test verifies it by search and must never modify the hero target. A separate manual publish creates the hero document and target risk properties.

- [ ] **Step 6: Commit the Phase 2 deliverable**

```powershell
git add scripts services/api demo
git commit -m "test: automate live DataHub acceptance flow"
```

## Phase 2 Acceptance Gate

- `gateway_mode=mcp` performs every context read through the official MCP server,
  preserves the Phase 1 `DataHubGateway` signatures, and never falls back to
  fixture evidence after MCP construction, discovery, or tool-call failure.
- Discovery requires the four core reads unconditionally; it requires mutation
  tools only for enabled mutation flags and treats `search_documents` as
  catalog-state dependent. The live gate first seeds a DataHub Document and
  retries discovery refresh before it requires document search.
- MCP search returns `AssetCandidate` records with explicit database and qualified
  identity. It filters database/schema/name case-insensitively, marks exact only
  for one database- and schema-qualified result, and returns candidates through
  the shared deterministic sorter.
- MCP evidence retains each canonical `AssetRef`'s owner names, named quality
  checks, hop, criticality, and actual matched-field provenance. Target schema
  evidence is change-kind scoped: ADD COLUMN returns `target_field_type=None`
  when the new field is absent pre-migration; CHANGE_TYPE validates requested
  current-field evidence with a nonblank type and the selected target URN as its
  source; rename/drop evidence is optional but receives the same validation when
  supplied.
- Missing CHANGE_TYPE type evidence produces the existing deterministic `UNKNOWN`
  classification without copying `old_type` or returning 503. Contradictory
  supplied field/type/source evidence fails closed with
  `IntegrationUnavailableError`.
- Raw downstream MCP results pass through `canonicalize_affected_assets` before
  evidence construction. Duplicate/permuted URNs yield the same sorted canonical
  assets, counts, score inputs, and claims; identity or matched-field conflicts
  fail closed with `IntegrationUnavailableError`.
- Downstream, dashboard, ML, critical, owner, and quality values are all derived
  from canonical assets. No MCP summary count is used as a parallel source of
  truth.
- Prior assessment history carries unique sorted stable document URNs, and
  `prior_warning_count` exactly equals that list length. History, governance,
  and missing-lineage factor provenance remains sourceable under the Phase 1
  score contract.
- The Northstar Postgres/dbt environment is reproducible from committed files.
- DataHub displays source datasets, transformations, two dashboards, one ML
  model, owners, real named quality assertions, descriptions, and downstream
  lineage. MCP Core 1.6 does not expose reliable per-asset assertion names, so
  gateway `quality_checks` remain empty and quality coverage remains honestly zero.
- Recorded MCP tests cover database-qualified matching, quality/type/field
  provenance, duplicate/permuted canonicalization, conflict rejection, ADD
  COLUMN without a pre-existing field, missing/contradictory CHANGE_TYPE
  evidence, and history URNs; the live test verifies the real graph retains the
  same public evidence shape.
- The hero migration produces a live assessment without fixture fallback.
- Publication preview makes no changes.
- Confirmed publication creates a DataHub document and risk properties.
- History retrieves the published assessment by affected asset with stable
  document-URN provenance.
- A failed mutation produces `partial` or `failed`, never a false success.
