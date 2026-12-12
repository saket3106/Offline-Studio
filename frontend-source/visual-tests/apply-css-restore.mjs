// Puts back the `!important` flags listed in ../docs/css-restore.json (from restore-scan.spec.js).
import { readFileSync, writeFileSync } from "node:fs";
import { parseCss } from "./cssSource.js";

const list = JSON.parse(readFileSync(new URL(process.argv[2] || "../../docs/css-restore.json", import.meta.url), "utf8"));
const byFile = Map.groupBy(list, (f) => f.file);
for (const [file, flags] of byFile) {
  const url = new URL(`../src/${file}`, import.meta.url);
  let text = readFileSync(url, "utf8");
  const rules = parseCss(text);
  const ends = flags.flatMap((f) => {
    const d = rules[f.ordinal].declarations[f.index];
    if (d.property !== f.property) throw new Error(`${file} rule ${f.ordinal}: unexpected ${d.property}`);
    return d.important ? [] : [d.start + text.slice(d.start, d.end).trimEnd().length]; // already restored
  }).sort((a, b) => b - a);
  for (const end of ends) text = text.slice(0, end) + " !important" + text.slice(end);
  writeFileSync(url, text);
  console.log(`${file}: restored ${ends.length}`);
}
