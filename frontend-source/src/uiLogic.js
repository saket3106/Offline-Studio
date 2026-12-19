// Presentation-only policies: no filesystem access and no inferred model capabilities.
export function formatModelName(value = "") {
  const raw = String(value)
    .split(/[\\/]/)
    .pop()
    .replace(/\.gguf$/i, "");
  const quant =
    raw
      .match(
        /(?:^|[-_. ])(IQ\d[\w_]*|Q\d(?:_[A-Z0-9]+)*|F16|BF16|MXFP4)(?=$|[-. ])/i,
      )?.[1]
      ?.toUpperCase() || "";
  let name = raw
    .replace(/^(?:openai|qwen|google)[/_](?=[a-z])/i, "")
    .replace(/[-_]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  name = name
    .replace(/gpt\s*oss\s*(\d+)b?/i, (_, n) => `GPT-OSS ${n}B`)
    .replace(/qwen\s*(\d(?:\.\d+)?)/i, "Qwen$1")
    .replace(/\b(\d+)b\b/gi, "$1B");
  if (quant)
    name = name
      .replace(new RegExp(quant.replaceAll("_", "[ _-]"), "i"), "")
      .trim();
  return { name: name || "No model selected", quantization: quant };
}
// Plain words for a file's compression code: people choose by quality and size, not by "Q4_K_M".
export function qualityLabel(code = "") {
  const q = String(code).toUpperCase();
  const bits = Number(q.match(/^I?Q(\d)/)?.[1]) || (q === "MXFP4" ? 4 : /^B?F16$/.test(q) ? 16 : 0);
  return !bits ? "" : bits <= 3 ? "Smaller, less exact" : bits === 4 ? "Balanced" : bits <= 6 ? "High quality" : "Full quality";
}
export function modelBlurb(m={}){const t=(String(m.name||'')+' '+String(m.architecture||'')).toLowerCase();
 if(/vl\b|vision|llava|mmproj/.test(t))return 'Reads images and scanned pages';
 if(/gpt[-_ ]?oss/.test(t))return 'Reasoning with adjustable thinking effort';
 if(/qwen/.test(t))return 'Everyday chat, writing and reasoning';
 if(/llama|mistral|gemma|phi/.test(t))return 'General chat and writing';
 return 'Local chat model';}
export const friendlyState = (value) =>
  ({
    present: "Installed",
    missing: "File missing",
    loaded: "Loaded",
    unloaded: "Not loaded",
    unsupported: "Compatibility not established",
  })[value] || value;
export function virtualRows({
  count,
  width,
  height,
  scrollTop,
  minWidth = 220,
  gap = 16,
  rowHeight = 248,
  overscan = 2,
}) {
  const columns = Math.max(
    1,
    Math.floor((Math.max(width, 1) + gap) / (minWidth + gap)),
  );
  const rows = Math.ceil(count / columns);
  const totalHeight = rows * rowHeight;
  // Filters, grouping, and chat deletion can shrink the list before the DOM
  // scroll position has been clamped by the browser. Never render an empty
  // window for a non-empty list just because the old offset is now too large.
  const visibleHeight = Math.max(0, height);
  const offset = Math.min(
    Math.max(0, Number(scrollTop) || 0),
    Math.max(0, totalHeight - visibleHeight),
  );
  const first = Math.max(0, Math.floor(offset / rowHeight) - overscan);
  const last = Math.min(
    rows,
    Math.ceil((offset + visibleHeight) / rowHeight) + overscan,
  );
  return {
    columns,
    start: first * columns,
    end: Math.min(count, last * columns),
    top: first * rowHeight,
    height: totalHeight,
    rowHeight,
  };
}

// Empty drafts are retained in SQLite for recovery, but a long run of them is
// noise in the navigation rail. Collapse only unpinned chats whose exact
// visible title is "New chat"; the current draft remains addressable and no
// record is deleted or mutated.
export function collapseDraftChats(chats = [], currentId = "") {
  if (!Array.isArray(chats)) return [];
  // POLISH 1.3: a chat with no messages (backend flag "empty") never shows in Recents, the current one included;
  // it appears once its first message is sent. Pinned chats always show.
  chats = chats.filter(chat => chat && (chat.pinned || !chat.empty));
  const drafts = chats.filter(
    chat =>
      chat &&
      !chat.pinned &&
      String(chat.title || "New chat").trim() === "New chat",
  );
  const hidden = drafts.filter(chat => chat.id !== currentId);
  if (hidden.length < 2) return chats;
  const hiddenIds = new Set(hidden.map(chat => chat.id));
  const firstHidden = chats.findIndex(chat => hiddenIds.has(chat.id));
  const group = {
    id: "__offline-studio-draft-group__",
    title: "New chat drafts",
    updated: Math.max(...hidden.map(chat => Number(chat.updated) || 0)),
    pinned: false,
    isDraftGroup: true,
    draftCount: hidden.length,
    draftIds: hidden.map(chat => chat.id),
  };
  const result = [];
  chats.forEach((chat, index) => {
    if (index === firstHidden) result.push(group);
    if (!hiddenIds.has(chat.id)) result.push(chat);
  });
  return result;
}

// Present only evidence referenced by the answer or marked as used by the
// backend. A retrieved candidate alone does not support a response claim.
export function usedMemorySources(message) {
  const sources = message?.metrics?.memory_sources;
  if (!Array.isArray(sources)) return [];
  const body = typeof message?.content === "string" ? message.content : "";
  return sources.filter(source => {
    if (!source || typeof source !== "object") return false;
    if (source.used === true) return true;
    const id = source.id;
    return typeof id === "string" && id.length > 0 && new RegExp(`(^|[^\\w])${id.replace(/[^\w]/g, "")}(?![\\w])`).test(body);
  });
}
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function friendlyDate(value) {
  const m = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
  return m ? `${MONTHS[Number(m[2]) - 1] || m[2]} ${Number(m[3])}, ${m[1]}` : String(value || "");
}
const EVIDENCE_LABEL = { USER_STATEMENT: "You said", USER_REQUEST: "You asked", USER_REPORTED_RESULT: "You reported", ASSISTANT_CLAIM_UNVERIFIED: "Assistant said", RUNTIME_TELEMETRY: "Recorded by the app" };
export function memorySourceLabel(source) {
  const kind = EVIDENCE_LABEL[source?.evidenceKind] || (source?.role === "user" ? "You said" : "Assistant said");
  return [source?.title || "Chat", friendlyDate(source?.date), kind].filter(Boolean).join(" · ");
}
export function shouldShowSources(message) {
  return usedMemorySources(message).length > 0;
}
// Stable across labels that are not unique (e.g. two chats named "Notes").
export function commandActionKey(action) {
  return action.id || action.label;
}
export function commandMatches(action, query) {
  const text = (action.label + " " + (action.keywords || "")).toLowerCase();
  return query
    .toLowerCase()
    .trim()
    .split(/\s+/)
    .every((word) => text.includes(word));
}
export const THEMES = ["dark", "light", "auto", "contrast"];
export function resolveTheme(mode, systemLight = false) {
  return mode === "auto"
    ? systemLight
      ? "light"
      : "dark"
    : mode === "contrast"
      ? "dark"
      : mode === "light"
        ? "light"
        : "dark";
}

// A checked research answer carries marks like "828 metres [2]". The app wrote them after comparing each claim with the
// page (citationValidation.marks), so only then do they become links to the page; "[2]" in any other answer, and in code,
// stays text. A dashed mark means the page supports the sentence only partly.
export function linkMarks(text, packet) {
  const marks = packet?.citationValidation?.marks || [], sources = packet?.sources || [];
  if (!marks.length || !sources.length) return String(text || "");
  const waiting = marks.map((mark) => ({ key: (mark.sources || []).join(","), mark }));
  const clean = (value) => String(value || "").replace(/["|[\]\\<>]/g, " ").replace(/\s+/g, " ").trim();
  const chip = (n, mark) => {
    const source = sources[n - 1];
    if (!source) return "";
    const note = source.fetchStatus === "SEARCH_RESULT_SNIPPET" ? "Search summary only \u00b7 " : mark?.support === "partly" ? "Partly supported \u00b7 " : "";
    return source.url ? `[[${n}]](${source.url.replace(/\(/g, "%28").replace(/\)/g, "%29").replace(/\|/g, "%7C").replace(/["\s<>]/g, encodeURIComponent)} "${note}${clean(source.title).slice(0, 120)}")` : `[${n}]`;
  };
  return String(text || "").split(/(^[ \t]*```[\s\S]*?(?:^[ \t]*```[ \t]*$|$(?![\s\S]))|`[^`\n]*`)/m).map((part, i) => i % 2 ? part
    : part.replace(/([ \t])((?:\[\d{1,2}\])+)(?!\()/g, (whole, space, group) => {
      const numbers = [...group.matchAll(/\d+/g)].map((m) => Number(m[0]));
      const at = waiting.findIndex((row) => row.key === numbers.join(","));
      if (at < 0) return whole;
      const [{ mark }] = waiting.splice(at, 1);
      return "\u00a0" + numbers.map((n) => chip(n, mark)).join("");
    })).join("");
}

// The pages an answer cites, as plain text for a copied answer: "[2] Title - https://\u2026".
export function citedSourceList(packet) {
  const used = [...new Set((packet?.citationValidation?.marks || []).flatMap((mark) => mark.sources || []))].sort((a, b) => a - b);
  return used.map((n) => [n, packet.sources?.[n - 1]]).filter(([, source]) => source).map(([n, source]) => `[${n}] ${source.title}${source.url ? ` - ${source.url}` : ""}`).join("\n");
}

// A copied or exported answer keeps its "[2]" marks, so the pages they stand for go with it.
export function answerWithSources(text, message) {
  const list = citedSourceList(message?.intelligence || message?.metrics?.intelligence);
  if (!list) return text;
  return [String(text || "").trimEnd(), "", "Sources:", "", ...list.split("\n").map((line) => `- ${line}`)].join("\n");
}

// Answers from before 2026-12-04 and a still streaming answer may hold internal source IDs (K + 16 hex): never shown.
const CITATION_ID = "K[0-9a-f]{16}";
export function linkCitations(text, sources = [], memorySources = [], packet = null) {
  const chip = () => "";
  const source = linkMarks(text, packet);
  // Past-chat evidence IDs (M2060) become the numbers of the readable source list under the answer.
  const memory = new Map(); (memorySources || []).forEach((s, i) => { if (s?.id) memory.set(String(s.id), i + 1); });
  const hasWeb = (sources || []).length > 0;
  const hasRefs = new RegExp(CITATION_ID).test(source) || (memory.size && /\bM\d{1,7}\b/.test(source)) || (hasWeb && /\bK\d{1,3}\b/.test(source));
  if (!hasRefs) return source;
  const memoryChip = (id) => (memory.has(id) ? `[${memory.get(id)}]` : "");
  // Code (fenced blocks and inline spans) is never rewritten: "()" and aligned spaces are real code.
  return source.split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/).map((part, i) => {
    if (i % 2) return part;
    let out = part;
    if (memory.size) {
      out = out.replace(/\[((?:M\d{1,7})(?:\s*[,;]\s*M\d{1,7})*)\]/g, (_, ids) => ids.split(/\s*[,;]\s*/).map(memoryChip).join(""));
      out = out.replace(/(^|[\s(,;])(M\d{1,7})\b/g, (whole, pre, id) => (memory.has(id) ? pre + memoryChip(id) : whole));
      out = out.replace(/\b(20\d\d-\d\d-\d\d)(?:[T ][\d:.]+(?:[+-]\d\d:\d\d|Z)?)?\b/g, (_, d) => friendlyDate(d));
    }
    // Model-invented short web IDs ("[K7]") point at nothing: drop them; the source list stays below.
    if (hasWeb) out = out.replace(/\s?\[K\d{1,3}\]/g, "").replace(/(^|[\s(,;])K\d{1,3}\b(?=[\s.,;)\]]|$)/g, "$1");
    out = out.replace(new RegExp(`\\[(${CITATION_ID})\\]\\(([^)\\s]+)\\)`, "g"), (_, id, url) => chip(id, url));
    out = out.replace(new RegExp(`\\[(${CITATION_ID})\\](?!\\()`, "g"), (_, id) => chip(id));
    out = out.replace(new RegExp(`(^|[\\s(,;])(${CITATION_ID})\\b`, "g"), (_, pre, id) => pre + chip(id));
    if (out === part) return part;
    return out.replace(/[ \t]+([.,;:!?])/g, "$1").replace(/\(\s*\)/g, "").replace(/([^\s]) {2,}/g, "$1 ");
  }).join("");
}

// Real app 13zf: "expenses/__init__.py" rendered as "expenses/**init**.py" because Markdown reads the double
// underscores as bold. Python dunder names and paths with them become inline code; code spans and blocks are untouched.
const DUNDER_TOKEN = /(^|[^\w`*\/])((?:[\w.-]+\/)*__[A-Za-z0-9]\w*__(?:\.\w+|\(\))?)(?![\w`])/g;
export function protectDunders(markdown = "") {
  return String(markdown).split(/(```[\s\S]*?```|`[^`\n]*`)/).map((part, i) => i % 2 ? part : part.replace(DUNDER_TOKEN, (_, pre, token) => `${pre}\`${token}\``)).join("");
}

// Streaming stability (2026-11-14): while tokens arrive, an open ``` fence rendered as plain paragraphs and then
// jumped into a code block, and a table header showed as a "| a | b |" line until its separator row arrived.
// During streaming only: close an open fence, and hold back a table that has no separator row yet and a
// half-written last table row. The completed message renders the model's text unchanged.
export function stabilizeStreamingMarkdown(markdown = "") {
  // A fence still being typed ("`" or "``" alone on the last line) showed as stray backticks for a token.
  let text = String(markdown).replace(/\n[ \t]*`{1,2}$/, "");
  const fences = (text.match(/^[ \t]*```/gm) || []).length;
  if (fences % 2) return text.replace(/\s*$/, "") + "\n```";
  // Citation IDs become numbered chips only when the answer completes (its source list arrives then); while
  // streaming they showed as raw "[K07625f7f45b…" text (screen recording 2026-11-15), so they are held back.
  text = text.replace(/\s?\[K[0-9a-f]{4,24}(?:[,;][K0-9a-f,; ]{0,200})?\](?:\s*(?:vs\.?|and|,)\s*\[K[0-9a-f]{4,24}\])*/g, "").replace(/\s?\[(?:K[0-9a-f]{4,24}[,;][K0-9a-f,; ]{0,200}|K?[0-9a-f]{0,24})$/, "");
  const lines = text.split("\n");
  // A table row is shown once the next line has begun: a row that is still arriving rendered as an empty row
  // holding the cursor, then filled cell by cell, and the columns re-measured on every token.
  if (lines.length && /^\s*\|/.test(lines[lines.length - 1])) lines.pop();
  // An unclosed "**" on the line being written closes so the words show bold, not as raw asterisks.
  const last = lines.length ? lines[lines.length - 1] : "";
  if (last && (last.match(/\*\*/g) || []).length % 2) lines[lines.length - 1] = /\*\*\s*$/.test(last) ? last.replace(/\s*\*\*\s*$/, "") : last.replace(/\s+$/, "") + "**";
  let start = lines.length;
  while (start > 0 && /^\s*\|/.test(lines[start - 1])) start--;
  const block = lines.slice(start);
  if (block.length && !block.some(line => /^\s*\|?\s*:?-{2,}/.test(line))) lines.splice(start);
  return lines.join("\n");
}

// Readable math without a math engine: the bundled models often write LaTeX (\( a \times b \), \frac{1}{2}),
// which showed as raw commands. Outside code, simple LaTeX becomes plain Unicode; anything unknown is kept.
const LATEX_SYMBOLS = { times: "×", cdot: "·", div: "÷", pm: "±", leq: "≤", le: "≤", geq: "≥", ge: "≥", neq: "≠", ne: "≠", approx: "≈", infty: "∞", to: "→", rightarrow: "→", leftarrow: "←", Rightarrow: "⇒", pi: "π", theta: "θ", alpha: "α", beta: "β", gamma: "γ", delta: "δ", Delta: "Δ", lambda: "λ", mu: "μ", sigma: "σ", Sigma: "Σ", sum: "Σ", int: "∫", partial: "∂", degree: "°", circ: "°", ldots: "…", dots: "…", cdots: "⋯", in: "∈", sqrt: "√", quad: " ", qquad: "  " };
const SUPERSCRIPT = { 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹", n: "ⁿ", "-": "⁻", "+": "⁺" };
function latexToText(expr) {
  let out = expr;
  for (let i = 0; i < 4; i++) {
    out = out.replace(/\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, (_, a, b) => `${/^[\w.]+$/.test(a) ? a : `(${a})`}/${/^[\w.]+$/.test(b) ? b : `(${b})`}`)
      .replace(/\\sqrt\s*\{([^{}]*)\}/g, (_, a) => /^[\w.]+$/.test(a) ? `√${a}` : `√(${a})`)
      .replace(/\\(?:text|mathrm|mathbf|operatorname|textbf)\s*\{([^{}]*)\}/g, "$1");
  }
  out = out.replace(/\^\{([0-9n+-]+)\}|\^([0-9n])/g, (m, a, b) => [...(a ?? b)].every(c => SUPERSCRIPT[c]) ? [...(a ?? b)].map(c => SUPERSCRIPT[c]).join("") : m)
    .replace(/\\left|\\right/g, "")
    .replace(/\\([A-Za-z]+)\b\s?/g, (m, name) => LATEX_SYMBOLS[name] != null ? LATEX_SYMBOLS[name] + (/^(quad|qquad)$/.test(name) ? "" : " ") : m)
    .replace(/\\([{}%$,;! ])/g, (_, c) => /[,;! ]/.test(c) ? " " : c)
    .replace(/ {2,}/g, " ").replace(/ ([)\]},.])/g, "$1").trim();
  return out;
}
export function readableMath(markdown = "") {
  return String(markdown).split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/).map((part, i) => i % 2 ? part : part
    .replace(/\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]/g, (_, a, b) => `\n\n**${latexToText(a ?? b)}**\n\n`)
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, a) => latexToText(a))
    .replace(/(^|[^\\$\w])\$([^$\n]{1,200}?)\$(?![\w$])/g, (m, pre, a) => /\\[A-Za-z]|[\^_=]/.test(a) && !/^\d+([.,]\d+)?$/.test(a.trim()) ? pre + latexToText(a) : m)
  ).join("");
}


