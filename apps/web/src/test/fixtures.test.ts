import { expect, it } from "vitest";

import { assessmentSchema } from "@/lib/contracts";

import { heroAssessment } from "./fixtures";

it("keeps the canonical hero assessment valid with intentional omissions", () => {
  expect(assessmentSchema.parse(heroAssessment)).toEqual(heroAssessment);
  expect(heroAssessment.change.old_type).toBeUndefined();
  expect(heroAssessment.change.new_type).toBeUndefined();
  expect(heroAssessment.rollout_steps).toHaveLength(2);
  expect(heroAssessment.validation_steps).toHaveLength(2);
  expect(heroAssessment.rollback_conditions).toHaveLength(2);
  expect(heroAssessment.recommended_reviewers).toHaveLength(1);
  expect(heroAssessment.evidence.unknowns).toEqual([]);
  const qualityAssetCount = heroAssessment.evidence.affected_assets.filter((asset) => asset.quality_checks.length > 0).length;
  expect(qualityAssetCount).toBe(4);
  expect(heroAssessment.evidence.quality_coverage).toBe(qualityAssetCount / heroAssessment.evidence.affected_assets.length);
  expect(heroAssessment.evidence.affected_assets).toHaveLength(7);
  expect(heroAssessment.evidence.affected_assets.length - qualityAssetCount).toBe(3);
});
