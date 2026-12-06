"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export default function VerificationChart({
  beforeErr,
  afterErr,
  beforeLat,
  afterLat,
  appliedLabel,
}: {
  beforeErr: number | null;
  afterErr: number | null;
  beforeLat: number | null;
  afterLat: number | null;
  appliedLabel: string;
}) {
  if (beforeErr === null && afterErr === null && beforeLat === null && afterLat === null) {
    return (
      <p className="m-0 text-sm text-[var(--text-muted)]">
        Post-remediation verification metrics are not available yet.
      </p>
    );
  }

  const data = [
    {
      metric: "Error rate (%)",
      Before: beforeErr ?? 0,
      After: afterErr ?? 0,
    },
    {
      metric: "Avg latency (ms)",
      Before: beforeLat ?? 0,
      After: afterLat ?? 0,
    },
  ];

  return (
    <div
      className="panel-nested"
      role="img"
      aria-label={`Verification metrics: Error rate before ${beforeErr ?? "not available"}%, after ${afterErr ?? "not available"}%; Latency before ${beforeLat ?? "not available"} ms, after ${afterLat ?? "not available"} ms`}
    >
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-bold">Before vs after fix</span>
        <span className="tabular-nums text-[var(--text-muted)]">
          Fix applied: {appliedLabel}
        </span>
      </div>
      <div style={{ width: "100%", height: 180 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
            <XAxis dataKey="metric" stroke="var(--text-muted)" fontSize={12} />
            <YAxis stroke="var(--text-muted)" fontSize={12} />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--bg-surface)",
                borderColor: "var(--border-subtle)",
                color: "var(--text-primary)",
                fontSize: "12px",
              }}
            />
            <Bar dataKey="Before" fill="var(--state-failed)" radius={[3, 3, 0, 0]} />
            <Bar dataKey="After" fill="var(--state-resolved)" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
