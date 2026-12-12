// Applies ../docs/css-audit.json (from important-audit.spec.js): drops the !important flags it proved unneeded.
import { readFileSync, writeFileSync } from "node:fs";
import { dropImportant } from "./cssSource.js";

const audit = JSON.parse(readFileSync(new URL("../../docs/css-audit.json", import.meta.url), "utf8"));
for (const [file, starts] of Object.entries(audit.removable)) {
  const url = new URL(`../src/${file}`, import.meta.url);
  const before = readFileSync(url, "utf8");
  const after = dropImportant(before, starts);
  const count = (t) => (t.match(/!important/g) || []).length;
  if (after !== before) writeFileSync(url, after);
  console.log(`${file}: ${count(before)} -> ${count(after)} !important`);
}
