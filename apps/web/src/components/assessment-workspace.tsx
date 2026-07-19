"use client";

import { useEffect, useRef, useState } from "react";

import { analyzeChange, ApiError, createPublicationPreview, publishAssessment } from "@/lib/api";
import type { Assessment, AnalyzeResult, PublicationPreview, PublishResult } from "@/lib/contracts";

import { AnalysisProgress } from "./analysis-progress";
import { BlastRadius } from "./blast-radius";
import { EvidencePanel } from "./evidence-panel";
import { MigrationEditor } from "./migration-editor";
import { RiskHeader } from "./risk-header";
import { type NarrativeEdits, SafetyPlan } from "./safety-plan";
import { PublicationReview } from "./publication-review";

type AssetCandidate = Extract<AnalyzeResult, { status: "needs_asset_confirmation" }> ["candidates"][number];

export type AssessmentState =
  | { kind: "editing" }
  | { kind: "analyzing" }
  | { kind: "needs_asset_confirmation"; sql: string; candidates: AssetCandidate[] }
  | { kind: "complete"; assessment: Assessment; edits: NarrativeEdits }
  | { kind: "previewing"; assessment: Assessment; edits: NarrativeEdits }
  | { kind: "review-ready"; assessment: Assessment; edits: NarrativeEdits; preview: PublicationPreview }
  | { kind: "confirmed"; assessment: Assessment; edits: NarrativeEdits; preview: PublicationPreview }
  | { kind: "publishing"; assessment: Assessment; edits: NarrativeEdits; preview: PublicationPreview }
  | { kind: "result"; assessment: Assessment; edits: NarrativeEdits; result: PublishResult }
  | { kind: "error"; message: string; code?: string; assessment?: Assessment; edits?: NarrativeEdits; canReview?: boolean };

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

function changedNarrative(assessment: Assessment, edits: NarrativeEdits): NarrativeEdits {
  const changed: NarrativeEdits = {} as NarrativeEdits;
  (Object.keys(edits) as Array<keyof NarrativeEdits>).forEach((key) => {
    if (edits[key].some((value, index) => value !== assessment[key][index]) || edits[key].length !== assessment[key].length) {
      changed[key] = edits[key];
    }
  });
  return changed;
}

function publicationError(caught: unknown, assessment: Assessment, edits: NarrativeEdits): Extract<AssessmentState, { kind: "error" }> {
  if (caught instanceof ApiError) {
    if (caught.status === 409) return { kind: "error", assessment, edits, code: caught.code, message: "This preview is no longer valid. Generate a new preview before publishing." };
    if (caught.status === 503 && caught.detail?.includes("Assessment document was saved")) {
      return { kind: "error", assessment, edits, code: caught.code, canReview: false, message: "The assessment document may already be saved in DataHub. Do not retry publication; load history later." };
    }
    if (caught.status >= 500 || caught.code === "integration_unavailable") return { kind: "error", assessment, edits, code: caught.code, message: dataHubUnavailable };
  }
  return { kind: "error", assessment, edits, message: "Publication could not be completed. Generate a new preview before trying again." };
}

