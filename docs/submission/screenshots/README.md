# Screenshot evidence

The committed screenshots are generated from the self-contained **fixture** Playwright/startup path and are safe local evidence only:

- `01-migration-entry.png` — empty migration editor.
- `02-risk-result.png` — Northstar fixture high-risk result.
- `03-distance-view.png` — reported lineage-distance view and affected-asset list.
- `04-publication-preview.png` — exact fixture publication preview before confirmation.
- `05-fixture-publication-result.png` — explicit fixture simulation result stating that no DataHub write occurred.

Do not use these screenshots as proof of a live DataHub mutation. A DataHub-document screenshot is intentionally absent: browser `live-write` mode is disabled until a dedicated isolated-target, document/search/property-readback harness exists and is separately authorized. The existing isolated API integration acceptance remains the only controlled-write proof.
