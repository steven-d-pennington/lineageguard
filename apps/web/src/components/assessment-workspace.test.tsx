import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, analyzeChange } from "@/lib/api";
import { heroAssessment } from "@/test/fixtures";

import { AssessmentWorkspace } from "./assessment-workspace";

vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api")>();
  return { ...original, analyzeChange: vi.fn() };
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
