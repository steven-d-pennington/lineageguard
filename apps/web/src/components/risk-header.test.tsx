import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { heroAssessment } from "@/test/fixtures";

import { RiskHeader } from "./risk-header";

it("leads with risk, confidence, exact impact, and the critical asset count", () => {
  render(<RiskHeader assessment={heroAssessment} />);

  expect(screen.getByRole("heading", { name: "High risk" })).toBeVisible();
  expect(screen.getByText(/confidence: high.*91\/100/i)).toBeVisible();
  expect(screen.getByText("4 datasets, 2 dashboards, and 1 ML model")).toBeVisible();
  expect(screen.getByText("1 critical asset")).toBeVisible();
});
