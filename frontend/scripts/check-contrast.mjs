import fs from "node:fs";
import path from "node:path";

const cssPath = path.resolve(process.cwd(), "src/app/globals.css");
const css = fs.readFileSync(cssPath, "utf8");

function extractVars(block) {
  const vars = {};
  const re = /(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})/g;
  let m;
  while ((m = re.exec(block)) !== null) {
    vars[m[1]] = m[2].toUpperCase();
  }
  return vars;
}

const rootMatch = css.match(/:root\s*\{([\s\S]*?)\}/);
const darkMatch = css.match(/:root\[data-theme="dark"\]\s*\{([\s\S]*?)\}/);

if (!rootMatch || !darkMatch) {
  console.error("Could not parse :root or :root[data-theme='dark'] in globals.css");
  process.exit(1);
}

const themes = {
  light: extractVars(rootMatch[1]),
  dark: extractVars(darkMatch[1]),
};

function hexToRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function relLuminance(hex) {
  const [r, g, b] = hexToRgb(hex).map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(fg, bg) {
  const l1 = relLuminance(fg);
  const l2 = relLuminance(bg);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

const checks = [
  ["text-primary on bg-surface", "--text-primary", "--bg-surface", 4.5],
  ["text-primary on bg-canvas", "--text-primary", "--bg-canvas", 4.5],
  ["text-muted on bg-surface", "--text-muted", "--bg-surface", 4.5],
  ["text-muted on bg-canvas", "--text-muted", "--bg-canvas", 4.5],
  ["state-resolved on bg-subtle", "--state-resolved", "--bg-subtle", 4.5],
  ["state-failed on bg-subtle", "--state-failed", "--bg-subtle", 4.5],
  ["state-active on bg-subtle", "--state-active", "--bg-subtle", 4.5],
  ["state-warning on bg-subtle", "--state-warning", "--bg-subtle", 4.5],
  ["diff-add-fg on diff-add-bg", "--diff-add-fg", "--diff-add-bg", 4.5],
  ["diff-rem-fg on diff-rem-bg", "--diff-rem-fg", "--diff-rem-bg", 4.5],
  ["focus-ring (state-active) on bg-surface", "--state-active", "--bg-surface", 3.0],
  ["focus-ring (state-active) on bg-canvas", "--state-active", "--bg-canvas", 3.0],
  ["btn-primary (btn-primary-fg) on state-active", "--btn-primary-fg", "--state-active", 4.5],
];

let failed = 0;
for (const [themeName, vars] of Object.entries(themes)) {
  console.log(`\n=== ${themeName.toUpperCase()} THEME ===`);
  for (const [label, fgKey, bgKey, minRatio] of checks) {
    const fg = fgKey.startsWith("#") ? fgKey : vars[fgKey];
    const bg = bgKey.startsWith("#") ? bgKey : vars[bgKey];
    const ratio = contrast(fg, bg);
    const ok = ratio >= minRatio;
    if (!ok) failed += 1;
    const tier = ratio >= 7.0 ? "AAA" : ratio >= 4.5 ? "AA" : ratio >= 3.0 ? "AA-Large/UI" : "FAIL";
    console.log(
      `${ok ? "PASS" : "FAIL"} | ${label}: ${fg} on ${bg} = ${ratio.toFixed(2)}:1 (min ${minRatio}:1, ${tier})`,
    );
  }
}

if (failed > 0) {
  console.error(`\n${failed} contrast check(s) failed.`);
  process.exit(1);
}
console.log("\nAll contrast checks passed.");