// A PC command typed in chat (2026-11-14): its outcome is answered in the conversation, not only in the Tasks tray.
// Returns {content, final} for the run's chat message; final is true once nothing more will change.
export function chatRunReply(run) {
  const status = String(run?.status || "");
  const steps = Array.isArray(run?.steps) ? run.steps : [];
  if (status === "planning" || status === "running") return {content: "", final: false};
  if (status === "awaiting") {
    const step = steps.find((s) => s.status === "awaiting");
    const what = step?.tool ? String(step.tool).replace(/_/g, " ") : "this action";
    return {content: `This needs your OK first (${what}). Confirm or skip it on the card in the Tasks tray.`, final: false};
  }
  if (status === "cancelled") return {content: "Stopped. Nothing else was changed.", final: true};
  const lines = [];
  const reply = String(run?.reply || "").trim();
  const done = steps.filter((s) => s.status === "done");
  const failed = steps.filter((s) => s.status === "error");
  const skipped = steps.filter((s) => s.status === "skipped");
  if (status === "error") lines.push(String(run?.error || "").trim() ? `That didn't work: ${String(run.error).trim()}` : "Sorry, that didn't work.");
  else if (reply) lines.push(reply);
  else if (done.length) lines.push(done.map((s) => s.message).filter(Boolean).join(" ") || "Done.");
  const files = done.flatMap((s) => Array.isArray(s.files) ? s.files : []).slice(0, 8);
  if (files.length) lines.push(files.map((f) => `- ${f?.name || String(f?.path || f).split(/[\\/]/).pop()}`).join("\n"));
  for (const s of failed) if (!reply.includes(s.message || "")) lines.push(`Couldn't finish ${String(s.tool || "a step").replace(/_/g, " ")}: ${s.message || "unknown error"}.`);
  if (skipped.length) lines.push(`Skipped: ${skipped.map((s) => String(s.tool || "step").replace(/_/g, " ")).join(", ")}.`);
  return {content: lines.join("\n\n") || "Done.", final: true};
}

