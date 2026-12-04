import Link from "next/link";
import { redirect } from "next/navigation";
import IncidentDetailClient from "@/components/IncidentDetailClient";
import NotAuthorized from "@/components/NotAuthorized";
import { requireAuthorizedUser } from "@/lib/auth/server";
import {
  deriveStage,
  getIncident,
  getIncidentEvidence,
  getIncidentInvestigations,
  getIncidentPostmortem,
  getIncidentRemediations,
  getIncidents,
} from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function IncidentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const authCheck = await requireAuthorizedUser();
  if (!authCheck.ok) {
    if (authCheck.status === 401) {
      redirect("/sign-in");
    }
    return <NotAuthorized userId={authCheck.userId} reason={authCheck.detail} />;
  }
  const { id } = await params;
  const incident = await getIncident(id);

  if (!incident) {
    return (
      <div className="panel" style={{ padding: "1.5rem" }}>
        <p style={{ marginTop: 0 }}>Incident not found or backend unreachable.</p>
        <Link href="/">Incidents</Link>
      </div>
    );
  }

  const [evidence, investigations, remediations, postmortem, allIncidents] = await Promise.all([
    getIncidentEvidence(id),
    getIncidentInvestigations(id),
    getIncidentRemediations(id),
    getIncidentPostmortem(id),
    getIncidents(),
  ]);

  const pastIncidents = (allIncidents?.items ?? []).map((inc) => ({
    id: inc.id,
    incident_number: inc.incident_number,
  }));

  const stage = deriveStage(incident, investigations, remediations);

  return (
    <div>
      <nav aria-label="Breadcrumb" style={{ marginBottom: "0.75rem", color: "var(--text-muted)" }}>
        <Link href="/">Incidents</Link> / <span className="mono">{incident.incident_number}</span>
      </nav>
      <IncidentDetailClient
        incident={incident}
        evidence={evidence}
        investigations={investigations}
        remediations={remediations}
        postmortem={postmortem}
        stage={stage}
        pastIncidents={pastIncidents}
      />
    </div>
  );
}
