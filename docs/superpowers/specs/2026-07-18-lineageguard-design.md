# LineageGuard Design Specification

**Date:** 2026-07-18  
**Status:** Approved in conversation; awaiting review of this written specification  
**Working title:** LineageGuard  
**Tagline:** Know what your database change will break before you deploy it.

## 1. Product Summary

LineageGuard is a metadata-aware migration safety agent built for the DataHub Hackathon. A data or database engineer submits a SQL schema migration, and LineageGuard uses DataHub's context graph to determine the likely downstream blast radius, identify affected owners and business assets, assign an explainable risk and confidence level, and produce an approval-ready migration safety plan.

After human review, LineageGuard publishes the assessment back into DataHub. The assessment becomes searchable organizational knowledge that future engineers and agents can use when evaluating related changes.

The hackathon version focuses on a polished, evidence-backed workflow rather than executing migrations or enforcing deployment gates.

## 2. Goals

- Make a proposed database change understandable before deployment.
- Use DataHub lineage, schemas, ownership, governance context, and quality signals as essential analysis inputs.
- Separate deterministic facts and scoring from AI-generated explanation.
- Give engineers a concrete rollout, validation, communication, and rollback plan.
- Preserve approved assessments inside DataHub for future retrieval.
- Demonstrate one complete workflow that can grow into a commercial change-control product.
- Deliver a credible submission within a 30-50 hour implementation budget.

## 3. Non-Goals

The first version will not:

- Execute migrations against production databases.
- Automatically block pull requests or deployments.
- Integrate fully with GitHub, GitLab, Slack, or Teams.
- Support arbitrary SQL or every database dialect.
- Send real owner notifications.
- Provide enterprise authentication, authorization, or multi-tenant isolation.
- Let an AI model modify DataHub metadata without human approval.
- Attempt to replace a database administrator's final judgment.

## 4. Primary User and Use Case

The primary user is a data engineer, database engineer, analytics engineer, or platform engineer preparing a schema migration.

The initial supported use case is a PostgreSQL-style `ALTER TABLE` migration affecting a known DataHub dataset. The engineer wants to know:

- What will this change?
- What downstream assets could break?
- Which business workflows are exposed?
- Who owns those assets?
- How complete is the available evidence?
- What is the safest way to roll out and validate the change?

## 5. Core User Journey

### 5.1 Submit the change

The user pastes a SQL migration or loads a saved example. LineageGuard parses the SQL and suggests a matching DataHub asset. The user confirms the asset when the match is ambiguous.

### 5.2 Interpret the migration

LineageGuard converts the parsed operation into a plain-language statement. Example:

> Renames `commerce.orders.customer_id` to `buyer_id`. Existing downstream queries that reference `customer_id` may fail.

### 5.3 Gather DataHub evidence

LineageGuard retrieves:

- Dataset and field schemas.
- Direct and indirect downstream lineage.
- Dashboards, charts, pipelines, and ML assets in the affected graph.
- Owners, domains, glossary terms, descriptions, tags, and criticality indicators.
- Available quality assertions or health signals.
- Previous LineageGuard assessments referring to related assets.

### 5.4 Produce the assessment

The result begins with a risk level, confidence level, and concise impact statement. It then presents:

- The interpreted change.
- Risk factors and supporting evidence.
- A compact blast-radius graph and affected-asset list.
- People whose review or notification is recommended.
- Unknown or incomplete metadata.
- A safe rollout, validation, and rollback checklist.

### 5.5 Review and publish

The user can edit the generated assessment. Publishing requires explicit confirmation. The approved assessment is saved into DataHub, and limited LineageGuard metadata is applied to the target asset when supported.

### 5.6 Retrieve prior knowledge

The assessment history view finds prior LineageGuard documents by target or affected asset. New analyses can include relevant prior findings as evidence, creating a small but useful operational memory loop.

## 6. Demonstration Environment

The fictional company is **Northstar Commerce**, an online retailer with a small, internally consistent data estate.

### 6.1 Source data

A lightweight PostgreSQL database contains synthetic records for:

- `commerce.customers`
- `commerce.orders`
- `commerce.products`
- `commerce.payments`
- `commerce.shipments`

### 6.2 Downstream assets

A small transformation project and synthetic DataHub entities create this principal lineage:

```text
commerce.orders
  -> analytics.stg_orders
      -> analytics.daily_revenue
          -> Executive Revenue Dashboard
      -> analytics.customer_lifetime_value
          -> Customer Insights Dashboard
          -> Customer Segmentation Model
```

The graph includes realistic owners, domains, descriptions, business terms, criticality labels, and quality checks. External dashboard and ML products do not need to run; their DataHub entities and metadata must be credible and inspectable.