// Live web-search steps before the answer starts, folded from the backend's intelligenceProgress events
// (owner 2026-12-02: show the searching like online assistants do). Only sites and the search text are kept.
const siteOf = (url) => { try { return new URL(String(url)).hostname.replace(/^www\./, ""); } catch { return ""; } };
export function researchStep(state, event) {
  const s = state || { stage: "", queries: [], sites: [], read: 0 };
  const read = Math.max(s.read, Number(event?.counts?.analyzed) || 0);
  switch (event?.stage) {
    case "LOCAL_RETRIEVAL": return { ...s, stage: s.stage || "local", read, hurried: false };
    case "SEARCHING": case "GAP_SEARCH": {
      const q = String(event.detail || "").trim();
      const queries = q && !/^Deep research:|table values missing/i.test(q) && !s.queries.includes(q) ? [...s.queries, q].slice(-4) : s.queries;
      return { ...s, stage: "searching", queries, read };
    }
    case "READING": {
      const site = siteOf(event.detail);
      return { ...s, stage: "reading", sites: site && !s.sites.includes(site) ? [...s.sites, site].slice(0, 8) : s.sites, read };
    }
    case "ANALYZED": case "SOURCE_FAILED": return { ...s, stage: s.stage === "searching" ? "reading" : s.stage || "reading", read };
    case "UNDERSTANDING": return { ...s, stage: "understanding", read, hurried: false };
    case "CHECKING": return { ...s, stage: "checking", read };
    case "READY_FOR_SYNTHESIS": return { ...s, stage: "writing", read };
    default: return { ...s, read };
  }
}
export function researchLabel(r) {
  if (!r) return "";
  const web = r.queries.length || r.sites.length;
  if (r.stage === "local") return "Checking saved knowledge";
  if (r.stage === "understanding") return "Understanding the question";
  if (r.stage === "checking") return r.read ? `Checking what is still missing · ${r.read} read` : "Checking what is still missing";
  if (r.stage === "searching") return "Searching the web";
  if (r.stage === "reading") return r.read ? `Reading sources · ${r.read} read` : "Reading sources";
  if (r.stage === "writing" && web) { const n = r.read || r.sites.length; return `Writing the answer from ${n} source${n === 1 ? "" : "s"}`; }
  return "";
}

