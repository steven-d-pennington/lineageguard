# Three-minute demo script

| Time | Story |
| --- | --- |
| 0:00–0:25 | “A column rename can be syntactically valid and still break reporting. Here is `customer_id` becoming `buyer_id` on Northstar orders.” Select **Dangerous column rename**. |
| 0:25–0:55 | Click **Analyze change**. Explain that LineageGuard parses the proposed change and uses DataHub metadata to identify the affected asset and investigate lineage; it never executes the SQL. |
| 0:55–1:35 | Show **high risk**, the reported lineage-distance view, and the Executive Revenue Dashboard. Call out that this is a business consequence, not just a schema diff. |
| 1:35–2:10 | Open Evidence and the safety plan. Explain confidence, owner/quality gaps, and that missing lineage remains uncertainty rather than a safety claim. |
| 2:10–2:35 | Select **Review publication**. Show the exact `save_document` and `add_structured_properties` plan and the required confirmation. In the fixture demo, publish only to show the explicit simulation/no-write message. |
| 2:35–2:55 | Explain that the fixture record was not stored in DataHub. Browser live writes are disabled until a dedicated isolated-target/readback harness exists; the current controlled-write proof is the separate isolated API integration acceptance. |
| 2:55–3:00 | “LineageGuard makes a migration’s path from SQL change to business impact reviewable before the change reaches production.” |

Do not demonstrate a live DataHub write unless the presenter has separate authorization and an isolated acceptance target.
