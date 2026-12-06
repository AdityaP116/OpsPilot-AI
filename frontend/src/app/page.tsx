import OverviewClient from "@/components/dashboard/OverviewClient";
import { ErrorState } from "@/components/ui/primitives";
import { getIncidents } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const data = await getIncidents();

  if (data === null) {
    return (
      <ErrorState message="Unable to reach the OpsPilot backend. Ensure the FastAPI server is running on port 8000." />
    );
  }

  return <OverviewClient items={data.items} total={data.total} />;
}
