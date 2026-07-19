import type { Assessment } from "@/lib/contracts";

function uniqueOwners(assessment: Assessment) {
  return [...new Set(assessment.evidence.affected_assets.flatMap((asset) => asset.owner_names))];
}

export function EvidencePanel({ assessment }: { assessment: Assessment }) {
  const evidence = assessment.evidence;
  const owners = uniqueOwners(assessment);
  const ownerCount = Math.round(evidence.owner_coverage * evidence.affected_assets.length);

  return (
    <section className="evidence-panel" aria-labelledby="evidence-heading">
      <h2 id="evidence-heading">Evidence</h2>
      <dl className="evidence-facts">
        <div><dt>Target field</dt><dd>{evidence.target_field_type ? `${evidence.target_field_type.field_name}: ${evidence.target_field_type.data_type}` : "Unavailable"}</dd></div>
        <div><dt>Owner coverage</dt><dd>{ownerCount}/{evidence.affected_assets.length} metadata contacts</dd></div>
        <div><dt>Quality metadata</dt><dd>{Math.round(evidence.quality_coverage * evidence.affected_assets.length)}/{evidence.affected_assets.length} affected assets</dd></div>
        <div><dt>Prior warnings</dt><dd>{evidence.prior_warning_count}</dd></div>
      </dl>

      <section aria-labelledby="risk-factors-heading">
        <h3 id="risk-factors-heading">Risk factors</h3>
        <ul>
          {assessment.score.risk_factors.map((factor) => (
            <li key={factor.code}>
              <span>{factor.label}</span>{" "}
              {factor.evidence_urns.length === 0 ? <span className="rule-based">Rule-based</span> : null}
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="claims-heading">
        <h3 id="claims-heading">Claims</h3>
        <ul>
          {assessment.claims.map((claim) => (
            <li key={claim.text}>
              <p>{claim.text}</p>
              <details>
                <summary>Show DataHub evidence</summary>
                <ul>{claim.evidence_urns.map((urn) => <li className="urn" key={urn}>{urn}</li>)}</ul>
              </details>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="owners-heading">
        <h3 id="owners-heading">Metadata contacts</h3>
        <p>Owners are metadata contacts, not approvers.</p>
        <ul>{owners.map((owner) => <li key={owner}>{owner}</li>)}</ul>
      </section>

      <section aria-labelledby="affected-assets-heading">
        <h3 id="affected-assets-heading">Affected assets</h3>
        <p>Quality checks are metadata, not passed checks.</p>
        <ul>
          {evidence.affected_assets.map((asset) => (
            <li key={asset.urn}>
              {asset.name} ({asset.entity_type})
              {asset.quality_checks.length > 0 ? ` — ${asset.quality_checks.join(", ")} metadata signal` : null}
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="unknowns-heading">
        <h3 id="unknowns-heading">Factual gaps</h3>
        <ul>{assessment.unknowns.map((unknown) => <li key={unknown}>{unknown}</li>)}</ul>
      </section>
    </section>
  );
}
