import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import type { Assessment } from "@/lib/contracts";
import { heroAssessment } from "@/test/fixtures";

import { BlastRadius } from "./blast-radius";

type Asset = Assessment["evidence"]["affected_assets"][number];

afterEach(cleanup);

function asset(name: string, entity_type: string, hop: number, urn: string, critical = false): Asset {
  return { urn, name, entity_type, hop, owner_names: [], quality_checks: [], critical };
}

it("groups a scrambled canonical response by reported distance with deterministic code-point ordering", () => {
  const assets = [...heroAssessment.evidence.affected_assets].reverse();
  render(<BlastRadius targetName={heroAssessment.evidence.target_name} assets={assets} />);

  const affectedAssets = screen.getByRole("list", { name: "Affected assets" });
  expect(
    within(affectedAssets)
      .getAllByRole("listitem")
      .filter((item) => item.classList.contains("asset-row"))
      .map((item) => item.querySelector(".asset-name")?.textContent),
  ).toEqual([
    "orders",
    "customer_health",
    "orders_daily",
    "Orders overview",
    "revenue_daily",
    "Revenue overview",
    "customer-risk",
  ]);
  expect(screen.getByRole("heading", { name: "Hop not reported (1)" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "1 hop downstream (2)" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "2 hops downstream (2)" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "3 hops downstream (2)" })).toBeVisible();
});

it("exposes every affected asset, the changed source, and criticality without requiring the ruler", () => {
  render(<BlastRadius targetName={heroAssessment.evidence.target_name} assets={heroAssessment.evidence.affected_assets} />);

  expect(screen.getByRole("list", { name: "Affected assets" })).toBeVisible();
  expect(screen.getByText("Changed source")).toBeVisible();
  expect(screen.getByText(heroAssessment.evidence.target_name)).toBeVisible();
  for (const item of heroAssessment.evidence.affected_assets) expect(screen.getByText(item.name)).toBeVisible();
  expect(screen.getByText("Critical")).toBeVisible();
  expect(screen.getByText("Connections between individual assets were not returned.")).toBeVisible();
});

it("keeps the SVG decorative and free of claimed lineage connections", () => {
  const { container } = render(<BlastRadius targetName={heroAssessment.evidence.target_name} assets={heroAssessment.evidence.affected_assets} />);
  const ruler = container.querySelector(".blast-radius svg");

  expect(ruler).toHaveAttribute("aria-hidden", "true");
  expect(ruler).toHaveAttribute("focusable", "false");
  expect(ruler).not.toHaveAttribute("tabindex");
  expect(ruler?.querySelectorAll("path, marker, [marker-start], [marker-mid], [marker-end]")).toHaveLength(0);
});

it("uses honest empty and missing-distance wording", () => {
  const { rerender } = render(<BlastRadius targetName="commerce.orders" assets={[]} />);

  expect(screen.getByText("No affected assets were returned by DataHub.")).toBeVisible();
  expect(screen.getByText("Changed source")).toBeVisible();

  rerender(<BlastRadius targetName="commerce.orders" assets={[asset("unreported_orders", "dataset", 0, "urn:unreported")]} />);
  expect(screen.getByRole("heading", { name: "Hop not reported (1)" })).toBeVisible();
  expect(screen.getAllByText("Hop not reported").length).toBeGreaterThan(0);
});

it("hides the ruler below 720px and protects identifiers from overflow", () => {
  const css = readFileSync(resolve(import.meta.dirname, "../app/globals.css"), "utf8");

  expect(css).toMatch(/@media \(max-width:\s*720px\)[\s\S]*\.distance-ruler\s*\{[\s\S]*display:\s*none/);
  expect(css).toMatch(/\.asset-name,[\s\S]*\.asset-urn\s*\{[\s\S]*min-inline-size:\s*0[\s\S]*max-width:\s*100%[\s\S]*overflow-wrap:\s*anywhere/);
});
