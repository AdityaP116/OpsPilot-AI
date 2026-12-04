import { redirect } from "next/navigation";
import IncidentListClient from "@/components/IncidentListClient";
import { getIncidents } from "@/lib/api";
import { requireAuthorizedUser } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const authCheck = await requireAuthorizedUser();
  if (!authCheck.ok) {
    redirect("/sign-in");
  }
  const data = await getIncidents();

  if (data === null) {
    return (
      <div className="panel" style={{ padding: "1.5rem", borderColor: "var(--state-failed)" }}>
        <h1 style={{ marginTop: 0 }}>Incidents</h1>
        <p style={{ color: "var(--state-failed)", marginBottom: 0 }}>
          Unable to reach the OpsPilot backend. Ensure the FastAPI server is running on port 8000.
        </p>
      </div>
    );
  }

  return <IncidentListClient items={data.items} total={data.total} />;
}
