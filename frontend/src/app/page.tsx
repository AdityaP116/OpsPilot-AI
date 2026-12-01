import Link from "next/link";
import { getIncidents } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const data = await getIncidents();

  if (data === null) {
    return (
      <div style={{ padding: "1.5rem", background: "#1f2937", borderRadius: "8px", border: "1px solid #ef4444" }}>
        <h1 style={{ marginTop: 0 }}>Incidents</h1>
        <p style={{ color: "#fca5a5" }}>
          Unable to reach OpsPilot backend. Ensure the FastAPI server is running on port 8000.
        </p>
      </div>
    );
  }

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.5rem" }}>
        <h1 style={{ margin: 0 }}>Incidents ({data.total})</h1>
      </div>

      {data.items.length === 0 ? (
        <div style={{ padding: "2rem", background: "#111827", borderRadius: "8px", border: "1px solid #1f2937" }}>
          No incidents recorded yet.
        </div>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", background: "#111827", borderRadius: "8px" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid #1f2937", textAlign: "left", color: "#9ca3af" }}>
                <th style={{ padding: "0.75rem" }}>Number</th>
                <th style={{ padding: "0.75rem" }}>Title</th>
                <th style={{ padding: "0.75rem" }}>Service</th>
                <th style={{ padding: "0.75rem" }}>Severity</th>
                <th style={{ padding: "0.75rem" }}>Status</th>
                <th style={{ padding: "0.75rem" }}>Started At</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((inc) => (
                <tr key={inc.id} style={{ borderBottom: "1px solid #1f2937" }}>
                  <td style={{ padding: "0.75rem", fontWeight: 600 }}>
                    <Link href={`/incidents/${inc.id}`}>{inc.incident_number}</Link>
                  </td>
                  <td style={{ padding: "0.75rem" }}>{inc.title}</td>
                  <td style={{ padding: "0.75rem" }}>{inc.service_name}</td>
                  <td style={{ padding: "0.75rem" }}>{inc.severity}</td>
                  <td style={{ padding: "0.75rem" }}>{inc.status}</td>
                  <td style={{ padding: "0.75rem", fontSize: "0.875rem", color: "#9ca3af" }}>
                    {new Date(inc.started_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
