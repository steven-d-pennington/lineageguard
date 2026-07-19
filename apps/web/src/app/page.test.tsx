import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AppShell } from "@/components/app-shell";

import Home from "./page";

describe("Home", () => {
  it("provides the shell skip target and labelled change-control work surface", () => {
    render(
      <AppShell>
        <Home />
      </AppShell>,
    );

    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#main-content",
    );
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
    expect(screen.getByLabelText("Change control rail")).toBeInTheDocument();
    expect(screen.getByLabelText("Evidence surface")).toBeInTheDocument();
  });
});
