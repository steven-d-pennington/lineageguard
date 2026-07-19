"use client";

import { useState } from "react";

import { examples } from "@/lib/examples";

type MigrationEditorProps = {
  disabled: boolean;
  onAnalyze: (sql: string) => void;
};

export function MigrationEditor({ disabled, onAnalyze }: MigrationEditorProps) {
  const [sql, setSql] = useState("");
  const helpId = "migration-sql-help";

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!disabled && sql.trim()) {
      onAnalyze(sql);
    }
  }

  return (
    <form className="migration-editor" onSubmit={submit}>
      <div className="editor-heading">
        <p>Migration input</p>
        <label htmlFor="migration-sql">Migration SQL</label>
      </div>
      <textarea
        id="migration-sql"
        name="migration-sql"
        value={sql}
        onChange={(event) => setSql(event.target.value)}
        aria-describedby={helpId}
        placeholder="ALTER TABLE commerce.orders ..."
        rows={12}
      />
      <p id={helpId} className="editor-help">
        LineageGuard analyzes metadata and never executes SQL.
      </p>
      <div className="editor-actions">
        <div className="example-actions" aria-label="Migration examples">
          {Object.values(examples).map((example) => (
            <button key={example.label} type="button" onClick={() => setSql(example.sql)} disabled={disabled}>
              {example.label}
            </button>
          ))}
        </div>
        <button type="submit" disabled={disabled || !sql.trim()}>
          {disabled ? "Analyzing change…" : "Analyze change"}
        </button>
      </div>
    </form>
  );
}
