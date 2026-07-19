import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { heroAssessment } from "@/test/fixtures";

import { SafetyPlan } from "./safety-plan";

it("labels inputs, preserves row order, and emits copied narrative arrays only", () => {
  const onChange = vi.fn();
  const value = {
    rollout_steps: [...heroAssessment.rollout_steps],
    validation_steps: [...heroAssessment.validation_steps],
    rollback_conditions: [...heroAssessment.rollback_conditions],
  };
  render(<SafetyPlan value={value} onChange={onChange} />);

  const rolloutInputs = screen.getAllByRole("textbox", { name: /rollout step/i });
  expect(rolloutInputs.map((input) => input.getAttribute("value"))).toEqual(heroAssessment.rollout_steps);
  fireEvent.change(rolloutInputs[0], { target: { value: "Notify owners before maintenance." } });

  expect(onChange).toHaveBeenLastCalledWith({
    rollout_steps: ["Notify owners before maintenance.", heroAssessment.rollout_steps[1]],
    validation_steps: heroAssessment.validation_steps,
    rollback_conditions: heroAssessment.rollback_conditions,
  });
  expect(value.rollout_steps).toEqual(heroAssessment.rollout_steps);
});