// Seconds the local model spent reasoning before its first visible word (0 when it did not reason).
export function thoughtSeconds(metrics) {
  const ms = Number(metrics?.first_visible_token_ms);
  const effort = String(metrics?.reasoning_effort || "");
  const model = String(metrics?.model_identity?.modelName || metrics?.model || "");
  const reasoned = effort === "high" || (!!effort && /gpt-?oss/i.test(model)) || Number(metrics?.reasoning_tokens) > 0;
  return reasoned && ms >= 1000 ? Math.max(1, Math.round(ms / 1000)) : 0;
}

// KaTeX (bundled, offline): display math ($$…$$, \[…\]) becomes a ```math block and inline math (\(…\), $…$ that
// looks like TeX) an inline code span marked with U+2061, so the renderer can typeset both. Code is left alone.
export const MATH_MARK = "⁡";
// The column a formula has to start in to stay inside the list item above it, or 0. At the left edge it would end the list,
// and the indented lines that follow ("    * F: state matrix") would be shown as a code block.
export function listColumn(text, at, after) {
  const start = text.lastIndexOf("\n", at - 1) + 1, before = text.slice(start, at);
  const same = /^([ \t]*)(?:[-*+]|\d{1,3}[.)])([ \t]+)/.exec(before);
  if (same) return same[0].length;
  const own = /^[ \t]*/.exec(before)[0].length;
  const next = /^[ \t]*\n*(?:[ \t]*\n)*([ \t]*)\S/.exec(text.slice(after));
  const depth = Math.max(own, next && /\n/.test(next[0]) ? next[1].length : 0);
  if (!depth) return 0;
  for (const line of text.slice(0, start).split("\n").reverse()) {
    if (!line.trim()) continue;
    const item = /^([ \t]*)(?:[-*+]|\d{1,3}[.)])([ \t]+)/.exec(line);
    if (item && item[0].length <= depth) return item[0].length;
    if (!item && /^\S/.test(line)) return 0;
  }
  return 0;
}
export function markMath(markdown = "") {
  const inline = (tex) => /`/.test(tex) ? latexToText(tex) : "`" + MATH_MARK + tex.trim() + "`";
  const whole = String(markdown);
  let offset = 0;
  return whole.split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/).map((part, i) => {
    const from = offset;
    offset += part.length;
    if (i % 2) return part;
    return part
      .replace(/\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]/g, (m, a, b, at) => {
        const pad = " ".repeat(listColumn(whole, from + at, from + at + m.length));
        return "\n\n" + pad + "```math\n" + String(a ?? b).trim().split("\n").map((line) => pad + line.trim()).join("\n") + "\n" + pad + "```\n\n" + pad;
      })
      .replace(/\\\(([\s\S]+?)\\\)/g, (_, a) => inline(a))
      .replace(/(^|[^\\$\w])\$([^$\n]{1,200}?)\$(?![\w$])/g, (m, pre, a) => (/\\[A-Za-z]|[\^_=]/.test(a) || /^[A-Za-z]'?$/.test(a) || /^[A-Za-z]\s*[-+<>]\s*(?:\d{1,3}|[A-Za-z])$/.test(a)) && !/^\d+([.,]\d+)?$/.test(a.trim()) ? pre + inline(a) : m);
  }).join("");
}

// A rendered table as Markdown or CSV (rows of cell text; the first row is the header).
export function tableToMarkdown(rows = []) {
  if (!rows.length) return "";
  const width = Math.max(...rows.map((r) => r.length));
  const cell = (v) => String(v ?? "").replace(/\|/g, "\\|").replace(/\s*\n\s*/g, " ").trim();
  const line = (r) => "| " + Array.from({ length: width }, (_, i) => cell(r[i])).join(" | ") + " |";
  return [line(rows[0]), "| " + Array.from({ length: width }, () => "---").join(" | ") + " |", ...rows.slice(1).map(line)].join("\n");
}
export function tableToCsv(rows = []) {
  const cell = (v) => { const s = String(v ?? ""); return /[",\n\r]/.test(s) || /^\s|\s$/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
  return rows.map((r) => r.map(cell).join(",")).join("\r\n");
}

// File name for a downloaded code block.
const CODE_EXTENSIONS = { python: "py", py: "py", javascript: "js", js: "js", jsx: "jsx", typescript: "ts", ts: "ts", tsx: "tsx", json: "json", html: "html", css: "css", bash: "sh", sh: "sh", shell: "sh", powershell: "ps1", ps1: "ps1", sql: "sql", yaml: "yml", yml: "yml", markdown: "md", md: "md", java: "java", c: "c", cpp: "cpp", "c++": "cpp", csharp: "cs", cs: "cs", go: "go", rust: "rs", rs: "rs", ruby: "rb", php: "php", xml: "xml", toml: "toml", ini: "ini", kotlin: "kt", swift: "swift", r: "r", lua: "lua", dockerfile: "Dockerfile", makefile: "Makefile", csv: "csv", text: "txt", plaintext: "txt", txt: "txt" };
export function codeFileName(lang = "") {
  const key = String(lang || "").toLowerCase();
  const ext = CODE_EXTENSIONS[key];
  if (ext === "Dockerfile" || ext === "Makefile") return ext;
  return "snippet." + (ext || (/^[a-z0-9]{1,6}$/.test(key) ? key : "txt"));
}

// Composer attachments: pastes longer than this become a "Pasted text" file.
export const LONG_PASTE_CHARS = 2000;
export const isLongPaste = (text) => typeof text === "string" && text.length > LONG_PASTE_CHARS;

export function formatFileSize(bytes) {
  const n = Number(bytes);
  if (!Number.isFinite(n) || n <= 0) return "";
  if (n < 1024) return n + " B";
  const units = ["KB", "MB", "GB"];
  let value = n / 1024, unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return (value >= 10 ? Math.round(value) : Math.round(value * 10) / 10) + " " + units[unit];
}

// ↑ in an empty composer edits the most recent answered user message (or nothing).
export function lastEditableUserIndex(messages) {
  const list = Array.isArray(messages) ? messages : [];
  for (let i = list.length - 2; i >= 0; i -= 1) {
    const m = list[i];
    if (m?.role === "user" && Number.isFinite(Number(m.sourceMessageId ?? m.id))) return i;
  }
  return -1;
}

// Side panel (Ctrl+Shift+B): the chat's code blocks, web sources and files, newest first.
export function sidePanelItems(messages) {
  const code = [], sources = [], files = [], seenFiles = new Set(), seenSources = new Set();
  const addFile = (path, from) => {
    const p = String(path || "").trim();
    if (!p || p === "{}" || p === "[]" || seenFiles.has(p.toLowerCase())) return;
    seenFiles.add(p.toLowerCase());
    files.push({ path: p, name: p.split(/[\\/]/).pop(), from });
  };
  (Array.isArray(messages) ? messages : []).forEach((m, index) => {
    if (!m || m.streaming) return;
    if (m.role === "assistant") {
      const text = String(m.content || "");
      for (const match of text.matchAll(/```([\w+#.-]*)[^\n]*\n([\s\S]*?)```/g)) {
        const lang = match[1].toLowerCase();
        if (lang === "math" || !match[2].trim()) continue;
        const source = match[2].replace(/\n$/, "");
        code.push({ id: `${m.id}-${code.length}`, messageIndex: index, lang, source, lines: source.split("\n").length, preview: source.split("\n").find(l => l.trim())?.trim().slice(0, 80) || "" });
      }
      const packet = m.intelligence || m.metrics?.intelligence;
      for (const s of packet?.sources || []) {
        const key = (s.url || s.title || s.id || "") + "";
        if (!key || seenSources.has(key)) continue;
        seenSources.add(key);
        sources.push({ id: `${packet.id}:${s.id}`, packetId: packet.id, sourceId: s.id, title: s.title || s.domain || "Source", domain: s.domain || "", excerpt: String(s.excerpt || "").slice(0, 240) });
      }
      if (m.attachment && /\.(pdf|docx|pptx|txt|md|rtf|csv|xlsx)$/i.test(m.attachment) && m.outputMode !== "CHAT") addFile(m.attachment, "answer");
    } else if (m.role === "user") {
      (Array.isArray(m.attachments) ? m.attachments : m.attachment ? [m.attachment] : []).forEach(p => addFile(typeof p === "string" ? p : p?.path, "you"));
    }
  });
  return { code: code.reverse(), sources: sources.reverse(), files: files.reverse() };
}

