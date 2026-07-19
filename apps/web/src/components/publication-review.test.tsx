import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { PublicationReview } from "./publication-review";

const preview = {
  digest: "a".repeat(64),
  reviewed_assessment: { summary: "Reviewed assessment." },
  plan: {
    items: [{ tool: "save_document", description: "Save the approved assessment", arguments: { title: "Assessment" } }],
  },
};

describe("PublicationReview", () => {
  it("does not publish until the user confirms the exact current digest", () => {
    const publish = vi.fn();
    render(<PublicationReview preview={preview} onPublish={publish} publishing={false} />);

    expect(screen.getByRole("button", { name: "Publish assessment" })).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed these DataHub changes/i }));
    fireEvent.click(screen.getByRole("button", { name: "Publish assessment" }));

    expect(publish).toHaveBeenCalledWith(preview.digest);
    expect(screen.getByText(preview.digest)).toBeVisible();
    expect(screen.getByText("save_document")).toBeVisible();
    expect(screen.getByRole("group", { name: /Confirm publication/i })).toBeVisible();
  });
});