### 6.3 Golden migrations

The main demonstration change is:

```sql
ALTER TABLE commerce.orders
RENAME COLUMN customer_id TO buyer_id;
```

LineageGuard should recommend an expand-and-contract rollout: add the replacement column, backfill it, keep both values synchronized temporarily, update and validate consumers, and remove the old column in a later release.

Additional examples prove that the system is not hardcoded:

- Low risk: add a nullable column.
- High risk: narrow a numeric type in a way that could truncate order values.
- Reduced confidence: analyze an asset with incomplete lineage.
- Operational concern: analyze an asset with no owner.
- Ambiguous input: match a table name found in more than one platform or schema.

## 7. Analysis Design

### 7.1 Deterministic SQL parsing

A real SQL parser produces a normalized change representation. The first version supports:

- Add column.
- Rename column.
- Drop column.
- Change column type.

Each parsed change contains the operation, table identifier, field identifier, old definition when available, new definition, and source SQL span. Unsupported or partially parsed SQL must be reported explicitly.

### 7.2 Asset resolution

The normalized table identifier is searched in DataHub. Exact platform, database, schema, and table matches are preferred. Ambiguous results require user confirmation and are never resolved silently.

### 7.3 Context collection

The analysis service uses the official DataHub MCP Server as the primary agent-facing integration. It gathers entity details, schema fields, lineage, ownership, governance context, quality signals, and prior assessment documents.

Context is normalized into an evidence package so every risk factor can retain its source asset or metadata reference.

### 7.4 Risk scoring

Risk is calculated deterministically on a 0-100 scale. Initial weighting:

- Change severity: 0-40.
- Downstream impact: 0-25.
- Business criticality: 0-15.
- Ownership and quality gaps: 0-10.
- Relevant historical warnings: 0-10.

Initial risk bands:

- 0-24: Low.
- 25-49: Medium.
- 50-74: High.
- 75-100: Critical.

Specific weights will be stored in configuration and covered by golden tests. The interface must explain which factors contributed to the score.

Missing metadata must not reduce risk merely because fewer dependencies were found. Instead, it lowers confidence and may add an uncertainty risk factor.

### 7.5 Confidence scoring

Confidence is separate from risk and reflects evidence completeness:

- Asset-match certainty.
- Schema completeness.
- Field-level lineage availability.
- Ownership and quality-metadata coverage.

The assessment must distinguish “low known impact” from “insufficient evidence to determine impact.”

### 7.6 AI reasoning

The AI receives only the normalized migration, deterministic scores, evidence package, and relevant prior assessments. It generates:

- Plain-language risk explanation.
- Likely failure modes grounded in the evidence.
- Rollout and compatibility recommendations.
- Validation queries or checks.
- Rollback conditions.
- Owner-review and communication recommendations.
- Explicit unknowns.

Asset counts, dependency relationships, owners, and scores come from deterministic processing. The AI may summarize them but may not invent or alter them.

Generated output must conform to a structured schema and be validated before display.

## 8. DataHub Read and Write Integration

### 8.1 Read operations

LineageGuard will visibly use DataHub for:

- Asset search and resolution.
- Entity and schema retrieval.
- Direct and multi-hop lineage traversal.
- Ownership, domain, description, tag, term, and criticality context.
- Quality or assertion signals.
- Search and retrieval of prior LineageGuard documents.

### 8.2 Write operations

Publishing an approved assessment will:

- Save a DataHub document containing the complete assessment.
- Record the target and affected DataHub asset identifiers in the document.
- Apply a LineageGuard assessment tag or equivalent marker.
- Update configured structured properties such as latest assessed risk, assessment date, and assessment identifier when the environment supports them.

All write operations happen only after explicit review and confirmation. Partial write failures must be reported item by item and must not be presented as a successful publish.

## 9. User Interface

LineageGuard is a focused workflow, not a general chat interface.

### 9.1 New assessment

- SQL editor.
- Suggested and confirmed DataHub target asset.
- Saved demonstration migrations.
- Analyze action.

### 9.2 Analysis progress

The application exposes meaningful progress stages: parsing, asset resolution, lineage retrieval, affected-asset analysis, owner and quality lookup, scoring, and report generation.

### 9.3 Risk assessment

The page leads with risk, confidence, and an impact statement, followed by:

- Proposed change.
- Risk evidence.
- Blast-radius graph and affected assets.
- Owners and recommended reviewers.
- Safe migration plan.
- Validation and rollback checklist.
- Evidence and unknowns.

### 9.4 Review and publish

The user can edit narrative fields, inspect the exact DataHub mutations to be made, and publish after confirmation.

### 9.5 Assessment history