// The effort chip shows only for models that can reason (an unknown model name keeps it visible).
export function supportsThinking(name) {
  const value = String(name || "").split(/[\\/]/).pop();
  if (!value.trim()) return true;
  return /(qwen-?3|qwq|gpt-?oss|deepseek-?r1|r1-?distill|magistral|phi-?4[\w-]*reasoning|exaone[\w-]*deep|smollm-?3|hermes-?4|granite[\w.-]*thinking)/i.test(value);
}

// A failed task whose message names a Settings page gets a button that opens that page.
const RECOVERY_SECTIONS = [["Models", "Model Manager"], ["Voice input", "Voice Input"], ["Image generation", "Image Generation"], ["Read aloud", "Read Aloud"]];
export function errorRecovery(text = "") {
  // resource_manager.refusal: the model does not fit in memory, another installed one does.
  const other = /free\. (\S[^\n]*?) is installed and fits now\./.exec(String(text || ""));
  if (other) return { label: `Answer with ${formatModelName(other[1]).name || other[1]}`, lighter: true };
  const m = /Fix in Settings ▸ ([A-Za-z ]+?)[.\s]*$/m.exec(String(text || ""));
  if (!m) return null;
  const hit = RECOVERY_SECTIONS.find(([label]) => label.toLowerCase() === m[1].trim().toLowerCase());
  return hit ? { label: `Fix in Settings ▸ ${hit[0]}`, section: hit[1] } : null;
}

