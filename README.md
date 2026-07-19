# LineageGuard

LineageGuard is a migration-safety instrument for data engineers. It turns a proposed supported SQL change into a reviewable blast-radius assessment: the risk, confidence, affected assets, known gaps, and safe rollout actions are visible before anyone changes a production table.

## Hero workflow

1. Select **Dangerous column rename** (`commerce.orders.customer_id` to `buyer_id`).
2. Analyze the metadata; LineageGuard resolves the asset and traces downstream lineage.
3. Review the high-risk outcome, including the Executive Revenue Dashboard, confidence, metadata gaps, and safety plan.
4. Open the exact publication preview, explicitly approve its digest, and publish only when the environment permits it.

The default fixture path simulates publication locally. It displays **No DataHub write occurred** and never contacts a DataHub instance.

## Why DataHub matters

SQL parsing describes the intended schema edit, but it cannot establish the business blast radius. DataHub supplies catalog identity, field/schema evidence, lineage, ownership/quality metadata, and historical assessments. In live mode, it is also the system that stores the reviewed assessment and structured properties.

## Architecture

The Next.js 16 client sends migration SQL to the FastAPI service on `127.0.0.1:8000`. The service parses/scorers are the authority for the assessment. Its gateway is selected at process start:

- `fixture` — reads the committed Northstar fixture and uses `FixturePublicationTools`, a local simulator.
- `mcp` — invokes the configured DataHub MCP server. Connection failures are typed HTTP 503 responses; the application never silently substitutes fixture evidence.

See [architecture.md](docs/submission/architecture.md) for tool-level boundaries.

## Supported SQL

`ALTER TABLE` operations for add column, rename column, drop column, and change type are supported. LineageGuard never executes submitted SQL. Unsupported statements return an actionable error.

## Safe local fixture quickstart

Prerequisites: Node.js/npm, Python/uv, and the repository dependencies already installed.

```powershell
.\scripts\start-lineageguard.ps1 -Mode fixture
```

Open `http://127.0.0.1:3000`. The script checks that ports 3000 and 8000 are free, starts only the local API and web app as hidden processes, waits for health endpoints, and prints exact cleanup PIDs. It does not start, stop, or mutate DataHub.

If those default ports belong to another local project, choose an explicit isolated pair rather than reusing it:

```powershell
.\scripts\start-lineageguard.ps1 -Mode fixture -ApiPort 8100 -WebPort 3100
```

## Live setup — read-only browser story by default

Live mode requires an already-running DataHub and a separately configured MCP connection. Keep the GMS token server-only; do not use `NEXT_PUBLIC_` for credentials.

```powershell
$env:LINEAGEGUARD_DATAHUB_GMS_URL = 'http://localhost:8080'
$env:LINEAGEGUARD_DATAHUB_MCP_COMMAND = 'uvx'
$env:LINEAGEGUARD_DATAHUB_MCP_PACKAGE = 'mcp-server-datahub@0.6.0'
.\scripts\start-lineageguard.ps1 -Mode mcp
```

Live browser testing stops at the publication preview. `LINEAGEGUARD_E2E_MODE=live-write` fails closed: controlled browser writes are unavailable until a dedicated isolated-target, document/search/property-readback harness is implemented and separately user-authorized. The existing isolated API integration acceptance is the only proven controlled-write path; it is not part of the normal demo or local gate.

## Northstar load

Northstar loading is a separate, potentially state-changing DataHub workflow. Do not run it merely to start the application.

```powershell
.\scripts\start-datahub.ps1
.\scripts\load-northstar.ps1
.\scripts\verify-northstar.ps1
```

The fixture demo does not require Docker, DataHub, or Northstar loading.

## Tests

```powershell
Set-Location services/api
uv run pytest -q
uv run ruff check src tests

Set-Location ../../apps/web
npm test
npm run lint
npm run build
$env:LINEAGEGUARD_E2E_MODE = 'fixture'
npx playwright test --project=fixture
```

The Playwright gate defaults to ports 8000/3000 and fails on a collision. For an explicit isolated local run, set both `LINEAGEGUARD_API_PORT=8100` and `LINEAGEGUARD_WEB_PORT=3100`; the API URL, web URL, and browser base URL remain derived from those two values.

Chromium is a one-time Playwright dependency. If it is not already installed, run `npx playwright install chromium` separately; that command downloads browser software and is intentionally not part of the repeatable local gate.

## Safety boundaries and limitations

- Fixture results are illustrative, explicitly simulated, and not live DataHub evidence.
- DataHub MCP failures return typed 503 errors; fixture fallback is prohibited.
- Publication requires a server-issued preview digest and explicit user confirmation.
- The local demo stack has **no enterprise authentication or authorization**. Do not expose it publicly as-is.
- Supported SQL and lineage interpretation are intentionally narrow; missing or zero lineage is uncertainty, not proof of safety.
- A repository remote, deployment, video recording/upload, Devpost submission, and live write each require separate human authorization.

## License

Licensed under the [Apache License, Version 2.0](LICENSE). The license text is included without an invented copyright-holder notice.
