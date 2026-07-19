import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, analyzeChange } from "@/lib/api";

import { AssessmentWorkspace } from "./assessment-workspace";

vi.mock("@/lib/api", async (importOriginal) => {
  const original = await importOriginal<typeof import("@/lib/api")>();
  return { ...original, analyzeChange: vi.fn() };
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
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
