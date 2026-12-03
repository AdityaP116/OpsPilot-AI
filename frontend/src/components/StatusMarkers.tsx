import React from "react";

export function StatusBadge({ status }: { status: string }) {
  const norm = status.toUpperCase();
  let cls = "state-badge state-active";
  let shape = (
    <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
      <circle cx="5" cy="5" r="4" fill="currentColor" />
    </svg>
  );

  if (norm === "RESOLVED") {
    cls = "state-badge state-resolved";
    shape = (
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <path d="M1.5 5.2L4 7.7L8.5 2.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
      </svg>
    );
  } else if (norm === "FAILED") {
    cls = "state-badge state-failed";
    shape = (
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <path d="M2 2L8 8M8 2L2 8" fill="none" stroke="currentColor" strokeWidth="1.8" />
      </svg>
    );
  } else if (norm === "REMEDIATING" || norm === "VERIFYING") {
    cls = "state-badge state-warning";
    shape = (
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <rect x="2" y="2" width="6" height="6" fill="currentColor" />
      </svg>
    );
  }

  return (
    <span className={cls} aria-label={`Status: ${status}`}>
      {shape}
      <span>{status}</span>
    </span>
  );
}

export function SeverityIndicator({ severity }: { severity: string }) {
  const norm = severity.toUpperCase();
  let cls = "severity-label";
  let shape = (
    <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
      <rect x="2" y="2" width="6" height="6" fill="none" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );

  if (norm === "CRITICAL") {
    cls = "severity-label severity-critical";
    shape = (
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <polygon points="5,1 9,9 1,9" fill="currentColor" />
      </svg>
    );
  } else if (norm === "HIGH") {
    cls = "severity-label severity-high";
    shape = (
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <polygon points="5,1 9,5 5,9 1,5" fill="currentColor" />
      </svg>
    );
  } else if (norm === "MEDIUM") {
    shape = (
      <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true">
        <rect x="2" y="2" width="6" height="6" fill="currentColor" />
      </svg>
    );
  }

  return (
    <span className={cls} aria-label={`Severity: ${severity}`}>
      {shape}
      <span>{severity}</span>
    </span>
  );
}