const IMAGE_FILE = /\.(png|jpe?g|webp|bmp|gif)$/i;
const AUDIO_FILE = /\.(mp3|wav|m4a|aac|ogg|oga|opus|flac|wma|webm|mp4|m4v|mkv|mov|avi|wmv)$/i;
// Sending a file or photo with no text (as in other desktop assistants): the message gets a short, visible request
// instead of the Send button staying disabled.
export function attachmentOnlyPrompt(attachments = []) {
  const files = (attachments || []).filter(Boolean);
  if (!files.length) return "";
  const images = files.every((file) => IMAGE_FILE.test(String(file.path || file.name || "")));
  if (images) return files.length === 1 ? "Describe this image." : "Describe these images.";
  if (files.length === 1 && AUDIO_FILE.test(String(files[0].path || files[0].name || ""))) return "Summarize this recording: the main points, decisions, action items and open questions, with timestamps for the key moments.";
  return files.length === 1 ? "Summarize this file." : "Summarize these files.";
}

/** Live Voice: the part of a reply the voice has already said, ending on a whole word.
 * spoken/spokenLength come from the speech engine (characters of the spoken text); the same
 * fraction is applied to the displayed text, so the words appear as they are heard. */
export function spokenPrefix(text, spoken, spokenLength) {
  const value = String(text || "");
  if (!value || !(spokenLength > 0)) return value;
  // Absolute spoken characters, not a fraction: streamed speech grows its length while it plays, and a
  // fraction then shrank the shown text (live test 2026-11-29: "A large language" -> "A large" -> ...).
  const spokenChars = Math.max(0, Number(spoken || 0));
  if (spokenChars >= spokenLength && spokenLength >= value.length) return value;
  if (spokenChars <= 0) return "";
  let cut = Math.min(value.length, Math.round(spokenChars));
  const next = value.slice(cut).search(/\s/);
  cut = next < 0 ? value.length : cut + next;
  return value.slice(0, cut);
}

