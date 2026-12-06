import "server-only";

export interface Incident {
  id: string;
  incident_number: string;
  title: string;
  description: string | null;
  service_name: string;
  severity: string;
  status: string;
  source: string;
  error_rate: string | null;
  affected_requests: number | null;
  started_at: string;
  detected_at: string;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface EvidenceItem {
  id: string;
  incident_id: string;
  service_name: string;
  sample_count: number;
  error_rate_percent: number;
  avg_latency_ms: number;
  telemetry_snapshot: Record<string, unknown>;
  created_at: string;
}

export interface Investigation {
  id: string;
  incident_id: string;
  model_name: string;
  root_cause_summary: string;
  suggested_remediation: string;
  confidence_score: number | null;
  created_at: string;
}

export interface RemediationProposal {
  id: string;
  incident_id: string;
  investigation_id: string | null;
  target_file: string;
  patch_diff: string;
  explanation: string;
  model_name: string;
  status: string;
  pr_url: string | null;
  pr_number: number | null;
  branch_name: string | null;
  validation_result: { passed?: boolean; output?: string; error?: string } | null;
  validated_at: string | null;
  created_at: string;
}

export interface Postmortem {
  id: string;
  incident_id: string;
  markdown: string;
  generated_at: string;
}

const API_BASE = process.env.API_BASE_URL || "http://127.0.0.1:8000";
const API_KEY = process.env.API_KEY || "";

async function fetchBackend<T>(path: string): Promise<T | null> {
  try {
    const headers: Record<string, string> = {};
    if (API_KEY) headers["X-API-Key"] = API_KEY;
    const res = await fetch(`${API_BASE}${path}`, { cache: "no-store", headers });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  }
}

export async function getIncidents(): Promise<{ items: Incident[]; total: number } | null> {
  return fetchBackend<{ items: Incident[]; total: number }>("/api/v1/incidents?limit=50");
}

export async function getIncident(id: string): Promise<Incident | null> {
  return fetchBackend<Incident>(`/api/v1/incidents/${id}`);
}

export async function getIncidentEvidence(id: string): Promise<EvidenceItem[]> {
  return (await fetchBackend<EvidenceItem[]>(`/api/v1/incidents/${id}/evidence`)) ?? [];
}

export async function getIncidentInvestigations(id: string): Promise<Investigation[]> {
  return (await fetchBackend<Investigation[]>(`/api/v1/incidents/${id}/investigations`)) ?? [];
}

export async function getIncidentRemediations(id: string): Promise<RemediationProposal[]> {
  return (await fetchBackend<RemediationProposal[]>(`/api/v1/incidents/${id}/remediations`)) ?? [];
}

export async function getIncidentPostmortem(id: string): Promise<Postmortem | null> {
  return fetchBackend<Postmortem>(`/api/v1/incidents/${id}/postmortem`);
}

export function deriveStage(
  incident: Incident,
  investigations: Investigation[],
  remediations: RemediationProposal[]
): string {
  if (incident.status === "RESOLVED") return "verified";
  if (remediations.some((r) => r.pr_url)) return "PR open";
  if (remediations.length > 0) return "fix proposed";
  if (investigations.length > 0 || incident.status === "INVESTIGATING") return "investigating";
  return "detected";
}
