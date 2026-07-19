import type { Assessment } from "@/lib/contracts";

export function RiskHeader({ assessment }: { assessment: Assessment }) {
  const evidence = assessment.evidence;
  const datasets = evidence.affected_assets.filter((asset) => asset.entity_type.toLowerCase() === "dataset").length;
  const modelLabel = evidence.ml_asset_count === 1 ? "ML model" : "ML models";
  const criticalLabel = evidence.critical_count === 1 ? "critical asset" : "critical assets";

  return (
    <header className={`risk-thesis risk-${assessment.score.risk_label.toLowerCase()}`}>
      <p className="eyebrow">Migration preflight / {assessment.score.risk_score.toString().padStart(3, "0")}</p>
      <h1>{assessment.score.risk_label} risk</h1>
      <p className="risk-impact">{datasets} datasets, {evidence.dashboard_count} dashboards, and {evidence.ml_asset_count} {modelLabel}</p>
      <p className="confidence">Confidence: {assessment.score.confidence_label} · {assessment.score.confidence_score}/100</p>
      <p className="critical-count">{evidence.critical_count} {criticalLabel}</p>
    </header>
  );
}
