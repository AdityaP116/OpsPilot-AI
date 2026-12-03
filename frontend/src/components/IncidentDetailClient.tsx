"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import type {
  EvidenceItem,
  Incident,
  Investigation,
  Postmortem,
  RemediationProposal,
} from "@/lib/api";
import { SeverityIndicator, StatusBadge } from "@/components/StatusMarkers";

interface Props {
  incident: Incident;
  evidence: EvidenceItem[];
  investigations: Investigation[];
  remediations: RemediationProposal[];
  postmortem: Postmortem | null;
  stage: string;
  pastIncidents?: { id: string; incident_number: string }[];
}

function isSafeHttpUrl(url: string | null | undefined): boolean {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function formatTs(iso: string | null | undefined): string {
  if (!iso) return "not available";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "not available";
  return d.toLocaleString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZoneName: "short",
  });
}

function shortDiffHash(diff: string | null | undefined): string {
  if (!diff) return "not available";
  let h = 0x811c9dc5;
  for (let i = 0; i < diff.length; i += 1) {
    h ^= diff.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0).toString(16).padStart(8, "0");
}

function getNextAction(
  incident: Incident,
  investigations: Investigation[],
  remediations: RemediationProposal[],
): { label: string; href: string } {
  const latestRem = remediations[remediations.length - 1];
  if (incident.status === "RESOLVED") {
    return { label: "Incident verified and resolved", href: "#stage-verified" };
  }
  if (incident.status === "FAILED") {
    return { label: "Verification failed — review post-fix metrics", href: "#stage-verified" };
  }
  if (latestRem && latestRem.status !== "APPROVED" && latestRem.status !== "APPLIED") {
    return { label: "Fix ready for review and approval", href: "#stage-fix" };
  }
  if (latestRem?.pr_url) {
    return { label: "Pull request opened — awaiting verification", href: "#stage-pr" };
  }
  if (investigations.length > 0) {
    return { label: "Root cause identified — awaiting remediation proposal", href: "#stage-investigated" };
  }
  return { label: "Investigation in progress", href: "#stage-detected" };
}

function StageDot({ done, active }: { done: boolean; active?: boolean }) {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true" style={{ flexShrink: 0 }}>
      <circle
        cx="7"
        cy="7"
        r="5"
        fill={done ? "var(--state-resolved)" : active ? "var(--state-active)" : "none"}
        stroke={done ? "var(--state-resolved)" : active ? "var(--state-active)" : "var(--text-muted)"}
        strokeWidth="2"
      />
    </svg>
  );
}

