import { describe, expect, it, vi } from "vitest";

import { analyzeChange, ApiError } from "./api";
import { analyzeResultSchema } from "./contracts";

const completeResult = {
  status: "complete",
  candidates: [],
  assessment: {
    id: "assessment-1",
    change: {
      kind: "rename_column",
      table: { name: "orders" },
      column: "customer_id",
      new_column: "buyer_id",
      source_sql: "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;",
    },
    target_urn: "urn:li:dataset:orders",
    summary: "Renaming a high-impact field.",
    score: {
      risk_score: 72,
      risk_label: "high",
      confidence_score: 88,
      confidence_label: "high",
      risk_factors: [],
    },
    claims: [],
    rollout_steps: [],
    validation_steps: [],
    rollback_conditions: [],
    recommended_reviewers: [],
    unknowns: [],
    evidence: {
      target_urn: "urn:li:dataset:orders",
      target_name: "orders",
      affected_assets: [
        {
          urn: "urn:li:dataset:downstream",
          name: "downstream",
          entity_type: "dataset",
          hop: 1,
          owner_names: [],
          quality_checks: [],
          critical: false,
        },
      ],
      downstream_count: 1,
      dashboard_count: 0,
      ml_asset_count: 0,
      critical_count: 0,
      owner_coverage: 0,
      quality_coverage: 0,
      field_lineage_available: true,
      prior_warning_count: 0,
      prior_assessment_urns: [],
      unknowns: [],
    },
  },
};

describe("analyzeChange", () => {
  it("validates every supported response variant while allowing omitted optional values", () => {
    expect(analyzeResultSchema.parse(completeResult)).toMatchObject({ status: "complete" });
    expect(
      analyzeResultSchema.parse({
        status: "needs_asset_confirmation",
        candidates: [
          { urn: "one", name: "one", platform: "postgres", database: "northstar", qualified_name: "one", exact_match: false },
          { urn: "two", name: "two", platform: "postgres", database: "northstar", qualified_name: "two", exact_match: false },
        ],
      }),
    ).toMatchObject({ status: "needs_asset_confirmation" });
    expect(
      analyzeResultSchema.parse({ status: "asset_not_found", candidates: [], message: "No match." }),
    ).toMatchObject({ status: "asset_not_found" });
  });

  it("rejects null optional values and unknown response keys", () => {
    expect(() => analyzeResultSchema.parse({ ...completeResult, extra: true })).toThrow();
    expect(() =>
      analyzeResultSchema.parse({
        ...completeResult,
        assessment: {
          ...completeResult.assessment,
          change: { ...completeResult.assessment.change, new_column: null },
        },
      }),
    ).toThrow();
  });

  it("normalizes the API URL and returns a validated response", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(completeResult), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(analyzeChange("ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;")).resolves.toMatchObject({ status: "complete" });
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/assessments/analyze",
      expect.objectContaining({ method: "POST" }),
    );
    vi.unstubAllGlobals();
  });

  it("retains code and detail from valid non-OK JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ code: "unsupported_migration", detail: "Only ALTER TABLE is supported." }), { status: 422 }),
      ),
    );

    await expect(analyzeChange("DELETE FROM orders;")).rejects.toMatchObject({
      name: "ApiError",
      status: 422,
      code: "unsupported_migration",
      detail: "Only ALTER TABLE is supported.",
    });
    vi.unstubAllGlobals();
  });

  it("uses the status fallback for malformed, HTML, and empty error bodies", async () => {
    for (const body of ["", "<html>failure</html>", "not-json"]) {
      vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body, { status: 503 })));
      await expect(analyzeChange("ALTER TABLE orders ADD COLUMN note text;")).rejects.toEqual(
        new ApiError(503, "Analysis failed with status 503"),
      );
    }
    vi.unstubAllGlobals();
  });

  it("rejects malformed successful JSON and preserves AbortError cancellation", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>success</html>", { status: 200 })));
    await expect(analyzeChange("ALTER TABLE orders ADD COLUMN note text;")).rejects.toThrow();

    const abort = new DOMException("The operation was aborted.", "AbortError");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abort));
    await expect(analyzeChange("ALTER TABLE orders ADD COLUMN note text;")).rejects.toBe(abort);
    vi.unstubAllGlobals();
  });
});
