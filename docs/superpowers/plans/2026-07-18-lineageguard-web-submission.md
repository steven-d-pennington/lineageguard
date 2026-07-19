# LineageGuard Web Experience and Submission Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the polished LineageGuard web workflow, optional structured AI report generation, complete browser verification, and hackathon-ready documentation and demo artifacts.

**Architecture:** A Next.js 16 App Router frontend consumes the stable FastAPI contract and keeps the workflow explicit: submit, observe evidence collection, inspect risk, review mutations, and publish. Visual design uses a database-change “trace” as the signature element rather than a generic card dashboard; the API retains all scoring and metadata authority.

**Tech Stack:** Node.js 22.12+, Next.js 16, React 19, TypeScript 5, Tailwind CSS 4 plus CSS custom properties, Vitest 5, Testing Library, Playwright, FastAPI, httpx

## Global Constraints

- Complete the Analysis Core plan before starting; complete live DataHub read/write tasks before the publication UI acceptance gate.
- The primary user is a database, data, analytics, or platform engineer reviewing a migration.
- The UI is a focused workflow, not a general chat interface.
- Lead with risk, confidence, and impact; expose DataHub evidence for every important claim.
- Use active, consistent actions: `Analyze change`, `Review publication`, and `Publish assessment`.
- Preserve a human approval step before every DataHub mutation; publish only the exact server-issued preview digest after explicit confirmation.
- Missing lineage must appear as reduced confidence and uncertainty, never as safety.
- Provide visible keyboard focus, reduced-motion support, 360 px responsive behavior, and WCAG AA contrast.
- Never put secrets in `NEXT_PUBLIC_*` variables.
- Use the exact Northstar hero migration and counts from the accepted live graph; update fixture counts only when live verification proves a different graph.
- Do not deploy or incur hosting cost without separate user authorization.

---

## Visual Direction

**Subject:** A change-control instrument for engineers evaluating the path from one SQL statement to business consequences.

**Single job:** Make a proposed migration's blast radius and safe rollout obvious enough to approve or reject.

**Palette:**

- Porcelain `#F2F5F6` — main working surface.
- Carbon `#172126` — text and navigation.
- Blueprint `#315CFF` — selected evidence and lineage trace.
- Signal amber `#D98216` — incomplete evidence and medium risk.
- Fault red `#B8322A` — high/critical risk.
- Verified teal `#08766D` — confirmed checks and successful publication.

**Typography:** `Barlow Condensed` for compact operational headings, `IBM Plex Sans` for body/interface text, and `IBM Plex Mono` for SQL, scores, identifiers, and evidence labels. Bundle fonts through npm or `next/font`; do not depend on runtime font downloads.

**Layout:** A narrow control rail holds the SQL change while a wide evidence surface follows the change downward through the graph. Results use rules, aligned columns, and deliberate whitespace instead of a grid of interchangeable rounded cards.

**Signature:** The **blast-radius trace** is a continuous blueprint-colored line beginning at the changed column, branching through affected assets, and terminating at business outcomes. During analysis it illuminates one verified segment at a time; with reduced motion it appears fully rendered.

**Self-critique:** The first concept used cream, serif headlines, and terracotta, which would resemble a common generated editorial theme. The revised cool technical palette, condensed industrial type, and database trace are specific to migration safety. Boldness is concentrated in the trace; surrounding controls remain quiet.

## File Structure

```text
apps/web/
  package.json
  next.config.ts
  vitest.config.ts
  playwright.config.ts
  src/app/
    layout.tsx                          Fonts, metadata, application shell
    page.tsx                            New-assessment workflow
    globals.css                         Tokens, typography, accessibility, trace styling
    history/page.tsx                    Published assessment history
  src/components/
    app-shell.tsx                       Header, navigation, environment indicator
    migration-editor.tsx                SQL input and saved examples
    analysis-progress.tsx               Evidence-collection trace state
    risk-header.tsx                     Risk/confidence/impact thesis
    blast-radius.tsx                    Accessible SVG lineage trace
    evidence-panel.tsx                  Claims, unknowns, affected assets
    safety-plan.tsx                     Rollout/validation/rollback editing
    publication-review.tsx              Exact mutation preview and confirmation
    assessment-history.tsx              DataHub-backed history list
  src/lib/
    api.ts                              Typed HTTP client
    contracts.ts                        Zod runtime schemas and inferred types
    examples.ts                         Golden migrations
  src/test/
    setup.ts
    fixtures.ts                         Stable API responses derived from backend fixture
  tests/
    workflow.fixture.spec.ts            Self-starting fixture golden path
    workflow.live.spec.ts               MCP-backed live Northstar golden path
    failures.fixture.spec.ts            Fixture ambiguity, unsupported SQL, missing-lineage, and partial-write paths
    failures.live.spec.ts               MCP-unavailable path with no fixture evidence
services/api/
  src/lineageguard_api/openai_report_generator.py
  tests/test_openai_report_generator.py
README.md
LICENSE
docs/submission/
  demo-script.md
  devpost-copy.md
  architecture.md
  screenshots/
```

### Task 1: Scaffold the web app and lock the visual system

**Files:**
- Create: `apps/web/package.json` and standard Next.js scaffold files
- Create: `apps/web/src/app/layout.tsx`
- Create: `apps/web/src/app/globals.css`
- Create: `apps/web/src/components/app-shell.tsx`
- Create: `apps/web/src/test/setup.ts`
- Create: `apps/web/src/components/app-shell.test.tsx`

**Interfaces:**
- Consumes: Nothing.
- Produces: Next.js application shell at `/`; design tokens; `AppShell({children})`.

- [ ] **Step 1: Scaffold with the official Next.js defaults and add test dependencies**

Run:

```powershell
npx create-next-app@16 apps/web --ts --tailwind --eslint --app --src-dir --import-alias "@/*" --use-npm
Set-Location apps/web
npm install zod @fontsource/barlow-condensed @fontsource/ibm-plex-sans @fontsource/ibm-plex-mono
npm install -D vitest@5 @vitejs/plugin-react @testing-library/react @testing-library/jest-dom jsdom @playwright/test
```

