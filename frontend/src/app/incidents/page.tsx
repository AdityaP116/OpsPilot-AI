import { redirect } from "next/navigation";
import IncidentListClient from "@/components/IncidentListClient";
import NotAuthorized from "@/components/NotAuthorized";
import { ErrorState } from "@/components/ui/primitives";
import { getIncidents } from "@/lib/api";
import { requireAuthorizedUser } from "@/lib/auth/server";

export const dynamic = "force-dynamic";

export default async function IncidentsPage() {
  const authCheck = await requireAuthorizedUser();
  if (!authCheck.ok) {
    if (authCheck.status === 401) {
      redirect("/sign-in");
    }
    return <NotAuthorized userId={authCheck.userId} reason={authCheck.detail} />;
  }
  const data = await getIncidents();

  if (data === null) {
    return (
      <ErrorState message="Unable to reach the OpsPilot backend. Ensure the FastAPI server is running on port 8000." />
    );
  }

  return <IncidentListClient items={data.items} total={data.total} />;
}
