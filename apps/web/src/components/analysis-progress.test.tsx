import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { heroAssessment } from "@/test/fixtures";

import { AnalysisProgress } from "./analysis-progress";

it("shows one honest pending status and the six completed evidence stages", () => {
  const { rerender } = render(<AnalysisProgress state="analyzing" />);
  expect(screen.getByRole("status")).toHaveTextContent("Querying DataHub context.");
  expect(screen.queryByText(/%/)).not.toBeInTheDocument();

  rerender(<AnalysisProgress state="complete" assessment={heroAssessment} />);
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(screen.getAllByRole("listitem")).toHaveLength(6);
  expect(screen.getByText("Prepared safety plan")).toBeVisible();
});

it("keeps unavailable field lineage visibly uncertain", () => {
  render(<AnalysisProgress state="complete" assessment={{ ...heroAssessment, evidence: { ...heroAssessment.evidence, field_lineage_available: false, downstream_count: 0 } }} />);

  expect(screen.getByText(/field lineage is unavailable/i)).toBeVisible();
});

it("keeps zero descendants visibly uncertain even when field lineage is available", () => {
  const { container } = render(<AnalysisProgress state="complete" assessment={{ ...heroAssessment, evidence: { ...heroAssessment.evidence, field_lineage_available: true, downstream_count: 0 } }} />);

  expect(within(container).getByText(/zero descendants are still uncertain evidence/i)).toBeVisible();
});
