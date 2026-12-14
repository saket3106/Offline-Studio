// Dead selector audit: a selector that needs a class no code ever writes can never match, in any state or theme.
// Run after `vite build` (it reads ../ui, the built app with every lazy chunk: Mermaid, KaTeX, Shiki, ...):
//   node visual-tests/dead-selectors.mjs            report
//   node visual-tests/dead-selectors.mjs --write    remove dead selectors (a rule whose selectors are all dead goes)
// "Used" = the class appears as a whole word in the built JS/HTML, in src/*.js(x)/json, or in the Python backend
// (which writes some HTML). A class built at run time ("tone-" + x, `rail-${x}`) counts as used through its prefix.
// Classes only inside :not(), :is(), :where() and attribute values are not required, so they never mark a selector dead.
import { readFileSync, readdirSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { parseCss } from "./cssSource.js";

const here = new URL(".", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const SRC = join(here, "..", "src");
const ROOT = join(here, "..", "..");
const BUILT = process.env.BUILT_UI || join(ROOT, "ui");
const write = process.argv.includes("--write");

const files = (dir, test) => (existsSync(dir) ? readdirSync(dir, { withFileTypes: true }) : [])
  .flatMap((e) => (e.isDirectory() ? (e.name === "node_modules" || e.name === "vendor-skip" ? [] : files(join(dir, e.name), test)) : test(e.name) ? [join(dir, e.name)] : []));
const read = (p) => readFileSync(p, "utf8");
if (!existsSync(join(BUILT, "index.html"))) throw new Error(`No built app at ${BUILT}: run vite build first (or set BUILT_UI).`);
const corpus = [
  ...files(BUILT, (n) => /\.(js|html)$/.test(n)),
  ...files(SRC, (n) => /\.(jsx?|json|html)$/.test(n) && !/\.(vitest|test)\.jsx?$/.test(n)),
  ...readdirSync(ROOT).filter((n) => n.endsWith(".py")).map((n) => join(ROOT, n)),
].map(read).join("\n");

const cache = new Map();
function used(cls) {
  if (cache.has(cls)) return cache.get(cls);
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  let ok = new RegExp(`(?<![\\w-])${esc(cls)}(?![\\w-])`).test(corpus);
  // Built at run time: a prefix ending in "-" or "_" followed by an expression.
  for (let k = cls.length - 1; !ok && k > 1; k--) {
    if (cls[k - 1] !== "-" && cls[k - 1] !== "_") continue;
    ok = new RegExp(`(?<![\\w-])${esc(cls.slice(0, k))}(?:\\$\\{|["'\`]\\s*\\+)`).test(corpus);
  }
  cache.set(cls, ok);
  return ok;
}

// Classes a selector needs. Drops :not/:is/:where/:matches/:-webkit-any arguments and attribute selectors.
function required(selector) {
  let s = selector.replace(/\[[^\]]*\]/g, "");
  for (let guard = 0; guard < 20; guard++) {
    const m = /:(not|is|where|matches|-webkit-any)\(/.exec(s);
    if (!m) break;
    let depth = 0, k = m.index + m[0].length - 1;
    for (; k < s.length; k++) { if (s[k] === "(") depth++; else if (s[k] === ")" && --depth === 0) break; }
    s = s.slice(0, m.index) + s.slice(k + 1);
  }
  return [...s.matchAll(/\.((?:\\.|[\w-])+)/g)].map((m) => m[1].replace(/\\(.)/g, "$1")).filter((c) => !/^\d/.test(c));
}
function splitList(prelude) {
  const out = []; let depth = 0, from = 0;
  for (let k = 0; k < prelude.length; k++) {
    const c = prelude[k];
    if (c === "(" || c === "[") depth++; else if (c === ")" || c === "]") depth--;
    else if (c === "," && depth === 0) { out.push(prelude.slice(from, k)); from = k + 1; }
  }
  out.push(prelude.slice(from));
  return out;
}

const report = {};
let totalRules = 0, totalDeadRules = 0, totalImportant = 0, totalSelectors = 0;
for (const path of files(SRC, (n) => n.endsWith(".css")).filter((p) => !p.includes(`${"vendor"}`))) {
  const name = path.slice(SRC.length + 1).replace(/\\/g, "/");
  const text = read(path);
  const eol = text.includes("\r\n") ? "\r\n" : "\n"; // keep the file's own line endings
  const edits = [];
  const dead = new Set();
  let deadRules = 0, important = 0, selectors = 0;
  for (const rule of parseCss(text)) {
    if (rule.nested) continue;
    const parts = splitList(rule.selector);
    const keep = parts.filter((p) => {
      const missing = required(p).filter((c) => !used(c));
      missing.forEach((c) => dead.add(c));
      return !missing.length;
    });
    if (keep.length === parts.length) continue;
    selectors += parts.length - keep.length;
    // Selector text runs from rule.start to the "{" before bodyStart.
    const open = rule.bodyStart - 1;
    if (!keep.length) {
      deadRules++;
      important += rule.declarations.filter((d) => d.important).length;
      edits.push([rule.start, rule.bodyEnd + 1, ""]);
    } else {
      const raw = text.slice(rule.start, open);
      const trailing = /\s*$/.exec(raw)[0];
      edits.push([rule.start, open, keep.map((p) => p.trim()).join("," + eol) + trailing]);
    }
  }
  totalRules += parseCss(text).length; totalDeadRules += deadRules; totalImportant += important; totalSelectors += selectors;
  if (!edits.length) continue;
  report[name] = { deadRules, deadSelectors: selectors, important, classes: [...dead].sort() };
  if (write) {
    let out = text;
    for (const [a, b, rep] of edits.sort((x, y) => y[0] - x[0])) {
      let end = b;
      if (rep === "") while (end < out.length && (out[end] === "\r" || out[end] === "\n") && end - b < 2) end++; // drop the emptied line
      out = out.slice(0, a) + rep + out.slice(end);
    }
    // Media/supports blocks left empty by the removal.
    out = out.replace(/@(media|supports)[^{]*\{\s*\}\s*\r?\n?/g, "");
    writeFileSync(path, out);
  }
}
console.log(JSON.stringify(report, null, 1));
console.log(`\nrules ${totalRules}, dead rules ${totalDeadRules}, dead selectors ${totalSelectors}, !important in dead rules ${totalImportant}${write ? " (removed)" : ""}`);
