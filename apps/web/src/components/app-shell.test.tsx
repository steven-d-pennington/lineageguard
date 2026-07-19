import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AppShell } from "./app-shell";

describe("AppShell", () => {
  it("exposes the product and primary navigation", () => {
    const { container } = render(
      <AppShell>
        <main>Content</main>
      </AppShell>,
    );

    expect(screen.getByRole("banner")).toHaveTextContent("LineageGuard");
    expect(screen.getByRole("link", { name: "New assessment" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(
      screen.getByRole("link", { name: "Assessment history" }),
    ).toHaveAttribute("href", "/history");
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#main-content",
    );
    expect(screen.getByText("DataHub evidence")).toBeVisible();
    expect(container.querySelector(".environment i")).not.toBeInTheDocument();
  });
});
