import { analyzeResultSchema, type AnalyzeResult } from "./contracts";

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

  static fromResponse(status: number, body: unknown): ApiError {
    const fallback = `Analysis failed with status ${status}`;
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
    throw ApiError.fromResponse(response.status, body);
  }

  return analyzeResultSchema.parse(body);
}
