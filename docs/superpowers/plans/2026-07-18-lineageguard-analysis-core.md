# LineageGuard Analysis Core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a working FastAPI service that parses supported PostgreSQL migrations, calculates explainable risk and confidence, assembles evidence-backed reports, and exposes a stable HTTP contract using a deterministic demo gateway.

**Architecture:** The service is a Python 3.12 package organized around small domain contracts, a PostgreSQL AST parser, deterministic scoring, a `DataHubGateway` protocol, and a report-generator protocol. Phase 1 uses a fixture-backed gateway so the entire analysis workflow is testable before a live DataHub instance exists; Phase 2 replaces that adapter without changing the application core.

**Tech Stack:** Python 3.12, FastAPI, Pydantic 2, pglast 7, httpx, pytest, pytest-asyncio, Ruff, uv

## Global Constraints

- Support only PostgreSQL-style add-column, rename-column, drop-column, and change-column-type operations.
- Never execute submitted SQL.
- Asset counts, lineage, owners, risk, and confidence are deterministic; AI may explain but may not invent them.
- Missing metadata lowers confidence and may add uncertainty risk within the capped ownership, quality, and lineage-uncertainty category; it never implies low risk.
- Ambiguous asset matches require explicit user selection.
- Unsupported SQL returns a precise unsupported-operation response.
- DataHub failures must never be replaced with fabricated live evidence.
- Approved assessments may be published only after a separate explicit publish request.
- Use Python `>=3.12,<3.14`; create the environment with `uv`, not the machine's Python 3.14 interpreter.
- Keep secrets in environment variables and exclude `.env` files from Git.

---

## File Structure

```text
services/api/
  pyproject.toml                         Python package, dependencies, test and lint configuration
  src/lineageguard_api/
    __init__.py                          Package marker
    app.py                               FastAPI construction and exception mapping
    settings.py                          Environment-backed settings
    domain.py                            Shared Pydantic contracts and enums
    errors.py                            Typed application errors
    migration_parser.py                  PostgreSQL AST to normalized migration changes
    scoring.py                           Deterministic risk and confidence engine
    gateway.py                           DataHubGateway protocol
    fixture_gateway.py                   Northstar fixture adapter for Phase 1
    report_generator.py                  ReportGenerator protocol and deterministic implementation
    orchestrator.py                      End-to-end analysis use case
    routes/
      health.py                          Health endpoint
      assessments.py                     Parse, analyze, and candidate-selection endpoints
  tests/
    fixtures/northstar_context.json      Stable evidence graph for golden tests
    test_health.py                       App bootstrap contract
    test_migration_parser.py             Supported and unsupported SQL behavior
    test_scoring.py                      Risk/confidence rules and boundaries
    test_fixture_gateway.py              Candidate matching and evidence normalization
    test_report_generator.py             Evidence-grounding contract
    test_orchestrator.py                 Golden analysis workflows
    test_assessment_routes.py            HTTP contract tests
```

### Task 1: Bootstrap the API and health contract

**Files:**
- Modify: `.gitignore` (preserve existing entries and add Python-local exclusions)
- Create: `services/api/pyproject.toml`
- Create: `services/api/src/lineageguard_api/__init__.py`
- Create: `services/api/src/lineageguard_api/app.py`
- Create: `services/api/src/lineageguard_api/routes/health.py`
- Create: `services/api/tests/test_health.py`

**Interfaces:**
- Consumes: Nothing.
- Produces: `lineageguard_api.app:create_app() -> FastAPI`; `GET /api/health -> {"status":"ok","service":"lineageguard-api"}`.

- [ ] **Step 1: Preserve `.gitignore`, create the package marker, and add package configuration and the failing health test**

If `.gitignore` already exists, extend it rather than replacing it. Add only the required Python-local exclusions (for example `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, and `.env`) while preserving every existing entry. Create the empty `services/api/src/lineageguard_api/__init__.py` package marker before dependency synchronization so test collection can resolve the package and fail specifically for the not-yet-created `lineageguard_api.app` module.

```toml
# services/api/pyproject.toml
[project]
name = "lineageguard-api"
version = "0.1.0"
requires-python = ">=3.12,<3.14"
dependencies = [
  "fastapi>=0.116,<1",
  "httpx>=0.28,<1",
  "pglast>=7.10,<8",
  "pydantic-settings>=2.10,<3",
  "uvicorn[standard]>=0.35,<1",
]

[dependency-groups]
dev = [
  "pytest>=8.4,<9",
  "pytest-asyncio>=1.1,<2",
  "ruff>=0.12,<1",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/lineageguard_api"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]

[tool.ruff]
line-length = 100
target-version = "py312"
```

```python
# services/api/tests/test_health.py
from fastapi.testclient import TestClient

from lineageguard_api.app import create_app


def test_health_reports_service_ready() -> None:
    response = TestClient(create_app()).get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "lineageguard-api"}
```

- [ ] **Step 2: Create the Python 3.12 environment and verify the test fails**

Run:

```powershell
uv python install 3.12
Set-Location services/api
uv sync --python 3.12
uv run pytest tests/test_health.py -v
```

Expected: collection fails with `ModuleNotFoundError` for `lineageguard_api.app`.

- [ ] **Step 3: Implement the minimal FastAPI application**

```python
# services/api/src/lineageguard_api/routes/health.py
from fastapi import APIRouter

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "lineageguard-api"}
```

```python
# services/api/src/lineageguard_api/app.py
from fastapi import FastAPI

from lineageguard_api.routes.health import router as health_router


def create_app() -> FastAPI:
    app = FastAPI(title="LineageGuard API", version="0.1.0")
    app.include_router(health_router)
    return app