Expected: Next.js reports a created TypeScript App Router application. Record the resolved versions in `package-lock.json`.

Add `"test": "vitest"` to `package.json` scripts and configure the DOM test environment:

```ts
// apps/web/vitest.config.ts
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({ plugins: [react()], test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"] }, resolve: { alias: { "@": new URL("./src", import.meta.url).pathname } } });
```

```ts
// apps/web/src/test/setup.ts
import "@testing-library/jest-dom/vitest";
```


- [ ] **Step 2: Write the failing shell accessibility test**

```tsx
// apps/web/src/components/app-shell.test.tsx
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AppShell } from "./app-shell";

describe("AppShell", () => {
  it("exposes the product and primary navigation", () => {
    render(<AppShell><main>Content</main></AppShell>);
    expect(screen.getByRole("banner")).toHaveTextContent("LineageGuard");
    expect(screen.getByRole("link", { name: "New assessment" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Assessment history" })).toHaveAttribute("href", "/history");
  });
});
```

- [ ] **Step 3: Run the test and verify failure**

Run: `npm run test -- src/components/app-shell.test.tsx`

Expected: import failure for `app-shell`.

- [ ] **Step 4: Implement the shell and exact visual tokens**

```tsx
// apps/web/src/components/app-shell.tsx
import Link from "next/link";
import type { ReactNode } from "react";

export function AppShell({ children }: { children: ReactNode }) {
  return <div className="app-frame">
    <header className="app-header">
      <Link className="wordmark" href="/" aria-label="LineageGuard home"><span aria-hidden="true">LG/</span> LineageGuard</Link>
      <nav aria-label="Primary"><Link href="/">New assessment</Link><Link href="/history">Assessment history</Link></nav>
      <span className="environment"><i aria-hidden="true" /> DataHub connected</span>
    </header>
    {children}
  </div>;
}
```

```css
/* beginning of apps/web/src/app/globals.css */
:root {
  --porcelain: #f2f5f6;
  --carbon: #172126;
  --blueprint: #315cff;
  --signal: #d98216;
  --fault: #b8322a;
  --verified: #08766d;
  --rule: #c9d1d4;
  --surface: #ffffff;
  --focus: #0b57d0;
}
* { box-sizing: border-box; }
html { background: var(--porcelain); color: var(--carbon); }
body { margin: 0; font-family: var(--font-body), system-ui, sans-serif; }
a { color: inherit; }
:focus-visible { outline: 3px solid var(--focus); outline-offset: 3px; }
.app-header { min-height: 68px; display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; border-bottom: 1px solid var(--carbon); padding: 0 28px; }
.wordmark { font-family: var(--font-display), sans-serif; font-size: 1.35rem; font-weight: 700; text-decoration: none; letter-spacing: .02em; }
.app-header nav { display: flex; gap: 24px; }
.environment { justify-self: end; font: 12px/1 var(--font-mono), monospace; }
.environment i { display: inline-block; width: 8px; height: 8px; margin-right: 8px; border-radius: 50%; background: var(--verified); }
@media (max-width: 720px) { .app-header { grid-template-columns: 1fr auto; padding: 14px 18px; } .app-header nav { grid-column: 1 / -1; grid-row: 2; margin-top: 12px; } .environment { grid-column: 2; grid-row: 1; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { scroll-behavior: auto !important; animation-duration: .01ms !important; animation-iteration-count: 1 !important; } }
```

Import `@fontsource/barlow-condensed/600.css`, `@fontsource/ibm-plex-sans/400.css`, `@fontsource/ibm-plex-sans/600.css`, and `@fontsource/ibm-plex-mono/400.css` in `layout.tsx`; set the three CSS variables to those bundled families so the app never downloads fonts at runtime.

- [ ] **Step 5: Run test, lint, build, and commit**

Run: `npm run test -- --run && npm run lint && npm run build`

Expected: shell test passes, lint passes, production build succeeds.

```powershell
git add apps/web
git commit -m "feat: establish LineageGuard web identity"
```

### Task 2: Add typed API contracts and the migration entry workflow

**Files:**
- Create: `apps/web/src/lib/contracts.ts`
- Create: `apps/web/src/lib/api.ts`
- Create: `apps/web/src/lib/examples.ts`
- Create: `apps/web/src/components/migration-editor.tsx`
- Create: `apps/web/src/components/assessment-workspace.tsx`
- Create: `apps/web/src/components/migration-editor.test.tsx`
- Modify: `apps/web/src/app/page.tsx`
- Modify: `services/api/src/lineageguard_api/app.py`
- Modify: `services/api/src/lineageguard_api/settings.py`

**Interfaces:**
- Consumes: `POST {NEXT_PUBLIC_API_BASE_URL}/api/assessments/analyze`.
- Produces: validated `AnalyzeResult`; `MigrationEditor({onAnalyze})`.

- [ ] **Step 1: Define runtime schemas matching the FastAPI response**

