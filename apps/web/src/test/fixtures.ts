import { assessmentSchema } from "@/lib/contracts";

export const heroAssessment = assessmentSchema.parse({
  id: "assessment-northstar-customer-id",
  change: {
    kind: "rename_column",
    table: { database: "northstar", schema: "commerce", name: "orders" },
    column: "customer_id",
    new_column: "buyer_id",
    source_sql: "ALTER TABLE commerce.orders RENAME COLUMN customer_id TO buyer_id;",
  },
  target_urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)",
  summary: "Renaming customer_id affects downstream business reporting.",
  score: {
    risk_score: 61,
    risk_label: "High",
    confidence_score: 91,
    confidence_label: "High",
    risk_factors: [
      {
        code: "critical-descendant",
        label: "A critical downstream asset depends on this field",
        points: 30,
        evidence_urns: ["urn:li:dataset:(urn:li:dataPlatform:snowflake,northstar.analytics.customer_health,PROD)"],
      },
      { code: "rename-rule", label: "Column rename requires consumer coordination", points: 12, evidence_urns: [] },
    ],
  },
  claims: [
    {
      text: "A customer health dataset uses customer_id.",
      evidence_urns: ["urn:li:dataset:(urn:li:dataPlatform:snowflake,northstar.analytics.customer_health,PROD)"],
    },
  ],
  rollout_steps: ["Notify dataset owners before the migration.", "Deploy consumer updates before renaming the column."],
  validation_steps: ["Confirm dashboards resolve buyer_id.", "Review the customer health model after deployment."],
  rollback_conditions: ["Rollback if a critical dashboard fails.", "Rollback if the customer health model loses its input."],
  recommended_reviewers: ["Commerce data owner"],
  unknowns: ["One affected asset has no metadata owner.", "Three affected assets have no quality metadata."],
  evidence: {
    target_urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)",
    target_name: "northstar.commerce.orders",
    target_field_type: {
      field_name: "customer_id",
      data_type: "uuid",
      source_urn: "urn:li:schemaField:(urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD),customer_id)",
    },
    affected_assets: [
      { urn: "urn:li:dataset:(urn:li:dataPlatform:postgres,northstar.commerce.orders,PROD)", name: "orders", entity_type: "dataset", hop: 0, owner_names: ["Priya Shah"], quality_checks: ["orders freshness"], critical: false, matched_field: "customer_id" },
      { urn: "urn:li:dataset:(urn:li:dataPlatform:snowflake,northstar.analytics.customer_health,PROD)", name: "customer_health", entity_type: "dataset", hop: 1, owner_names: ["Ana Kim"], quality_checks: ["customer health completeness"], critical: true, matched_field: "customer_id" },
      { urn: "urn:li:dataset:(urn:li:dataPlatform:snowflake,northstar.analytics.orders_daily,PROD)", name: "orders_daily", entity_type: "dataset", hop: 1, owner_names: ["Sam Lee"], quality_checks: [], critical: false, matched_field: "customer_id" },
      { urn: "urn:li:dataset:(urn:li:dataPlatform:snowflake,northstar.analytics.revenue_daily,PROD)", name: "revenue_daily", entity_type: "dataset", hop: 2, owner_names: ["Mia Patel"], quality_checks: [], critical: false, matched_field: "customer_id" },
      { urn: "urn:li:dashboard:(looker,northstar-orders)", name: "Orders overview", entity_type: "dashboard", hop: 2, owner_names: ["Ana Kim"], quality_checks: ["dashboard freshness"], critical: false },
      { urn: "urn:li:dashboard:(looker,northstar-revenue)", name: "Revenue overview", entity_type: "dashboard", hop: 3, owner_names: ["Sam Lee"], quality_checks: [], critical: false },
      { urn: "urn:li:mlModel:(northstar,customer-risk)", name: "customer-risk", entity_type: "ml_model", hop: 3, owner_names: [], quality_checks: ["model input freshness"], critical: false },
    ],
    downstream_count: 7,
    dashboard_count: 2,
    ml_asset_count: 1,
    critical_count: 1,
    owner_coverage: 6 / 7,
    quality_coverage: 4 / 7,
    field_lineage_available: true,
    prior_warning_count: 1,
    prior_assessment_urns: ["urn:li:document:prior-customer-id-warning"],
    unknowns: [],
  },
});