app = create_app()
```

- [ ] **Step 4: Run the test and lint checks**

Run: `uv run pytest tests/test_health.py -v && uv run ruff check src tests`

Expected: one test passes and Ruff exits successfully.

- [ ] **Step 5: Commit the bootstrap**

```powershell
git add .gitignore services/api
git commit -m "feat: bootstrap LineageGuard analysis API"
```

### Task 2: Define domain contracts and parse supported migrations

**Files:**
- Create: `services/api/src/lineageguard_api/domain.py`
- Create: `services/api/src/lineageguard_api/errors.py`
- Create: `services/api/src/lineageguard_api/migration_parser.py`
- Create: `services/api/tests/test_migration_parser.py`

**Interfaces:**
- Consumes: Raw SQL string.
- Produces: `parse_migration(sql: str) -> list[MigrationChange]` using `ChangeKind`, `TableRef`, and `MigrationChange` from `domain.py`.

- [ ] **Step 1: Write tests for all four supported operations and one rejection**

```python
# services/api/tests/test_migration_parser.py
import pytest

from lineageguard_api.domain import ChangeKind
from lineageguard_api.errors import UnsupportedMigrationError
from lineageguard_api.migration_parser import parse_migration


@pytest.mark.parametrize(
    ("sql", "kind", "column", "new_column"),
    [
        ("ALTER TABLE commerce.orders ADD COLUMN notes text;", ChangeKind.ADD_COLUMN, "notes", None),
        ("ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;", ChangeKind.RENAME_COLUMN, "customer_id", "buyer_id"),
        ("ALTER TABLE commerce.orders DROP COLUMN customer_id;", ChangeKind.DROP_COLUMN, "customer_id", None),
        ("ALTER TABLE commerce.orders ALTER COLUMN total TYPE integer;", ChangeKind.CHANGE_TYPE, "total", None),
    ],
)
def test_parse_supported_change(sql: str, kind: ChangeKind, column: str, new_column: str | None) -> None:
    [change] = parse_migration(sql)

    assert change.kind is kind
    assert change.table.schema_name == "commerce"
    assert change.table.name == "orders"
    assert change.column == column
    assert change.new_column == new_column


def test_rejects_data_mutation_sql() -> None:
    with pytest.raises(UnsupportedMigrationError, match="Only ALTER TABLE schema changes"):
        parse_migration("DELETE FROM commerce.orders;")


def test_rejects_more_than_one_change_with_a_precise_message() -> None:
    with pytest.raises(UnsupportedMigrationError, match=r"^Exactly one schema change is supported per assessment\.$"):
        parse_migration(
            "ALTER TABLE commerce.orders ADD COLUMN notes text; "
            "ALTER TABLE commerce.orders DROP COLUMN customer_id;"
        )
```

- [ ] **Step 2: Run the parser tests and confirm they fail**

Run: `uv run pytest tests/test_migration_parser.py -v`

Expected: collection fails because `lineageguard_api.domain` does not exist.

- [ ] **Step 3: Add the normalized contracts**

```python
# services/api/src/lineageguard_api/domain.py
from enum import StrEnum

from pydantic import BaseModel, Field


class ChangeKind(StrEnum):
    ADD_COLUMN = "add_column"
    RENAME_COLUMN = "rename_column"
    DROP_COLUMN = "drop_column"
    CHANGE_TYPE = "change_type"


class TableRef(BaseModel):
    database: str | None = None
    schema_name: str | None = Field(default=None, alias="schema")
    name: str

    model_config = {"populate_by_name": True}


class MigrationChange(BaseModel):
    kind: ChangeKind
    table: TableRef
    column: str
    new_column: str | None = None
    old_type: str | None = None
    new_type: str | None = None
    nullable: bool | None = None
    source_sql: str
```

```python
# services/api/src/lineageguard_api/errors.py
class LineageGuardError(Exception):
    """Base class for expected application errors."""


class UnsupportedMigrationError(LineageGuardError):
    pass


class AmbiguousAssetError(LineageGuardError):
    pass


class IntegrationUnavailableError(LineageGuardError):
    pass
```

- [ ] **Step 4: Implement AST-based PostgreSQL parsing**

Use `pglast.parse_sql` and inspect `RenameStmt` or `AlterTableStmt`; do not classify operations from regular expressions. The implementation must normalize `RangeVar` into `TableRef`, map `AlterTableType.AT_AddColumn`, `AT_DropColumn`, and `AT_AlterColumnType`, and use `RawStream` only to render type nodes.

```python
# services/api/src/lineageguard_api/migration_parser.py
from pglast import ast, parse_sql
from pglast.enums import AlterTableType, ObjectType
from pglast.stream import RawStream

from lineageguard_api.domain import ChangeKind, MigrationChange, TableRef
from lineageguard_api.errors import UnsupportedMigrationError


def _table(relation: ast.RangeVar) -> TableRef:
    return TableRef(database=relation.catalogname, schema=relation.schemaname, name=relation.relname)