```ts
// apps/web/src/lib/contracts.ts
import { z } from "zod";

export const assetCandidateSchema = z.object({ urn: z.string(), name: z.string(), platform: z.string(), database: z.string(), qualified_name: z.string(), exact_match: z.boolean() }).strict();
export const assetSchema = z.object({ urn: z.string(), name: z.string(), entity_type: z.string(), hop: z.number().int().nonnegative(), owner_names: z.array(z.string()), quality_checks: z.array(z.string()), critical: z.boolean(), matched_field: z.string().optional() }).strict();
export const fieldTypeEvidenceSchema = z.object({ field_name: z.string(), data_type: z.string(), source_urn: z.string() }).strict();
export const scoreSchema = z.object({ risk_score: z.number().int().min(0).max(100), risk_label: z.string(), confidence_score: z.number().int().min(0).max(100), confidence_label: z.string(), risk_factors: z.array(z.object({ code: z.string(), label: z.string(), points: z.number().int().nonnegative(), evidence_urns: z.array(z.string()) }).strict()), type_change_classification: z.enum(["numeric_narrowing", "numeric_widening", "numeric_unchanged", "unknown"]).optional() }).strict();
export const changeSchema = z.object({ kind: z.enum(["add_column", "rename_column", "drop_column", "change_type"]), table: z.object({ database: z.string().optional(), schema: z.string().optional(), name: z.string() }).strict(), column: z.string(), new_column: z.string().optional(), old_type: z.string().optional(), new_type: z.string().optional(), nullable: z.boolean().optional(), source_sql: z.string() }).strict();
export const evidenceSchema = z.object({ target_urn: z.string(), target_name: z.string(), target_field_type: fieldTypeEvidenceSchema.optional(), affected_assets: z.array(assetSchema), downstream_count: z.number().int().nonnegative(), dashboard_count: z.number().int().nonnegative(), ml_asset_count: z.number().int().nonnegative(), critical_count: z.number().int().nonnegative(), owner_coverage: z.number().min(0).max(1), quality_coverage: z.number().min(0).max(1), field_lineage_available: z.boolean(), prior_warning_count: z.number().int().nonnegative(), prior_assessment_urns: z.array(z.string()), unknowns: z.array(z.string()) }).strict();
export const assessmentSchema = z.object({ id: z.string(), change: changeSchema, target_urn: z.string(), summary: z.string(), score: scoreSchema, claims: z.array(z.object({ text: z.string(), evidence_urns: z.array(z.string()).min(1) }).strict()), rollout_steps: z.array(z.string()), validation_steps: z.array(z.string()), rollback_conditions: z.array(z.string()), recommended_reviewers: z.array(z.string()), unknowns: z.array(z.string()), evidence: evidenceSchema }).strict();
export const analyzeResultSchema = z.discriminatedUnion("status", [
  z.object({ status: z.literal("complete"), candidates: z.array(assetCandidateSchema).length(0), assessment: assessmentSchema }).strict(),
  z.object({ status: z.literal("needs_asset_confirmation"), candidates: z.array(assetCandidateSchema).min(2) }).strict(),
  z.object({ status: z.literal("asset_not_found"), candidates: z.array(assetCandidateSchema).length(0), message: z.string().trim().min(1) }).strict(),
]);
export type Assessment = z.infer<typeof assessmentSchema>;
export type AnalyzeResult = z.infer<typeof analyzeResultSchema>;
```

The API route uses `response_model_exclude_none=True`, including for nested models.
Therefore nullable domain properties are omitted, not serialized as `null`; keep the
`.optional()` contracts above and reject a silent null-shape regression. Required
default arrays such as `candidates`, `quality_checks`, and
`prior_assessment_urns` remain present.

- [ ] **Step 2: Write the failing editor interaction test**

```tsx
// apps/web/src/components/migration-editor.test.tsx
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { MigrationEditor } from "./migration-editor";

it("loads the hero migration and submits it", () => {
  const onAnalyze = vi.fn();
  render(<MigrationEditor disabled={false} onAnalyze={onAnalyze} />);
  fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
  fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));
  expect(onAnalyze).toHaveBeenCalledWith(expect.stringContaining("RENAME COLUMN customer_id TO buyer_id"));
});
```

- [ ] **Step 3: Implement examples, API client, and editor**

```ts
// apps/web/src/lib/examples.ts
export const examples = {
  rename: { label: "Dangerous column rename", sql: "ALTER TABLE commerce.orders\nRENAME COLUMN customer_id TO buyer_id;" },
  nullable: { label: "Safe nullable column", sql: "ALTER TABLE commerce.orders\nADD COLUMN delivery_notes text;" },
  narrowing: { label: "Risky type reduction", sql: "ALTER TABLE commerce.orders\nALTER COLUMN order_total TYPE integer;" },
} as const;
```

```ts
// apps/web/src/lib/api.ts
import { analyzeResultSchema, type AnalyzeResult } from "./contracts";

const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export async function analyzeChange(sql: string, selectedUrn?: string, signal?: AbortSignal): Promise<AnalyzeResult> {
  const response = await fetch(`${baseUrl.replace(/\/+$/, "")}/api/assessments/analyze`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ sql, selected_urn: selectedUrn ?? null }), signal });
  const text = await response.text();
  let body: unknown;
  try { body = text ? JSON.parse(text) : undefined; } catch { body = undefined; }
  if (!response.ok) throw ApiError.fromResponse(response.status, body);
  return analyzeResultSchema.parse(body);
}
```

`ApiError` retains HTTP status and a parsed application code/detail when available,
but uses `Analysis failed with status <n>` for malformed, HTML, or empty error
responses. Pass AbortError through unchanged. Add client tests for non-OK JSON,
malformed error bodies, malformed successful JSON, and cancellation.

`MigrationEditor` is a client component using a semantic form, associated labeled
`<textarea>`, `aria-describedby` no-execution help, three `type="button"` examples,
and a `type="submit"` action disabled for blank SQL or an in-flight request. It
never executes SQL and says so below the editor. Keep `page.tsx` a Server Component;
render a client `AssessmentWorkspace` that owns one AbortController, cancels a
superseded/unmounted request, rejects stale completions, and exposes polite progress
and actionable error states.

- [ ] **Step 4: Add explicit CORS settings to the API**

Add `allowed_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]` to API settings and install `CORSMiddleware` with only those configured origins, `allow_credentials=False`, `allow_methods=["GET","POST"]`, and `allow_headers=["content-type"]`. Add FastAPI tests that configured and unconfigured POST origins receive, respectively, the exact allow-origin header or none; also test configured and unconfigured OPTIONS preflight. Document `LINEAGEGUARD_ALLOWED_ORIGINS` as a JSON array in `.env.example`.

- [ ] **Step 5: Run both frontend and API tests and commit**

Run: `npm run test -- --run && npm run lint` in `apps/web`, then `uv run pytest -q` in `services/api`.

Expected: editor and CORS tests pass.

