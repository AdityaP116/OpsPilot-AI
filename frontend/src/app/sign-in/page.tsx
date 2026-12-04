"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "@/lib/auth/client";

export default function SignInPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleEmailSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    try {
      const res =
        mode === "signup"
          ? await authClient.signUp.email({
              email,
              password,
              name: name.trim() || email.split("@")[0],
            })
          : await authClient.signIn.email({ email, password });
      if (res?.error) {
        setErrorMsg(res.error.message || (mode === "signup" ? "Sign-up failed." : "Sign-in failed."));
      } else {
        router.push("/");
        router.refresh();
      }
    } catch {
      setErrorMsg("Unable to reach authentication service.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSocialSignIn(provider: "github" | "google") {
    setBusy(true);
    setErrorMsg(null);
    try {
      const callbackURL =
        typeof window !== "undefined" ? `${window.location.origin}/` : "/";
      await authClient.signIn.social({ provider, callbackURL });
    } catch {
      setErrorMsg("Unable to start social sign-in.");
      setBusy(false);
    }
  }

  return (
    <div style={{ maxWidth: "420px", margin: "2rem auto" }}>
      <div className="panel" style={{ padding: "1.5rem", display: "flex", flexDirection: "column", gap: "1rem" }}>
        <h1 style={{ margin: 0, fontSize: "1.5rem", fontWeight: 700 }}>Sign in to OpsPilot AI</h1>
        <p style={{ margin: 0, color: "var(--text-muted)" }}>
          Access is restricted to authorized on-call accounts in <code>ALLOWED_USERS</code>.
        </p>

        {errorMsg && (
          <div role="alert" className="panel-nested" style={{ borderColor: "var(--state-failed)", color: "var(--state-failed)" }}>
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleEmailSubmit} style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
          {mode === "signup" && (
            <label style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
              <span>Name</span>
              <input
                type="text"
                className="btn"
                style={{ fontWeight: 400 }}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
          )}
          <label style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
            <span>Email</span>
            <input
              type="email"
              required
              className="btn"
              style={{ fontWeight: 400 }}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
            <span>Password</span>
            <input
              type="password"
              required
              className="btn"
              style={{ fontWeight: 400 }}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy
              ? mode === "signup"
                ? "Creating account..."
                : "Signing in..."
              : mode === "signup"
                ? "Create account"
                : "Sign in with email"}
          </button>
        </form>

        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={() => {
            setMode((m) => (m === "signin" ? "signup" : "signin"));
            setErrorMsg(null);
          }}
        >
          {mode === "signin" ? "Need an account? Sign up" : "Already have an account? Sign in"}
        </button>

        <div style={{ display: "flex", gap: "0.5rem" }}>
          <button type="button" className="btn" style={{ flex: 1 }} disabled={busy} onClick={() => handleSocialSignIn("github")}>
            GitHub
          </button>
          <button type="button" className="btn" style={{ flex: 1 }} disabled={busy} onClick={() => handleSocialSignIn("google")}>
            Google
          </button>
        </div>
      </div>
    </div>
  );
}