def parse_migration(sql: str) -> list[MigrationChange]:
    try:
        statements = parse_sql(sql)
    except Exception as exc:
        raise UnsupportedMigrationError(f"PostgreSQL could not parse the migration: {exc}") from exc

    changes: list[MigrationChange] = []
    for raw in statements:
        node = raw.stmt
        if isinstance(node, ast.RenameStmt) and node.renameType == ObjectType.OBJECT_COLUMN:
            changes.append(MigrationChange(
                kind=ChangeKind.RENAME_COLUMN,
                table=_table(node.relation),
                column=node.subname,
                new_column=node.newname,
                source_sql=sql[raw.stmt_location: raw.stmt_location + raw.stmt_len] if raw.stmt_len else sql,
            ))
            continue
        if not isinstance(node, ast.AlterTableStmt):
            raise UnsupportedMigrationError("Only ALTER TABLE schema changes are supported.")
        for command in node.cmds:
            if command.subtype == AlterTableType.AT_AddColumn:
                definition = command.def_
                changes.append(MigrationChange(
                    kind=ChangeKind.ADD_COLUMN,
                    table=_table(node.relation),
                    column=definition.colname,
                    new_type=RawStream()(definition.typeName),
                    nullable=not any(getattr(getattr(item, "contype", None), "name", None) == "CONSTR_NOTNULL" for item in definition.constraints),
                    source_sql=sql,
                ))
            elif command.subtype == AlterTableType.AT_DropColumn:
                changes.append(MigrationChange(kind=ChangeKind.DROP_COLUMN, table=_table(node.relation), column=command.name, source_sql=sql))
            elif command.subtype == AlterTableType.AT_AlterColumnType:
                changes.append(MigrationChange(
                    kind=ChangeKind.CHANGE_TYPE,
                    table=_table(node.relation),
                    column=command.name,
                    new_type=RawStream()(command.def_.typeName),
                    source_sql=sql,
                ))
            else:
                raise UnsupportedMigrationError(f"Unsupported ALTER TABLE operation: {command.subtype.name}")
    if not changes:
        raise UnsupportedMigrationError("No supported schema changes were found.")
    if len(changes) != 1:
        raise UnsupportedMigrationError("Exactly one schema change is supported per assessment.")
    return changes
```

- [ ] **Step 5: Run focused tests, correct AST-field differences against pglast 7, and keep the public contracts unchanged**

Run: `uv run pytest tests/test_migration_parser.py -v`

Expected: all six tests pass. If pglast 7 exposes a rendered node through a different field, adjust only the private parser implementation and add a regression assertion; do not change `MigrationChange`. Do not implement multi-change assessment: reject multiple SQL statements and multiple supported commands in one `ALTER TABLE` with the same precise error.

- [ ] **Step 6: Run the full suite and commit**

Run: `uv run pytest -q && uv run ruff check src tests`

Expected: all tests pass.

```powershell
git add services/api
git commit -m "feat: parse supported PostgreSQL migrations"
```

### Task 3: Calculate explainable risk and confidence

**Files:**
- Extend: `services/api/src/lineageguard_api/domain.py`
- Create: `services/api/src/lineageguard_api/scoring.py`
- Create: `services/api/tests/test_scoring.py`

**Interfaces:**
- Consumes: `MigrationChange`, `EvidenceBundle`.
- Produces: `score(change: MigrationChange, evidence: EvidenceBundle) -> ScoreCard`.

- [ ] **Step 1: Add failing scoring tests for danger and uncertainty**

```python
# services/api/tests/test_scoring.py
from lineageguard_api.domain import ChangeKind, EvidenceBundle, MigrationChange, TableRef
from lineageguard_api.scoring import score


def test_rename_with_business_consumers_is_high_risk() -> None:
    evidence = EvidenceBundle(target_urn="urn:orders", downstream_count=7, dashboard_count=2, ml_asset_count=1, critical_count=1, owner_coverage=0.8, quality_coverage=0.5, field_lineage_available=True)
    result = score(MigrationChange(kind=ChangeKind.RENAME_COLUMN, table=TableRef(schema="commerce", name="orders"), column="customer_id", new_column="buyer_id", source_sql="ALTER TABLE ..."), evidence)

    assert result.risk_label == "high"
    assert result.risk_score >= 50
    assert "rename_column" in {factor.code for factor in result.risk_factors}


def test_missing_lineage_reduces_confidence_instead_of_claiming_low_risk() -> None:
    evidence = EvidenceBundle(target_urn="urn:orders", downstream_count=0, dashboard_count=0, ml_asset_count=0, critical_count=0, owner_coverage=0.0, quality_coverage=0.0, field_lineage_available=False)
    result = score(MigrationChange(kind=ChangeKind.DROP_COLUMN, table=TableRef(schema="commerce", name="orders"), column="customer_id", source_sql="ALTER TABLE ..."), evidence)

    assert result.risk_label in {"high", "critical"}
    assert result.confidence_label == "low"
    assert "missing_lineage" in {factor.code for factor in result.risk_factors}


def test_nullable_addition_remains_low_risk_despite_many_consumers() -> None:
    evidence = EvidenceBundle(target_urn="urn:orders", downstream_count=7, dashboard_count=2, ml_asset_count=1, critical_count=1, owner_coverage=0.8, quality_coverage=0.5, field_lineage_available=True)
    result = score(MigrationChange(kind=ChangeKind.ADD_COLUMN, table=TableRef(schema="commerce", name="orders"), column="delivery_notes", new_type="text", nullable=True, source_sql="ALTER TABLE ..."), evidence)

    assert result.risk_label == "low"


def test_all_factor_points_stay_within_the_design_category_budget() -> None:
    evidence = EvidenceBundle(target_urn="urn:orders", downstream_count=99, dashboard_count=99, ml_asset_count=99, critical_count=99, owner_coverage=0.0, quality_coverage=0.0, field_lineage_available=False, prior_warning_count=99)
    result = score(MigrationChange(kind=ChangeKind.DROP_COLUMN, table=TableRef(schema="commerce", name="orders"), column="customer_id", source_sql="ALTER TABLE ..."), evidence)

    points = {factor.code: factor.points for factor in result.risk_factors}
    assert points["drop_column"] <= 40
    assert points["downstream_impact"] <= 25
    assert points["critical_assets"] <= 15
    assert points.get("governance_gap", 0) + points.get("missing_lineage", 0) <= 10
    assert points["history"] <= 10
    assert sum(points.values()) <= 100