```powershell
git add apps/web services/api
git commit -m "feat: submit typed migration assessments"
```

### Task 3: Build analysis progress and the risk-first result surface

**Files:**
- Create: `apps/web/src/components/analysis-progress.tsx`
- Create: `apps/web/src/components/risk-header.tsx`
- Create: `apps/web/src/components/evidence-panel.tsx`
- Create: `apps/web/src/components/safety-plan.tsx`
- Create: `apps/web/src/components/risk-header.test.tsx`
- Create: `apps/web/src/test/fixtures.ts`
- Modify: `apps/web/src/components/assessment-workspace.tsx`
- Modify: `apps/web/src/components/app-shell.tsx`
- Modify: `apps/web/src/app/page.tsx`
- Modify: `apps/web/src/app/globals.css`

**Interfaces:**
- Consumes: `Assessment` from `contracts.ts`.
- Produces: progress stages and editable assessment result; emits edited narrative arrays to publication review.

- [ ] **Step 1: Write the failing risk semantics test**

```tsx
// apps/web/src/components/risk-header.test.tsx
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { RiskHeader } from "./risk-header";
import { heroAssessment } from "@/test/fixtures";

it("leads with risk, confidence, and business impact", () => {
  render(<RiskHeader assessment={heroAssessment} />);
  expect(screen.getByRole("heading", { name: /high risk/i })).toBeVisible();
  expect(screen.getByText(/confidence: high.*91\/100/i)).toBeVisible();
  expect(screen.getByText(/4 datasets, 2 dashboards, and 1 ml model/i)).toBeVisible();
});
```

The hero fixture is the API's canonical Northstar assessment and must parse through
`assessmentSchema`: High risk `61/100`, High confidence `91/100`, four datasets,
two dashboards, one ML model, and one critical asset. Preserve omitted optional
fields while retaining required default arrays.

- [ ] **Step 2: Implement progress as evidence stages, not simulated percentages**

`AnalysisProgress` renders these ordered states: `Parsed schema change`, `Matched DataHub asset`, `Traced downstream lineage`, `Checked affected assets`, `Found owners and quality signals`, `Prepared safety plan`. Advance stages only when the client has actual corresponding state; while a single HTTP request is pending, expose only an indeterminate polite status with the honest label `Querying DataHub context`. A completed zero-lineage response remains uncertain evidence, never a safe result.

- [ ] **Step 3: Implement the risk thesis and evidence surface**

```tsx
// core of apps/web/src/components/risk-header.tsx
import type { Assessment } from "@/lib/contracts";

export function RiskHeader({ assessment }: { assessment: Assessment }) {
  const e = assessment.evidence;
  const datasetCount = e.affected_assets.filter((asset) => asset.entity_type.toLowerCase() === "dataset").length;
  return <header className={`risk-thesis risk-${assessment.score.risk_label}`}>
    <p className="eyebrow">Migration preflight / {assessment.score.risk_score.toString().padStart(3, "0")}</p>
    <h1>{assessment.score.risk_label} risk</h1>
    <p className="impact">This change reaches {datasetCount} datasets, {e.dashboard_count} dashboards, and {e.ml_asset_count} ML model.</p>
    <p className="confidence">Confidence: {assessment.score.confidence_label} · {assessment.score.confidence_score}/100</p>
  </header>;
}
```

`EvidencePanel` groups risk factors, claims, owners, and unknowns in native lists. Each claim provides a `Show DataHub evidence` disclosure listing its exact URNs; do not invent DataHub URLs. Risk factors without evidence URNs are labeled as rule-based, quality-check names are metadata rather than passed checks, and owners are contacts rather than inferred approvers. Render factual gaps once from `assessment.unknowns`. `SafetyPlan` uses labeled, reorder-free editable text rows for rollout, validation, and rollback, emits copied arrays, and never changes deterministic fields.

- [ ] **Step 4: Compose the page's state machine**

Keep `page.tsx` a Server Component that renders the client `AssessmentWorkspace`.
Extend the workspace's single discriminated state to `editing`, `analyzing`,
`needs_asset_confirmation`, `complete`, or `error`; do not move state or callbacks
across the Server/Client boundary. Candidate confirmation uses a labeled radio
fieldset showing qualified name, platform, and database, then resubmits the same SQL
with the selected URN. An MCP error message must say `DataHub could not be reached.
Check the configured connection and try again.` Unsupported SQL must list the four
supported operations. Clear old assessment evidence before every request and error,
and reject stale completions. Replace the shell's unconditional `DataHub connected`
text with neutral `DataHub evidence` unless a separately verified health state exists.

- [ ] **Step 5: Verify component, responsive, and reduced-motion behavior**

Run: `npm run test -- --run && npm run lint && npm run build`

Expected: tests cover exact hero risk/impact, truthful pending/completed progress,
claim evidence disclosure, rule-based factors, immutable safety edits, candidate
selection/retry, not-found/unsupported/503 errors, and stale-request clearing. At
360 px the SQL editor precedes the result; `minmax(0, 1fr)`, `min-width: 0`, and URN
wrapping prevent horizontal page scroll. Reduced-motion mode sets progress/trace
animation to `none`. Do not use signal amber as normal-size text on white because
that token does not meet AA contrast there.

- [ ] **Step 6: Commit the result workflow**

```powershell
git add apps/web
git commit -m "feat: present evidence-backed migration risk"
```

### Task 4: Implement the accessible blast-radius trace

**Files:**
- Create: `apps/web/src/components/blast-radius.tsx`
- Create: `apps/web/src/components/blast-radius.test.tsx`
- Modify: `apps/web/src/app/globals.css`

**Interfaces:**
- Consumes: target name and `Asset[]` with `hop`, `entity_type`, and criticality.
- Produces: semantic text list plus an `aria-hidden` SVG distance ruler.

- [ ] **Step 1: Write a failing accessibility and content test**

