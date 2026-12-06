import type { Metadata } from "next";
import { cookies } from "next/headers";
import AppShell from "@/components/layout/AppShell";
import QueryProvider from "@/components/QueryProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: "OpsPilot AI — Incident Console",
  description: "Incident detection, root-cause investigation, remediation, and verification.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const cookieStore = await cookies();
  const rawTheme = cookieStore.get("opspilot-theme")?.value;
  const initialTheme = rawTheme === "light" || rawTheme === "dark" ? rawTheme : null;

  return (
    <html lang="en" data-theme={initialTheme ?? undefined}>
      <body>
        <QueryProvider>
          <AppShell initialTheme={initialTheme}>{children}</AppShell>
        </QueryProvider>
      </body>
    </html>
  );
}
