"use client";

import type { Assessment } from "@/lib/contracts";

export type NarrativeEdits = Pick<Assessment, "rollout_steps" | "validation_steps" | "rollback_conditions">;

type SafetyPlanProps = {
  value: NarrativeEdits;
  onChange: (value: NarrativeEdits) => void;
};

const sections: Array<{ key: keyof NarrativeEdits; label: string }> = [
  { key: "rollout_steps", label: "Rollout step" },
  { key: "validation_steps", label: "Validation step" },
  { key: "rollback_conditions", label: "Rollback condition" },
];

export function SafetyPlan({ value, onChange }: SafetyPlanProps) {
  function update(key: keyof NarrativeEdits, index: number, next: string) {
    onChange({ ...value, [key]: value[key].map((step, stepIndex) => stepIndex === index ? next : step) });
  }

  return (
    <section className="safety-plan" aria-labelledby="safety-plan-heading">
      <h2 id="safety-plan-heading">Safety plan</h2>
      {sections.map(({ key, label }) => (
        <fieldset key={key}>
          <legend>{label}s</legend>
          {value[key].map((step, index) => {
            const id = `${key}-${index}`;
            return (
              <div className="safety-step" key={id}>
                <label htmlFor={id}>{label} {index + 1}</label>
                <input id={id} value={step} onChange={(event) => update(key, index, event.target.value)} />
              </div>
            );
          })}
        </fieldset>
      ))}
    </section>
  );
}
