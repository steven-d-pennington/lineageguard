import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, analyzeChange } from "@/lib/api";
import type { AnalyzeResult } from "@/lib/contracts";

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
        if (stateWriteTracker.unmounted) {
          stateWriteTracker.afterUnmount += 1;
        }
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

describe("AssessmentWorkspace", () => {
  it("aborts an in-flight analysis when unmounted", () => {
    const pending = new Promise<never>(() => {});
    vi.mocked(analyzeChange).mockReturnValue(pending);
    const { unmount } = render(<AssessmentWorkspace />);

    fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
    fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));

    const signal = vi.mocked(analyzeChange).mock.calls[0][2];
    expect(signal?.aborted).toBe(false);
    unmount();
    expect(signal?.aborted).toBe(true);
  });

  it("does not write state when an aborted request resolves after unmount", async () => {
    let resolveRequest!: (result: AnalyzeResult) => void;
    const pending = new Promise<AnalyzeResult>((resolve) => {
      resolveRequest = resolve;
    });
    vi.mocked(analyzeChange).mockReturnValue(pending);
    const { unmount } = render(<AssessmentWorkspace />);

    fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
    fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));

    stateWriteTracker.unmounted = true;
    unmount();
    await act(async () => {
      resolveRequest({
        status: "asset_not_found",
        candidates: [],
        message: "Late result.",
      });
      await pending;
    });

    expect(stateWriteTracker.afterUnmount).toBe(0);
  });

  it("aborts a superseded request and ignores its late result", async () => {
    let resolveFirst!: (result: AnalyzeResult) => void;
    let resolveSecond!: (result: AnalyzeResult) => void;
    const first = new Promise<AnalyzeResult>((resolve) => {
      resolveFirst = resolve;
    });
    const second = new Promise<AnalyzeResult>((resolve) => {
      resolveSecond = resolve;
    });
    vi.mocked(analyzeChange).mockReturnValueOnce(first).mockReturnValueOnce(second);
    const { container } = render(<AssessmentWorkspace />);

    fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
    const form = container.querySelector("form");
    expect(form).not.toBeNull();
    act(() => {
      fireEvent.submit(form!);
      fireEvent.submit(form!);
    });

    expect(analyzeChange).toHaveBeenCalledTimes(2);
    expect(vi.mocked(analyzeChange).mock.calls[0][2]?.aborted).toBe(true);
    expect(vi.mocked(analyzeChange).mock.calls[1][2]?.aborted).toBe(false);

    await act(async () => {
      resolveFirst({ status: "asset_not_found", candidates: [], message: "Stale result." });
      await first;
    });
    expect(screen.queryByText("Validated result: asset_not_found")).not.toBeInTheDocument();

    await act(async () => {
      resolveSecond({
        status: "needs_asset_confirmation",
        candidates: [
          {
            urn: "urn:one",
            name: "orders",
            platform: "postgres",
            database: "northstar",
            qualified_name: "northstar.commerce.orders",
            exact_match: false,
          },
          {
            urn: "urn:two",
            name: "orders",
            platform: "postgres",
            database: "warehouse",
            qualified_name: "warehouse.commerce.orders",
            exact_match: false,
          },
        ],
      });
      await second;
    });
    expect(screen.getByText("Validated result: needs_asset_confirmation")).toBeInTheDocument();
  });

  it("keeps validated non-complete results for the next workflow step", async () => {
    vi.mocked(analyzeChange).mockResolvedValue({
      status: "asset_not_found",
      candidates: [],
      message: "No matching asset.",
    });
    render(<AssessmentWorkspace />);

    fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
    fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));

    await waitFor(() => expect(screen.getByText("Validated result: asset_not_found")).toBeInTheDocument());
  });

  it("shows an actionable error and clears the progress state", async () => {
    vi.mocked(analyzeChange).mockRejectedValue(
      new ApiError(422, "Only ALTER TABLE schema changes are supported.", "unsupported_migration", "Only ALTER TABLE schema changes are supported."),
    );
    render(<AssessmentWorkspace />);

    fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
    fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Analysis could not be completed. Only ALTER TABLE schema changes are supported.",
      ),
    );
    expect(screen.getByText("Ready for analysis.")).toBeInTheDocument();
  });
});
