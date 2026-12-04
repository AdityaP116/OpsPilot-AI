import { NextResponse } from "next/server";
import { requireAuthorizedUser } from "@/lib/auth/server";

const ALLOWED_POST_ACTIONS = new Set(["start", "stop", "reset"]);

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

export async function GET(
  _req: Request,
  { params }: { params: Promise<{ action: string }> }
) {
  const authCheck = await requireAuthorizedUser();
  if (!authCheck.ok) {
    return NextResponse.json({ detail: authCheck.detail }, { status: authCheck.status });
  }
  const { action } = await params;
  if (action !== "status" && action !== "incidents") {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }
  const apiBase = process.env.API_BASE_URL || "http://127.0.0.1:8000";
  const apiKey = process.env.API_KEY || "";
  const targetUrl =
    action === "status"
      ? `${apiBase}/api/v1/demo/status`
      : `${apiBase}/api/v1/incidents?limit=5`;
  try {
    const headers: Record<string, string> = {};
    if (apiKey) headers["X-API-Key"] = apiKey;
    const res = await fetch(targetUrl, {
      cache: "no-store",
      headers,
    });
    const data = await res.json().catch(() => ({}));
    return NextResponse.json(data, { status: res.status });
  } catch (err) {
    return NextResponse.json(
      { detail: err instanceof Error ? err.message : "Backend unreachable" },
      { status: 502 }
    );
  }
}

export async function POST(
  req: Request,
  { params }: { params: Promise<{ action: string }> }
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

  const { action } = await params;
  if (!ALLOWED_POST_ACTIONS.has(action)) {
    return NextResponse.json({ detail: "Invalid demo action." }, { status: 404 });
  }

  const apiBase = process.env.API_BASE_URL || "http://127.0.0.1:8000";
  const apiKey = process.env.API_KEY || "";
  const body = await req.json().catch(() => ({}));

  try {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (apiKey) headers["X-API-Key"] = apiKey;
    const res = await fetch(`${apiBase}/api/v1/demo/${action}`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    return NextResponse.json(data, { status: res.status });
  } catch (err) {
    return NextResponse.json(
      { detail: err instanceof Error ? err.message : "Backend unreachable" },
      { status: 502 }
    );
  }
}