// Long chats mount their most recent messages first. The window never starts on an assistant reply whose question
// is hidden, so the first visible message is always one the person sent.
// Whether the chat keeps following its newest message after a scroll event. Near the end it always does. Farther
// away it still does when it was following and the view did not move up: content that grew below (a diagram drawn,
// code coloured, maths typeset) fires a scroll event too, and only a move up means the person scrolled away.
export function followsEnd(wasFollowing, distanceFromEnd, top, previousTop) {
  return distanceFromEnd < 120 || (!!wasFollowing && top >= previousTop - 1);
}

// A memory reading that barely moved is not news: keeping the old object spares a redraw of the whole app each minute.
const MEMORY_KEYS = ["freeRamBytes", "freeGpuBytes", "pagefileAvailableBytes"], MEMORY_STEP = 256 * 1024 ** 2;
export const isLowRam = bytes => Number(bytes) > 0 && Number(bytes) < 512 * 1024 ** 2;
export function mergeModelHealth(old, next) {
  if (!old || !next || typeof next !== "object") return next || {};
  if (isLowRam(old.freeRamBytes) !== isLowRam(next.freeRamBytes)) return next;
  for (const key of new Set([...Object.keys(old), ...Object.keys(next)])) {
    const a = old[key], b = next[key];
    if (MEMORY_KEYS.includes(key) && Number.isFinite(a) && Number.isFinite(b)) { if (Math.abs(a - b) >= MEMORY_STEP) return next; }
    else if (a !== b && JSON.stringify(a) !== JSON.stringify(b)) return next;
  }
  return old;
}
// Back / Forward: two visits are the same place when the view matches and, in the chat view, the chat does too.
export const samePlace = (a, b) => !!a && !!b && a.view === b.view && (a.view !== "chat" || (a.chat || "") === (b.chat || ""));
export const CHAT_RENDER_WINDOW = 80;
export function chatRenderStart(messages, count = CHAT_RENDER_WINDOW) {
  const list = messages || [];
  let start = Math.max(0, list.length - Number(count));
  if (!Number.isFinite(start)) return 0;
  while (start > 0 && list[start]?.role !== "user") start--;
  return start;
}

// A message typed while an answer is being written waits for it (one at a time, text only: attachments, uploads
// and composer tools are sent the normal way).
export function canQueueMessage({ busy, busyElsewhere, value, attachments = 0, uploads = 0, tool = null, queued = null }) {
  return !!(busy && !busyElsewhere && String(value || "").trim() && !attachments && !uploads && !tool && !queued);
}