```

- [ ] **Step 2: Run the tests and verify failure**

Run: `uv run pytest tests/test_scoring.py -v`

Expected: import failure for `EvidenceBundle` or `scoring`.

- [ ] **Step 3: Add evidence and score contracts**

```python
# append to services/api/src/lineageguard_api/domain.py
class AssetRef(BaseModel):
    urn: str
    name: str
    entity_type: str
    hop: int = 0
    owner_names: list[str] = Field(default_factory=list)
    critical: bool = False
    matched_field: str | None = None


class EvidenceBundle(BaseModel):
    target_urn: str
    target_name: str = ""
    affected_assets: list[AssetRef] = Field(default_factory=list)
    downstream_count: int
    dashboard_count: int
    ml_asset_count: int
    critical_count: int
    owner_coverage: float = Field(ge=0, le=1)
    quality_coverage: float = Field(ge=0, le=1)
    field_lineage_available: bool
    prior_warning_count: int = 0
    unknowns: list[str] = Field(default_factory=list)


class ScoreFactor(BaseModel):
    code: str
    label: str
    points: int
    evidence_urns: list[str] = Field(default_factory=list)


class ScoreCard(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    risk_label: str
    confidence_score: int = Field(ge=0, le=100)
    confidence_label: str
    risk_factors: list[ScoreFactor]
```

- [ ] **Step 4: Implement the scoring rules as named factors**

```python
# services/api/src/lineageguard_api/scoring.py
from lineageguard_api.domain import ChangeKind, EvidenceBundle, MigrationChange, ScoreCard, ScoreFactor

SEVERITY = {ChangeKind.ADD_COLUMN: 5, ChangeKind.RENAME_COLUMN: 25, ChangeKind.DROP_COLUMN: 40, ChangeKind.CHANGE_TYPE: 30}
MAX_DOWNSTREAM_IMPACT = 25
MAX_CRITICALITY = 15
MAX_GOVERNANCE_AND_UNCERTAINTY = 10
MAX_HISTORY = 10


def _label(value: int, bands: tuple[tuple[int, str], ...]) -> str:
    return next(label for ceiling, label in bands if value <= ceiling)


def score(change: MigrationChange, evidence: EvidenceBundle) -> ScoreCard:
    factors = [ScoreFactor(code=change.kind.value, label=f"Change severity: {change.kind.value}", points=SEVERITY[change.kind])]
    raw_impact = min(15, evidence.downstream_count * 2) + min(6, evidence.dashboard_count * 3) + min(4, evidence.ml_asset_count * 4)
    impact_multiplier = 0.2 if change.kind is ChangeKind.ADD_COLUMN and change.nullable is True else 1.0
    impact = min(MAX_DOWNSTREAM_IMPACT, round(raw_impact * impact_multiplier))
    if impact:
        factors.append(ScoreFactor(code="downstream_impact", label="Downstream business impact", points=impact, evidence_urns=[asset.urn for asset in evidence.affected_assets]))
    if evidence.critical_count:
        factors.append(ScoreFactor(code="critical_assets", label="Business-critical assets affected", points=min(MAX_CRITICALITY, evidence.critical_count * 5)))
    governance_gap = min(6, round((1 - evidence.owner_coverage) * 3 + (1 - evidence.quality_coverage) * 3))
    if governance_gap:
        factors.append(ScoreFactor(code="governance_gap", label="Ownership or quality coverage is incomplete", points=governance_gap))
    if not evidence.field_lineage_available:
        lineage_uncertainty = min(4, MAX_GOVERNANCE_AND_UNCERTAINTY - governance_gap)
        if lineage_uncertainty:
            factors.append(ScoreFactor(code="missing_lineage", label="Field-level lineage is unavailable", points=lineage_uncertainty))
    if evidence.prior_warning_count:
        factors.append(ScoreFactor(code="history", label="Prior related warnings exist", points=min(MAX_HISTORY, evidence.prior_warning_count * 5)))
    risk = sum(factor.points for factor in factors)
    confidence = 30 + (25 if evidence.field_lineage_available else 0) + round(evidence.owner_coverage * 20) + round(evidence.quality_coverage * 15) + (10 if evidence.target_urn else 0)
    return ScoreCard(
        risk_score=risk,
        risk_label=_label(risk, ((24, "low"), (49, "medium"), (74, "high"), (100, "critical"))),
        confidence_score=min(100, confidence),
        confidence_label=_label(min(100, confidence), ((49, "low"), (74, "medium"), (100, "high"))),
        risk_factors=factors,
    )
```

- [ ] **Step 5: Run boundary tests and commit**

Run: `uv run pytest tests/test_scoring.py -v && uv run pytest -q`

Expected: scoring tests and the full suite pass. The factor budgets must remain the approved allocation: change severity 0-40, downstream impact 0-25, business criticality 0-15, ownership/quality/lineage uncertainty combined 0-10, and history 0-10. The raw total must therefore be at most 100 before assigning the score; clipping is only defensive and must not hide an over-budget category.

```powershell
git add services/api
git commit -m "feat: score migration risk and evidence confidence"
```

### Task 4: Add the gateway boundary and Northstar fixture adapter

**Files:**
- Extend: `services/api/src/lineageguard_api/domain.py`
- Create: `services/api/src/lineageguard_api/gateway.py`
- Create: `services/api/src/lineageguard_api/fixture_gateway.py`
- Create: `services/api/tests/fixtures/northstar_context.json`
- Create: `services/api/tests/test_fixture_gateway.py`

**Interfaces:**
- Consumes: `TableRef`, selected asset URN, and `MigrationChange`.
- Produces: `DataHubGateway.search_assets(table) -> list[AssetCandidate]`; `collect_evidence(urn, change) -> EvidenceBundle`; later phases also implement `publish` and `history` on this protocol.

- [ ] **Step 1: Write failing candidate and evidence tests**

```python
# services/api/tests/test_fixture_gateway.py
from pathlib import Path

import pytest

from lineageguard_api.domain import ChangeKind, MigrationChange, TableRef
from lineageguard_api.fixture_gateway import FixtureDataHubGateway


@pytest.mark.asyncio
async def test_fixture_gateway_returns_exact_orders_match_and_business_impact() -> None:
    gateway = FixtureDataHubGateway(Path("tests/fixtures/northstar_context.json"))
    candidates = await gateway.search_assets(TableRef(schema="commerce", name="orders"))
    evidence = await gateway.collect_evidence(candidates[0].urn, MigrationChange(kind=ChangeKind.RENAME_COLUMN, table=TableRef(schema="commerce", name="orders"), column="customer_id", new_column="buyer_id", source_sql="ALTER TABLE ..."))

    assert [candidate.urn for candidate in candidates] == ["urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)"]
    assert evidence.dashboard_count == 2
    assert evidence.ml_asset_count == 1
    assert evidence.downstream_count == 7
```

- [ ] **Step 2: Run the test and verify failure**

Run: `uv run pytest tests/test_fixture_gateway.py -v`

Expected: import failure for `FixtureDataHubGateway`.

- [ ] **Step 3: Define the gateway protocol and candidate contract**

```python
# append to domain.py
class AssetCandidate(BaseModel):
    urn: str
    name: str
    platform: str
    qualified_name: str
    exact_match: bool
```

```python
# services/api/src/lineageguard_api/gateway.py
from typing import Protocol

from lineageguard_api.domain import AssetCandidate, EvidenceBundle, MigrationChange, TableRef


class DataHubGateway(Protocol):
    async def search_assets(self, table: TableRef) -> list[AssetCandidate]: ...
    async def collect_evidence(self, urn: str, change: MigrationChange) -> EvidenceBundle: ...
```

- [ ] **Step 4: Create the complete Northstar fixture**

The JSON must contain the exact orders URN, seven downstream assets, two assets with `entity_type: "dashboard"`, one with `entity_type: "mlModel"`, owners on at least six assets, one critical dashboard, field-level lineage for `customer_id`, quality coverage on at least half the assets, and one prior assessment referencing the orders URN. Keep the fixture under 300 lines and assert those counts in the test.

```json
{
  "assets": [
    {
      "urn": "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)",
      "name": "orders",
      "platform": "postgres",
      "qualified_name": "northstar.commerce.orders",
      "schema": "commerce",
      "fields": ["order_id", "customer_id", "order_total", "created_at"]
    }
  ],
  "lineage": {
    "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)": []
  },
  "prior_assessments": []
}
```

- [ ] **Step 5: Implement fixture search and evidence normalization**

```python
# services/api/src/lineageguard_api/fixture_gateway.py
import json
from pathlib import Path

from lineageguard_api.domain import AssetCandidate, AssetRef, EvidenceBundle, MigrationChange, TableRef


class FixtureDataHubGateway:
    def __init__(self, path: Path) -> None:
        self.data = json.loads(path.read_text(encoding="utf-8"))

    async def search_assets(self, table: TableRef) -> list[AssetCandidate]:
        matches = [asset for asset in self.data["assets"] if asset["name"].lower() == table.name.lower() and (table.schema_name is None or asset["schema"].lower() == table.schema_name.lower())]
        return [AssetCandidate(urn=asset["urn"], name=asset["name"], platform=asset["platform"], qualified_name=asset["qualified_name"], exact_match=True) for asset in matches]

    async def collect_evidence(self, urn: str, change: MigrationChange) -> EvidenceBundle:
        descendants = self.data["lineage"].get(urn, [])
        assets = [AssetRef.model_validate(item) for item in descendants]
        owned = sum(bool(asset.owner_names) for asset in assets)
        quality = sum(bool(item.get("quality_checks")) for item in descendants)
        return EvidenceBundle(
            target_urn=urn,
            target_name=next(asset["qualified_name"] for asset in self.data["assets"] if asset["urn"] == urn),
            affected_assets=assets,
            downstream_count=len(assets),
            dashboard_count=sum(asset.entity_type == "dashboard" for asset in assets),
            ml_asset_count=sum(asset.entity_type == "mlModel" for asset in assets),
            critical_count=sum(asset.critical for asset in assets),
            owner_coverage=owned / len(assets) if assets else 0,
            quality_coverage=quality / len(assets) if assets else 0,
            field_lineage_available=any(item.get("matched_field") == change.column for item in descendants),
            prior_warning_count=sum(urn in item["asset_urns"] for item in self.data["prior_assessments"]),
            unknowns=[] if descendants else ["No downstream lineage was returned."],
        )
```

- [ ] **Step 6: Run gateway tests and commit**

Run: `uv run pytest tests/test_fixture_gateway.py -v && uv run pytest -q`

Expected: gateway and full suite pass.

```powershell
git add services/api
git commit -m "feat: add Northstar evidence gateway"
```

### Task 5: Orchestrate analysis and generate an evidence-grounded report

**Files:**
- Extend: `services/api/src/lineageguard_api/domain.py`
- Create: `services/api/src/lineageguard_api/report_generator.py`
- Create: `services/api/src/lineageguard_api/orchestrator.py`
- Create: `services/api/tests/test_report_generator.py`
- Create: `services/api/tests/test_orchestrator.py`

**Interfaces:**
- Consumes: SQL, optional selected URN, `DataHubGateway`, `ReportGenerator`.
- Produces: `AnalysisOrchestrator.analyze(sql: str, selected_urn: str | None) -> AnalyzeResult` with either candidates requiring confirmation or a completed assessment.

- [ ] **Step 1: Write failing golden-path and ambiguity tests**

```python
# services/api/tests/test_orchestrator.py
from pathlib import Path

import pytest

from lineageguard_api.fixture_gateway import FixtureDataHubGateway
from lineageguard_api.orchestrator import AnalysisOrchestrator
from lineageguard_api.report_generator import DeterministicReportGenerator


@pytest.mark.asyncio
async def test_analyze_rename_returns_high_risk_expand_contract_plan() -> None:
    service = AnalysisOrchestrator(FixtureDataHubGateway(Path("tests/fixtures/northstar_context.json")), DeterministicReportGenerator())
    result = await service.analyze("ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;", selected_urn=None)

    assert result.status == "complete"
    assert result.assessment.score.risk_label == "high"
    assert any("retain" in step.lower() for step in result.assessment.rollout_steps)
    assert all(claim.evidence_urns for claim in result.assessment.claims)
```

- [ ] **Step 2: Run the test and verify failure**

Run: `uv run pytest tests/test_orchestrator.py -v`

Expected: import failure for `orchestrator`.

- [ ] **Step 3: Add assessment contracts**

```python
# append to domain.py
class EvidenceClaim(BaseModel):
    text: str
    evidence_urns: list[str]


class Assessment(BaseModel):
    id: str
    change: MigrationChange
    target_urn: str
    score: ScoreCard
    summary: str
    claims: list[EvidenceClaim]
    rollout_steps: list[str]
    validation_steps: list[str]
    rollback_conditions: list[str]
    recommended_reviewers: list[str]
    unknowns: list[str]
    evidence: EvidenceBundle


class AnalyzeResult(BaseModel):
    status: str
    candidates: list[AssetCandidate] = Field(default_factory=list)
    assessment: Assessment | None = None
```

- [ ] **Step 4: Implement a deterministic report generator and orchestration**

```python
# services/api/src/lineageguard_api/report_generator.py
from typing import Protocol

from lineageguard_api.domain import Assessment, ChangeKind, EvidenceBundle, MigrationChange, ScoreCard


class ReportGenerator(Protocol):
    async def generate(self, change: MigrationChange, evidence: EvidenceBundle, score: ScoreCard) -> dict[str, object]: ...


class DeterministicReportGenerator:
    async def generate(self, change: MigrationChange, evidence: EvidenceBundle, score: ScoreCard) -> dict[str, object]:
        owners = sorted({owner for asset in evidence.affected_assets for owner in asset.owner_names})
        templates = {
            ChangeKind.ADD_COLUMN: {"rollout_steps": ["Deploy the nullable column without changing existing writers.", "Update consumers that need the new value in a compatible release."], "validation_steps": ["Confirm the new column is nullable and existing writes continue."], "rollback_conditions": ["Rollback if the deployment changes existing write behavior."]},
            ChangeKind.RENAME_COLUMN: {"rollout_steps": ["Add the replacement column while retaining the original column.", "Backfill and synchronize both columns.", "Update and validate downstream consumers.", "Remove the original column in a later migration."], "validation_steps": ["Compare row counts before and after the change.", "Validate null rates and customer joins.", "Verify affected dashboard totals."], "rollback_conditions": ["Rollback if downstream validation fails or totals diverge."]},
            ChangeKind.DROP_COLUMN: {"rollout_steps": ["Deprecate the column and remove every confirmed consumer before dropping it.", "Drop the column only in a later approved release."], "validation_steps": ["Prove no consumer still references the column before removal."], "rollback_conditions": ["Restore the column or halt if a consumer reference is detected."]},
            ChangeKind.CHANGE_TYPE: {"rollout_steps": ["Validate existing values against the target type before changing it.", "Deploy a compatible conversion and update dependent consumers."], "validation_steps": ["Check conversion errors, truncation, and downstream query results."], "rollback_conditions": ["Rollback if conversion loses values or consumer validation fails."]},
        }[change.kind]
        return {
            "summary": f"{score.risk_label.title()} risk: {change.kind.value} affects {evidence.downstream_count} downstream assets.",
            "claims": [{"text": f"{asset.name} is {asset.hop} hop(s) downstream.", "evidence_urns": [asset.urn]} for asset in evidence.affected_assets],
            **templates,
            "recommended_reviewers": owners,
            "unknowns": evidence.unknowns,
        }
```

```python
# services/api/src/lineageguard_api/orchestrator.py
from uuid import uuid4

from lineageguard_api.domain import AnalyzeResult, Assessment
from lineageguard_api.gateway import DataHubGateway
from lineageguard_api.migration_parser import parse_migration
from lineageguard_api.report_generator import ReportGenerator
from lineageguard_api.scoring import score


class AnalysisOrchestrator:
    def __init__(self, gateway: DataHubGateway, reports: ReportGenerator) -> None:
        self.gateway = gateway
        self.reports = reports

    async def analyze(self, sql: str, selected_urn: str | None) -> AnalyzeResult:
        [change] = parse_migration(sql)
        candidates = await self.gateway.search_assets(change.table)
        if selected_urn is None and len(candidates) != 1:
            return AnalyzeResult(status="needs_asset_confirmation", candidates=candidates)
        target_urn = selected_urn or candidates[0].urn
        evidence = await self.gateway.collect_evidence(target_urn, change)
        score_card = score(change, evidence)
        narrative = await self.reports.generate(change, evidence, score_card)
        assessment = Assessment(id=str(uuid4()), change=change, target_urn=target_urn, score=score_card, evidence=evidence, **narrative)
        return AnalyzeResult(status="complete", assessment=assessment)
```

- [ ] **Step 5: Add operation-specific report templates, report validation tests, and run the complete core suite**

The report test must deliberately return a claim with an empty `evidence_urns` list and assert Pydantic validation rejects it after adding `min_length=1` to `EvidenceClaim.evidence_urns`. Add a parameterized test covering every `ChangeKind`; assert the chosen rollout template contains an operation-specific expected action and that only a rename uses the expand-and-contract wording. The deterministic generator must branch on `change.kind`, using distinct rollout, validation, and rollback templates for add-column, rename-column, drop-column, and change-type operations; it must never return a rename-only plan for another operation.

Run: `uv run pytest tests/test_report_generator.py tests/test_orchestrator.py -v && uv run pytest -q`

Expected: all tests pass.

- [ ] **Step 6: Commit the orchestration core**

```powershell
git add services/api
git commit -m "feat: orchestrate evidence-backed migration assessments"
```

### Task 6: Expose the stable assessment HTTP API

**Files:**
- Create: `services/api/src/lineageguard_api/settings.py`
- Create: `services/api/src/lineageguard_api/routes/assessments.py`
- Modify: `services/api/src/lineageguard_api/app.py`
- Create: `services/api/tests/test_assessment_routes.py`
- Create: `services/api/.env.example`

**Interfaces:**
- Consumes: `POST /api/assessments/analyze` with `{sql, selected_urn?}`.
- Produces: HTTP 200 `AnalyzeResult`; HTTP 422 for unsupported SQL; fixture mode configured by `LINEAGEGUARD_GATEWAY_MODE=fixture` and `LINEAGEGUARD_FIXTURE_PATH`.

- [ ] **Step 1: Write failing route tests for complete and unsupported results**

```python
# services/api/tests/test_assessment_routes.py
from fastapi.testclient import TestClient

from lineageguard_api.app import create_app


def test_analyze_route_returns_complete_assessment() -> None:
    response = TestClient(create_app()).post("/api/assessments/analyze", json={"sql": "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;"})

    assert response.status_code == 200
    assert response.json()["status"] == "complete"
    assert response.json()["assessment"]["score"]["risk_label"] == "high"


def test_analyze_route_rejects_data_change_sql() -> None:
    response = TestClient(create_app()).post("/api/assessments/analyze", json={"sql": "DELETE FROM commerce.orders;"})

    assert response.status_code == 422
    assert response.json()["code"] == "unsupported_migration"


def test_analyze_route_rejects_multiple_changes_precisely() -> None:
    response = TestClient(create_app()).post(
        "/api/assessments/analyze",
        json={"sql": "ALTER TABLE commerce.orders ADD COLUMN notes text; ALTER TABLE commerce.orders DROP COLUMN customer_id;"},
    )

    assert response.status_code == 422
    assert response.json() == {"code": "unsupported_migration", "message": "Exactly one schema change is supported per assessment."}
```

- [ ] **Step 2: Run the route tests and verify failure**

Run: `uv run pytest tests/test_assessment_routes.py -v`

Expected: 404 for the unimplemented route.

- [ ] **Step 3: Add settings, dependency construction, the route, and typed error mapping**

```python
# services/api/src/lineageguard_api/settings.py
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    gateway_mode: str = "fixture"
    fixture_path: Path = Path("tests/fixtures/northstar_context.json")
    model_config = SettingsConfigDict(env_prefix="LINEAGEGUARD_", env_file=".env", extra="ignore")
```

```python
# services/api/src/lineageguard_api/routes/assessments.py
from fastapi import APIRouter, Request
from pydantic import BaseModel

from lineageguard_api.domain import AnalyzeResult

router = APIRouter(prefix="/api/assessments")


class AnalyzeRequest(BaseModel):
    sql: str
    selected_urn: str | None = None


@router.post("/analyze", response_model=AnalyzeResult)
async def analyze(payload: AnalyzeRequest, request: Request) -> AnalyzeResult:
    return await request.app.state.orchestrator.analyze(payload.sql, payload.selected_urn)
```

Update `create_app()` to construct `Settings`, `FixtureDataHubGateway`, and `AnalysisOrchestrator`, include the assessment router, and register an exception handler that maps `UnsupportedMigrationError` to status 422 with `{"code":"unsupported_migration","message":str(exc)}`.

- [ ] **Step 4: Add explicit fixture environment documentation**

```dotenv
# services/api/.env.example
LINEAGEGUARD_GATEWAY_MODE=fixture
LINEAGEGUARD_FIXTURE_PATH=tests/fixtures/northstar_context.json
```

- [ ] **Step 5: Run all service verification**

Run:

```powershell
Set-Location services/api
uv run pytest -q
uv run ruff check src tests
uv run uvicorn lineageguard_api.app:app --host 127.0.0.1 --port 8000
```

Expected: all tests pass, Ruff exits successfully, and `http://127.0.0.1:8000/api/health` returns the health contract. Stop the server after the manual check.

- [ ] **Step 6: Commit the Phase 1 deliverable**

```powershell
git add services/api
git commit -m "feat: expose migration assessment API"
```

## Phase 1 Final-Review Corrections

This correction section supersedes any earlier illustrative contract or implementation
snippet in this plan where the behavior differs. It is part of the Phase 1 public
contract and remains the adapter boundary for Phase 2.

### Migration and candidate resolution

- `ADD COLUMN ... NOT NULL` is detected from PostgreSQL `CONSTR_NOTNULL` constraints;
  a missing AST constraint list means the new column is nullable.
- Nullable additions retain the low-severity compatible path. Required additions use a
  higher severity factor and a staged plan: introduce a compatible nullable column,
  backfill it, validate writers and consumers, then enforce `NOT NULL` in a later
  release. A required addition with unknown evidence must not be labeled low risk.
- Fixture assets and `AssetCandidate` carry an explicit `database`. `search_assets`
  case-insensitively matches a supplied table database before schema/name selection.
  A schema-only suggestion is not marked `exact_match`; a database-qualified migration
  that has no candidate must never collect evidence from a different database.
- `AnalyzeResult` has three valid shapes: `complete`,
  `needs_asset_confirmation` with at least two viable candidates, and the recoverable
  `asset_not_found` outcome with no candidates, no assessment, and a nonblank message.

### Canonical evidence contract

- `AssetRef` preserves `quality_checks` with the asset that supplied them.
  `EvidenceBundle` validates its downstream, dashboard, ML, critical, owner-coverage,
  and quality-coverage values against canonical normalized `affected_assets` before
  scoring. Zero affected assets have zero ownership and quality coverage.
- Target schema types are represented by `FieldTypeEvidence(field_name, data_type,
  source_urn)`. The source URN must equal the evidence target URN. The fixture gateway
  resolves this evidence from target-field records and the orchestrator copies it to
  `MigrationChange.old_type` only for a type-change assessment.
- Numeric type classification is deterministic: narrowing receives a 40-point severity
  factor, widening 15, unchanged numeric capacity 20, and unclassifiable type changes
  retain the generic 30. Existing change severities remain within the approved 0-40
  budget; all categories still sum to a raw maximum of 100.
- Unknowns are deterministic and explicit: no downstream lineage first, missing
  field-level lineage, then incomplete owner metadata and incomplete quality metadata.
  For zero descendants, owner and quality coverage are reported as unavailable rather
  than silently treated as complete.

### API and report behavior

- `IntegrationUnavailableError` maps to HTTP 503 with the stable body shape
  `{\"code\": \"integration_unavailable\", \"message\": \"...\"}`. Fixture and
  live/MCP evidence remain distinct; unavailability never receives fabricated evidence.
- Reports summarize the real normalized change in plain language rather than enum text:
  table, affected column, replacement column, nullability, and target type are included
  whenever the operation supplies them. Numeric narrowing and widening use distinct
  rollout and validation guidance.

### Corrected acceptance checks

- Test all four supported migrations plus nullable and required additions, database
  qualification, typed no-match, canonical evidence mismatch rejection, integration
  503, target field-type provenance, numeric narrowing/widening, unknowns, and
  plain-language summaries.
- Run `uv run pytest -q -W error`, `uv run ruff check src tests`, fixture JSON parsing
  with required Northstar counts and fewer than 300 lines, plus real HTTP health, hero,
  no-match, and controlled 503 requests before Phase 1 is accepted.

## Phase 1 Follow-up Corrections

This section further refines the canonical evidence contract after the final-review
re-review. It supersedes any earlier illustrative behavior that would allow these
states to be silently normalized or unsourced.

- Before copying a target field type into `MigrationChange.old_type`, the
  orchestrator compares `FieldTypeEvidence.field_name` with the requested change
  column case-insensitively. A mismatch raises `IntegrationUnavailableError` with
  the expected and received field names; type classification must not proceed from
  a different field's schema evidence.
- Gateway adapters normalize lineage through the reusable
  `gateway_canonicalizer.py` boundary. Repeated descendant URNs are coalesced by
  minimum hop, merged owner and quality sets, and logical-OR criticality, then
  sorted by URN. Conflicting asset identity or matched-field metadata fails closed
  with `IntegrationUnavailableError`. Candidate choices are sorted
  deterministically before return.
- `EvidenceBundle` rejects duplicate affected-asset URNs so adapters cannot submit
  uncanonicalized lineage after aggregate counts have been computed.
- Historical warnings carry their unique prior-assessment document URNs. The
  warning count must exactly equal that provenance list, and the fixture refuses a
  related history record without a stable document URN. History, governance-gap,
  and missing-lineage score factors expose the document or asset URNs that support
  them.

### Follow-up acceptance checks

- A mismatched target type field returns the precise `IntegrationUnavailableError`
  before `old_type` is copied.
- Duplicate and permuted descendant input produces the same canonical affected
  assets, downstream count, score, and report claims; conflicting identity or field
  metadata is rejected.
- Duplicate `EvidenceBundle` assets and inconsistent/duplicate prior-assessment
  provenance are rejected. Fixture history exposes a stable document URN, and all
  three evidence-derived score factors expose their source URNs.

## Phase 1 Acceptance Gate

Run from `services/api`:

```powershell
uv run pytest -q
uv run ruff check src tests
```

Expected outcomes:

- Every supported golden migration parses into the normalized contract.
- Unsupported DML is rejected without execution.
- The hero rename returns a high-risk assessment with seven affected assets.
- Missing lineage lowers confidence and remains visibly risky.
- Every narrative claim contains at least one evidence URN.
- The HTTP API runs completely in fixture mode without a DataHub installation.
