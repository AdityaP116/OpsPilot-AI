"use client";

import { useState } from "react";

export default function ThemeToggle({ initialTheme }: { initialTheme: "light" | "dark" | null }) {
  const [theme, setTheme] = useState<"light" | "dark" | null>(initialTheme);

  function toggle() {
    const next: "light" | "dark" = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    document.cookie = `opspilot-theme=${next}; path=/; max-age=31536000; SameSite=Lax`;
  }

  return (
    <button type="button" className="btn" onClick={toggle} aria-label="Toggle color theme">
      {theme === "dark" ? "Light theme" : "Dark theme"}
    </button>
  );
}