export function AssessmentWorkspace() {
  const controllerRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const [state, setState] = useState<AssessmentState>({ kind: "editing" });
  const [selectedCandidateUrn, setSelectedCandidateUrn] = useState("");
  const outcomeRef = useRef<HTMLHeadingElement | null>(null);

  useEffect(
    () => () => {
      controllerRef.current?.abort();
      requestIdRef.current += 1;
    },
    [],
  );

  useEffect(() => {
    if (state.kind === "result" || state.kind === "error") outcomeRef.current?.focus();
  }, [state.kind]);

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

  async function requestPreview(assessment: Assessment, edits: NarrativeEdits) {
    controllerRef.current?.abort();
    const controller = new AbortController();
    const requestId = requestIdRef.current + 1;
    controllerRef.current = controller;
    requestIdRef.current = requestId;
    setState({ kind: "previewing", assessment, edits });
    try {
      const preview = await createPublicationPreview(assessment.id, changedNarrative(assessment, edits), controller.signal);
      if (requestIdRef.current === requestId) setState({ kind: "review-ready", assessment, edits, preview });
    } catch (caught) {
      if (caught instanceof DOMException && caught.name === "AbortError") return;
      if (requestIdRef.current === requestId) setState(publicationError(caught, assessment, edits));
    }
  }

  async function publish(assessment: Assessment, edits: NarrativeEdits, preview: PublicationPreview, digest: string) {
    controllerRef.current?.abort();
    const controller = new AbortController();
    const requestId = requestIdRef.current + 1;
    controllerRef.current = controller;
    requestIdRef.current = requestId;
    setState({ kind: "publishing", assessment, edits, preview });
    try {
      const result = await publishAssessment(assessment.id, digest, controller.signal);
      if (requestIdRef.current === requestId) setState({ kind: "result", assessment, edits, result });
    } catch (caught) {
      if (caught instanceof DOMException && caught.name === "AbortError") return;
      if (requestIdRef.current === requestId) setState(publicationError(caught, assessment, edits));
    }
  }

  const complete = ["complete", "previewing", "review-ready", "confirmed", "publishing", "result"].includes(state.kind)
    ? state as Extract<AssessmentState, { assessment: Assessment }>
    : state.kind === "error" && state.assessment && state.edits ? state : null;
  const assessment = complete?.assessment;
  const edits = complete?.edits;
  const confirming = state.kind === "needs_asset_confirmation" ? state : null;

  return (
    <main id="main-content" className="work-surface" tabIndex={-1}>
      <section className="change-control-rail" aria-label="Change control rail">
        <MigrationEditor disabled={state.kind === "analyzing"} onAnalyze={requestAnalysis} />
      </section>
      <section className="evidence-surface" aria-label="Evidence surface">
        {state.kind === "analyzing" ? <AnalysisProgress state="analyzing" /> : null}
        {state.kind === "error" ? <h2 className="analysis-error" ref={outcomeRef} tabIndex={-1} role="alert">{state.message}</h2> : null}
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
        {assessment && edits ? (
          <div className="assessment-result">
            <AnalysisProgress state="complete" assessment={assessment} />
            <RiskHeader assessment={assessment} />
            <BlastRadius targetName={assessment.evidence.target_name} assets={assessment.evidence.affected_assets} />
            <EvidencePanel assessment={assessment} />
            {(state.kind === "complete" || state.kind === "error") ? <>
              <SafetyPlan value={edits} onChange={(nextEdits) => setState({ kind: "complete", assessment, edits: nextEdits })} />
              {(state.kind !== "error" || state.canReview !== false) ? <button type="button" onClick={() => void requestPreview(assessment, edits)}>Review publication</button> : null}
            </> : null}
            {state.kind === "previewing" ? <p role="status">Preparing the exact DataHub publication preview.</p> : null}
            {(state.kind === "review-ready" || state.kind === "confirmed" || state.kind === "publishing") ? <PublicationReview
              key={state.preview.digest}
              preview={state.preview}
              publishing={state.kind === "publishing"}
              onConfirmationChange={(confirmed) => {
                if (state.kind === "review-ready" && confirmed) setState({ ...state, kind: "confirmed" });
                if (state.kind === "confirmed" && !confirmed) setState({ ...state, kind: "review-ready" });
              }}
              onPublish={(digest) => void publish(assessment, edits, state.preview, digest)}
            /> : null}
            {state.kind === "result" ? <PublicationOutcome result={state.result} headingRef={outcomeRef} /> : null}
          </div>
        ) : null}
      </section>
    </main>
  );
}

function PublicationOutcome({ result, headingRef }: { result: PublishResult; headingRef: React.RefObject<HTMLHeadingElement | null> }) {
  const successful = result.results.filter((item) => item.success);
  const failed = result.results.filter((item) => !item.success && !item.skipped);
  const skipped = result.results.filter((item) => item.skipped);
  const heading = result.simulation
    ? result.status === "partial"
      ? "Fixture publication partially simulated"
      : "Publication recorded in fixture mode"
    : result.status === "complete"
      ? "Published to DataHub"
      : result.status === "partial" ? "Publication partially completed" : "Publication failed";
  return <section className="publication-outcome" aria-labelledby="publication-outcome-heading">
    <h2 id="publication-outcome-heading" ref={headingRef} tabIndex={-1}>{heading}</h2>
    {result.simulation ? <p>No DataHub write occurred.</p> : null}
    {([ ["Successful tools", successful], ["Failed tools", failed], ["Skipped tools", skipped] ] as const).map(([label, items]) => items.length ? <section key={label}><h3>{label}</h3><ul>{items.map((item) => <li key={item.tool}><code>{item.tool}</code>{item.error ? `: ${item.error}` : ""}</li>)}</ul></section> : null)}
  </section>;
}