```tsx
// apps/web/src/components/blast-radius.test.tsx
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { BlastRadius } from "./blast-radius";
import { heroAssessment } from "@/test/fixtures";

it("exposes every graph node without requiring the SVG", () => {
  render(<BlastRadius targetName={heroAssessment.evidence.target_name} assets={heroAssessment.evidence.affected_assets} />);
  expect(screen.getByRole("list", { name: "Affected assets" })).toBeVisible();
  for (const asset of heroAssessment.evidence.affected_assets) expect(screen.getByText(asset.name)).toBeVisible();
  expect(screen.getByText(/connections between individual assets were not returned/i)).toBeVisible();
  expect(document.querySelector(".blast-radius svg")).toHaveAttribute("aria-hidden", "true");
});
```

- [ ] **Step 2: Implement a deterministic reported-distance layout**

The API returns a canonical flat descendant set and each asset's reported `hop`; it
does not return parent/child adjacency. Name the view `Affected assets by reported
lineage distance`, show the changed source separately, and never fabricate
node-to-node edges or call descendants business outcomes. Sort by `hop` ascending,
then code-point comparisons of lowercase entity type, lowercase name, original name,
and URN. Group headings are `1 hop downstream (n)`, `2 hops downstream (n)`, and
`Hop not reported (n)` for hop zero.

```tsx
// public interface of blast-radius.tsx
import type { z } from "zod";
import { assetSchema } from "@/lib/contracts";

type Asset = z.infer<typeof assetSchema>;

export function BlastRadius({ targetName, assets }: { targetName: string; assets: Asset[] }) {
  const compare = (left: string, right: string) => left < right ? -1 : left > right ? 1 : 0;
  const groups = [...assets].sort((a, b) => a.hop - b.hop || compare(a.entity_type.toLowerCase(), b.entity_type.toLowerCase()) || compare(a.name.toLowerCase(), b.name.toLowerCase()) || compare(a.name, b.name) || compare(a.urn, b.urn)).reduce<Map<number, Asset[]>>((map, asset) => { const group = map.get(asset.hop) ?? []; group.push(asset); map.set(asset.hop, group); return map; }, new Map());
  return <section aria-labelledby="blast-radius-title" className="blast-radius">
    <header><p>DataHub lineage</p><h2 id="blast-radius-title">Affected assets by reported lineage distance</h2></header>
    <p>Connections between individual assets were not returned.</p>
    <svg aria-hidden="true" focusable="false" viewBox="0 0 1000 420">{/* source marker, labelled hop columns, independent asset marks; no edges */}</svg>
    <ol aria-label="Affected assets" className="asset-list">{[...groups.values()].flat().map((asset) => <li key={asset.urn}><span>{asset.entity_type}</span>{asset.name}{asset.critical && <strong>Critical</strong>}<small>{asset.hop === 0 ? "Hop not reported" : `Hop ${asset.hop}`}</small></li>)}</ol>
  </section>;
}
```

- [ ] **Step 3: Style the trace as the single signature element**

Use blueprint-blue 2 px rules, square node corners, mono entity labels, and a
fault-red marker plus textual `Critical` label for critical assets. The SVG is a
static, non-interactive distance ruler: no paths, arrowheads, animation, tab stops,
or click handlers. The semantic grouped list is authoritative. At widths below
720 px, hide the SVG and make the list full width; wrap long identifiers and set
zero minimum inline sizes to prevent horizontal overflow. Test scrambled-input
sort/group order, all seven fixture assets, target label, critical text, empty state,
the no-edge explanation, scoped SVG accessibility, and browser behavior at 360 px.

- [ ] **Step 4: Run tests and commit**

Run: `npm run test -- --run && npm run lint && npm run build`

Expected: all graph nodes are accessible with SVG disabled; build succeeds.

```powershell
git add apps/web
git commit -m "feat: visualize DataHub blast radius"
```

### Task 5: Add publication review, confirmation, and history

**Files:**
- Extend: `apps/web/src/lib/contracts.ts`
- Extend: `apps/web/src/lib/api.ts`
- Create: `apps/web/src/components/publication-review.tsx`
- Create: `apps/web/src/components/publication-review.test.tsx`
- Create: `apps/web/src/components/assessment-history.tsx`
- Create: `apps/web/src/app/history/page.tsx`
- Modify: `apps/web/src/components/assessment-workspace.tsx`
- Modify: `apps/web/src/app/page.tsx`
- Modify: `services/api/src/lineageguard_api/assessment_repository.py`
- Modify: `services/api/src/lineageguard_api/routes/assessments.py`
- Modify: `services/api/tests/test_assessment_repository.py`
- Modify: `services/api/tests/test_assessment_routes.py`

**Interfaces:**
- Consumes: Phase 2 preview/publish/history API endpoints.
- Produces: exact mutation preview, typed confirmation, per-mutation results, and live DataHub-backed or explicitly simulated fixture history.

- [ ] **Step 1: Write the failing no-silent-write test**

```tsx
// apps/web/src/components/publication-review.test.tsx
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { PublicationReview } from "./publication-review";

it("does not publish until the user confirms the exact mutations", () => {
  const publish = vi.fn();
  render(<PublicationReview preview={publicationPreview} onPublish={publish} />);
  fireEvent.click(screen.getByRole("button", { name: "Publish assessment" }));
  expect(publish).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed these DataHub changes/i }));
  fireEvent.click(screen.getByRole("button", { name: "Publish assessment" }));
  expect(publish).toHaveBeenCalledWith(publicationPreview.digest);
});
```

- [ ] **Step 2: Add validated preview-revision, publication, and history clients**

Extend Zod contracts with mutation plans/results, `PublicationPreview.digest`, an explicit `simulation` flag, and history summaries. Analyze responses omit `None`, but preview/publish/history routes do not: define a separate reviewed-assessment preview schema whose optional domain values may be explicit `null`; do not weaken the analyze schema. `MutationResult.response`, `error`, and history `modified_at` may also be `null`. Add `createPublicationPreview(id, narrativeEdits)`, `publishAssessment(id, previewDigest)`, and `getHistory(assetUrn)` where the asset URN is required. Generalize `ApiError` operation text so preview, publication, and history failures do not say `Analysis failed`. The preview sends only strict narrative edits with untouched values omitted; the publish client sends exactly `{ preview_digest, confirmed: true }` and never submits editable narrative or deterministic fields. All methods reject malformed API data.

