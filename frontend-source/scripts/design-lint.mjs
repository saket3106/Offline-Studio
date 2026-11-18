// POLISH Step 3 sweep: flags values outside the design scales and copy rules.
//   node scripts/design-lint.mjs [--json]   exits 1 when a rule has violations
// Radius 6/8/12/14/20/999 (plus 0, 50% and 1-4 px hairline/inline radii), control heights 28/32/36/44 on
// buttons/inputs/selects (taller cards and textareas are not controls), font weights 400/500/600, "…" as one character, no "!" in user-facing strings.
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";

const SRC = path.resolve(import.meta.dirname, "../src");
const files = readdirSync(SRC).filter((f) => /\.(css|jsx|js)$/.test(f) && !/\.(test|vitest)\.|generated|mockAdapter|qa/.test(f));
const RADIUS = new Set([0, 1, 2, 3, 4, 6, 8, 12, 14, 20, 28, 999]); // 28: the E1 composer (marathon 2026-11-18)
const HEIGHT = new Set([28, 32, 36, 44]);
const out = { radius: [], height: [], weight: [], ellipsis: [], exclamation: [] };
const at = (file, src, idx) => `${file}:${src.slice(0, idx).split("\n").length}`;

for (const file of files) {
  const src = readFileSync(path.join(SRC, file), "utf8");
  const css = file.endsWith(".css");
  for (const m of src.matchAll(/border-radius\s*:\s*([^;}"']+)/g)) {
    for (const v of m[1].matchAll(/(\d+(?:\.\d+)?)px/g)) if (!RADIUS.has(Number(v[1]))) out.radius.push(`${at(file, src, m.index)} ${m[1].trim()}`);
  }
  if (css) {
    // Control heights: rules whose selector names a button, input, select or control class.
    for (const m of src.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
      if (!/button|input|select|\.btn|control|chip|segmented/.test(m[1]) || /@keyframes|::|scrollbar/.test(m[1])) continue;
      for (const h of m[2].matchAll(/(?:^|;|\s)(?:min-)?height\s*:\s*(\d+)px/g)) if (!HEIGHT.has(Number(h[1])) && Number(h[1]) > 20 && Number(h[1]) <= 48) out.height.push(`${at(file, src, m.index + m[1].length + h.index)} ${m[1].trim().slice(0, 60)} height ${h[1]}px`);
    }
  }
  // @font-face declares the variable font's range (100 900); that is not a weight in use.
  for (const m of src.replace(/@font-face\s*\{[^}]*\}/g, (b) => " ".repeat(b.length)).matchAll(/font-?[wW]eight\s*:\s*["']?(\d{3})/g)) if (!["400", "500", "600"].includes(m[1])) out.weight.push(`${at(file, src, m.index)} ${m[1]}`);
  if (!css) {
    // User-facing strings: JSX text and string literals that read as copy (start with a capital, contain a space).
    for (const m of src.matchAll(/(["'`>])([A-Z][^"'`<>{}\n]{3,}?)(?=["'`<])/g)) {
      const s = m[2];
      if (/\.\.\.(?!\w)/.test(s) && !/\.\.\.[a-z]/.test(s)) out.ellipsis.push(`${at(file, src, m.index)} ${s.slice(0, 60)}`);
      if (/ /.test(s) && /[a-z]!(\s|$)/.test(s) && !/!==?|!\w/.test(s)) out.exclamation.push(`${at(file, src, m.index)} ${s.slice(0, 60)}`);
    }
  }
}
const total = Object.values(out).reduce((a, v) => a + v.length, 0);
if (process.argv.includes("--json")) console.log(JSON.stringify(out, null, 1));
else for (const [k, v] of Object.entries(out)) { console.log(`${k}: ${v.length}`); for (const line of v.slice(0, 40)) console.log("  " + line); }
console.log(total ? `FAIL: ${total} design-scale or copy violation(s)` : "PASS: radius, control height, font weight and copy rules hold");
process.exit(total ? 1 : 0);
