"use client";

import { useEffect, useRef, useState } from "react";

import { analyzeChange, ApiError } from "@/lib/api";
import type { AnalyzeResult } from "@/lib/contracts";

import { MigrationEditor } from "./migration-editor";

export function AssessmentWorkspace() {
  const controllerRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyzeResult | null>(null);

  useEffect(
    () => () => {
      controllerRef.current?.abort();
      requestIdRef.current += 1;
    },
    [],
  );

  async function handleAnalyze(sql: string) {
    controllerRef.current?.abort();
    const controller = new AbortController();
    const requestId = requestIdRef.current + 1;
    controllerRef.current = controller;
    requestIdRef.current = requestId;
    setIsAnalyzing(true);
    setError(null);

    try {
      const nextResult = await analyzeChange(sql, undefined, controller.signal);
      if (requestIdRef.current === requestId) {
        setResult(nextResult);
      }
    } catch (caught) {
      if (caught instanceof DOMException && caught.name === "AbortError") {
        return;
      }
      if (requestIdRef.current === requestId) {
        setError(
          caught instanceof ApiError && caught.detail
            ? caught.detail
            : "Check the migration SQL and try the analysis again.",
        );
      }
    } finally {
      if (requestIdRef.current === requestId) {
        setIsAnalyzing(false);
      }
    }
  }

  return (
    <main id="main-content" className="work-surface" tabIndex={-1}>
      <section className="change-control-rail" aria-label="Change control rail">
        <MigrationEditor disabled={isAnalyzing} onAnalyze={handleAnalyze} />
      </section>
      <section className="evidence-surface" aria-label="Evidence surface">
        <p aria-live="polite">{isAnalyzing ? "Analyzing migration metadata…" : "Ready for analysis."}</p>
        {error ? <p role="alert">Analysis could not be completed. {error}</p> : null}
        {result ? <p className="visually-hidden">Validated result: {result.status}</p> : null}
      </section>
    </main>
  );
}
