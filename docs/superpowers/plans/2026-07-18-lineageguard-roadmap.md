# LineageGuard Implementation Roadmap

The approved design is split into three independently testable plans because the product contains three substantial subsystems.

## Execution Order

1. [Analysis Core](./2026-07-18-lineageguard-analysis-core.md) — parses migrations, scores risk/confidence, generates grounded reports, and exposes a fixture-backed API.
2. [DataHub and Northstar Demo](./2026-07-18-lineageguard-datahub-demo.md) — adds the official MCP integration, live metadata graph, reviewed write-back, and history.
3. [Web Experience and Submission](./2026-07-18-lineageguard-web-submission.md) — builds the signature interface, structured AI option, browser verification, and submission materials.

Each plan has its own acceptance gate. Do not begin the next phase until the prior gate passes.

## Time Budget

| Phase | Target | Cut line |
| --- | ---: | --- |
| Analysis core | 10-12 hours | Required |
| DataHub and Northstar | 14-17 hours | Required |
| Web experience | 12-15 hours | Required |
| Submission hardening | 4-6 hours | Required |
| Open-source contribution | 3-5 hours | Stretch only after every gate passes |

Core target: **40-50 hours**. If execution trends above the budget, remove the optional OpenAI report adapter first and use the deterministic evidence-backed report; remove richer assessment-history comparison second. Do not cut live MCP read/write, the hero graph, explicit publication review, browser verification, or submission quality.

## Product Checkpoints

- **Checkpoint 1:** A migration submitted to the API returns a truthful fixture-backed assessment.
- **Checkpoint 2:** The same API returns the assessment from live DataHub and can publish it after confirmation.
- **Checkpoint 3:** The web application completes the full hero story and passes browser verification.
- **Checkpoint 4:** The repository, demo video script, public test path, and Devpost copy are ready.

## Decisions Locked by Planning

- PostgreSQL is the first supported SQL dialect.
- `pglast` provides the real PostgreSQL AST.
- DataHub MCP Server is the primary application integration.
- `save_document` preserves assessments; structured properties hold latest risk metadata.
- The Northstar estate uses PostgreSQL, dbt, synthetic dashboards, and one synthetic ML model.
- The web app uses Next.js 16 and a separate FastAPI service.
- AI narrative generation is adapter-based and must pass evidence-grounding validation.
- Public hosting requires separate user authorization and a cost/availability decision.
