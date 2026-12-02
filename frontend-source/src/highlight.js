// Code highlighting with Shiki (bundled, MIT): the JavaScript regex engine (no WASM), GitHub light and dark themes as
// CSS variables so a theme switch needs no re-highlight, and each grammar loaded the first time its language appears.
// Results are cached by language and text, so a finished block is highlighted once, not on every streamed token.
// The highlighter itself loads on first use too, so it stays out of the start-up bundle.

const LANGS = {
  python: () => import("shiki/langs/python.mjs"), javascript: () => import("shiki/langs/javascript.mjs"),
  typescript: () => import("shiki/langs/typescript.mjs"), jsx: () => import("shiki/langs/jsx.mjs"), tsx: () => import("shiki/langs/tsx.mjs"),
  json: () => import("shiki/langs/json.mjs"), jsonc: () => import("shiki/langs/jsonc.mjs"), bash: () => import("shiki/langs/bash.mjs"),
  powershell: () => import("shiki/langs/powershell.mjs"), bat: () => import("shiki/langs/bat.mjs"), html: () => import("shiki/langs/html.mjs"),
  css: () => import("shiki/langs/css.mjs"), scss: () => import("shiki/langs/scss.mjs"), sql: () => import("shiki/langs/sql.mjs"),
  yaml: () => import("shiki/langs/yaml.mjs"), toml: () => import("shiki/langs/toml.mjs"), ini: () => import("shiki/langs/ini.mjs"),
  xml: () => import("shiki/langs/xml.mjs"), markdown: () => import("shiki/langs/markdown.mjs"), diff: () => import("shiki/langs/diff.mjs"),
  c: () => import("shiki/langs/c.mjs"), cpp: () => import("shiki/langs/cpp.mjs"), csharp: () => import("shiki/langs/csharp.mjs"),
  java: () => import("shiki/langs/java.mjs"), kotlin: () => import("shiki/langs/kotlin.mjs"), swift: () => import("shiki/langs/swift.mjs"),
  go: () => import("shiki/langs/go.mjs"), rust: () => import("shiki/langs/rust.mjs"), php: () => import("shiki/langs/php.mjs"),
  ruby: () => import("shiki/langs/ruby.mjs"), lua: () => import("shiki/langs/lua.mjs"), r: () => import("shiki/langs/r.mjs"),
  dart: () => import("shiki/langs/dart.mjs"), docker: () => import("shiki/langs/docker.mjs"), latex: () => import("shiki/langs/latex.mjs"),
  regex: () => import("shiki/langs/regex.mjs"), graphql: () => import("shiki/langs/graphql.mjs"), vue: () => import("shiki/langs/vue.mjs"),
};
const ALIASES = { py: "python", python3: "python", js: "javascript", mjs: "javascript", cjs: "javascript", node: "javascript", ts: "typescript",
  sh: "bash", shell: "bash", zsh: "bash", console: "bash", shellscript: "bash", ps: "powershell", ps1: "powershell", pwsh: "powershell",
  cmd: "bat", batch: "bat", htm: "html", yml: "yaml", md: "markdown", "c++": "cpp", hpp: "cpp", cc: "cpp", h: "c", cs: "csharp", "c#": "csharp",
  kt: "kotlin", golang: "go", rs: "rust", rb: "ruby", dockerfile: "docker", tex: "latex", svg: "xml", json5: "jsonc" };

export function shikiLanguage(lang = "") {
  const key = String(lang || "").trim().toLowerCase();
  const name = ALIASES[key] || key;
  return LANGS[name] ? name : "";
}

let core = null;
const ready = new Set();
const getCore = () => core || (core = Promise.all([import("shiki/core"), import("shiki/engine/javascript")])
  .then(([{ createHighlighterCore }, { createJavaScriptRegexEngine }]) => createHighlighterCore({
    themes: [import("shiki/themes/github-dark-default.mjs"), import("shiki/themes/github-light-default.mjs")],
    langs: [],
    engine: createJavaScriptRegexEngine({ forgiving: true }),
  })));

const cache = new Map();
const CACHE_MAX = 400;
const keyOf = (lang, code) => lang + "\u0000" + code;
export const cachedTokens = (lang, code) => cache.get(keyOf(shikiLanguage(lang), code)) || null;

// Lines of {content, style} tokens; style holds --shiki-light / --shiki-dark colours. Null for unknown languages.
export async function highlightTokens(lang, code) {
  const name = shikiLanguage(lang);
  if (!name || !code || code.length > 200000) return null;
  const key = keyOf(name, code);
  if (cache.has(key)) return cache.get(key);
  const hl = await getCore();
  if (!ready.has(name)) { await hl.loadLanguage(LANGS[name]()); ready.add(name); }
  const { tokens } = hl.codeToTokens(code, { lang: name, themes: { dark: "github-dark-default", light: "github-light-default" }, defaultColor: false });
  const lines = tokens.map((line) => line.map((t) => ({ content: t.content, style: t.htmlStyle || {}, fontStyle: t.fontStyle || 0 })));
  if (cache.size >= CACHE_MAX) cache.delete(cache.keys().next().value);
  cache.set(key, lines);
  return lines;
}
