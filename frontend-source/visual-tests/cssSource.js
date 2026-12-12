// Minimal CSS source reader for the override audit: style rules in document order with the at-rules around
// them and each declaration's text position. Not a general parser: plain CSS as written in src/*.css.
export function parseCss(text) {
  const rules = [];
  let i = 0;
  const n = text.length;
  const skipComment = () => {
    const end = text.indexOf("*/", i + 2);
    i = end < 0 ? n : end + 2;
  };
  // Index of the matching close brace for the "{" at `open`, honouring strings, comments and nesting.
  const blockEnd = (open) => {
    let depth = 0;
    for (let k = open; k < n; k++) {
      const c = text[k];
      if (c === "/" && text[k + 1] === "*") {
        const e = text.indexOf("*/", k + 2);
        k = e < 0 ? n : e + 1;
      } else if (c === '"' || c === "'") {
        k = stringEnd(k);
      } else if (c === "{") depth++;
      else if (c === "}" && --depth === 0) return k;
    }
    return n;
  };
  const stringEnd = (k) => {
    const q = text[k];
    for (let m = k + 1; m < n; m++) {
      if (text[m] === "\\") m++;
      else if (text[m] === q) return m;
    }
    return n;
  };
  function walk(start, end, context) {
    i = start;
    while (i < end) {
      const c = text[i];
      if (/\s/.test(c)) { i++; continue; }
      if (c === "/" && text[i + 1] === "*") { skipComment(); continue; }
      // Prelude up to "{" or ";" at depth 0.
      let k = i, paren = 0;
      while (k < end) {
        const ch = text[k];
        if (ch === "/" && text[k + 1] === "*") { const e = text.indexOf("*/", k + 2); k = e < 0 ? end : e + 2; continue; }
        if (ch === '"' || ch === "'") { k = stringEnd(k) + 1; continue; }
        if (ch === "(") paren++;
        else if (ch === ")") paren--;
        else if (paren === 0 && (ch === "{" || ch === ";")) break;
        k++;
      }
      const prelude = text.slice(i, k).replace(/\/\*[\s\S]*?\*\//g, "").trim();
      if (k >= end || text[k] === ";") { i = k + 1; continue; }
      const close = blockEnd(k);
      if (prelude.startsWith("@")) {
        const name = prelude.slice(1).split(/[\s(]/)[0].toLowerCase();
        if (["media", "supports", "layer", "container"].includes(name)) {
          const save = close;
          walk(k + 1, close, [...context, prelude]);
          i = save + 1;
        } else i = close + 1; // @keyframes, @font-face, @property...: not style rules
        continue;
      }
      const body = text.slice(k + 1, close);
      const rule = { selector: prelude, context, start: i, bodyStart: k + 1, bodyEnd: close, nested: body.includes("{"), declarations: [] };
      if (!rule.nested) readDeclarations(rule, k + 1, close);
      rules.push(rule);
      i = close + 1;
    }
  }
  function readDeclarations(rule, start, end) {
    let k = start, from = start, paren = 0;
    const flush = (to) => {
      const raw = text.slice(from, to);
      const clean = raw.replace(/\/\*[\s\S]*?\*\//g, "");
      const colon = clean.indexOf(":");
      if (colon > 0) {
        const property = clean.slice(0, colon).trim().toLowerCase();
        const value = clean.slice(colon + 1).trim();
        const important = /!\s*important\s*$/i.test(value);
        if (property) rule.declarations.push({ property, value, important, start: from, end: to });
      }
    };
    while (k < end) {
      const ch = text[k];
      if (ch === "/" && text[k + 1] === "*") { const e = text.indexOf("*/", k + 2); k = e < 0 ? end : e + 2; continue; }
      if (ch === '"' || ch === "'") { k = stringEnd(k) + 1; continue; }
      if (ch === "(") paren++;
      else if (ch === ")") paren--;
      else if (ch === ";" && paren === 0) { flush(k); from = k + 1; }
      k++;
    }
    flush(end);
  }
  walk(0, n, []);
  return rules;
}

/** Text with " !important" removed from the given declarations (by start offset), positions kept stable. */
export function dropImportant(text, starts) {
  const wanted = new Set(starts);
  const edits = [];
  for (const rule of parseCss(text)) {
    for (const d of rule.declarations) {
      if (!d.important || !wanted.has(d.start)) continue;
      const slice = text.slice(d.start, d.end);
      const m = /\s*!\s*important(\s*)$/i.exec(slice);
      if (m) edits.push([d.start + m.index, d.end - m[1].length]);
    }
  }
  edits.sort((a, b) => b[0] - a[0]);
  let out = text;
  for (const [a, b] of edits) out = out.slice(0, a) + out.slice(b);
  return out;
}
