"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "@/lib/auth/client";

export default function NotAuthorized({
  userId,
  reason,
}: {
  userId?: string;
  reason: string;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function handleSignOut() {
    setBusy(true);
    try {
      await authClient.signOut();
    } finally {
      router.push("/sign-in");
      router.refresh();
    }
  }

  return (
    <div style={{ maxWidth: "520px", margin: "2rem auto" }}>
      <div className="panel" style={{ padding: "1.5rem", display: "flex", flexDirection: "column", gap: "0.75rem" }}>
        <h1 style={{ margin: 0, fontSize: "1.375rem", fontWeight: 700, color: "var(--state-failed)" }}>
          Not authorized (403)
        </h1>
        <p style={{ margin: 0 }}>{reason}</p>
        {userId && (
          <div className="panel-nested">
            <strong>Your user ID:</strong> <span className="mono">{userId}</span>
            <div style={{ marginTop: "0.25rem", color: "var(--text-muted)" }}>
              Add this ID to <code>ALLOWED_USERS</code> in <code>frontend/.env.local</code> to grant access.
            </div>
          </div>
        )}
        <div>
          <button type="button" className="btn" disabled={busy} onClick={handleSignOut}>
            {busy ? "Signing out..." : "Sign out"}
          </button>
        </div>
      </div>
    </div>
  );
}
