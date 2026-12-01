import Link from "next/link";
import IncidentDetailClient from "@/components/IncidentDetailClient";
import {
  deriveStage,
  getIncident,
  getIncidentEvidence,
  getIncidentInvestigations,
  getIncidentPostmortem,
  getIncidentRemediations,
} from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function IncidentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const incident = await getIncident(id);

  if (!incident) {
    return (
      <div style={{ padding: "1.5rem", background: "#1f2937", borderRadius: "8px" }}>
        <p>Incident not found or backend unreachable.</p>
        <Link href="/">← Back to Incidents</Link>
      </div>
    );
  }

  const [evidence, investigations, remediations, postmortem] = await Promise.all([
    getIncidentEvidence(id),
    getIncidentInvestigations(id),
    getIncidentRemediations(id),
    getIncidentPostmortem(id),
  ]);

  const stage = deriveStage(incident, investigations, remediations);

  return (
    <div>
      <div style={{ marginBottom: "1rem" }}>
        <Link href="/">← Back to Incidents</Link>
      </div>
      <IncidentDetailClient
        incident={incident}
        evidence={evidence}
        investigations={investigations}
        remediations={remediations}
        postmortem={postmortem}
        stage={stage}
      />
    </div>
  );
}
