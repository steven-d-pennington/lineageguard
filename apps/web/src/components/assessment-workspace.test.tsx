import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, analyzeChange, createPublicationPreview, publishAssessment } from "@/lib/api";
import { heroAssessment } from "@/test/fixtures";

import { AssessmentWorkspace } from "./assessment-workspace";

vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api")>();
  return { ...original, analyzeChange: vi.fn(), createPublicationPreview: vi.fn(), publishAssessment: vi.fn() };
});

const stateWriteTracker = vi.hoisted(() => ({ afterUnmount: 0, unmounted: false }));

vi.mock("react", async (importOriginal) => {
  const original = await importOriginal<typeof import("react")>();
  return {
    ...original,
    useState<T>(initialState: T | (() => T)) {
      const [state, setState] = original.useState(initialState);
      const trackedSetState: typeof setState = (nextState) => {
        if (stateWriteTracker.unmounted) stateWriteTracker.afterUnmount += 1;
        setState(nextState);
      };
      return [state, trackedSetState] as const;
    },
  };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  stateWriteTracker.afterUnmount = 0;
  stateWriteTracker.unmounted = false;
});

function startAnalysis() {
  fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
  fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));
}

describe("AssessmentWorkspace", () => {
  it("previews changed narrative only and publishes the confirmed current digest", async () => {
    vi.mocked(analyzeChange).mockResolvedValue({ status: "complete", candidates: [], assessment: heroAssessment });
    vi.mocked(createPublicationPreview).mockResolvedValue({
      digest: "b".repeat(64),
      plan: { items: [{ tool: "save_document", description: "Save the approved assessment", arguments: {} }] },
      reviewed_assessment: heroAssessment,
    });
    vi.mocked(publishAssessment).mockResolvedValue({ status: "complete", simulation: false, results: [] });
    render(<AssessmentWorkspace />);

    startAnalysis();
    await screen.findByRole("heading", { name: "High risk" });
    fireEvent.change(screen.getByLabelText("Rollout step 1"), { target: { value: "Deploy after approval." } });
    fireEvent.click(screen.getByRole("button", { name: "Review publication" }));
    await screen.findByRole("heading", { name: "Review publication" });
    expect(createPublicationPreview).toHaveBeenCalledWith(
      heroAssessment.id,
      { rollout_steps: ["Deploy after approval.", heroAssessment.rollout_steps[1]] },
      expect.any(AbortSignal),
    );
    expect(screen.getByRole("button", { name: "Publish assessment" })).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed these DataHub changes/i }));
    fireEvent.click(screen.getByRole("button", { name: "Publish assessment" }));

    await screen.findByRole("heading", { name: "Published to DataHub" });
    expect(publishAssessment).toHaveBeenCalledWith(heroAssessment.id, "b".repeat(64), expect.any(AbortSignal));
  });

  it("requires a fresh preview after a stale publication response", async () => {
    vi.mocked(analyzeChange).mockResolvedValue({ status: "complete", candidates: [], assessment: heroAssessment });
    vi.mocked(createPublicationPreview).mockResolvedValue({ digest: "c".repeat(64), plan: { items: [] }, reviewed_assessment: heroAssessment });
    vi.mocked(publishAssessment).mockRejectedValue(new ApiError(409, "Stale", "stale_publication_preview", "Stale"));
    render(<AssessmentWorkspace />);

    startAnalysis();
    await screen.findByRole("heading", { name: "High risk" });
    fireEvent.click(screen.getByRole("button", { name: "Review publication" }));
    await screen.findByRole("checkbox", { name: /I reviewed these DataHub changes/i });
    fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed these DataHub changes/i }));
    fireEvent.click(screen.getByRole("button", { name: "Publish assessment" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Generate a new preview before publishing.");
    expect(screen.queryByText("c".repeat(64))).not.toBeInTheDocument();
  });

  it("discards a stale preview response after a new assessment begins", async () => {
    let resolvePreview!: (value: { digest: string; plan: { items: []; }; reviewed_assessment: typeof heroAssessment }) => void;
    vi.mocked(analyzeChange).mockResolvedValue({ status: "complete", candidates: [], assessment: heroAssessment });
    vi.mocked(createPublicationPreview).mockReturnValue(new Promise((resolve) => { resolvePreview = resolve; }));
    render(<AssessmentWorkspace />);

    startAnalysis();
    await screen.findByRole("heading", { name: "High risk" });
    fireEvent.click(screen.getByRole("button", { name: "Review publication" }));
    fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));
    await act(async () => { resolvePreview({ digest: "d".repeat(64), plan: { items: [] }, reviewed_assessment: heroAssessment }); });

    expect(screen.queryByRole("heading", { name: "Review publication" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "High risk" })).toBeVisible();
  });

  it("uses truthful simulation and partial-publication outcome wording", async () => {
    vi.mocked(analyzeChange).mockResolvedValue({ status: "complete", candidates: [], assessment: heroAssessment });
    vi.mocked(createPublicationPreview).mockResolvedValue({ digest: "e".repeat(64), plan: { items: [] }, reviewed_assessment: heroAssessment });
    vi.mocked(publishAssessment).mockResolvedValue({
      status: "partial",
      simulation: true,
      results: [
        { tool: "save_document", success: true, skipped: false, response: {}, error: null },
        { tool: "add_structured_properties", success: false, skipped: false, response: null, error: "denied" },
        { tool: "notify", success: false, skipped: true, response: null, error: "not run" },
      ],
    });
    render(<AssessmentWorkspace />);

    startAnalysis();
    await screen.findByRole("heading", { name: "High risk" });
    fireEvent.click(screen.getByRole("button", { name: "Review publication" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: /I reviewed these DataHub changes/i }));
    fireEvent.click(screen.getByRole("button", { name: "Publish assessment" }));

    expect(await screen.findByRole("heading", { name: "Fixture publication partially simulated" })).toBeVisible();
    expect(screen.getByText("No DataHub write occurred.")).toBeVisible();
    expect(screen.getByRole("heading", { name: "Successful tools" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Failed tools" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Skipped tools" })).toBeVisible();
    expect(screen.queryByText("Published to DataHub")).not.toBeInTheDocument();
  });

  it("does not offer a publication retry after DataHub saves before history refresh fails", async () => {
    vi.mocked(analyzeChange).mockResolvedValue({ status: "complete", candidates: [], assessment: heroAssessment });
    vi.mocked(createPublicationPreview).mockResolvedValue({ digest: "f".repeat(64), plan: { items: [] }, reviewed_assessment: heroAssessment });
    vi.mocked(publishAssessment).mockRejectedValue(new ApiError(503, "Saved", "integration_unavailable", "Assessment document was saved, but DataHub history discovery is unavailable."));
    render(<AssessmentWorkspace />);

    startAnalysis();
    await screen.findByRole("heading", { name: "High risk" });
    fireEvent.click(screen.getByRole("button", { name: "Review publication" }));
    fireEvent.click(await screen.findByRole("checkbox", { name: /I reviewed these DataHub changes/i }));
    fireEvent.click(screen.getByRole("button", { name: "Publish assessment" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("may already be saved in DataHub");
    expect(screen.queryByRole("button", { name: "Review publication" })).not.toBeInTheDocument();
  });

  it("retries the same SQL with an explicitly selected candidate URN", async () => {
    vi.mocked(analyzeChange)
      .mockResolvedValueOnce({
        status: "needs_asset_confirmation",
        candidates: [
          { urn: "urn:one", name: "orders", platform: "postgres", database: "northstar", qualified_name: "northstar.commerce.orders", exact_match: false },
          { urn: "urn:two", name: "orders", platform: "postgres", database: "warehouse", qualified_name: "warehouse.commerce.orders", exact_match: false },
        ],
      })
      .mockResolvedValueOnce({ status: "complete", candidates: [], assessment: heroAssessment });
    render(<AssessmentWorkspace />);

    startAnalysis();
    await screen.findByRole("group", { name: "Confirm DataHub asset" });
    expect(screen.getByLabelText(/northstar\.commerce\.orders.*postgres.*northstar/i)).not.toBeChecked();
    fireEvent.click(screen.getByLabelText(/warehouse\.commerce\.orders.*postgres.*warehouse/i));
    fireEvent.click(screen.getByRole("button", { name: "Confirm asset and analyze" }));

    await waitFor(() => expect(screen.getByRole("heading", { name: "High risk" })).toBeVisible());
    expect(analyzeChange).toHaveBeenNthCalledWith(
      2,
      expect.stringContaining("RENAME COLUMN customer_id TO buyer_id"),
      "urn:two",
      expect.any(AbortSignal),
    );
  });

  it.each([
    ["asset_not_found", { status: "asset_not_found" as const, candidates: [], message: "No DataHub asset matched this table." }, "No DataHub asset matched this table."],
    ["unsupported SQL", new ApiError(422, "Unsupported", "unsupported_migration", "Unsupported"), "Supported SQL operations: add, rename, drop, and change-type."],
    ["503 DataHub failure", new ApiError(503, "Gateway unavailable", "datahub_unavailable", "Gateway unavailable"), "DataHub could not be reached. Check the configured connection and try again."],
  ])("shows a truthful %s error without a result", async (_name, response, expected) => {
    if (response instanceof Error) {
      vi.mocked(analyzeChange).mockRejectedValue(response);
    } else {
      vi.mocked(analyzeChange).mockResolvedValue(response);
    }
    render(<AssessmentWorkspace />);

    startAnalysis();

    expect(await screen.findByRole("alert")).toHaveTextContent(expected);
    expect(screen.queryByRole("heading", { name: /risk/i })).not.toBeInTheDocument();
    expect(screen.queryByText("Querying DataHub context.")).not.toBeInTheDocument();
  });

  it("clears prior evidence before a new request that fails", async () => {
    vi.mocked(analyzeChange)
      .mockResolvedValueOnce({ status: "complete", candidates: [], assessment: heroAssessment })
      .mockRejectedValueOnce(new ApiError(503, "Gateway unavailable", "datahub_unavailable", "Gateway unavailable"));
    render(<AssessmentWorkspace />);

    startAnalysis();
    expect(await screen.findByRole("heading", { name: "High risk" })).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));

    expect(screen.queryByRole("heading", { name: "High risk" })).not.toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("DataHub could not be reached. Check the configured connection and try again.");
  });

  it("aborts a superseded request and ignores its stale completion", async () => {
    let resolveFirst!: (value: { status: "complete"; candidates: []; assessment: typeof heroAssessment }) => void;
    let resolveSecond!: (value: { status: "asset_not_found"; candidates: []; message: string }) => void;
    const first = new Promise<{ status: "complete"; candidates: []; assessment: typeof heroAssessment }>((resolve) => { resolveFirst = resolve; });
    const second = new Promise<{ status: "asset_not_found"; candidates: []; message: string }>((resolve) => { resolveSecond = resolve; });
    vi.mocked(analyzeChange).mockReturnValueOnce(first).mockReturnValueOnce(second);
    const { container } = render(<AssessmentWorkspace />);

    fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
    const form = container.querySelector("form");
    expect(form).not.toBeNull();
    act(() => { fireEvent.submit(form!); fireEvent.submit(form!); });
    expect(vi.mocked(analyzeChange).mock.calls[0][2]?.aborted).toBe(true);

    await act(async () => { resolveFirst({ status: "complete", candidates: [], assessment: heroAssessment }); await first; });
    expect(screen.queryByRole("heading", { name: "High risk" })).not.toBeInTheDocument();
    await act(async () => { resolveSecond({ status: "asset_not_found", candidates: [], message: "No matching asset." }); await second; });
    expect(await screen.findByRole("alert")).toHaveTextContent("No matching asset.");
  });

  it("aborts an in-flight analysis when unmounted", () => {
    vi.mocked(analyzeChange).mockReturnValue(new Promise(() => {}));
    const { unmount } = render(<AssessmentWorkspace />);

    startAnalysis();
    const signal = vi.mocked(analyzeChange).mock.calls[0][2];
    unmount();

    expect(signal?.aborted).toBe(true);
  });

  it("invalidates a late completion after unmount without writing state", async () => {
    let resolveRequest!: (value: { status: "complete"; candidates: []; assessment: typeof heroAssessment }) => void;
    const pending = new Promise<{ status: "complete"; candidates: []; assessment: typeof heroAssessment }>((resolve) => { resolveRequest = resolve; });
    vi.mocked(analyzeChange).mockReturnValue(pending);
    const { unmount } = render(<AssessmentWorkspace />);

    startAnalysis();
    stateWriteTracker.unmounted = true;
    unmount();
    await act(async () => { resolveRequest({ status: "complete", candidates: [], assessment: heroAssessment }); await pending; });

    expect(stateWriteTracker.afterUnmount).toBe(0);
  });
});
