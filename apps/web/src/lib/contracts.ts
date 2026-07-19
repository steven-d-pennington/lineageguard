import { z } from "zod";

export const assetCandidateSchema = z
  .object({
    urn: z.string(),
    name: z.string(),
    platform: z.string(),
    database: z.string(),
    qualified_name: z.string(),
    exact_match: z.boolean(),
  })
  .strict();

export const assetSchema = z
  .object({
    urn: z.string(),
    name: z.string(),
    entity_type: z.string(),
    hop: z.number().int().nonnegative(),
    owner_names: z.array(z.string()),
    quality_checks: z.array(z.string()),
    critical: z.boolean(),
    matched_field: z.string().optional(),
  })
  .strict();

export const fieldTypeEvidenceSchema = z
  .object({ field_name: z.string(), data_type: z.string(), source_urn: z.string() })
  .strict();

export const scoreSchema = z
  .object({
    risk_score: z.number().int().min(0).max(100),
    risk_label: z.string(),
    confidence_score: z.number().int().min(0).max(100),
    confidence_label: z.string(),
    risk_factors: z.array(
      z
        .object({
          code: z.string(),
          label: z.string(),
          points: z.number().int().nonnegative(),
          evidence_urns: z.array(z.string()),
        })
        .strict(),
    ),
    type_change_classification: z
      .enum(["numeric_narrowing", "numeric_widening", "numeric_unchanged", "unknown"])
      .optional(),
  })
  .strict();

export const changeSchema = z
  .object({
    kind: z.enum(["add_column", "rename_column", "drop_column", "change_type"]),
    table: z
      .object({ database: z.string().optional(), schema: z.string().optional(), name: z.string() })
      .strict(),
    column: z.string(),
    new_column: z.string().optional(),
    old_type: z.string().optional(),
    new_type: z.string().optional(),
    nullable: z.boolean().optional(),
    source_sql: z.string(),
  })
  .strict();

export const evidenceSchema = z
  .object({
    target_urn: z.string(),
    target_name: z.string(),
    target_field_type: fieldTypeEvidenceSchema.optional(),
    affected_assets: z.array(assetSchema),
    downstream_count: z.number().int().nonnegative(),
    dashboard_count: z.number().int().nonnegative(),
    ml_asset_count: z.number().int().nonnegative(),
    critical_count: z.number().int().nonnegative(),
    owner_coverage: z.number().min(0).max(1),
    quality_coverage: z.number().min(0).max(1),
    field_lineage_available: z.boolean(),
    prior_warning_count: z.number().int().nonnegative(),
    prior_assessment_urns: z.array(z.string()),
    unknowns: z.array(z.string()),
  })
  .strict();

export const assessmentSchema = z
  .object({
    id: z.string(),
    change: changeSchema,
    target_urn: z.string(),
    summary: z.string(),
    score: scoreSchema,
    claims: z.array(
      z.object({ text: z.string(), evidence_urns: z.array(z.string()).min(1) }).strict(),
    ),
    rollout_steps: z.array(z.string()),
    validation_steps: z.array(z.string()),
    rollback_conditions: z.array(z.string()),
    recommended_reviewers: z.array(z.string()),
    unknowns: z.array(z.string()),
    evidence: evidenceSchema,
  })
  .strict();

export const analyzeResultSchema = z.discriminatedUnion("status", [
  z
    .object({
      status: z.literal("complete"),
      candidates: z.array(assetCandidateSchema).length(0),
      assessment: assessmentSchema,
    })
    .strict(),
  z
    .object({
      status: z.literal("needs_asset_confirmation"),
      candidates: z.array(assetCandidateSchema).min(2),
    })
    .strict(),
  z
    .object({
      status: z.literal("asset_not_found"),
      candidates: z.array(assetCandidateSchema).length(0),
      message: z.string().trim().min(1),
    })
    .strict(),
]);

export type Assessment = z.infer<typeof assessmentSchema>;
export type AnalyzeResult = z.infer<typeof analyzeResultSchema>;

const nullableString = z.string().nullable().optional();

const previewAssetSchema = assetSchema.extend({ matched_field: nullableString }).strict();
const previewFieldTypeEvidenceSchema = fieldTypeEvidenceSchema.nullable().optional();
const previewScoreSchema = scoreSchema.extend({
  type_change_classification: z
    .enum(["numeric_narrowing", "numeric_widening", "numeric_unchanged", "unknown"])
    .nullable()
    .optional(),
}).strict();
const previewChangeSchema = changeSchema.extend({
  table: z.object({ database: nullableString, schema: nullableString, name: z.string() }).strict(),
  new_column: nullableString,
  old_type: nullableString,
  new_type: nullableString,
  nullable: z.boolean().nullable().optional(),
}).strict();
const previewEvidenceSchema = evidenceSchema.extend({
  target_field_type: previewFieldTypeEvidenceSchema,
  affected_assets: z.array(previewAssetSchema),
}).strict();

export const previewAssessmentSchema = assessmentSchema.extend({
  change: previewChangeSchema,
  score: previewScoreSchema,
  evidence: previewEvidenceSchema,
}).strict();

export const narrativeEditsSchema = z.object({
  summary: z.string().optional(),
  rollout_steps: z.array(z.string()).optional(),
  validation_steps: z.array(z.string()).optional(),
  rollback_conditions: z.array(z.string()).optional(),
  recommended_reviewers: z.array(z.string()).optional(),
  unknowns: z.array(z.string()).optional(),
}).strict();

export const mutationItemSchema = z.object({
  tool: z.string(),
  description: z.string(),
  arguments: z.record(z.string(), z.unknown()),
}).strict();

export const publicationPreviewSchema = z.object({
  digest: z.string(),
  plan: z.object({ items: z.array(mutationItemSchema) }).strict(),
  reviewed_assessment: previewAssessmentSchema,
}).strict();

export const mutationResultSchema = z.object({
  tool: z.string(),
  success: z.boolean(),
  skipped: z.boolean(),
  response: z.record(z.string(), z.unknown()).nullable(),
  error: z.string().nullable(),
}).strict();

export const publishResultSchema = z.object({
  status: z.enum(["complete", "partial", "failed"]),
  results: z.array(mutationResultSchema),
  simulation: z.boolean(),
}).strict();

export const assessmentHistoryItemSchema = z.object({
  urn: z.string(),
  title: z.string(),
  modified_at: z.string().nullable(),
}).strict();

export type NarrativeEdits = z.infer<typeof narrativeEditsSchema>;
export type PublicationPreview = z.infer<typeof publicationPreviewSchema>;
export type PublishResult = z.infer<typeof publishResultSchema>;
export type AssessmentHistoryItem = z.infer<typeof assessmentHistoryItemSchema>;
