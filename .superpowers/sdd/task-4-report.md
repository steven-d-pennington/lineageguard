# Task 4 Report: Northstar Evidence Gateway

## Scope

Implemented the `DataHubGateway` protocol and a deterministic JSON-backed
`FixtureDataHubGateway` for the Northstar fixture. The adapter exposes stable
async `search_assets` and `collect_evidence` signatures.

## RED / GREEN evidence

1. RED: `uv run pytest tests/test_fixture_gateway.py -v -W error` failed at
   collection with `ModuleNotFoundError: No module named
   'lineageguard_api.fixture_gateway'` after the first real adapter tests were
   added.
2. GREEN: after adding the candidate model, gateway protocol, adapter, and
   fixture, the focused gateway suite passed: `5 passed in 0.16s`.
3. RED: after adding the runtime protocol-conformance test, the focused suite
   failed as expected with `TypeError: Instance and class checks can only be
   used with @runtime_checkable protocols`.
4. GREEN: adding `@runtime_checkable` to `DataHubGateway` produced `6 passed
   in 0.14s`.

## Exact fixture assertions

The real fixture is valid JSON and 88 lines (under 300). Its orders lineage
contains exactly 7 downstream assets: 2 dashboards, 1 ML model, 6 owned
assets, 1 critical asset (the Executive Revenue Dashboard), and 4 assets with
quality checks. The fixture contains one prior assessment referencing the
exact orders URN. Tests assert:

- the single exact commerce orders URN and `exact_match=True`;
- 7 downstream assets, 2 dashboards, and 1 ML model;
- owner coverage `6 / 7`, quality coverage `4 / 7`, one critical dashboard,
  field lineage for `customer_id`, and one previous warning;
- case-insensitive table/schema lookup and intentionally non-exact ambiguous
  lookup without a schema;
- unknown lineage state for archive orders with no descendants, without
  fabricating evidence;
- structural adapter conformance to `DataHubGateway`.

## Files

- `services/api/src/lineageguard_api/domain.py`
- `services/api/src/lineageguard_api/gateway.py`
- `services/api/src/lineageguard_api/fixture_gateway.py`
- `services/api/tests/fixtures/northstar_context.json`
- `services/api/tests/test_fixture_gateway.py`

## Verification

- `uv run pytest tests/test_fixture_gateway.py -v -W error` - 6 passed
- `uv run pytest -q -W error` - 36 passed
- `uv run ruff check src tests` - all checks passed
- JSON parse/count check - valid; 88 lines; required fixture counts confirmed
- `git diff --check` - clean

## Self-review and concerns

`critical_count` is computed from the same normalized affected assets used by
the evidence bundle, satisfying its invariant. Missing descendants return the
explicit unknown message and zero counts. The fixture adapter intentionally
does not invent a live DataHub behavior; it only deterministically normalizes
the supplied fixture. No known concerns.
