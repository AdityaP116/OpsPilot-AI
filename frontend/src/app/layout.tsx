import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "OpsPilot AI — Autonomous On-Call Engineer",
  description: "Incident detection, root-cause investigation, remediation, and verification.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header style={{ borderBottom: "1px solid #1f2937", padding: "1rem 2rem", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <Link href="/" style={{ fontSize: "1.25rem", fontWeight: 700, color: "#f9fafb" }}>
            OpsPilot AI
          </Link>
          <span style={{ fontSize: "0.875rem", color: "#9ca3af" }}>
            WATCH → ROOT-CAUSE → FIX → PROVE IT WORKED
          </span>
        </header>
        <main style={{ maxWidth: "1100px", margin: "0 auto", padding: "2rem" }}>{children}</main>
      </body>
    </html>
  );
}
