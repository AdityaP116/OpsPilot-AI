"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo } from "react";
import { Activity, AlertTriangle, CheckCircle2, RefreshCw, Server } from "lucide-react";
import type { Incident } from "@/lib/api";
import { SeverityIndicator, StatusBadge } from "@/components/StatusMarkers";
import { Card, EmptyState } from "@/components/ui/primitives";

export default function OverviewClient({
  items,
  total,
}: {
  items: Incident[];
  total: number;
}) {
  const router = useRouter();

  useEffect(() => {
    const timer = setInterval(() => router.refresh(), 5000);
    return () => clearInterval(timer);
  }, [router]);

  const stats = useMemo(() => {
    const active = items.filter((i) => !["RESOLVED", "FAILED"].includes(i.status.toUpperCase()));
    const resolved = items.filter((i) => i.status.toUpperCase() === "RESOLVED");
    const failed = items.filter((i) => i.status.toUpperCase() === "FAILED");
    const services = new Map<string, { total: number; active: number; latestStatus: string }>();
    for (const inc of items) {
      const svc = inc.service_name || "unknown";
      const prev = services.get(svc) ?? { total: 0, active: 0, latestStatus: inc.status };
      prev.total += 1;
      if (!["RESOLVED", "FAILED"].includes(inc.status.toUpperCase())) {
        prev.active += 1;
      }
      services.set(svc, prev);
    }
    return { active: active.length, resolved: resolved.length, failed: failed.length, services };
  }, [items]);

  const recent = items.slice(0, 6);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="m-0 text-2xl font-bold tracking-tight">Operations Overview</h1>
          <p className="mt-1 text-sm text-[var(--text-muted)]">
            Live backend telemetry, active incidents, and service health.
          </p>
        </div>
        <button type="button" className="btn" onClick={() => router.refresh()}>
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Refresh</span>
        </button>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs font-bold text-[var(--text-muted)]">
            <span>Backend health</span>
            <Activity className="h-4 w-4 text-[var(--state-resolved)]" aria-hidden="true" />
          </div>
          <div className="mt-2 text-xl font-bold text-[var(--state-resolved)]">Connected</div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs font-bold text-[var(--text-muted)]">
            <span>Active incidents</span>
            <AlertTriangle className="h-4 w-4 text-[var(--state-warning)]" aria-hidden="true" />
          </div>
          <div className="tabular-nums mt-2 text-xl font-bold">{stats.active}</div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs font-bold text-[var(--text-muted)]">
            <span>Verified resolved</span>
            <CheckCircle2 className="h-4 w-4 text-[var(--state-resolved)]" aria-hidden="true" />
          </div>
          <div className="tabular-nums mt-2 text-xl font-bold">{stats.resolved}</div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs font-bold text-[var(--text-muted)]">
            <span>Total recorded</span>
            <Server className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />
          </div>
          <div className="tabular-nums mt-2 text-xl font-bold">{total}</div>
        </Card>
      </div>

      {/* Service Status Overview */}
      <div className="flex flex-col gap-3">
        <h2 className="m-0 text-base font-bold">Service status</h2>
        {stats.services.size === 0 ? (
          <EmptyState
            title="No services reported yet"
            description="Services appear here once incidents are detected."
          />
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from(stats.services.entries()).map(([svc, info]) => (
              <Card key={svc} className="flex items-center justify-between p-4">
                <div>
                  <div className="mono font-bold">{svc}</div>
                  <div className="tabular-nums text-xs text-[var(--text-muted)]">
                    {info.total} total · {info.active} active
                  </div>
                </div>
                <StatusBadge status={info.active > 0 ? "DEGRADED" : "RESOLVED"} />
              </Card>
            ))}
          </div>
        )}
      </div>

      {/* Recent Incidents */}
      <div className="flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h2 className="m-0 text-base font-bold">Recent incidents</h2>
          <Link href="/incidents" className="text-sm font-medium">
            View all incidents
          </Link>
        </div>
        {recent.length === 0 ? (
          <EmptyState
            title="No incidents recorded yet"
            description="Incidents appear here when the poller or detection engine triggers."
          />
        ) : (
          <Card className="overflow-x-auto">
            <table className="dense-table">
              <thead>
                <tr>
                  <th>Number</th>
                  <th>Summary</th>
                  <th>Service</th>
                  <th>Severity</th>
                  <th>Stage</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((inc) => (
                  <tr key={inc.id}>
                    <td>
                      <Link href={`/incidents/${inc.id}`} className="mono font-medium">
                        {inc.incident_number}
                      </Link>
                    </td>
                    <td>{inc.title || "not available"}</td>
                    <td>{inc.service_name || "not available"}</td>
                    <td>
                      <SeverityIndicator severity={inc.severity} />
                    </td>
                    <td>
                      <StatusBadge status={inc.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </div>
    </div>
  );
}
