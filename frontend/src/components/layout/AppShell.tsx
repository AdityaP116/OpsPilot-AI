"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, AlertTriangle, FlaskConical, Menu, X } from "lucide-react";
import { useState } from "react";
import ThemeToggle from "@/components/ThemeToggle";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: Activity },
  { href: "/incidents", label: "Incidents", icon: AlertTriangle },
  { href: "/demo", label: "Demo Center", icon: FlaskConical },
];

export default function AppShell({
  initialTheme,
  children,
}: {
  initialTheme: "light" | "dark" | null;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  if (pathname === "/sign-in") {
    return <main className="mx-auto max-w-6xl p-6">{children}</main>;
  }

  return (
    <div className="flex min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Desktop Sidebar */}
      <aside className="hidden w-56 shrink-0 flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] md:flex">
        <div className="flex h-14 items-center border-b border-[var(--border-subtle)] px-4">
          <Link href="/" className="flex items-center gap-2.5 text-base font-bold tracking-tight text-[var(--text-primary)] no-underline">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/logo.jpg" alt="OpsPilot AI logo" width={28} height={28} className="rounded" />
            <span>OpsPilot AI</span>
          </Link>
        </div>
        <nav aria-label="Sidebar" className="flex flex-1 flex-col gap-1 p-3">
          {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                className={cn(
                  "flex items-center gap-2.5 rounded px-3 py-2 text-sm font-medium no-underline transition-colors",
                  active
                    ? "bg-[var(--bg-subtle)] text-[var(--text-primary)] font-bold"
                    : "text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]",
                )}
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 md:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="btn md:hidden"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label="Toggle navigation menu"
              aria-expanded={mobileOpen}
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
            <Link href="/" className="flex items-center gap-2 text-sm font-bold text-[var(--text-primary)] no-underline md:hidden">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src="/logo.jpg" alt="OpsPilot AI logo" width={24} height={24} className="rounded" />
              <span>OpsPilot AI</span>
            </Link>
          </div>
          <ThemeToggle initialTheme={initialTheme} />
        </header>

        {mobileOpen && (
          <nav
            aria-label="Mobile navigation"
            className="flex flex-col gap-1 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 md:hidden"
          >
            {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
              const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
              return (
                <Link
                  key={href}
                  href={href}
                  onClick={() => setMobileOpen(false)}
                  className={cn(
                    "flex items-center gap-2.5 rounded px-3 py-2 text-sm font-medium no-underline",
                    active
                      ? "bg-[var(--bg-subtle)] text-[var(--text-primary)] font-bold"
                      : "text-[var(--text-muted)]",
                  )}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  <span>{label}</span>
                </Link>
              );
            })}
          </nav>
        )}

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
