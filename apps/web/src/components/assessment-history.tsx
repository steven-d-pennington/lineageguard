"use client";

import { useEffect, useRef, useState } from "react";

import { getHistory } from "@/lib/api";
import type { AssessmentHistoryItem } from "@/lib/contracts";

type HistoryState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "complete"; items: AssessmentHistoryItem[] }
  | { kind: "error" };

export function AssessmentHistory() {
  const [assetUrn, setAssetUrn] = useState("");
  const [state, setState] = useState<HistoryState>({ kind: "idle" });
  const controllerRef = useRef<AbortController | null>(null);
  const requestRef = useRef(0);
  const outcomeRef = useRef<HTMLHeadingElement | null>(null);

  useEffect(() => () => {
    controllerRef.current?.abort();
    requestRef.current += 1;
  }, []);
  useEffect(() => {
    if (state.kind === "error" || state.kind === "complete") outcomeRef.current?.focus();
  }, [state.kind]);

  async function loadHistory() {
    const currentUrn = assetUrn.trim();
    if (!currentUrn) {
      setState({ kind: "idle" });
      return;
    }
    controllerRef.current?.abort();
    const controller = new AbortController();
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    controllerRef.current = controller;
    setState({ kind: "loading" });
    try {
      const items = await getHistory(currentUrn, controller.signal);
      if (requestRef.current === requestId) setState({ kind: "complete", items });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      if (requestRef.current === requestId) setState({ kind: "error" });
    }
  }

  return (
    <main id="main-content" className="work-surface" tabIndex={-1}>
      <section className="assessment-history" aria-labelledby="assessment-history-heading">
        <h1 id="assessment-history-heading">Assessment history</h1>
        <form onSubmit={(event) => { event.preventDefault(); void loadHistory(); }}>
          <label htmlFor="asset-urn">Asset URN</label>
          <input id="asset-urn" value={assetUrn} onChange={(event) => setAssetUrn(event.target.value)} />
          <button type="submit" disabled={!assetUrn.trim() || state.kind === "loading"}>Load history</button>
        </form>
        {state.kind === "idle" ? <p>Analyze or select an asset to view assessment history.</p> : null}
        {state.kind === "loading" ? <p role="status">Loading assessment history from DataHub.</p> : null}
        {state.kind === "error" ? (
          <section aria-labelledby="history-error-heading">
            <h2 id="history-error-heading" ref={outcomeRef} tabIndex={-1} role="alert">DataHub could not load assessment history.</h2>
            <button type="button" onClick={() => void loadHistory()}>Try again</button>
          </section>
        ) : null}
        {state.kind === "complete" ? (
          <section aria-labelledby="history-results-heading">
            <h2 id="history-results-heading" ref={outcomeRef} tabIndex={-1}>Assessment documents</h2>
            {state.items.length === 0 ? <p>No assessment documents were returned for this asset.</p> : (
              <ul>
                {state.items.map((item) => <li key={item.urn}><code>{item.urn}</code><span>{item.title}</span>{item.modified_at ? <span>{item.modified_at}</span> : null}</li>)}
              </ul>
            )}
          </section>
        ) : null}
      </section>
    </main>
  );
}
