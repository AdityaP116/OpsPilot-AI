"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { StatusBadge } from "@/components/StatusMarkers";

const PIPELINE_STAGES = [
  "DETECTED",
  "INVESTIGATING",
  "DIAGNOSED",
  "REMEDIATING",
  "VERIFYING",
  "RESOLVED",
] as const;

interface LatestIncident {
  id: string;
  incident_number: string;
  title: string;
  service_name: string;
  status: string;
  detected_at: string;
}

interface DemoStatus {
  demo_enabled: boolean;
  app_env: string;
  target_service: string;
  active: boolean;
  expires_in_seconds: number;
  config?: {
    error_rate?: number;
    latency_ms?: number;
    duration_seconds?: number;
  };
}

export default function DemoControlsClient() {
  const [status, setStatus] = useState<DemoStatus | null>(null);
  const [faultType, setFaultType] = useState<"http_500" | "high_latency" | "combined">("http_500");
  const [errorRate, setErrorRate] = useState<number>(0.8);
  const [latencyMs, setLatencyMs] = useState<number>(3000);
  const [durationSeconds, setDurationSeconds] = useState<number>(60);
  const [confirmStart, setConfirmStart] = useState<boolean>(false);
  const [busy, setBusy] = useState<boolean>(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [latestIncident, setLatestIncident] = useState<LatestIncident | null>(null);

  const fetchLatestIncident = useCallback(async () => {
    try {
      const res = await fetch("/api/demo/incidents", { cache: "no-store" });
      if (!res.ok) return;
      const data = await res.json().catch(() => ({}));
      const items: LatestIncident[] = Array.isArray(data.items) ? data.items : [];
      const match = items.find((i) => i.service_name === "payment-api") ?? items[0] ?? null;
      setLatestIncident(match);
    } catch {
      // Non-fatal: keep last known incident
    }
  }, []);

  const fetchStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/demo/status", { cache: "no-store" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setErrorMsg(data.detail || `Demo status unavailable (HTTP ${res.status}).`);
        return;
      }
      setStatus(data);
      setErrorMsg(null);
    } catch {
      setErrorMsg("Unable to reach OpsPilot backend.");
    }
  }, []);

  useEffect(() => {
    fetchStatus();
    fetchLatestIncident();
  }, [fetchStatus, fetchLatestIncident]);

  useEffect(() => {
    const isIncidentActive =
      latestIncident !== null &&
      !["RESOLVED", "FAILED"].includes(latestIncident.status.toUpperCase());
    if (!status?.active && !isIncidentActive) return;
    const timer = setInterval(() => {
      fetchStatus();
      fetchLatestIncident();
    }, 3000);
    return () => clearInterval(timer);
  }, [status?.active, latestIncident, fetchStatus, fetchLatestIncident]);

  async function runAction(action: "start" | "stop" | "reset", payload?: Record<string, unknown>) {
    setBusy(true);
    setFeedback(null);
    setErrorMsg(null);
    try {
      const res = await fetch(`/api/demo/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload ?? {}),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setErrorMsg(data.detail || `Demo ${action} failed (HTTP ${res.status}).`);
      } else {
        setFeedback(`Demo ${action} succeeded.`);
        setConfirmStart(false);
        await fetchStatus();
      }
    } catch {
      setErrorMsg(`Network error during demo ${action}.`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
        <h1 style={{ margin: 0, fontSize: "1.5rem", fontWeight: 700, letterSpacing: "-0.02em" }}>
          Demo Controls
        </h1>
        <button type="button" className="btn" onClick={fetchStatus} disabled={busy}>
          Refresh status
        </button>
      </div>

      {errorMsg && (
        <div role="alert" className="panel" style={{ padding: "0.75rem 1rem", borderColor: "var(--state-failed)", color: "var(--state-failed)" }}>
          {errorMsg}
        </div>
      )}
      {feedback && (
        <div role="status" className="panel" style={{ padding: "0.75rem 1rem", borderColor: "var(--state-resolved)", color: "var(--state-resolved)" }}>
          {feedback}
        </div>
      )}

      <div className="panel" style={{ padding: "1rem", display: "flex", flexWrap: "wrap", gap: "1.25rem", alignItems: "center" }}>
        <div>
          <strong>Environment:</strong> {status?.app_env ?? "not available"}
        </div>
        <div>
          <strong>Demo mode:</strong> {status ? (status.demo_enabled ? "Enabled" : "Disabled") : "not available"}
        </div>
        <div>
          <strong>Target service:</strong> <span className="mono">{status?.target_service ?? "payment-api"}</span>
        </div>
        <div>
          <StatusBadge status={status?.active ? "DEGRADED (ACTIVE)" : "HEALTHY (IDLE)"} />
        </div>
        {status?.active && (
          <div className="tabular-nums">
            <strong>Expires in:</strong> {status.expires_in_seconds}s
          </div>
        )}
      </div>

      <div className="panel" style={{ padding: "1rem", display: "flex", flexDirection: "column", gap: "0.875rem" }}>
        <h2 style={{ margin: 0, fontSize: "1rem", fontWeight: 700 }}>Fault configuration</h2>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "0.75rem" }}>
          <label style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
            <span>Fault mode</span>
            <select
              className="btn"
              value={faultType}
              onChange={(e) => setFaultType(e.target.value as "http_500" | "high_latency" | "combined")}
            >
              <option value="http_500">HTTP 500 error spike</option>
              <option value="high_latency">High latency</option>
              <option value="combined">Combined (500 + latency)</option>
            </select>
          </label>

          <label style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
            <span>Duration (1–300s)</span>
            <input
              type="number"
              className="btn tabular-nums"
              min={1}
              max={300}
              value={durationSeconds}
              onChange={(e) => setDurationSeconds(Math.max(1, Math.min(300, Number(e.target.value) || 60)))}
            />
          </label>

          {(faultType === "http_500" || faultType === "combined") && (
            <label style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
              <span>Error rate (0.0–1.0)</span>
              <input
                type="number"
                className="btn tabular-nums"
                step={0.1}
                min={0}
                max={1}
                value={errorRate}
                onChange={(e) => setErrorRate(Math.max(0, Math.min(1, Number(e.target.value) || 0)))}
              />
            </label>
          )}

          {(faultType === "high_latency" || faultType === "combined") && (
            <label style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
              <span>Latency (0–30000 ms)</span>
              <input
                type="number"
                className="btn tabular-nums"
                step={250}
                min={0}
                max={30000}
                value={latencyMs}
                onChange={(e) => setLatencyMs(Math.max(0, Math.min(30000, Number(e.target.value) || 0)))}
              />
            </label>
          )}
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
          {!confirmStart ? (
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy || !status?.demo_enabled}
              onClick={() => setConfirmStart(true)}
            >
              Start fault
            </button>
          ) : (
            <>
              <button
                type="button"
                className="btn btn-primary"
                disabled={busy}
                onClick={() =>
                  runAction("start", {
                    fault_type: faultType,
                    error_rate: errorRate,
                    latency_ms: latencyMs,
                    duration_seconds: durationSeconds,
                  })
                }
              >
                Confirm start ({faultType})
              </button>
              <button type="button" className="btn" disabled={busy} onClick={() => setConfirmStart(false)}>
                Cancel
              </button>
            </>
          )}
          <button type="button" className="btn" disabled={busy || !status?.active} onClick={() => runAction("stop")}>
            Stop fault
          </button>
          <button type="button" className="btn" disabled={busy || !status?.demo_enabled} onClick={() => runAction("reset")}>
            Reset demo
          </button>
        </div>
      </div>

      <div className="panel" style={{ padding: "1rem", display: "flex", flexDirection: "column", gap: "0.75rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
          <h2 style={{ margin: 0, fontSize: "1rem", fontWeight: 700 }}>Live incident pipeline</h2>
          <button type="button" className="btn" onClick={fetchLatestIncident}>
            Refresh pipeline
          </button>
        </div>
        {!latestIncident ? (
          <p style={{ margin: 0, color: "var(--text-muted)" }}>
            No incidents recorded yet. Start a fault above to trigger real telemetry detection.
          </p>
        ) : (
          <>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "1rem", alignItems: "center" }}>
              <Link href={`/incidents/${latestIncident.id}`} className="mono" style={{ fontWeight: 700 }}>
                {latestIncident.incident_number}
              </Link>
              <span>{latestIncident.title}</span>
              <span className="mono">{latestIncident.service_name}</span>
              <StatusBadge status={latestIncident.status} />
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
              {PIPELINE_STAGES.map((stageName) => {
                const currentIdx = PIPELINE_STAGES.indexOf(
                  latestIncident.status.toUpperCase() as (typeof PIPELINE_STAGES)[number],
                );
                const stageIdx = PIPELINE_STAGES.indexOf(stageName);
                const isDone = currentIdx >= stageIdx && currentIdx !== -1;
                const isFailed = latestIncident.status.toUpperCase() === "FAILED";
                return (
                  <span
                    key={stageName}
                    className={`state-badge ${
                      isFailed && stageIdx === currentIdx
                        ? "state-failed"
                        : isDone
                          ? "state-resolved"
                          : ""
                    }`}
                  >
                    {stageName}
                  </span>
                );
              })}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