export default function IncidentDetailClient({
  incident,
  evidence,
  investigations,
  remediations,
  postmortem,
  stage,
  pastIncidents = [],
}: Props) {
  const router = useRouter();
  const [tab, setTab] = useState<"overview" | "postmortem">("overview");
  const [expanded, setExpanded] = useState<Record<string, boolean>>({
    detected: true,
    investigated: true,
    fix: true,
    pr: true,
    applied: false,
    verified: true,
  });
  const [confirmProposal, setConfirmProposal] = useState<RemediationProposal | null>(null);
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [changedStage, setChangedStage] = useState<string | null>(null);
  const prevSigRef = useRef<string>(`${incident.status}:${investigations.length}:${remediations.length}:${evidence.length}`);
  const dialogRef = useRef<HTMLDivElement | null>(null);

  const isActive = !["RESOLVED", "FAILED"].includes(incident.status);

  useEffect(() => {
    const sig = `${incident.status}:${investigations.length}:${remediations.length}:${evidence.length}`;
    if (sig !== prevSigRef.current) {
      prevSigRef.current = sig;
      setChangedStage(stage);
      const t = setTimeout(() => setChangedStage(null), 2000);
      return () => clearTimeout(t);
    }
  }, [incident.status, investigations.length, remediations.length, evidence.length, stage]);

  useEffect(() => {
    if (!isActive) return;
    const timer = setInterval(() => router.refresh(), 5000);
    return () => clearInterval(timer);
  }, [isActive, router]);

  // Trap focus inside confirm dialog
  useEffect(() => {
    if (!confirmProposal || !dialogRef.current) return;
    const el = dialogRef.current;
    const focusables = el.querySelectorAll<HTMLElement>(
      'button:not([disabled]), [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
    );
    focusables[0]?.focus();

    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setConfirmProposal(null);
        return;
      }
      if (e.key !== "Tab" || focusables.length === 0) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [confirmProposal]);

  async function handleApprove(proposalId: string) {
    setApprovingId(proposalId);
    setErrorMsg(null);
    try {
      const res = await fetch(`/api/remediations/${proposalId}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        if (res.status === 409) {
          setErrorMsg(
            `Hash mismatch (409): ${body.detail || "The proposed diff changed after validation. Refresh and review the updated diff."}`,
          );
        } else {
          setErrorMsg(body.detail || `Failed to approve remediation (HTTP ${res.status}).`);
        }
      } else {
        setConfirmProposal(null);
        router.refresh();
      }
    } catch {
      setErrorMsg("Network error while approving remediation.");
    } finally {
      setApprovingId(null);
    }
  }

  function toggleStage(key: string) {
    setExpanded((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  const latestInv = investigations[investigations.length - 1] ?? null;
  const latestRem = remediations[remediations.length - 1] ?? null;
  const verEv = [...evidence]
    .reverse()
    .find((e) => e.telemetry_snapshot?.event === "post_remediation_verification");

  const nextAction = getNextAction(incident, investigations, remediations);

  const beforeErr =
    typeof verEv?.telemetry_snapshot?.before_error_rate_percent === "number"
      ? verEv.telemetry_snapshot.before_error_rate_percent
      : evidence[0]?.error_rate_percent ?? null;
  const afterErr =
    typeof verEv?.telemetry_snapshot?.after_error_rate_percent === "number"
      ? verEv.telemetry_snapshot.after_error_rate_percent
      : verEv?.error_rate_percent ?? null;
  const beforeLat =
    typeof verEv?.telemetry_snapshot?.before_avg_latency_ms === "number"
      ? verEv.telemetry_snapshot.before_avg_latency_ms
      : evidence[0]?.avg_latency_ms ?? null;
  const afterLat =
    typeof verEv?.telemetry_snapshot?.after_avg_latency_ms === "number"
      ? verEv.telemetry_snapshot.after_avg_latency_ms
      : verEv?.avg_latency_ms ?? null;

  return (
    <div>
      <div style={{ marginBottom: "1rem" }}>
        <h1 style={{ margin: "0 0 0.375rem 0", fontSize: "1.5rem", fontWeight: 700, letterSpacing: "-0.02em" }}>
          <span className="mono">{incident.incident_number}</span>: {incident.title}
        </h1>
        <p style={{ margin: "0 0 0.75rem 0" }}>
          Next action: <a href={nextAction.href}>{nextAction.label}</a>
        </p>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "1rem", alignItems: "center" }}>
          <span>
            Service: <strong>{incident.service_name || "not available"}</strong>
          </span>
          <SeverityIndicator severity={incident.severity} />
          <StatusBadge status={incident.status} />
          <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
            Detected: {formatTs(incident.detected_at)}
          </span>
        </div>
      </div>

      <div role="tablist" aria-label="Incident views" style={{ display: "flex", gap: "0.5rem", marginBottom: "1rem" }}>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "overview"}
          className={tab === "overview" ? "btn btn-primary" : "btn"}
          onClick={() => setTab("overview")}
        >
          Timeline &amp; evidence
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "postmortem"}
          className={tab === "postmortem" ? "btn btn-primary" : "btn"}
          onClick={() => setTab("postmortem")}
        >
          Postmortem
        </button>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="panel"
          style={{ padding: "0.75rem 1rem", marginBottom: "1rem", borderColor: "var(--state-failed)", color: "var(--state-failed)" }}
        >
          {errorMsg}
        </div>
      )}

      {tab === "overview" ? (
        <div className="panel timeline-list">
          {/* 1. Detected */}
          <section id="stage-detected" className={`timeline-item ${changedStage === "detected" ? "changed-highlight" : ""}`}>
            <button
              type="button"
              className="timeline-header"
              aria-expanded={expanded.detected}
              onClick={() => toggleStage("detected")}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem", fontWeight: 700 }}>
                <StageDot done={true} />
                Detected
              </span>
              <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                {evidence.length} evidence item(s) · {expanded.detected ? "Collapse" : "Expand"}
              </span>
            </button>
            {expanded.detected && (
              <div className="timeline-body">
                {evidence.length === 0 ? (
                  <p style={{ margin: 0, color: "var(--text-muted)" }}>No evidence snapshots recorded yet.</p>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                    {evidence.map((ev, idx) => (
                      <div key={ev.id} id={`evidence-${ev.id}`} className="panel-nested">
                        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.25rem" }}>
                          <strong>Evidence #{idx + 1}</strong>
                          <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                            {formatTs(ev.created_at)}
                          </span>
                        </div>
                        <div className="tabular-nums">
                          Samples: {ev.sample_count} | Error rate: {ev.error_rate_percent}% | Avg latency: {ev.avg_latency_ms} ms
                        </div>
                        {ev.telemetry_snapshot && (
                          <pre className="mono" style={{ margin: "0.5rem 0 0 0", whiteSpace: "pre-wrap", overflowX: "auto" }}>
                            {JSON.stringify(ev.telemetry_snapshot, null, 2)}
                          </pre>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </section>

          {/* 2. Investigated */}
          <section id="stage-investigated" className={`timeline-item ${changedStage === "investigated" ? "changed-highlight" : ""}`}>
            <button
              type="button"
              className="timeline-header"
              aria-expanded={expanded.investigated}
              onClick={() => toggleStage("investigated")}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem", fontWeight: 700 }}>
                <StageDot done={Boolean(latestInv)} active={!latestInv && isActive} />
                Investigated
              </span>
              <span style={{ color: "var(--text-muted)" }}>
                {latestInv ? latestInv.model_name : "Pending"} · {expanded.investigated ? "Collapse" : "Expand"}
              </span>
            </button>
            {expanded.investigated && (
              <div className="timeline-body">
                {!latestInv ? (
                  <p style={{ margin: 0, color: "var(--text-muted)" }}>Investigation has not completed yet.</p>
                ) : (
                  <div className="panel-nested">
                    <p style={{ marginTop: 0 }}>
                      <strong>Root cause:</strong> {latestInv.root_cause_summary || "not available"}
                    </p>
                    <p>
                      <strong>Suggested remediation:</strong> {latestInv.suggested_remediation || "not available"}
                    </p>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                      <span style={{ color: "var(--text-muted)" }}>Citations:</span>
                      {evidence.length > 0 ? (
                        evidence.map((ev, idx) => (
                          <a key={ev.id} href={`#evidence-${ev.id}`} className="mono">
                            Evidence #{idx + 1}
                          </a>
                        ))
                      ) : (
                        <span style={{ color: "var(--text-muted)" }}>unverified</span>
                      )}
                      {Array.from(
                        new Set(
                          (`${latestInv.root_cause_summary} ${latestInv.suggested_remediation}`.match(/\bINC-[A-Z0-9-]+\b/g) ?? [])
                            .filter((num) => num !== incident.incident_number),
                        ),
                      ).map((num) => {
                        const match = pastIncidents.find((p) => p.incident_number === num);
                        return match ? (
                          <Link key={num} href={`/incidents/${match.id}`} className="mono">
                            {num}
                          </Link>
                        ) : (
                          <span key={num} className="mono" style={{ color: "var(--text-muted)" }}>
                            {num} (unverified)
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>

          {/* 3. Fix proposed */}
          <section id="stage-fix" className={`timeline-item ${changedStage === "fix_proposed" ? "changed-highlight" : ""}`}>
            <button
              type="button"
              className="timeline-header"
              aria-expanded={expanded.fix}
              onClick={() => toggleStage("fix")}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem", fontWeight: 700 }}>
                <StageDot done={Boolean(latestRem)} active={Boolean(latestInv && !latestRem)} />
                Fix proposed
              </span>
              <span style={{ color: "var(--text-muted)" }}>
                {latestRem ? latestRem.status : "Pending"} · {expanded.fix ? "Collapse" : "Expand"}
              </span>
            </button>
            {expanded.fix && (
              <div className="timeline-body">
                {!latestRem ? (
                  <p style={{ margin: 0, color: "var(--text-muted)" }}>No remediation proposal generated yet.</p>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                    <div>
                      <strong>Target file:</strong>{" "}
                      <span className="mono">{latestRem.target_file || "not available"}</span>
                    </div>
                    <div>
                      <strong>Validation:</strong>{" "}
                      {latestRem.validation_result?.passed === true
                        ? "passed"
                        : latestRem.validation_result?.passed === false
                          ? "failed"
                          : "not available"}{" "}
                      | <strong>Diff hash:</strong>{" "}
                      <span className="mono">{shortDiffHash(latestRem.patch_diff)}</span>
                    </div>
                    <div className="diff-block mono" role="region" aria-label="Proposed patch diff">
                      {(latestRem.patch_diff || "").split("\n").map((line, i) => {
                        const cls = line.startsWith("+")
                          ? "diff-line diff-add"
                          : line.startsWith("-")
                            ? "diff-line diff-rem"
                            : "diff-line";
                        return (
                          <span key={i} className={cls}>
                            {line}
                          </span>
                        );
                      })}
                    </div>
                    {latestRem.status !== "APPROVED" && latestRem.status !== "APPLIED" && (
                      <div>
                        <button
                          type="button"
                          className="btn btn-primary"
                          onClick={() => setConfirmProposal(latestRem)}
                        >
                          Approve fix
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </section>

          {/* 4. PR opened */}
          <section id="stage-pr" className={`timeline-item ${changedStage === "pr_opened" ? "changed-highlight" : ""}`}>
            <button
              type="button"
              className="timeline-header"
              aria-expanded={expanded.pr}
              onClick={() => toggleStage("pr")}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem", fontWeight: 700 }}>
                <StageDot done={Boolean(latestRem?.pr_url)} />
                PR opened
              </span>
              <span style={{ color: "var(--text-muted)" }}>
                {latestRem?.pr_url ? "Opened" : "Pending"} · {expanded.pr ? "Collapse" : "Expand"}
              </span>
            </button>
            {expanded.pr && (
              <div className="timeline-body">
                {latestRem?.pr_url && isSafeHttpUrl(latestRem.pr_url) ? (
                  <a href={latestRem.pr_url} target="_blank" rel="noopener noreferrer" className="mono">
                    {latestRem.pr_url}
                  </a>
                ) : (
                  <span style={{ color: "var(--text-muted)" }}>not available</span>
                )}
              </div>
            )}
          </section>

          {/* 5. Applied */}
          <section id="stage-applied" className="timeline-item">
            <button
              type="button"
              className="timeline-header"
              aria-expanded={expanded.applied}
              onClick={() => toggleStage("applied")}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem", fontWeight: 700 }}>
                <StageDot done={latestRem?.status === "APPROVED" || latestRem?.status === "APPLIED"} />
                Applied
              </span>
              <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                {latestRem?.status === "APPROVED" || latestRem?.status === "APPLIED" ? latestRem.status : "Pending"} · {expanded.applied ? "Collapse" : "Expand"}
              </span>
            </button>
            {expanded.applied && (
              <div className="timeline-body">
                {latestRem?.status === "APPROVED" || latestRem?.status === "APPLIED" ? (
                  <span>Remediation {latestRem.status.toLowerCase()}.</span>
                ) : (
                  <span style={{ color: "var(--text-muted)" }}>Awaiting human approval.</span>
                )}
              </div>
            )}
          </section>

          {/* 6. Verified */}
          <section id="stage-verified" className={`timeline-item ${changedStage === "verified" ? "changed-highlight" : ""}`}>
            <button
              type="button"
              className="timeline-header"
              aria-expanded={expanded.verified}
              onClick={() => toggleStage("verified")}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.5rem", fontWeight: 700 }}>
                <StageDot done={incident.status === "RESOLVED"} active={incident.status === "VERIFYING"} />
                Verified
              </span>
              <span style={{ color: "var(--text-muted)" }}>
                {incident.status === "RESOLVED"
                  ? "Resolved"
                  : incident.status === "FAILED"
                    ? "Failed"
                    : "Pending"}{" "}
                · {expanded.verified ? "Collapse" : "Expand"}
              </span>
            </button>
            {expanded.verified && (
              <div className="timeline-body">
                {beforeErr === null && afterErr === null ? (
                  <p style={{ margin: 0, color: "var(--text-muted)" }}>
                    Post-remediation verification metrics are not available yet.
                  </p>
                ) : (
                  <div className="panel-nested">
                    <div style={{ marginBottom: "0.5rem", fontWeight: 700 }}>
                      Before vs after fix (error rate % &amp; avg latency ms)
                    </div>
                    <svg
                      width="100%"
                      height="150"
                      viewBox="0 0 400 150"
                      role="img"
                      aria-label={`Error rate before ${beforeErr ?? "not available"}%, after ${afterErr ?? "not available"}%; Latency before ${beforeLat ?? "not available"} ms, after ${afterLat ?? "not available"} ms`}
                    >
                      <line x1="200" y1="6" x2="200" y2="140" stroke="var(--text-muted)" strokeDasharray="3 3" />
                      <text x="204" y="14" fontSize="10" fill="var(--text-muted)">
                        Fix applied ({verEv?.created_at ? formatTs(verEv.created_at) : "not available"})
                      </text>
                      <rect
                        x="20"
                        y="26"
                        width={Math.min(160, Math.max(4, (beforeErr ?? 0) * 1.6))}
                        height="16"
                        fill="var(--state-failed)"
                      />
                      <text x="20" y="54" fontSize="11" fill="var(--text-primary)">
                        Error rate before: {beforeErr ?? "not available"}%
                      </text>
                      <rect
                        x="220"
                        y="26"
                        width={Math.min(160, Math.max(4, (afterErr ?? 0) * 1.6))}
                        height="16"
                        fill="var(--state-resolved)"
                      />
                      <text x="220" y="54" fontSize="11" fill="var(--text-primary)">
                        Error rate after: {afterErr ?? "not available"}%
                      </text>
                      <rect
                        x="20"
                        y="72"
                        width={Math.min(160, Math.max(4, (beforeLat ?? 0) / 15))}
                        height="16"
                        fill="var(--state-warning)"
                      />
                      <text x="20" y="100" fontSize="11" fill="var(--text-primary)">
                        Latency before: {beforeLat ?? "not available"} ms
                      </text>
                      <rect
                        x="220"
                        y="72"
                        width={Math.min(160, Math.max(4, (afterLat ?? 0) / 15))}
                        height="16"
                        fill="var(--state-active)"
                      />
                      <text x="220" y="100" fontSize="11" fill="var(--text-primary)">
                        Latency after: {afterLat ?? "not available"} ms
                      </text>
                      <text x="20" y="130" fontSize="10" fill="var(--text-muted)">
                        Axes: error rate (0–100%), avg latency (ms)
                      </text>
                    </svg>
                  </div>
                )}
              </div>
            )}
          </section>
        </div>
      ) : (
        <div className="panel" style={{ padding: "1rem" }}>
          {!postmortem ? (
            <p style={{ margin: 0, color: "var(--text-muted)" }}>
              Postmortem has not been generated yet.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
              {postmortem.markdown.split("\n").map((line, i) => {
                if (line.startsWith("### ")) {
                  return <h4 key={i} style={{ margin: "0.5rem 0 0.25rem 0" }}>{line.slice(4)}</h4>;
                }
                if (line.startsWith("## ")) {
                  return <h3 key={i} style={{ margin: "0.75rem 0 0.25rem 0" }}>{line.slice(3)}</h3>;
                }
                if (line.startsWith("# ")) {
                  return <h2 key={i} style={{ margin: "0.75rem 0 0.25rem 0" }}>{line.slice(2)}</h2>;
                }
                if (line.startsWith("- ") || line.startsWith("* ")) {
                  return <div key={i} style={{ paddingLeft: "1rem" }}>• {line.slice(2)}</div>;
                }
                if (!line.trim()) {
                  return <div key={i} style={{ height: "0.25rem" }} />;
                }
                return <p key={i} style={{ margin: 0 }}>{line}</p>;
              })}
            </div>
          )}
        </div>
      )}

      {confirmProposal && (
        <div className="modal-backdrop" role="presentation" onClick={() => setConfirmProposal(null)}>
          <div
            ref={dialogRef}
            className="modal-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="approve-dialog-title"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id="approve-dialog-title" style={{ marginTop: 0, fontSize: "1.125rem" }}>
              Confirm remediation approval
            </h2>
            <p style={{ marginTop: 0, color: "var(--text-muted)" }}>
              Review the touched file, validation status, and diff hash before approving.
            </p>
            <div className="panel-nested" style={{ marginBottom: "1rem", display: "flex", flexDirection: "column", gap: "0.375rem" }}>
              <div>
                <strong>File touched:</strong>{" "}
                <span className="mono">{confirmProposal.target_file || "not available"}</span>
              </div>
              <div>
                <strong>Validation result:</strong>{" "}
                {confirmProposal.validation_result?.passed === true
                  ? "passed"
                  : confirmProposal.validation_result?.passed === false
                    ? "failed"
                    : "not available"}
              </div>
              <div>
                <strong>Diff hash:</strong>{" "}
                <span className="mono">{shortDiffHash(confirmProposal.patch_diff)}</span>
              </div>
            </div>
            {(confirmProposal.validation_result?.passed !== true || !confirmProposal.patch_diff) && (
              <p style={{ color: "var(--state-failed)", marginTop: 0 }}>
                Approval disabled: validation must pass and diff must be present.
              </p>
            )}
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.5rem" }}>
              <button type="button" className="btn" onClick={() => setConfirmProposal(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={
                  approvingId === confirmProposal.id ||
                  confirmProposal.validation_result?.passed !== true ||
                  !confirmProposal.patch_diff
                }
                onClick={() => handleApprove(confirmProposal.id)}
              >
                {approvingId === confirmProposal.id ? "Approving..." : "Confirm approval"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
