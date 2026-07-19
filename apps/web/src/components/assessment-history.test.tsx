import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getHistory } from "@/lib/api";

import { AssessmentHistory } from "./assessment-history";

vi.mock("@/lib/api", () => ({ getHistory: vi.fn() }));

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

describe("AssessmentHistory", () => {
  it("does not request unscoped history and asks for an asset", () => {
    render(<AssessmentHistory />);

    expect(screen.getByText("Analyze or select an asset to view assessment history.")).toBeVisible();
    expect(getHistory).not.toHaveBeenCalled();
  });

  it("renders sourced raw history fields and retries DataHub errors", async () => {
    vi.mocked(getHistory)
      .mockRejectedValueOnce(new Error("unavailable"))
      .mockResolvedValueOnce([{ urn: "urn:li:document:one", title: "One", modified_at: "1720000000000" }]);
    render(<AssessmentHistory />);

    const urn = screen.getByLabelText("Asset URN");
    fireEvent.change(urn, { target: { value: "urn:li:dataset:orders" } });
    fireEvent.click(screen.getByRole("button", { name: "Load history" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("DataHub could not load assessment history.");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    await waitFor(() => expect(screen.getByText("1720000000000")).toBeVisible());
    expect(getHistory).toHaveBeenLastCalledWith("urn:li:dataset:orders", expect.any(AbortSignal));
    expect(screen.queryByText(/fixture|live/i)).not.toBeInTheDocument();
  });

  it("uses the honest empty wording and does not invent a modified value", async () => {
    vi.mocked(getHistory).mockResolvedValueOnce([]).mockResolvedValueOnce([
      { urn: "urn:li:document:two", title: "Two", modified_at: null },
    ]);
    render(<AssessmentHistory />);

    fireEvent.change(screen.getByLabelText("Asset URN"), { target: { value: "urn:li:dataset:orders" } });
    fireEvent.click(screen.getByRole("button", { name: "Load history" }));
    expect(await screen.findByText("No assessment documents were returned for this asset.")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Load history" }));
    expect(await screen.findByText("Two")).toBeVisible();
    expect(screen.queryByText(/modified|1970/i)).not.toBeInTheDocument();
  });

  it("invalidates a deferred history response when unmounted", async () => {
    let resolveHistory!: (items: [{ urn: string; title: string; modified_at: null }]) => void;
    const pending = new Promise<[{ urn: string; title: string; modified_at: null }]>((resolve) => {
      resolveHistory = resolve;
    });
    vi.mocked(getHistory).mockReturnValue(pending);
    const { unmount } = render(<AssessmentHistory />);

    fireEvent.change(screen.getByLabelText("Asset URN"), { target: { value: "urn:li:dataset:orders" } });
    fireEvent.click(screen.getByRole("button", { name: "Load history" }));
    const signal = vi.mocked(getHistory).mock.calls[0][1];
    stateWriteTracker.unmounted = true;
    unmount();
    expect(signal?.aborted).toBe(true);

    await act(async () => {
      resolveHistory([{ urn: "urn:li:document:late", title: "Late", modified_at: null }]);
      await pending;
    });

    expect(stateWriteTracker.afterUnmount).toBe(0);
  });
});
