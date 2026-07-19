import type { Assessment } from "@/lib/contracts";

const stages = [
  "Parsed schema change",
  "Matched DataHub asset",
  "Traced downstream lineage",
  "Checked affected assets",
  "Found owners and quality signals",
  "Prepared safety plan",
];

type AnalysisProgressProps = {
  state: "analyzing" | "complete";
  assessment?: Assessment;
};

export function AnalysisProgress({ state, assessment }: AnalysisProgressProps) {
  if (state === "analyzing") {
    return <p className="analysis-status" role="status" aria-live="polite">Querying DataHub context.</p>;
  }

  const lineageUnavailable = !assessment?.evidence.field_lineage_available;
  const zeroDescendants = assessment?.evidence.downstream_count === 0;
  const uncertainty = lineageUnavailable || zeroDescendants;
  return (
    <section className="analysis-progress" aria-label="Evidence collection progress">
      <ol>
        {stages.map((stage) => <li key={stage}>{stage}</li>)}
      </ol>
      {uncertainty ? <p className="evidence-uncertainty">{lineageUnavailable ? "Field lineage is unavailable; " : ""}Zero descendants are still uncertain evidence, not a safe result.</p> : null}
    </section>
  );
}
