import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { heroAssessment } from "@/test/fixtures";

import { EvidencePanel } from "./evidence-panel";

afterEach(cleanup);

it("discloses exact evidence URNs and marks evidence-free factors as rule-based", () => {
  render(<EvidencePanel assessment={heroAssessment} />);

  expect(screen.getByText("Rule-based")).toBeVisible();
  fireEvent.click(screen.getByText("Show DataHub evidence"));
  expect(screen.getByText("urn:li:dataset:(urn:li:dataPlatform:snowflake,northstar.analytics.customer_health,PROD)")).toBeVisible();
});

it("renders factual gaps once from top-level unknowns", () => {
  render(<EvidencePanel assessment={heroAssessment} />);

  expect(screen.getByText("One affected asset has no metadata owner.")).toBeVisible();
  expect(screen.getByText("Three affected assets have no quality metadata.")).toBeVisible();
  expect(screen.getAllByText(/metadata owner/)).toHaveLength(1);
  expect(screen.getByText("6/7 metadata contacts")).toBeVisible();
  expect(screen.getByText(/orders freshness.*metadata signal/i)).toBeVisible();
  expect(screen.getByText(/quality checks are metadata, not passed checks/i)).toBeVisible();
});
