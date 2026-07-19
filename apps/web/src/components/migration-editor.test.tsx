import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { MigrationEditor } from "./migration-editor";

afterEach(cleanup);

describe("MigrationEditor", () => {
  it("loads the hero migration and submits it", () => {
    const onAnalyze = vi.fn();
    render(<MigrationEditor disabled={false} onAnalyze={onAnalyze} />);

    fireEvent.click(screen.getByRole("button", { name: "Dangerous column rename" }));
    fireEvent.click(screen.getByRole("button", { name: "Analyze change" }));

    expect(onAnalyze).toHaveBeenCalledWith(
      expect.stringContaining("RENAME COLUMN customer_id TO buyer_id"),
    );
  });

  it("describes metadata-only analysis and protects blank or active submissions", () => {
    const onAnalyze = vi.fn();
    const { rerender } = render(<MigrationEditor disabled={false} onAnalyze={onAnalyze} />);

    const editor = screen.getByRole("textbox", { name: "Migration SQL" });
    expect(editor).toHaveAttribute("aria-describedby");
    expect(screen.getByText(/analyzes metadata and never executes SQL/i)).toHaveAttribute(
      "id",
      editor.getAttribute("aria-describedby"),
    );
    expect(screen.getByRole("button", { name: "Analyze change" })).toBeDisabled();
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(4);
    expect(buttons.slice(0, 3).every((button) => button.type === "button")).toBe(true);
    expect(buttons[3]).toHaveAttribute("type", "submit");

    fireEvent.change(editor, { target: { value: "ALTER TABLE commerce.orders ADD COLUMN note text;" } });
    expect(screen.getByRole("button", { name: "Analyze change" })).toBeEnabled();

    rerender(<MigrationEditor disabled onAnalyze={onAnalyze} />);
    expect(screen.getByRole("button", { name: /analyzing change/i })).toBeDisabled();
  });
});
