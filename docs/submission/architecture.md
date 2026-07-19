# Architecture and DataHub boundaries

```text
Browser (Next.js) -> FastAPI assessment API -> fixture gateway OR DataHub MCP
                                              -> assessment/review response
Browser <- exact preview and typed result  <- server remains publication authority
```

The browser can submit SQL, view evidence, edit a safety narrative, and approve an exact preview digest. It never receives DataHub credentials and never invokes MCP directly. `LINEAGEGUARD_DATAHUB_GMS_TOKEN` is server-only; a `NEXT_PUBLIC_` secret is prohibited.

## MCP reads

In MCP mode, LineageGuard requires these read tools before accepting the service as healthy:

| Tool | Purpose |
| --- | --- |
| `search` | Resolve the proposed table to candidate catalog assets. |
| `get_entities` | Confirm canonical identity and fetch metadata for target and descendants. |
| `list_schema_fields` | Read field/type evidence when the migration needs it. |
| `get_lineage` | Collect downstream lineage up to the requested depth. |
| `search_documents` | Discover related assessment documents when the MCP server advertises it. |

MCP/tool failures become the typed `integration_unavailable` HTTP 503 response. The API does not fall back to fixtures, cached evidence, or a fabricated assessment.

## Publication boundary

Publication is a server-side, human-confirmed workflow. It creates a digest for an exact mutation plan, consumes that digest once, and uses only:

| Tool | Purpose |
| --- | --- |
| `save_document` | Store the assessment document related to the target asset. |
| `add_structured_properties` | Write latest risk, assessment date, and assessment ID properties. |

In fixture mode, `FixturePublicationTools` simulates those calls in memory and returns `simulation: true`; no DataHub write happens. In MCP mode these are real mutations, so the normal live browser test stops before Publish. `LINEAGEGUARD_E2E_MODE=live-write` is intentionally disabled and fails closed until a dedicated isolated-target, document/search/property-readback browser harness exists and receives separate authorization. The existing isolated API integration acceptance is the only proven controlled-write path and verifies the returned document plus all three GMS structured-property values.

## Local process boundary

`scripts/start-lineageguard.ps1` defaults to the API/web pair `127.0.0.1:8000` and `127.0.0.1:3000`, fails on a collision, and can use an explicit isolated pair with `-ApiPort` and `-WebPort`. Playwright uses the matching `LINEAGEGUARD_API_PORT` and `LINEAGEGUARD_WEB_PORT` overrides. It never starts or modifies DataHub. The expected DataHub listeners (`5434`, `8080`, and `9002`) are outside that script's port checks.
