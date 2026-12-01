"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type {
  EvidenceItem,
  Incident,
  Investigation,
  Postmortem,
  RemediationProposal,
} from "@/lib/api";

interface Props {
  incident: Incident;
  evidence: EvidenceItem[];
  investigations: Investigation[];
  remediations: RemediationProposal[];
  postmortem: Postmortem | null;
  stage: string;
}

export default function IncidentDetailClient({
  incident,
  evidence,
  investigations,
  remediations,
  postmortem,
  stage,
}: Props) {
  const router = useRouter();
  const [tab, setTab] = useState<"overview" | "postmortem">("overview");
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const isActive = !["RESOLVED", "FAILED"].includes(incident.status);

  useEffect(() => {
    if (!isActive) return;
    const timer = setInterval(() => router.refresh(), 5000);
    return () => clearInterval(timer);
  }, [isActive, router]);

  async function handleApprove(proposalId: string) {
    setApprovingId(proposalId);
    setErrorMsg(null);
    try {
      const res = await fetch(`/api/remediations/${proposalId}/approve`, { method: "POST" });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        setErrorMsg(body.detail || "Failed to approve remediation.");
      } else {
        router.refresh();
      }
    } catch {
      setErrorMsg("Network error while approving remediation.");
    } finally {
      setApprovingId(null);
    }
  }

  const verEv = [...evidence]
    .reverse()
    .find((e) => e.telemetry_snapshot?.event === "post_remediation_verification");

  return (
    <div>
      <div style={{ marginBottom: "1.5rem" }}>
        <h1 style={{ margin: "0 0 0.5rem 0" }}>
          {incident.incident_number}: {incident.title}
        </h1>
        <div style={{ display: "flex", gap: "1rem", color: "#9ca3af", fontSize: "0.9rem" }}>
          <span>Service: <strong>{incident.service_name}</strong></span>
          <span>Severity: <strong>{incident.severity}</strong></span>
          <span>Status: <strong>{incident.status}</strong></span>
          <span>Stage: <strong>{stage}</strong></span>
        </div>
      </div>

      <div style={{ display: "flex", gap: "0.75rem", marginBottom: "1.5rem" }}>
        <button
          onClick={() => setTab("overview")}
          style={{
            padding: "0.5rem 1rem",
            background: tab === "overview" ? "#2563eb" : "#1f2937",
            color: "#fff",
            border: "none",
            borderRadius: "6px",
            cursor: "pointer",
          }}
        >
          Overview &amp; Evidence
        </button>
        <button
          onClick={() => setTab("postmortem")}
          style={{
            padding: "0.5rem 1rem",
            background: tab === "postmortem" ? "#2563eb" : "#1f2937",
            color: "#fff",
            border: "none",
            borderRadius: "6px",
            cursor: "pointer",
          }}
        >
          Postmortem
        </button>
      </div>

      {errorMsg && (
        <div style={{ padding: "0.75rem", background: "#7f1d1d", borderRadius: "6px", marginBottom: "1rem" }}>
          {errorMsg}
        </div>
      )}

      {tab === "postmortem" ? (
        <div style={{ padding: "1.5rem", background: "#111827", borderRadius: "8px", border: "1px solid #1f2937" }}>
          {postmortem ? (
            <pre style={{ whiteSpace: "pre-wrap", margin: 0 }}>{postmortem.markdown}</pre>
          ) : (
            <p style={{ color: "#9ca3af", margin: 0 }}>
              Postmortem not available (incident must be RESOLVED).
            </p>
          )}
        </div>
      ) : (
        <div style={{ display: "grid", gap: "1.5rem" }}>
          {/* Timeline */}
          <section style={{ padding: "1.25rem", background: "#111827", borderRadius: "8px", border: "1px solid #1f2937" }}>
            <h2 style={{ marginTop: 0 }}>Timeline</h2>
            <ul style={{ margin: 0, paddingLeft: "1.25rem", lineHeight: 1.8 }}>
              <li>Detected: {new Date(incident.detected_at).toLocaleString()}</li>
              <li>Investigation: {investigations[0] ? new Date(investigations[0].created_at).toLocaleString() : "not available"}</li>
              <li>Remediation: {remediations[0] ? new Date(remediations[0].created_at).toLocaleString() : "not available"}</li>
              <li>Resolved: {incident.resolved_at ? new Date(incident.resolved_at).toLocaleString() : "not available"}</li>
            </ul>
          </section>

          {/* Evidence */}
          <section style={{ padding: "1.25rem", background: "#111827", borderRadius: "8px", border: "1px solid #1f2937" }}>
            <h2 style={{ marginTop: 0 }}>Evidence ({evidence.length})</h2>
            {evidence.length === 0 ? (
              <p style={{ color: "#9ca3af" }}>No evidence recorded yet.</p>
            ) : (
              evidence.map((ev) => (
                <div key={ev.id} style={{ padding: "0.75rem", background: "#0b0f19", borderRadius: "6px", marginBottom: "0.75rem" }}>
                  <div style={{ fontSize: "0.875rem", color: "#9ca3af" }}>
                    Samples: {ev.sample_count} | Error Rate: {ev.error_rate_percent}% | Avg Latency: {ev.avg_latency_ms}ms
                  </div>
                  <pre style={{ fontSize: "0.8rem", overflowX: "auto", margin: "0.5rem 0 0 0" }}>
                    {JSON.stringify(ev.telemetry_snapshot, null, 2)}
                  </pre>
                </div>
              ))
            )}
          </section>

          {/* AI Reasoning */}
          <section style={{ padding: "1.25rem", background: "#111827", borderRadius: "8px", border: "1px solid #1f2937" }}>
            <h2 style={{ marginTop: 0 }}>AI Reasoning</h2>
            {investigations.length === 0 ? (
              <p style={{ color: "#9ca3af" }}>No investigations recorded yet.</p>
            ) : (
              investigations.map((inv) => (
                <div key={inv.id} style={{ marginBottom: "1rem" }}>
                  <p><strong>Root Cause:</strong> {inv.root_cause_summary}</p>
                  <p><strong>Confidence:</strong> {inv.confidence_score ?? "not available"}</p>
                  <p><strong>Suggested Remediation:</strong> {inv.suggested_remediation}</p>
                </div>
              ))
            )}
          </section>

          {/* Remediation */}
          <section style={{ padding: "1.25rem", background: "#111827", borderRadius: "8px", border: "1px solid #1f2937" }}>
            <h2 style={{ marginTop: 0 }}>Remediation Proposals</h2>
            {remediations.length === 0 ? (
              <p style={{ color: "#9ca3af" }}>No remediation proposals yet.</p>
            ) : (
              remediations.map((rem) => (
                <div key={rem.id} style={{ padding: "0.75rem", background: "#0b0f19", borderRadius: "6px", marginBottom: "0.75rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span><strong>{rem.target_file}</strong> ({rem.status})</span>
                    {rem.status === "PROPOSED" || rem.status === "VALIDATED" ? (
                      <button
                        onClick={() => handleApprove(rem.id)}
                        disabled={approvingId === rem.id}
                        style={{ padding: "0.4rem 0.8rem", background: "#16a34a", color: "#fff", border: "none", borderRadius: "6px", cursor: "pointer" }}
                      >
                        {approvingId === rem.id ? "Approving..." : "Approve"}
                      </button>
                    ) : null}
                  </div>
                  {rem.pr_url && (
                    <p style={{ margin: "0.5rem 0" }}>
                      PR: <a href={rem.pr_url} target="_blank" rel="noreferrer">{rem.pr_url}</a>
                    </p>
                  )}
                  <pre style={{ fontSize: "0.8rem", overflowX: "auto", marginTop: "0.5rem" }}>{rem.patch_diff}</pre>
                </div>
              ))
            )}
          </section>

          {/* Verification */}
          <section style={{ padding: "1.25rem", background: "#111827", borderRadius: "8px", border: "1px solid #1f2937" }}>
            <h2 style={{ marginTop: 0 }}>Verification (Before / After)</h2>
            {verEv ? (
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem" }}>
                <div>
                  <div>Before Error Rate: {String(verEv.telemetry_snapshot.before_error_rate_percent ?? "not available")}%</div>
                  <div>After Error Rate: {String(verEv.telemetry_snapshot.after_error_rate_percent ?? "not available")}%</div>
                </div>
                <div>
                  <div>Before Latency: {String(verEv.telemetry_snapshot.before_avg_latency_ms ?? "not available")} ms</div>
                  <div>After Latency: {String(verEv.telemetry_snapshot.after_avg_latency_ms ?? "not available")} ms</div>
                </div>
              </div>
            ) : (
              <p style={{ color: "#9ca3af" }}>Verification not available yet.</p>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
