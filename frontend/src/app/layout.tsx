import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Atkinson_Hyperlegible, JetBrains_Mono } from "next/font/google";
import Link from "next/link";
import ThemeToggle from "@/components/ThemeToggle";
import "./globals.css";

const atkinson = Atkinson_Hyperlegible({
  subsets: ["latin"],
  weight: ["400", "700"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "OpsPilot AI — Incident Console",
  description: "Incident detection, root-cause investigation, remediation, and verification.",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const cookieStore = await cookies();
  const rawTheme = cookieStore.get("opspilot-theme")?.value;
  const initialTheme = rawTheme === "light" || rawTheme === "dark" ? rawTheme : null;

  return (
    <html
      lang="en"
      className={`${atkinson.variable} ${jetbrainsMono.variable}`}
      data-theme={initialTheme ?? undefined}
    >
      <body>
        <header className="site-header">
          <div style={{ display: "flex", alignItems: "center", gap: "1.25rem" }}>
            <Link href="/" className="site-brand">
              OpsPilot AI
            </Link>
            <nav aria-label="Primary" style={{ display: "flex", gap: "1rem" }}>
              <Link href="/">Incidents</Link>
              <Link href="/demo">Demo Controls</Link>
            </nav>
          </div>
          <ThemeToggle initialTheme={initialTheme} />
        </header>
        <main className="site-main">{children}</main>
      </body>
    </html>
  );
}
