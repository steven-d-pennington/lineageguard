"use client";

import { useEffect, useRef, useState } from "react";

import { analyzeChange, ApiError } from "@/lib/api";
import type { Assessment, AnalyzeResult } from "@/lib/contracts";

import { AnalysisProgress } from "./analysis-progress";
import { BlastRadius } from "./blast-radius";
import { EvidencePanel } from "./evidence-panel";
import { MigrationEditor } from "./migration-editor";
import { RiskHeader } from "./risk-header";
import { type NarrativeEdits, SafetyPlan } from "./safety-plan";

type AssetCandidate = Extract<AnalyzeResult, { status: "needs_asset_confirmation" }> ["candidates"][number];

export type AssessmentState =
  | { kind: "editing" }
  | { kind: "analyzing" }
  | { kind: "needs_asset_confirmation"; sql: string; candidates: AssetCandidate[] }
  | { kind: "complete"; assessment: Assessment; edits: NarrativeEdits }
  | { kind: "error"; message: string; code?: string };

const supportedOperations = "Supported SQL operations: add, rename, drop, and change-type.";
const dataHubUnavailable = "DataHub could not be reached. Check the configured connection and try again.";

function copiedNarrative(assessment: Assessment): NarrativeEdits {
  return {
    rollout_steps: [...assessment.rollout_steps],
    validation_steps: [...assessment.validation_steps],
    rollback_conditions: [...assessment.rollback_conditions],
  };
}

function errorState(caught: unknown): Extract<AssessmentState, { kind: "error" }> {
  if (caught instanceof ApiError) {
    if (caught.status >= 500 || caught.code === "datahub_unavailable") {
      return { kind: "error", message: dataHubUnavailable, code: caught.code };
    }
    if (caught.code === "unsupported_migration") {
      return { kind: "error", message: supportedOperations, code: caught.code };
    }
    return { kind: "error", message: caught.detail ?? "Check the migration SQL and try the analysis again.", code: caught.code };
  }
  return { kind: "error", message: "Check the migration SQL and try the analysis again." };
}

export function AssessmentWorkspace() {
  const controllerRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const [state, setState] = useState<AssessmentState>({ kind: "editing" });
  const [selectedCandidateUrn, setSelectedCandidateUrn] = useState("");

  useEffect(
    () => () => {
      controllerRef.current?.abort();
      requestIdRef.current += 1;
    },
    [],
  );

  async function requestAnalysis(sql: string, selectedUrn?: string) {
    controllerRef.current?.abort();
    const controller = new AbortController();
    const requestId = requestIdRef.current + 1;
    controllerRef.current = controller;
    requestIdRef.current = requestId;
    setSelectedCandidateUrn("");
    setState({ kind: "analyzing" });

    try {
      const result = await analyzeChange(sql, selectedUrn, controller.signal);
      if (requestIdRef.current !== requestId) return;

      if (result.status === "complete") {
        setState({ kind: "complete", assessment: result.assessment, edits: copiedNarrative(result.assessment) });
      } else if (result.status === "needs_asset_confirmation") {
        setState({ kind: "needs_asset_confirmation", sql, candidates: result.candidates });
      } else {
        setState({ kind: "error", message: result.message });
      }
    } catch (caught) {
      if (caught instanceof DOMException && caught.name === "AbortError") return;
      if (requestIdRef.current === requestId) setState(errorState(caught));
    }
  }

  const complete = state.kind === "complete" ? state : null;
  const confirming = state.kind === "needs_asset_confirmation" ? state : null;

  return (
    <main id="main-content" className="work-surface" tabIndex={-1}>
      <section className="change-control-rail" aria-label="Change control rail">
        <MigrationEditor disabled={state.kind === "analyzing"} onAnalyze={requestAnalysis} />
      </section>
      <section className="evidence-surface" aria-label="Evidence surface">
        {state.kind === "analyzing" ? <AnalysisProgress state="analyzing" /> : null}
        {state.kind === "error" ? <p className="analysis-error" role="alert">{state.message}</p> : null}
        {confirming ? (
          <form className="asset-confirmation" onSubmit={(event) => { event.preventDefault(); if (selectedCandidateUrn) void requestAnalysis(confirming.sql, selectedCandidateUrn); }}>
            <fieldset>
              <legend>Confirm DataHub asset</legend>
              <p>Select the asset before LineageGuard can assess its evidence.</p>
              {confirming.candidates.map((candidate) => (
                <label className="asset-candidate" key={candidate.urn}>
                  <input type="radio" name="asset-candidate" value={candidate.urn} checked={selectedCandidateUrn === candidate.urn} onChange={(event) => setSelectedCandidateUrn(event.target.value)} />
                  {candidate.qualified_name} · {candidate.platform} · {candidate.database}
                </label>
              ))}
            </fieldset>
            <button type="submit" disabled={!selectedCandidateUrn}>Confirm asset and analyze</button>
          </form>
        ) : null}
        {complete ? (
          <div className="assessment-result">
            <AnalysisProgress state="complete" assessment={complete.assessment} />
            <RiskHeader assessment={complete.assessment} />
            <BlastRadius targetName={complete.assessment.evidence.target_name} assets={complete.assessment.evidence.affected_assets} />
            <EvidencePanel assessment={complete.assessment} />
            <SafetyPlan value={complete.edits} onChange={(edits) => setState((current) => current.kind === "complete" ? { ...current, edits } : current)} />
          </div>
        ) : null}
      </section>
    </main>
  );
}
