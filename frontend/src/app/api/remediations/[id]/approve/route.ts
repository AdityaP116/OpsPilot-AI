import { NextResponse } from "next/server";
import { requireAuthorizedUser } from "@/lib/auth/server";

function getAllowedOrigins(): Set<string> {
  const origins = new Set<string>();
  const candidates = [
    process.env.DASHBOARD_BASE_URL || "http://localhost:3000",
    ...(process.env.ALLOWED_ORIGINS || "").split(","),
  ];
  for (const raw of candidates) {
    const trimmed = raw.trim();
    if (!trimmed) continue;
    try {
      origins.add(new URL(trimmed).origin);
    } catch {
      // Ignore malformed origin entries
    }
  }
  return origins;
}

export async function POST(
  req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const origin = req.headers.get("origin");
  const allowedOrigins = getAllowedOrigins();
  if (!origin || !allowedOrigins.has(origin)) {
    return NextResponse.json(
      { detail: "Forbidden: invalid or missing Origin header." },
      { status: 403 }
    );
  }

  const contentType = req.headers.get("content-type") || "";
  if (!contentType.toLowerCase().includes("application/json")) {
    return NextResponse.json(
      { detail: "Unsupported Media Type: application/json required." },
      { status: 415 }
    );
  }

  const authCheck = await requireAuthorizedUser();
  if (!authCheck.ok) {
    return NextResponse.json({ detail: authCheck.detail }, { status: authCheck.status });
  }

  const { id } = await params;
  const apiBase = process.env.API_BASE_URL || "http://127.0.0.1:8000";
  const apiKey = process.env.API_KEY || "";

  try {
    const headers: Record<string, string> = {};
    if (apiKey) headers["X-API-Key"] = apiKey;

    const res = await fetch(`${apiBase}/api/v1/remediations/${id}/approve`, {
      method: "POST",
      headers,
    });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch (err) {
    return NextResponse.json(
      { detail: err instanceof Error ? err.message : "Backend unreachable" },
      { status: 502 }
    );
  }
}
