// A4: every literal bridge call in the frontend ("call(bridge, 'name', ...)" and "desktopCall(bridge, 'name', ...)")
// must fit its method contract: known name, argument count inside required..params. Run: node scripts/contract-calls.mjs
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { METHODS } from "../src/contracts.generated.js";

const dir = new URL("../src/", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const files = readdirSync(dir).filter(f => /\.(jsx|js)$/.test(f) && !/test|contracts\.generated/.test(f));
const problems = [];
let count = 0;
for (const f of files) {
  const src = readFileSync(join(dir, f), "utf8");
  const re = /(?<![.\w])(?:call|desktopCall)\(\s*[A-Za-z_.?]+\s*,\s*["']([A-Za-z0-9_]+)["']/g;
  let m;
  while ((m = re.exec(src))) {
    // Walk to the matching close paren, counting top-level commas.
    let depth = 1, i = src.indexOf("(", m.index) + 1, commas = 0, quote = null, empty = true;
    for (; i < src.length && depth; i++) {
      const c = src[i];
      if (quote) { if (c === "\\") i++; else if (c === quote) quote = null; continue; }
      if (c === '"' || c === "'" || c === "`") { quote = c; continue; }
      if ("([{".includes(c)) depth++;
      else if (")]}".includes(c)) depth--;
      else if (c === "," && depth === 1) commas++;
    }
    const args = commas - 1; // minus bridge and name
    const spec = METHODS[m[1]];
    const line = src.slice(0, m.index).split("\n").length;
    count++;
    if (!spec) { problems.push(`${f}:${line} ${m[1]}: not in the bridge contract`); continue; }
    if (args < spec.required || args > spec.params.length) problems.push(`${f}:${line} ${m[1]}: ${args} arguments, contract ${spec.required}..${spec.params.length}`);
    void empty;
  }
}
console.log(problems.length ? problems.join("\n") : `PASS: ${count} bridge calls fit their contracts`);
process.exit(problems.length ? 1 : 0);
