// Override merge: folds a later rule into the nearest earlier rule with the same selector and at-rule context,
// so an override layer's value lands in the base rule it overrides (run from frontend-source):
//   node visual-tests/merge-overrides.mjs            report
//   node visual-tests/merge-overrides.mjs --write    rewrite src/*.css
// Cascade-neutral by construction: both rules match the same elements with the same specificity, so moving a
// declaration from the later rule to the end of the earlier one only changes its order against the rules in
// between; it moves only when none of those sets a property of the same family (margin-left vs margin, top vs inset,
// font-size vs font, ...) and no declaration of that family stays behind it in the later rule. Rules with nested
// blocks, and the rules an @import brings in, count as setting everything. A later rule left empty goes.
// After a merge, a declaration in the grown rule is dropped when a later one in the same rule has the same property,
// is at least as important and is valid in this engine (CSS.supports), so the earlier one can never apply.
// The cascade order is the order the dev server inserts the stylesheets (the order of the built index.css).
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { createServer } from "vite";
import { chromium } from "@playwright/test";
import { parseCss } from "./cssSource.js";

const here = new URL(".", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const ROOT = join(here, "..");
const SRC = join(ROOT, "src");
const write = process.argv.includes("--write");

// Shorthand families: two properties interact in the cascade only if their families meet.
const SPECIAL = {
  inset: ["inset"], top: ["inset"], right: ["inset"], bottom: ["inset"], left: ["inset"],
  width: ["size"], height: ["size"], "min-width": ["size"], "max-width": ["size"], "min-height": ["size"], "max-height": ["size"],
  "inline-size": ["size"], "block-size": ["size"], "min-inline-size": ["size"], "max-inline-size": ["size"],
  "min-block-size": ["size"], "max-block-size": ["size"], "aspect-ratio": ["size"],
  gap: ["gap"], "row-gap": ["gap", "row"], "column-gap": ["gap", "column"], "grid-gap": ["gap", "grid"],
  "grid-row-gap": ["gap", "grid"], "grid-column-gap": ["gap", "grid"],
  "line-height": ["line", "font"], "white-space": ["white", "text"], "word-wrap": ["word", "overflow"],
  place: ["align"], columns: ["column"], "color-scheme": ["color"],
};
function family(prop) {
  if (prop.startsWith("--")) return [prop];
  const p = prop.replace(/^-(webkit|moz|ms|o)-/, "");
  if (p === "all") return ["*"];
  if (SPECIAL[p]) return SPECIAL[p];
  const head = p.split("-")[0];
  if (head === "inset") return ["inset"];
  if (head === "place" || head === "align" || head === "justify") return ["align"];
  if (head === "columns") return ["column"];
  if (head === "min" || head === "max") return ["size"];
  return [head];
}
const meets = (a, b) => a.includes("*") || b.includes("*") || a.some((x) => b.includes(x));
const norm = (sel) => sel.replace(/\s+/g, " ").replace(/\s*([>+~,])\s*/g, "$1").trim();
const bare = (value) => value.replace(/\s*!\s*important\s*$/i, "").trim();

async function cascadeOrder() {
  const server = await createServer({ root: ROOT, configFile: join(ROOT, "vite.config.js"), logLevel: "error", server: { port: 5181, strictPort: false, host: "127.0.0.1" } });
  await server.listen();
  const browser = await chromium.launch({ channel: "msedge", headless: true });
  try {
    const page = await browser.newPage();
    await page.goto(`${server.resolvedUrls.local[0]}?mock`);
    await page.locator(".composer-shell").waitFor({ timeout: 60000 });
    const ids = await page.evaluate(() => [...document.querySelectorAll("style[data-vite-dev-id]")].map((n) => n.getAttribute("data-vite-dev-id")));
    const order = ids.map((id) => id.replace(/\\/g, "/")).filter((id) => /\/src\/[^/]+\.css$/.test(id)).map((id) => id.split("/src/").pop());
    return { order, page, close: async () => { await browser.close(); await server.close(); } };
  } catch (e) { await browser.close(); await server.close(); throw e; }
}

const { order, page, close } = await cascadeOrder();
const texts = Object.fromEntries(order.map((f) => [f, readFileSync(join(SRC, f), "utf8")]));
const eolOf = (f) => (texts[f].includes("\r\n") ? "\r\n" : "\n");
const count = (re) => order.reduce((a, f) => a + (texts[f].match(re) || []).length, 0);
const before = { important: count(/!important/g), rules: order.reduce((a, f) => a + parseCss(texts[f]).length, 0), bytes: order.reduce((a, f) => a + texts[f].length, 0) };

// Engine validity of every declaration value, for the dead-declaration cleanup.
const pairs = [...new Set(order.flatMap((f) => parseCss(texts[f]).flatMap((r) => r.declarations.map((d) => JSON.stringify([d.property, bare(d.value)])))))];
const valid = new Map(Object.entries(await page.evaluate((list) => Object.fromEntries(list.map((k) => { const [p, v] = JSON.parse(k); return [k, CSS.supports(p, v)]; })), pairs)));
await close();
const isValid = (d) => valid.get(JSON.stringify([d.property, bare(d.value)])) === true;

// Text range of a declaration including its ";" and the spaces after it; whole line when it stands alone.
function declRange(text, d) {
  let a = d.start + /^\s*/.exec(text.slice(d.start, d.end))[0].length;
  let b = text[d.end] === ";" ? d.end + 1 : d.end;
  while (text[b] === " " || text[b] === "\t") b++;
  const lineStart = text.lastIndexOf("\n", a - 1) + 1;
  if (/^[ \t]*$/.test(text.slice(lineStart, a)) && (text[b] === "\r" || text[b] === "\n")) { a = lineStart; b += text[b] === "\r" ? 2 : 1; }
  return [a, b];
}
function ruleRange(text, rule) {
  let a = rule.start, b = rule.bodyEnd + 1;
  const lineStart = text.lastIndexOf("\n", a - 1) + 1;
  while (text[b] === " " || text[b] === "\t") b++;
  if (/^[ \t]*$/.test(text.slice(lineStart, a)) && (text[b] === "\r" || text[b] === "\n" || b >= text.length)) { a = lineStart; b += text[b] === "\r" ? 2 : text[b] === "\n" ? 1 : 0; }
  return [a, b];
}
function appendTo(text, rule, decls, eol) {
  const body = text.slice(rule.bodyStart, rule.bodyEnd);
  const trailing = /\s*$/.exec(body)[0];
  let core = body.slice(0, body.length - trailing.length);
  if (core.trim() && !core.trim().endsWith(";")) core += ";";
  if (body.includes("\n")) {
    const indent = /\n([ \t]*)\S[^\n]*$/.exec(core)?.[1] ?? "  ";
    core += decls.map((d) => eol + indent + d + ";").join("");
  } else core += decls.map((d) => " " + d + ";").join("");
  return text.slice(0, rule.bodyStart) + core + trailing + text.slice(rule.bodyEnd);
}
// In-memory model: every style rule in cascade order with its declarations; text is rewritten once at the end.
// A file with @import (styles.css pulls in Tailwind) gets a barrier first: the imported rules sit there.
const barrier = (file) => (/@import\b/.test(texts[file]) ? [{ file, rule: null, key: "@import", nested: true, decls: [], changed: false }] : []);
const model = order.flatMap((file) => [...barrier(file), ...parseCss(texts[file]).map((rule) => ({
  file, rule, key: norm(rule.selector) + "\u0000" + rule.context.map(norm).join("\u0000"), nested: rule.nested,
  decls: rule.declarations.map((d) => ({ ...d, text: texts[file].slice(d.start, d.end).replace(/\/\*[\s\S]*?\*\//g, "").trim(), fam: family(d.property), orig: d })),
  changed: false,
}))]);
const famsOf = (r) => (r.nested ? [["*"]] : r.decls.map((d) => d.fam));
// In one rule: drop a declaration a later same-property one always beats.
const droppedList = [];
function dropShadowed(r) {
  const keep = r.decls.filter((d, i) => !r.decls.slice(i + 1).some((l) => l.property === d.property && (l.important || !d.important) && isValid(l)));
  const dropped = r.decls.length - keep.length;
  for (const d of r.decls) if (!keep.includes(d)) droppedList.push(`${r.file} ${norm(r.rule.selector).slice(0, 60)} { ${d.text} } < ${r.decls.filter((l) => l.property === d.property).at(-1).text}`);
  r.decls = keep;
  return dropped;
}

let merges = 0, moved = 0, removedRules = 0, shadowed = 0, passes = 0;
const byFile = {};
for (let changed = true; changed && passes < 20; passes++) {
  changed = false;
  for (let j = 0; j < model.length; j++) {
    const late = model[j];
    if (late.nested || !late.decls.length) continue;
    let i = j - 1;
    while (i >= 0 && (model[i].key !== late.key || (!model[i].decls.length && !model[i].nested))) i--;
    if (i < 0 || model[i].nested) continue;
    const early = model[i];
    const between = [];
    for (let k = i + 1; k < j; k++) for (const f of famsOf(model[k])) between.push(f);
    const stuck = [], take = [];
    for (const d of late.decls) {
      if (stuck.some((s) => meets(s, d.fam)) || between.some((s) => meets(s, d.fam))) stuck.push(d.fam);
      else take.push(d);
    }
    if (!take.length) continue;
    late.decls = late.decls.filter((d) => !take.includes(d));
    if (!late.decls.length) removedRules++;
    early.decls.push(...take);
    shadowed += dropShadowed(early);
    early.changed = late.changed = true;
    merges++; moved += take.length; changed = true;
    const k = `${late.file} -> ${early.file}`; byFile[k] = (byFile[k] || 0) + take.length;
  }
}

// Rewrite: per file, changed rules from the last to the first so earlier offsets stay valid.
for (const file of order) {
  let text = texts[file];
  const eol = eolOf(file);
  for (const r of model.filter((m) => m.file === file && m.changed).reverse()) {
    if (!r.decls.length) { const [a, b] = ruleRange(text, r.rule); text = text.slice(0, a) + text.slice(b); continue; }
    const own = (d) => d.orig && r.rule.declarations.includes(d.orig);
    const kept = new Set(r.decls.filter(own).map((d) => d.orig));
    for (const d of [...r.rule.declarations].reverse()) if (!kept.has(d)) { const [a, b] = declRange(text, d); text = text.slice(0, a) + text.slice(b); }
    const added = r.decls.filter((d) => !own(d));
    if (added.length) text = appendTo(text, parseCss(text).find((x) => x.start === r.rule.start), added.map((d) => d.text), eol);
  }
  texts[file] = text.replace(/@(media|supports)[^{]*\{\s*\}[ \t]*\r?\n?/g, "");
}
const after = { important: count(/!important/g), rules: order.reduce((a, f) => a + parseCss(texts[f]).length, 0), bytes: order.reduce((a, f) => a + texts[f].length, 0) };
console.log(JSON.stringify({ droppedList, order, passes, merges, movedDeclarations: moved, removedRules, droppedShadowed: shadowed, before, after, byFile }, null, 1));
if (write) for (const f of order) if (texts[f] !== readFileSync(join(SRC, f), "utf8")) writeFileSync(join(SRC, f), texts[f]);
