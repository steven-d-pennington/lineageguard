import Link from "next/link";
import type { ReactNode } from "react";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="app-frame">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <header className="app-header">
        <Link className="wordmark" href="/" aria-label="LineageGuard home">
          <span aria-hidden="true">LG/</span> LineageGuard
        </Link>
        <nav aria-label="Primary">
          <Link href="/">New assessment</Link>
          <Link href="/history">Assessment history</Link>
        </nav>
        <span className="environment">
          <i aria-hidden="true" /> DataHub connected
        </span>
      </header>
      {children}
    </div>
  );
}