Before any mutation begins, atomically consume the matching stored preview from the
repository. A preview digest is one-use even when execution or post-save search
refresh fails, preventing retries or double-clicks from duplicating DataHub writes.
Missing, consumed, or mismatched previews return the existing typed 409 and require
a newly generated preview. Add repository and route tests proving one-use behavior.

- [ ] **Step 3: Implement review and per-mutation outcomes**

The review shows each tool name in mono type, a plain-language description, a native collapsed JSON disclosure, and the exact preview digest being approved. Use explicit client states `editing -> previewing -> review-ready -> confirmed -> publishing -> result`. Narrative edits, a new assessment, errors, or stale responses invalidate the checkbox, digest, and prior result; abort/discard stale preview requests. The publish button remains disabled until the current preview is confirmed. A 409 requires a new preview. A partial result lists successful, failed, and skipped tools separately and never displays `Published` unless every mutation succeeded. Fixture results with `simulation: true` must say `Publication recorded in fixture mode` and visibly state that no DataHub write occurred; only a non-simulated complete result may say `Published to DataHub`. If document save succeeded but history refresh returned the typed 503, state that the document may already be saved and do not offer automatic retry. Move focus to the outcome or error heading.

- [ ] **Step 4: Implement DataHub-backed history**

The Phase 2 history route requires `asset_urn` and returns only document URN, title,
and raw nullable modified value. A direct history route without an asset URN asks
the user to analyze or select an asset; it never calls unscoped history. Display
exactly those sourced fields and the raw modified string when present; do not infer
risk, target asset, dates, a DataHub UI URL, or whether an empty array proves no
published documents. Use the honest empty wording `No assessment documents were
returned for this asset.` The response has no gateway-mode indicator, so do not
label a directly loaded history list as fixture or live. Only a just-completed
`PublishResult.simulation` may display fixture-simulation wording. Integration
errors name DataHub and offer `Try again`.

- [ ] **Step 5: Run tests and commit**

Run: `npm run test -- --run && npm run lint && npm run build`

Expected: tests cover no request before confirmation, exact digest, edit invalidation,
one-use/stale previews, complete/partial/failed/simulation outcomes, typed post-save
503 wording, required history asset URN, empty/raw-null/error history, narrow client
boundaries, accessible fieldset/checkbox/live status, and focus on outcomes.

```powershell
git add apps/web services/api
git commit -m "feat: review and publish DataHub assessments"
```

### Task 6: Add optional structured AI report generation

**Critical-path decision:** defer this optional adapter until after Task 7 and the
complete submission gate pass. The deterministic generator already produces the
grounded safety narrative and remains the demo default. This task must not block
the DataHub workflow, browser verification, or submission artifacts.

If implemented later, use the Responses API through the existing `httpx` dependency
with Structured Outputs, `store: false`, an injected timeout-bounded client, and a
`SecretStr` API key. Send the resolved change without `source_sql`, evidence, and
deterministic score only. Catch only a dedicated report-generation failure and fall
back to the deterministic generator with the exact same change/evidence/score plus
one AI-unavailable disclosure; never catch or mask parser, gateway, scoring, or
domain-validation failures. Keep all tests offline with an HTTP mock transport.

**Files:**
- Create: `services/api/src/lineageguard_api/openai_report_generator.py`
- Create: `services/api/tests/test_openai_report_generator.py`
- Modify: `services/api/src/lineageguard_api/settings.py`
- Modify: `services/api/src/lineageguard_api/app.py`
- Modify: `services/api/.env.example`

**Interfaces:**
- Consumes: normalized change, evidence, and score.
- Produces: the same validated report dictionary as `DeterministicReportGenerator`; configured by `LINEAGEGUARD_REPORT_MODE`.

- [ ] **Step 1: Write the failing request-grounding test**

```python
# services/api/tests/test_openai_report_generator.py
import httpx
import pytest

from lineageguard_api.openai_report_generator import OpenAIReportGenerator


@pytest.mark.asyncio
async def test_request_contains_only_structured_evidence(hero_change, hero_evidence, hero_score) -> None:
    captured = {}
    async def handler(request: httpx.Request) -> httpx.Response:
        captured.update(__import__("json").loads(request.content))
        text = __import__("json").dumps({"summary": "High risk", "claims": [{"text": "Revenue is downstream", "evidence_urns": [hero_evidence.affected_assets[0].urn]}], "rollout_steps": ["Retain the old column."], "validation_steps": ["Compare counts."], "rollback_conditions": ["Counts diverge."], "recommended_reviewers": ["Data Platform"], "unknowns": []})
        return httpx.Response(200, json={"output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}]})
    generator = OpenAIReportGenerator(api_key="test", model="gpt-5-mini", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    await generator.generate(hero_change, hero_evidence, hero_score)
    assert "source_sql" not in str(captured["input"])
    assert hero_evidence.target_urn in str(captured["input"])
```

- [ ] **Step 2: Implement the Responses API adapter with strict JSON output**

`OpenAIReportGenerator` posts to `https://api.openai.com/v1/responses` using `Authorization: Bearer`, `model`, a compact input containing `change.model_dump(exclude={"source_sql"})`, evidence, and score, plus a strict JSON-schema text format matching the report dictionary. Parse the `text` value from the response's `output` message content whose type is `output_text`, validate every claim has an evidence URN present in the input evidence set, and raise `ReportGenerationError` for HTTP, JSON, schema, or grounding failures.

- [ ] **Step 3: Preserve deterministic evidence on AI failure**

In the orchestrator, catch only `ReportGenerationError`, generate the deterministic report, and append `AI explanation was unavailable; this report uses deterministic evidence and recommendations.` to `unknowns`. Never catch DataHub gateway failures in this fallback.