History lists prior assessments by date, risk, target asset, and affected assets. Selecting one opens the DataHub-backed assessment.

## 10. Technical Architecture

### 10.1 Components

- **Web application:** Next.js and TypeScript for the user interface.
- **Analysis service:** Python service for SQL parsing, context normalization, scoring, AI orchestration, and validation.
- **Metadata platform:** Open-source DataHub.
- **Agent integration:** Official DataHub MCP Server.
- **Demo data:** PostgreSQL source tables plus a small transformation project and synthetic dashboard/ML metadata.
- **AI provider:** Configurable behind a small adapter; the final provider is an implementation-time decision.

### 10.2 Logical flow

```text
Browser
  -> LineageGuard web application
      -> analysis service
          -> SQL parser
          -> DataHub MCP Server
              -> open-source DataHub
          -> deterministic scoring
          -> AI reasoning adapter
      <- validated assessment
  -> human review
  -> DataHub MCP mutation tools
      -> document and metadata write-back
```

### 10.3 Persistence

Draft state may use lightweight application persistence. Approved assessments live in DataHub and are treated as the durable source of truth for history.

## 11. Failure and Safety Behavior

- Ambiguous asset matches require confirmation.
- Missing lineage lowers confidence and adds uncertainty; it never implies safety.
- Missing ownership is shown as operational risk and a remediation action.
- Unsupported SQL returns a precise unsupported-operation result.
- DataHub unavailability returns an integration error without fabricated fallback evidence.
- AI failure preserves deterministic results and permits regeneration.
- Invalid AI output is rejected by schema validation.
- Publishing previews the intended mutations and requires confirmation.
- Partial publication reports exactly what succeeded and failed.
- The application never executes the submitted migration.

## 12. Verification Strategy

### 12.1 Unit tests

- Supported SQL parsing and normalization.
- Unsupported and ambiguous SQL behavior.
- Asset matching and ambiguity rules.
- Risk and confidence scoring boundaries.
- Evidence normalization and deduplication.
- Generated-output schema validation.

### 12.2 Integration tests

- DataHub asset search and schema retrieval.
- Multi-hop lineage collection.
- Ownership and quality-signal retrieval.
- Document publication and metadata write-back.
- Retrieval of prior assessments.
- Partial mutation failure handling.

### 12.3 Golden end-to-end scenarios

- Nullable-column addition.
- Column rename with several downstream consumers.
- Numeric type narrowing.
- Missing lineage.
- Missing owner.
- Ambiguous asset.

Golden scenarios assert affected assets, risk band, confidence behavior, required warnings, and recommended safety-plan elements.

## 13. Submission Story

The three-minute demonstration follows one transformation:

1. Submit an apparently simple `customer_id` rename.
2. Reveal its downstream datasets, executive dashboards, ML asset, and owners through DataHub.
3. Explain the deterministic risk and evidence confidence.
4. Generate an actionable expand-and-contract migration plan.
5. Review and publish the assessment.
6. Open DataHub to show the durable document and metadata.
7. Show that a later assessment can retrieve the prior knowledge.

The primary competitive positioning is metadata-aware development and real agent work. LineageGuard goes beyond displaying lineage: it interprets a proposed change, evaluates the graph in that context, recommends an operational decision, and preserves the result.

## 14. Delivery Boundary and Stretch Goals

The core workflow takes priority over all integrations and expansions.

If the core is stable early enough, stretch work may include:

- Package a reusable migration-impact DataHub skill.
- Make a small upstream DataHub documentation or code contribution.
- Accept a migration diff from a repository without implementing full pull-request checks.
- Add a richer comparison against prior assessments.

GitHub enforcement, real notifications, broader SQL support, and production authentication remain roadmap items.

## 15. Open Implementation Decisions

These decisions should be resolved through short feasibility checks during planning:

- Exact SQL parser library and its PostgreSQL `ALTER TABLE` coverage.
- Exact DataHub document-to-asset association supported by the current MCP mutation tools.
- Structured properties versus tags for the latest risk summary.
- AI provider and model used for the public demonstration.
- Hosting strategy for a testable hackathon instance of open-source DataHub.
- Whether the event's supplied e-commerce metadata can be reused directly or is faster to adapt into Northstar Commerce.

None of these decisions changes the approved product workflow.

## 16. Reference Material

- DataHub Hackathon: https://datahub.devpost.com/
- Rules: https://datahub.devpost.com/rules
- Resources: https://datahub.devpost.com/resources
- Agent Context Kit: https://docs.datahub.com/docs/dev-guides/agent-context/agent-context
- DataHub Skills: https://docs.datahub.com/docs/dev-guides/agent-context/skills
- DataHub MCP Server: https://github.com/acryldata/mcp-server-datahub
