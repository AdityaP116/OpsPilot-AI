"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Incident } from "@/lib/api";
import { SeverityIndicator, StatusBadge } from "@/components/StatusMarkers";

type SortKey = "incident_number" | "service_name" | "severity" | "status" | "started_at";
type SortDir = "asc" | "desc";

const SEVERITY_RANK: Record<string, number> = {
  CRITICAL: 4,
  HIGH: 3,
  MEDIUM: 2,
  LOW: 1,
};

const PAGE_SIZE = 20;

function formatRelativeAge(iso: string): string {
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return "not available";
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  return `${diffDay}d ago`;
}

function formatAbsoluteWithTz(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "not available";
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    timeZoneName: "short",
  });
}

export default function IncidentListClient({ items, total }: { items: Incident[]; total: number }) {
  const router = useRouter();
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [serviceFilter, setServiceFilter] = useState<string>("ALL");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [liveRefresh, setLiveRefresh] = useState<boolean>(true);
  const [sortKey, setSortKey] = useState<SortKey>("started_at");
  const [sortDir, setSortDir] = useState<SortDir>("desc");
  const [page, setPage] = useState<number>(1);
  const rowRefs = useRef<Array<HTMLAnchorElement | null>>([]);

  useEffect(() => {
    if (!liveRefresh) return;
    const timer = setInterval(() => router.refresh(), 5000);
    return () => clearInterval(timer);
  }, [liveRefresh, router]);

  const services = useMemo(() => {
    return Array.from(new Set(items.map((i) => i.service_name).filter(Boolean))).sort();
  }, [items]);

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return items.filter((inc) => {
      if (statusFilter !== "ALL" && inc.status.toUpperCase() !== statusFilter) return false;
      if (serviceFilter !== "ALL" && inc.service_name !== serviceFilter) return false;
      if (q) {
        const hay = `${inc.incident_number} ${inc.title} ${inc.service_name}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [items, statusFilter, serviceFilter, searchQuery]);

  const sorted = useMemo(() => {
    const copy = [...filtered];
    copy.sort((a, b) => {
      let cmp = 0;
      if (sortKey === "severity") {
        cmp = (SEVERITY_RANK[a.severity.toUpperCase()] ?? 0) - (SEVERITY_RANK[b.severity.toUpperCase()] ?? 0);
      } else if (sortKey === "started_at") {
        cmp = Date.parse(a.started_at) - Date.parse(b.started_at);
      } else {
        cmp = a[sortKey].localeCompare(b[sortKey]);
      }
      return sortDir === "asc" ? cmp : -cmp;
    });
    return copy;
  }, [filtered, sortKey, sortDir]);

  const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paged = sorted.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir(key === "started_at" || key === "severity" ? "desc" : "asc");
    }
    setPage(1);
  }

  function ariaSortFor(key: SortKey): "ascending" | "descending" | "none" {
    if (sortKey !== key) return "none";
    return sortDir === "asc" ? "ascending" : "descending";
  }

  function handleRowKeyDown(e: React.KeyboardEvent<HTMLAnchorElement>, idx: number) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      rowRefs.current[Math.min(paged.length - 1, idx + 1)]?.focus();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      rowRefs.current[Math.max(0, idx - 1)]?.focus();
    }
  }

  return (
    <div>
      <div className="table-toolbar">
        <h1 style={{ margin: 0, fontSize: "1.5rem", fontWeight: 700, letterSpacing: "-0.02em" }}>
          Incidents <span className="tabular-nums">({total})</span>
        </h1>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
          <input
            type="search"
            className="btn"
            style={{ fontWeight: 400, minWidth: "180px" }}
            placeholder="Search number or title..."
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setPage(1);
            }}
            aria-label="Search incidents"
          />
          <select
            className="btn"
            value={serviceFilter}
            onChange={(e) => {
              setServiceFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter incidents by service"
          >
            <option value="ALL">All services</option>
            {services.map((svc) => (
              <option key={svc} value={svc}>
                {svc}
              </option>
            ))}
          </select>
          <select
            className="btn"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            aria-label="Filter incidents by status"
          >
            <option value="ALL">All statuses</option>
            <option value="OPEN">Open</option>
            <option value="DETECTED">Detected</option>
            <option value="INVESTIGATING">Investigating</option>
            <option value="DIAGNOSED">Diagnosed</option>
            <option value="REMEDIATING">Remediating</option>
            <option value="VERIFYING">Verifying</option>
            <option value="RESOLVED">Resolved</option>
            <option value="FAILED">Failed</option>
          </select>
          <button
            type="button"
            className="btn"
            onClick={() => setLiveRefresh((v) => !v)}
            aria-pressed={liveRefresh}
          >
            {liveRefresh ? "Live: On" : "Live: Paused"}
          </button>
          <button type="button" className="btn" onClick={() => router.refresh()}>
            Refresh
          </button>
        </div>
      </div>

      {paged.length === 0 ? (
        <div className="panel" style={{ padding: "1.5rem" }}>
          {items.length === 0
            ? "No incidents recorded yet. Incidents appear here when the poller or detection engine triggers."
            : `No incidents match status "${statusFilter}".`}
        </div>
      ) : (
        <div className="panel table-wrap">
          <table className="dense-table">
            <thead>
              <tr>
                <th aria-sort={ariaSortFor("incident_number")}>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("incident_number")}>
                    Number {sortKey === "incident_number" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                  </button>
                </th>
                <th>Summary</th>
                <th aria-sort={ariaSortFor("service_name")}>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("service_name")}>
                    Service {sortKey === "service_name" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                  </button>
                </th>
                <th aria-sort={ariaSortFor("severity")}>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("severity")}>
                    Severity {sortKey === "severity" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                  </button>
                </th>
                <th aria-sort={ariaSortFor("status")}>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("status")}>
                    Stage {sortKey === "status" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                  </button>
                </th>
                <th aria-sort={ariaSortFor("started_at")}>
                  <button type="button" className="sort-btn" onClick={() => toggleSort("started_at")}>
                    Age {sortKey === "started_at" ? (sortDir === "asc" ? "↑" : "↓") : ""}
                  </button>
                </th>
              </tr>
            </thead>
            <tbody>
              {paged.map((inc, idx) => (
                <tr key={inc.id}>
                  <td>
                    <Link
                      href={`/incidents/${inc.id}`}
                      ref={(el) => {
                        rowRefs.current[idx] = el;
                      }}
                      onKeyDown={(e) => handleRowKeyDown(e, idx)}
                      className="mono"
                      style={{ fontWeight: 500 }}
                    >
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
                  <td className="tabular-nums" title={formatAbsoluteWithTz(inc.started_at)}>
                    {formatRelativeAge(inc.started_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {totalPages > 1 && (
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "0.75rem" }}>
          <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
            Page {safePage} of {totalPages}
          </span>
          <div style={{ display: "flex", gap: "0.5rem" }}>
            <button
              type="button"
              className="btn"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