- [ ] **Step 4: Configure modes and test both**

```dotenv
LINEAGEGUARD_REPORT_MODE=deterministic
LINEAGEGUARD_OPENAI_API_KEY=
LINEAGEGUARD_OPENAI_MODEL=gpt-5-mini
```

`create_app()` uses `OpenAIReportGenerator` only when mode is `openai` and the API key exists; invalid configuration fails application startup with a specific message.

- [ ] **Step 5: Run API verification and commit**

Run: `uv run pytest tests/test_openai_report_generator.py tests/test_orchestrator.py -v && uv run pytest -q && uv run ruff check src tests`

Expected: grounded generation, invalid claim rejection, API failure fallback, and DataHub failure non-fallback tests pass.

```powershell
git add services/api
git commit -m "feat: generate grounded migration guidance"
```

### Task 7: Verify the complete story and prepare submission artifacts

**Files:**
- Create: `apps/web/playwright.config.ts`
- Create: `apps/web/tests/workflow.fixture.spec.ts`
- Create: `apps/web/tests/workflow.live.spec.ts`
- Create: `apps/web/tests/workflow.live-write.spec.ts`
- Create: `apps/web/tests/failures.fixture.spec.ts`
- Create: `apps/web/tests/failures.live.spec.ts`
- Create: `README.md`
- Create: `LICENSE`
- Create: `docs/submission/demo-script.md`
- Create: `docs/submission/devpost-copy.md`
- Create: `docs/submission/architecture.md`
- Create: `docs/submission/checklist.md`
- Create: `docs/submission/screenshots/README.md`
- Create: `scripts/start-lineageguard.ps1`

**Interfaces:**
- Consumes: running API, web app, and either explicit fixture mode or live DataHub mode.
- Produces: verified main workflow, Apache-2.0 repository documentation, three-minute script, and reproducible startup.

- [ ] **Step 1: Write the main browser test before final wiring**

```ts
// apps/web/tests/workflow.fixture.spec.ts
import { expect, test } from "@playwright/test";

test("fixture path analyzes, previews, and records a simulated publication", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dangerous column rename" }).click();
  await page.getByRole("button", { name: "Analyze change" }).click();
  await expect(page.getByRole("heading", { name: /high risk/i })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Blast radius" })).toBeVisible();
  await expect(page.getByText("Executive Revenue Dashboard")).toBeVisible();
  await page.getByRole("button", { name: "Review publication" }).click();
  await page.getByRole("checkbox", { name: /I reviewed these DataHub changes/i }).check();
  await page.getByRole("button", { name: "Publish assessment" }).click();
  await expect(page.getByText("Publication recorded in fixture mode")).toBeVisible();
});
```

```ts
// apps/web/tests/workflow.live.spec.ts
import { expect, test } from "@playwright/test";

test("live MCP path analyzes and previews the hero migration without writing", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Dangerous column rename" }).click();
  await page.getByRole("button", { name: "Analyze change" }).click();
  await expect(page.getByRole("heading", { name: /high risk/i })).toBeVisible();
  await expect(page.getByText("Executive Revenue Dashboard")).toBeVisible();
  await page.getByRole("button", { name: "Review publication" }).click();
  await expect(page.getByText("save_document")).toBeVisible();
  await expect(page.getByText(/fixture mode|no DataHub write occurred/i)).not.toBeVisible();
});
```

The fixture test asserts simulation text only. The default live project is read-only
through publication preview and must not click Publish. Put real browser publication
in `workflow.live-write.spec.ts`, gated by both `LINEAGEGUARD_E2E_MODE=live-write`
and explicit user authorization. Do not share publication assertions between modes.

- [ ] **Step 2: Add mode-specific failure-story browser tests**

`failures.fixture.spec.ts` tests ambiguous asset selection, unsupported SQL, missing-lineage confidence, and partial simulated publication. `failures.live.spec.ts` tests MCP unavailability without fixture evidence. Each test asserts the user is told what happened and the next valid action; neither test file may contain assertions intended for the other project.

- [ ] **Step 3: Add self-contained Playwright startup and the safe local startup script**

Create `apps/web/playwright.config.ts` before running browser tests. The default `LINEAGEGUARD_E2E_MODE=fixture` path must be self-starting and run only the fixture project. `LINEAGEGUARD_E2E_MODE=live` selects only the read-only live project; `live-write` selects only the separately authorized controlled-write project. Live modes start the API with MCP mode and require the live DataHub connection variables. All paths set `use.baseURL` to `http://127.0.0.1:3000` and start the API and web server automatically; live modes use `reuseExistingServer: false` and fail fast when 3000 or 8000 is occupied, so they cannot accidentally reuse a fixture server.

```ts
import { defineConfig } from "@playwright/test";

const mode = process.env.LINEAGEGUARD_E2E_MODE ?? "fixture";
const modes = new Set(["fixture", "live", "live-write"]);
if (!modes.has(mode)) throw new Error("LINEAGEGUARD_E2E_MODE must be fixture, live, or live-write");
const live = mode !== "fixture";
const requiredLive = ["LINEAGEGUARD_DATAHUB_GMS_URL", "LINEAGEGUARD_DATAHUB_MCP_COMMAND", "LINEAGEGUARD_DATAHUB_MCP_PACKAGE"];
if (live && requiredLive.some((name) => !process.env[name])) throw new Error("Live Playwright requires DataHub MCP connection variables");

export default defineConfig({
  testDir: "./tests",
  use: { baseURL: "http://127.0.0.1:3000" },
  projects: live
    ? [{ name: mode, testMatch: mode === "live-write" ? "**/*.live-write.spec.ts" : "**/*.live.spec.ts" }]
    : [{ name: "fixture", testMatch: "**/*.fixture.spec.ts" }],
  webServer: [
    {
      command: "uv run uvicorn lineageguard_api.app:app --host 127.0.0.1 --port 8000",
      cwd: "../../services/api",
      url: "http://127.0.0.1:8000/api/health",
      reuseExistingServer: live ? false : !process.env.CI,
      env: live
        ? { LINEAGEGUARD_GATEWAY_MODE: "mcp", LINEAGEGUARD_DATAHUB_GMS_URL: process.env.LINEAGEGUARD_DATAHUB_GMS_URL!, LINEAGEGUARD_DATAHUB_GMS_TOKEN: process.env.LINEAGEGUARD_DATAHUB_GMS_TOKEN ?? "", LINEAGEGUARD_DATAHUB_MCP_COMMAND: process.env.LINEAGEGUARD_DATAHUB_MCP_COMMAND!, LINEAGEGUARD_DATAHUB_MCP_PACKAGE: process.env.LINEAGEGUARD_DATAHUB_MCP_PACKAGE!, LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE: process.env.LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE ?? "LineageGuard Assessments" }
        : { LINEAGEGUARD_GATEWAY_MODE: "fixture", LINEAGEGUARD_FIXTURE_PATH: "tests/fixtures/northstar_context.json" },
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 3000",
      cwd: ".",
      url: "http://127.0.0.1:3000",
      reuseExistingServer: live ? false : !process.env.CI,
      env: { NEXT_PUBLIC_API_BASE_URL: "http://127.0.0.1:8000" },
    },
  ],
});
```

