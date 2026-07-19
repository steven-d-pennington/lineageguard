import type { z } from "zod";

import { assetSchema } from "@/lib/contracts";

type Asset = z.infer<typeof assetSchema>;

function compareCodePoints(left: string, right: string) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function groupLabel(hop: number, count: number) {
  if (hop === 0) return `Hop not reported (${count})`;
  return `${hop} ${hop === 1 ? "hop" : "hops"} downstream (${count})`;
}

function sortedGroups(assets: Asset[]) {
  const groups = new Map<number, Asset[]>();
  const sorted = [...assets].sort(
    (left, right) =>
      left.hop - right.hop ||
      compareCodePoints(left.entity_type.toLowerCase(), right.entity_type.toLowerCase()) ||
      compareCodePoints(left.name.toLowerCase(), right.name.toLowerCase()) ||
      compareCodePoints(left.name, right.name) ||
      compareCodePoints(left.urn, right.urn),
  );

  for (const asset of sorted) {
    const group = groups.get(asset.hop) ?? [];
    group.push(asset);
    groups.set(asset.hop, group);
  }

  return groups;
}

function DistanceRuler({ groups }: { groups: Map<number, Asset[]> }) {
  const entries = [...groups.entries()];
  const spacing = 720 / Math.max(entries.length, 1);

  return (
    <svg aria-hidden="true" className="distance-ruler" focusable="false" viewBox="0 0 1000 260">
      <text className="distance-ruler-label" x="70" y="32">Source</text>
      <rect className="source-marker" height="18" width="18" x="70" y="54" />
      {entries.map(([hop, assets], index) => {
        const x = 240 + index * spacing;
        return (
          <g key={hop}>
            <text className="distance-ruler-label" textAnchor="middle" x={x} y="32">
              {hop === 0 ? "Hop not reported" : `Hop ${hop}`}
            </text>
            <line className="distance-ruler-column" x1={x} x2={x} y1="54" y2="230" />
            {assets.map((asset, assetIndex) => (
              <rect className={asset.critical ? "distance-ruler-mark is-critical" : "distance-ruler-mark"} height="12" key={asset.urn} width="12" x={x - 6} y={64 + assetIndex * 22} />
            ))}
          </g>
        );
      })}
    </svg>
  );
}

export function BlastRadius({ targetName, assets }: { targetName: string; assets: Asset[] }) {
  const groups = sortedGroups(assets);

  return (
    <section aria-labelledby="blast-radius-title" className="blast-radius">
      <header>
        <p>DataHub lineage evidence</p>
        <h2 id="blast-radius-title">Affected assets by reported lineage distance</h2>
      </header>
      <p className="changed-source"><span>Changed source</span> <strong>{targetName}</strong></p>
      <p className="lineage-limit">Connections between individual assets were not returned.</p>
      <DistanceRuler groups={groups} />
      {groups.size === 0 ? <p className="blast-empty">No affected assets were returned by DataHub.</p> : (
        <ol aria-label="Affected assets" className="asset-list">
          {[...groups.entries()].map(([hop, group]) => {
            const headingId = `reported-hop-${hop}`;
            return (
              <li className="asset-group" key={hop}>
                <h3 id={headingId}>{groupLabel(hop, group.length)}</h3>
                <ol aria-labelledby={headingId}>
                  {group.map((asset) => (
                    <li className="asset-row" key={asset.urn}>
                      <span className="asset-entity">{asset.entity_type}</span>
                      <span className="asset-name">{asset.name}</span>
                      {asset.critical ? <strong className="critical-asset"><i aria-hidden="true" />Critical</strong> : null}
                      <small>{asset.hop === 0 ? "Hop not reported" : `Hop ${asset.hop}`}</small>
                      <span className="asset-urn">{asset.urn}</span>
                    </li>
                  ))}
                </ol>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
