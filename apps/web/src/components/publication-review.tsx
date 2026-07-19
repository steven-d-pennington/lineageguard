"use client";

import { useState } from "react";

import type { PublicationPreview } from "@/lib/contracts";

type PublicationReviewProps = {
  preview: PublicationPreview;
  onPublish: (digest: string) => void;
  onConfirmationChange?: (confirmed: boolean) => void;
  publishing: boolean;
};

export function PublicationReview({ preview, onPublish, onConfirmationChange, publishing }: PublicationReviewProps) {
  const [confirmed, setConfirmed] = useState(false);

  return (
    <section className="publication-review" aria-labelledby="publication-review-heading">
      <h2 id="publication-review-heading">Review publication</h2>
      <p role="status">Review-ready: no DataHub write has occurred.</p>
      <p className="preview-digest"><span>Preview digest</span> <code>{preview.digest}</code></p>
      <ol>
        {preview.plan.items.map((item) => (
          <li key={`${item.tool}-${item.description}`}>
            <code>{item.tool}</code>
            <p>{item.description}</p>
            <details>
              <summary>Arguments</summary>
              <pre aria-label={`${item.tool} arguments`}>{JSON.stringify(item.arguments, null, 2)}</pre>
            </details>
          </li>
        ))}
      </ol>
      <fieldset>
        <legend>Confirm publication</legend>
        <label>
          <input
            type="checkbox"
            checked={confirmed}
            disabled={publishing}
            onChange={(event) => { setConfirmed(event.target.checked); onConfirmationChange?.(event.target.checked); }}
          />
          I reviewed these DataHub changes and approve this exact preview digest.
        </label>
      </fieldset>
      <button type="button" disabled={!confirmed || publishing} onClick={() => onPublish(preview.digest)}>
        {publishing ? "Publishing assessment…" : "Publish assessment"}
      </button>
    </section>
  );
}