// "Copy as plain text" in the answer menu: the answer without Markdown marks, for pasting into email or a form.
export function markdownToPlainText(markdown = "") {
  let text = String(markdown || "").replace(/\r\n?/g, "\n");
  text = text.replace(/```[^\n]*\n([\s\S]*?)```/g, (_m, code) => code.replace(/\n$/, ""));
  text = text.replace(/<!--[\s\S]*?-->/g, "");
  text = text.replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1");
  text = text.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1");
  text = text.replace(/^[ \t]{0,3}#{1,6}[ \t]+/gm, "");
  text = text.replace(/^[ \t]{0,3}>[ \t]?/gm, "");
  text = text.replace(/^[ \t]*[-*+][ \t]+\[[ xX]\][ \t]+/gm, "• ").replace(/^([ \t]*)[-*+][ \t]+/gm, "$1• ");
  text = text.replace(/^[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*(\n|$)/gm, "");
  text = text.replace(/^[ \t]*\|(.*)\|[ \t]*$/gm, (_m, row) => row.split("|").map((cell) => cell.trim()).join("\t"));
  text = text.replace(/^[ \t]*(-{3,}|\*{3,}|_{3,})[ \t]*$/gm, "");
  text = text.replace(/(\*\*|__)(.+?)\1/g, "$2").replace(/(^|[^\w*])\*(?!\s)([^*\n]+?)\*(?!\w)/g, "$1$2").replace(/(^|[^\w_])_(?!\s)([^_\n]+?)_(?!\w)/g, "$1$2");
  text = text.replace(/~~(.+?)~~/g, "$1").replace(/`([^`\n]+)`/g, "$1");
  return text.replace(/\n{3,}/g, "\n\n").trim();
}

// Pillar 4 (2026-12-14): nothing is cut silently. When the engine had to shorten this turn to fit the model's
// memory (integrated_runtime._fit_messages "transformations"), the answer says so in plain words.
// Live context meter beside the prompt box (owner 2026-12-14): about how much of the model's window the next send
// fills, updated as the user types. The conversation counts from the latest measured turn (prompt + reply tokens,
// which already include instructions and tools) plus what came after it; text is about 3.6 characters a token.
export const CHARS_PER_TOKEN = 3.6;
const TEXT_ATTACHMENT = /\.(txt|md|markdown|csv|tsv|json|jsonl|log|py|js|jsx|ts|tsx|html?|css|xml|ya?ml|ini|toml|c|cc|cpp|h|hpp|cs|java|kt|go|rs|rb|php|sh|ps1|bat|sql|r|lua|swift)$/i;
export function estimateTokens(chars) {
  return Math.ceil(Math.max(0, Number(chars) || 0) / CHARS_PER_TOKEN);
}
export function historyTokens(messages = []) {
  const list = Array.isArray(messages) ? messages : [];
  let total = 0;
  for (let i = list.length - 1; i >= 0; i--) {
    const m = list[i] || {};
    const measured = Number(m.metrics?.prompt_tokens || 0) + Number(m.metrics?.generated_tokens || 0);
    if (m.role === "assistant" && measured > 0 && !m.streaming) return total + measured;
    total += estimateTokens(String(m.content || "").length);
  }
  return total;
}
export function attachmentTokens(attachments = []) {
  return (Array.isArray(attachments) ? attachments : []).reduce((sum, a) => {
    const text = a && (a.kind === "Pasted text" || TEXT_ATTACHMENT.test(String(a.name || "")));
    return sum + (text ? estimateTokens(Number(a.size) || 0) : 0);
  }, 0);
}
export function contextEstimate({ history = 0, draft = "", attachments = [], context = 0 } = {}) {
  const ctx = Number(context) || 0;
  if (ctx <= 0) return null;
  const message = estimateTokens(String(draft || "").length) + attachmentTokens(attachments);
  const used = Math.max(0, Number(history) || 0) + message;
  const share = used / ctx;
  return { used, history: used - message, message, context: ctx, share: Math.min(1, share), level: share >= 1 ? "over" : share >= 0.85 ? "high" : "ok" };
}
export function compactTokens(n) {
  const v = Math.max(0, Math.round(Number(n) || 0));
  if (v < 1000) return String(v);
  const k = v / 1024 >= 100 || v % 1024 === 0 ? Math.round(v / 1024) : Math.round(v / 102.4) / 10;
  return `${k}k`;
}
export function contextMeterTitle(e) {
  if (!e) return "";
  const base = `About ${e.used.toLocaleString()} of ${e.context.toLocaleString()} tokens: conversation ${e.history.toLocaleString()}, this message ${e.message.toLocaleString()}.`;
  return e.level === "over" ? `${base} This is over the limit, so the oldest messages will be left out.` : e.level === "high" ? `${base} Nearly full: a new chat keeps answers sharp.` : base;
}

export function contextFitNote(metrics) {
  const kinds = new Set();
  let dropped = 0;
  for (const fit of Array.isArray(metrics?.prompt_fits) ? metrics.prompt_fits : []) {
    for (const t of Array.isArray(fit?.transformations) ? fit.transformations : []) {
      kinds.add(t?.kind);
      if (t?.kind === "older_turns_dropped") dropped += Number(t.message_count) || 0;
    }
  }
  const parts = [];
  if (kinds.has("older_turns_dropped")) parts.push(dropped > 0 ? `the oldest ${dropped === 1 ? "message was" : `${dropped} messages were`} left out` : "older messages were left out");
  if (kinds.has("document_excerpt_selected")) parts.push("only the most relevant parts of your message or document were read");
  if (kinds.has("tool_output_shortened") || kinds.has("evidence_shortened") || kinds.has("system_shortened")) parts.push("some background material was shortened");
  if (!parts.length) return "";
  const text = parts.join("; ");
  return `To fit the model's memory, ${text}.`;
}

