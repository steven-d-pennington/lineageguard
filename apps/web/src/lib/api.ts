import {
  analyzeResultSchema,
  assessmentHistoryItemSchema,
  narrativeEditsSchema,
  publicationPreviewSchema,
  publishResultSchema,
  type AnalyzeResult,
  type AssessmentHistoryItem,
  type NarrativeEdits,
  type PublicationPreview,
  type PublishResult,
} from "./contracts";

const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | undefined;
  readonly detail: string | undefined;

  constructor(status: number, message: string, code?: string, detail?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
  }

  static fromResponse(status: number, body: unknown, operation = "Analysis"): ApiError {
    const fallback = `${operation} failed with status ${status}`;
    if (!body || typeof body !== "object" || Array.isArray(body)) {
      return new ApiError(status, fallback);
    }

    const { code, detail, message } = body as Record<string, unknown>;
    const resolvedDetail = typeof detail === "string" ? detail : typeof message === "string" ? message : undefined;
    if (typeof code !== "string" || !resolvedDetail) {
      return new ApiError(status, fallback);
    }

    return new ApiError(status, resolvedDetail, code, resolvedDetail);
  }
}

export async function analyzeChange(
  sql: string,
  selectedUrn?: string,
  signal?: AbortSignal,
): Promise<AnalyzeResult> {
  const response = await fetch(`${baseUrl.replace(/\/+$/, "")}/api/assessments/analyze`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ sql, selected_urn: selectedUrn ?? null }),
    signal,
  });
  const text = await response.text();
  let body: unknown;

  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    body = undefined;
  }

  if (!response.ok) {
    throw ApiError.fromResponse(response.status, body, "Analysis");
  }

  return analyzeResultSchema.parse(body);
}

async function request<T>(
  path: string,
  operation: string,
  schema: { parse: (value: unknown) => T },
  init: RequestInit,
): Promise<T> {
  const response = await fetch(`${baseUrl.replace(/\/+$/, "")}${path}`, init);
  const text = await response.text();
  let body: unknown;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    body = undefined;
  }
  if (!response.ok) throw ApiError.fromResponse(response.status, body, operation);
  return schema.parse(body);
}

export async function createPublicationPreview(
  assessmentId: string,
  edits: NarrativeEdits,
  signal?: AbortSignal,
): Promise<PublicationPreview> {
  const parsed = narrativeEditsSchema.parse(edits);
  const body = Object.fromEntries(Object.entries(parsed).filter(([, value]) => value !== undefined));
  return request(
    `/api/assessments/${encodeURIComponent(assessmentId)}/publication-preview`,
    "Preview request",
    publicationPreviewSchema,
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body), signal },
  );
}

export async function publishAssessment(
  assessmentId: string,
  previewDigest: string,
  signal?: AbortSignal,
): Promise<PublishResult> {
  return request(
    `/api/assessments/${encodeURIComponent(assessmentId)}/publish`,
    "Publication",
    publishResultSchema,
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ preview_digest: previewDigest, confirmed: true }), signal },
  );
}

export async function getHistory(assetUrn: string, signal?: AbortSignal): Promise<AssessmentHistoryItem[]> {
  if (!assetUrn.trim()) throw new Error("An asset URN is required to load history.");
  return request(
    `/api/assessments/history?asset_urn=${encodeURIComponent(assetUrn)}`,
    "History request",
    { parse: (value) => assessmentHistoryItemSchema.array().parse(value) },
    { method: "GET", signal },
  );
}