The fixture API path must use the Phase 2 `FixturePublicationTools` simulator. Fixture browser tests assert the explicit fixture-mode label and never fabricate or assert live DataHub evidence. Live modes use only MCP configuration and cannot start unless all connection variables are supplied. Default live mode stops at a real preview. The authorized live-write mode must verify the returned document/assessment identity, retry document discovery after refresh, and read back all three structured properties through GMS; browser success text alone is insufficient.

`start-lineageguard.ps1` accepts `-Mode fixture|mcp`, validates ports, starts the API and web development servers in hidden background processes, waits with bounded health timeouts, and prints `http://127.0.0.1:3000`. It must not start or modify DataHub. Live verification passes environment variables in a child process (or restores them) rather than leaving credentials in the caller's PowerShell session.

- [ ] **Step 4: Create the repository and submission documentation**

`README.md` must include: problem, hero workflow, why DataHub is essential, architecture, supported SQL, local fixture quickstart, live DataHub setup, Northstar loading, tests, safety boundaries, current limitations, and Apache-2.0 license notice. It explicitly warns that the local demo stack has no enterprise authentication and must not be exposed publicly as-is. `architecture.md` names every MCP read/write tool. `devpost-copy.md` contains final project description, technologies, challenges, accomplishments, lessons, and future work without unsupported prize claims. `checklist.md` leaves human-owned fields for repository URL, project URL, public video URL, team attribution, Devpost form review, submission, and receipt. Use the complete Apache-2.0 text only after the user supplies/approves the copyright holder; do not invent one.

`demo-script.md` uses this timed structure:

```text
0:00-0:25  Problem and dangerous migration
0:25-0:55  Parse and DataHub investigation
0:55-1:35  Blast radius and business consequences
1:35-2:10  Evidence, confidence, and migration safety plan
2:10-2:35  Human review and publication
2:35-2:55  DataHub document and future retrieval
2:55-3:00  Product statement
```

- [ ] **Step 5: Add Apache-2.0 license and run the full local gate**

Run:

```powershell
Set-Location services/api
uv run pytest -q
uv run ruff check src tests
Set-Location ../../apps/web
npm run test -- --run
npm run lint
npm run build
# One-time networked setup, separate from the offline gate:
npx playwright install chromium
$env:LINEAGEGUARD_E2E_MODE='fixture'
npx playwright test --project=fixture
```

Expected: all unit, integration-fixture, build, and fixture-browser checks pass. The fixture command is self-contained through `playwright.config.ts`; no manually launched API, web server, or DataHub instance is a prerequisite.

- [ ] **Step 6: Run the read-only live story; authorize writes separately**

After the Phase 2 live gate has loaded Northstar, run the separate live project; do not reuse a fixture server or test project:

```powershell
Set-Location apps/web
$env:LINEAGEGUARD_E2E_MODE='live'
$env:LINEAGEGUARD_GATEWAY_MODE='mcp'
$env:LINEAGEGUARD_DATAHUB_GMS_URL='http://localhost:8080'
$env:LINEAGEGUARD_DATAHUB_MCP_COMMAND='uvx'
$env:LINEAGEGUARD_DATAHUB_MCP_PACKAGE='mcp-server-datahub@0.6.0'
$env:LINEAGEGUARD_DATAHUB_MCP_PARENT_TITLE='LineageGuard Assessments'
npx playwright test --project=live
```

The default live project starts its own MCP-mode API and web server with server reuse disabled, verifies real analysis and publication preview, and performs no mutation. A separately authorized `live-write` run may publish only to the controlled acceptance target and must confirm the exact document plus structured-property readback. Capture five named screenshots—migration entry, risk result, distance view, publication preview, and DataHub document—with the DataHub-document image generated only by the authorized live-write gate. Never rely on Playwright's disposable default results directory.

- [ ] **Step 7: Commit the submission-ready deliverable**

```powershell
git add README.md LICENSE apps/web services/api scripts docs/submission
git commit -m "docs: prepare LineageGuard hackathon submission"
```

## Phase 3 Acceptance Gate

- The interface is recognizable as a migration-safety instrument, not a template dashboard.
- The hero flow completes in under three minutes without editing hidden state.
- Risk, confidence, affected assets, owners, unknowns, and safety actions are visible.
- Every important claim exposes DataHub evidence.
- Publication requires review and explicit confirmation.
- Partial write failures are truthful.
- The complete experience works at 360 px and with keyboard-only navigation and reduced motion.
- API tests, UI tests, production builds, the self-starting Playwright fixture project, and the read-only MCP-backed Playwright live project pass; controlled live writes remain separately authorized.
- Documentation and demo materials satisfy the public Apache-2.0 submission requirements.
- Any public deployment remains a separate user-authorized action.
