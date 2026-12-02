// Offline diagram engine for ```mermaid answers. It parses the subset local models write (flowchart/graph,
// sequenceDiagram, mindmap) and lays it out as boxes and arrows with no network and no HTML injection: the view draws
// every label as an SVG text node. Anything else is reported as unsupported so the caller can show the source.

const FONT = 13;
const LINE_H = 18;
const NODE_PAD_X = 14;
const NODE_PAD_Y = 10;
const NODE_MAX_TEXT = 190;

// Rough text width at 13px for tests and non-DOM use; the view passes a canvas measurer.
export const approxMeasure = (text) => {
  let w = 0;
  for (const ch of String(text)) w += /[A-Z@MW%]/.test(ch) ? 8.6 : /[a-z0-9]/.test(ch) ? 6.9 : /[\s.,:;'|!il]/.test(ch) ? 3.8 : /[ऀ-ॿ　-鿿]/.test(ch) ? 12.5 : 7.4;
  return Math.ceil(w);
};

export function cleanLabel(raw = "") {
  return String(raw).trim().replace(/^"([\s\S]*)"$/, "$1").replace(/^`([\s\S]*)`$/, "$1")
    .replace(/#quot;/g, '"').replace(/#amp;/g, "&").replace(/#lt;/g, "<").replace(/#gt;/g, ">")
    .replace(/<br\s*\/?>/gi, "\n").replace(/<\/?(?:b|i|em|strong|u|small|sub|sup|span)\b[^>]*>/gi, "")
    .replace(/\*\*([^*]+)\*\*/g, "$1").replace(/(^|\s)\*([^*\s][^*]*)\*/g, "$1$2").replace(/\\n/g, "\n").trim();
}

export function wrapText(text, maxWidth, measure = approxMeasure) {
  const lines = [];
  for (const para of String(text).split("\n")) {
    let line = "";
    for (const word of para.split(/\s+/).filter(Boolean)) {
      const next = line ? line + " " + word : word;
      if (line && measure(next) > maxWidth) { lines.push(line); line = word; } else line = next;
    }
    lines.push(line);
  }
  return lines.length ? lines : [""];
}

// Mermaid front matter ("---\ntitle: …\n---") names the diagram; the rest is the diagram itself.
export function splitFrontmatter(source = "") {
  const text = String(source);
  const m = /^\s*---[ \t]*\n([\s\S]*?)\n[ \t]*---[ \t]*(?:\n|$)/.exec(text);
  if (!m) return { title: "", body: text };
  const t = /^\s*title\s*:\s*(.+)$/m.exec(m[1]);
  return { title: t ? cleanLabel(t[1].trim().replace(/^(["'])([\s\S]*)\1$/, "$2")) : "", body: text.slice(m[0].length) };
}

export function diagramKind(source = "") {
  const first = splitFrontmatter(source).body.split("\n").map((l) => l.trim()).find((l) => l && !l.startsWith("%%")) || "";
  if (/^(?:flowchart|graph)\b/i.test(first)) return "flowchart";
  if (/^sequenceDiagram\b/.test(first)) return "sequence";
  if (/^mindmap\b/.test(first)) return "mindmap";
  return first.split(/\s/)[0] || "empty";
}

// ---------- Flowchart ----------
// [opener, closer, shape], longest openers first.
const OPENERS = [["(((", ")))", "circle"], ["([", "])", "stadium"], ["[(", ")]", "database"], ["((", "))", "circle"],
  ["[[", "]]", "subroutine"], ["{{", "}}", "hexagon"], ["[/", "/]", "rect"], ["[/", "\\]", "rect"], ["[\\", "\\]", "rect"],
  ["[\\", "/]", "rect"], ["[", "]", "rect"], ["(", ")", "round"], ["{", "}", "diamond"], [">", "]", "rect"]];
const ID_RE = /^[A-Za-z0-9_À-￿]+/;
// A link with its text inside (-- yes -->) or after it (-->|yes|); ~~~ is an invisible spacer.
const LINK_TEXT_RE = /^(<?)(--|==|-\.)\s+([^\s|][^|]*?)\s+(-{2,}|={2,}|\.+-)(>|o|x)?/;
const LINK_RE = /^(<?)(-{2,}|={2,}|-\.+-|~~~)(>|o|x)?\s*(?:\|([^|]*)\|)?/;

function parseNodeToken(text) {
  const m = ID_RE.exec(text);
  if (!m) return null;
  const id = m[0], after = text.slice(id.length);
  for (const [open, close, shape] of OPENERS) {
    if (!after.startsWith(open)) continue;
    const body = after.slice(open.length);
    let label, used;
    if (body.startsWith('"')) {
      const q = body.indexOf('"', 1);
      if (q < 0 || !body.slice(q + 1).trimStart().startsWith(close)) continue;
      label = body.slice(1, q); used = body.slice(q + 1).indexOf(close) + q + 1 + close.length;
    } else {
      const end = body.indexOf(close);
      if (end < 0) continue;
      label = body.slice(0, end); used = end + close.length;
    }
    let length = id.length + open.length + used;
    const cls = /^:::[\w-]+/.exec(text.slice(length)); if (cls) length += cls[0].length;
    return { id, shape, label: cleanLabel(label), length };
  }
  const cls = /^:::[\w-]+/.exec(after);
  return { id, shape: "rect", label: null, length: id.length + (cls ? cls[0].length : 0) };
}

function parseLink(rest) {
  let m = LINK_TEXT_RE.exec(rest);
  if (m) {
    const body = m[2] + m[4];
    return { length: m[0].length, link: { label: cleanLabel(m[3]), style: /=/.test(body) ? "thick" : /\./.test(body) ? "dotted" : "solid", arrow: !!m[5], both: !!m[1] } };
  }
  m = LINK_RE.exec(rest);
  if (!m) return null;
  return { length: m[0].length, link: { label: cleanLabel(m[4] ?? ""), style: m[2] === "~~~" ? "invisible" : /=/.test(m[2]) ? "thick" : /\./.test(m[2]) ? "dotted" : "solid", arrow: !!m[3], both: !!m[1] } };
}

export function parseFlowchart(source) {
  const lines = String(source).split("\n");
  const header = lines.findIndex((l) => l.trim() && !l.trim().startsWith("%%"));
  const dir = (/^(?:flowchart|graph)\s+(TB|TD|BT|LR|RL)\b/i.exec(lines[header].trim())?.[1] || "TD").toUpperCase();
  const nodes = new Map(), edges = [], groups = [];
  const stack = [];
  const touch = (tok) => {
    let n = nodes.get(tok.id);
    if (!n) { n = { id: tok.id, label: tok.id, shape: "rect", order: nodes.size, group: stack.at(-1) ?? null }; nodes.set(tok.id, n); }
    if (tok.label != null) { n.label = tok.label || " "; n.shape = tok.shape; }
    return n;
  };
  const statements = [];
  const headRest = lines[header].trim().replace(/^(?:flowchart|graph)(?:\s+(?:TB|TD|BT|LR|RL))?\s*;?/i, "");
  for (const raw of [headRest, ...lines.slice(header + 1)]) {
    const line = raw.replace(/%%.*$/, "").trim();
    if (!line) continue;
    statements.push(...line.split(/;\s*(?=(?:[^"]*"[^"]*")*[^"]*$)/).map((s) => s.trim()).filter(Boolean));
  }
  for (const line of statements) {
    if (/^subgraph\b/.test(line)) {
      const rest = line.slice(8).trim();
      const m = /^([\w-]+)\s*\[([\s\S]*)\]$/.exec(rest);
      groups.push({ id: m ? m[1] : rest || "group" + groups.length, label: cleanLabel(m ? m[2] : rest) });
      stack.push(groups.length - 1);
      continue;
    }
    if (line === "end") { stack.pop(); continue; }
    if (/^(?:direction|classDef|class|style|linkStyle|click|accTitle|accDescr)\b/.test(line)) continue;
    // A statement: node (& node)* (link node (& node)*)*
    let rest = line, prev = null, ok = true;
    while (rest.length) {
      const group = [];
      for (;;) {
        const tok = parseNodeToken(rest);
        if (!tok) { ok = false; break; }
        group.push(touch(tok));
        rest = rest.slice(tok.length).trim();
        if (rest.startsWith("&")) { rest = rest.slice(1).trim(); continue; }
        break;
      }
      if (!ok) break;
      if (prev) for (const a of prev.nodes) for (const b of group) edges.push({ from: a.id, to: b.id, ...prev.link });
      if (!rest) break;
      const lk = parseLink(rest);
      if (!lk) { ok = false; break; }
      rest = rest.slice(lk.length).trim();
      prev = { nodes: group, link: lk.link };
      if (!rest) { ok = false; break; }
    }
    if (!ok) throw new Error("Unrecognised flowchart line");
  }
  if (!nodes.size) throw new Error("The flowchart has no nodes");
  return { kind: "flowchart", dir, nodes: [...nodes.values()], edges, groups };
}

// Layered layout (longest path ranks, dummy nodes for long edges, barycentre ordering).
export function layoutFlowchart(graph, measure = approxMeasure) {
  const vertical = graph.dir === "TD" || graph.dir === "TB" || graph.dir === "BT";
  const maxText = vertical ? NODE_MAX_TEXT : 170;
  const nodes = graph.nodes.map((n) => {
    const lines = wrapText(n.label, maxText, measure);
    const tw = Math.max(...lines.map(measure)), th = lines.length * LINE_H;
    let w = Math.max(tw + NODE_PAD_X * 2, 64), h = th + NODE_PAD_Y * 2;
    if (n.shape === "diamond") { w = Math.max(tw * 1.5 + 34, 90); h = Math.max(th * 1.7 + 22, 56); }
    if (n.shape === "circle") { w = h = Math.max(tw + 28, th + 28, 56); }
    if (n.shape === "hexagon") w += 24;
    return { ...n, lines, w, h };
  });
  const index = new Map(nodes.map((n, i) => [n.id, i]));
  const visible = graph.edges; // invisible links still shape the layout
  // Cycle breaking: DFS in declaration order, reversing back edges.
  const out = nodes.map(() => []);
  visible.forEach((e, k) => { if (e.from !== e.to) out[index.get(e.from)].push(k); });
  const state = nodes.map(() => 0), reversed = new Set();
  const dfs = (v) => {
    state[v] = 1;
    for (const k of out[v]) { const t = index.get(visible[k].to); if (state[t] === 1) reversed.add(k); else if (!state[t]) dfs(t); }
    state[v] = 2;
  };
  nodes.forEach((_, v) => { if (!state[v]) dfs(v); });
  const dag = visible.map((e, k) => e.from === e.to ? null : reversed.has(k) ? [index.get(e.to), index.get(e.from)] : [index.get(e.from), index.get(e.to)]);
  // Longest-path ranking.
  const rank = nodes.map(() => 0);
  for (let pass = 0; pass < nodes.length; pass++) {
    let changed = false;
    for (const d of dag) if (d && rank[d[1]] < rank[d[0]] + 1) { rank[d[1]] = rank[d[0]] + 1; changed = true; }
    if (!changed) break;
  }
  // Pull sources down next to their first child so side inputs sit beside the step they feed.
  nodes.forEach((_, v) => {
    if (dag.some((d) => d && d[1] === v)) return;
    const kids = dag.filter((d) => d && d[0] === v).map((d) => rank[d[1]]);
    if (kids.length) rank[v] = Math.max(rank[v], Math.min(...kids) - 1);
  });
  // Proper layering with dummies.
  const items = nodes.map((n, i) => ({ kind: "node", i, rank: rank[i], size: vertical ? n.w : n.h, depth: vertical ? n.h : n.w }));
  const chains = dag.map((d, k) => {
    if (!d) return null;
    const chain = [d[0]];
    // Loop-back edges are routed around the outside (below), so they take no room inside the layers.
    if (!reversed.has(k)) for (let r = rank[d[0]] + 1; r < rank[d[1]]; r++) { items.push({ kind: "dummy", rank: r, size: 14, depth: 0 }); chain.push(items.length - 1); }
    chain.push(d[1]);
    return chain;
  });
  const maxRank = Math.max(0, ...items.map((it) => it.rank));
  const layers = Array.from({ length: maxRank + 1 }, () => []);
  items.forEach((it, k) => layers[it.rank].push(k));
  layers.forEach((l) => l.sort((a, b) => (items[a].kind === "node" ? nodes[items[a].i].order : 1e6 + a) - (items[b].kind === "node" ? nodes[items[b].i].order : 1e6 + b)));
  const up = items.map(() => []), down = items.map(() => []);
  chains.forEach((c) => c && c.slice(1).forEach((t, j) => { up[t].push(c[j]); down[c[j]].push(t); }));
  const pos = new Map();
  const reindex = () => layers.forEach((l) => l.forEach((k, j) => pos.set(k, j)));
  reindex();
  const bary = (k, nbrs) => nbrs[k].length ? nbrs[k].reduce((s, t) => s + pos.get(t), 0) / nbrs[k].length : pos.get(k);
  for (let sweep = 0; sweep < 6; sweep++) {
    const downward = sweep % 2 === 0;
    const order = downward ? layers.slice(1) : layers.slice(0, -1).reverse();
    for (const l of order) {
      const b = new Map(l.map((k) => [k, bary(k, downward ? up : down)]));
      l.sort((x, y) => b.get(x) - b.get(y) || pos.get(x) - pos.get(y));
      l.forEach((k, j) => pos.set(k, j));
    }
  }
  // Cross-axis coordinates: pack, then pull each layer towards its neighbours' centres.
  const GAP = 30;
  const cross = new Array(items.length).fill(0);
  const pack = (l, want) => {
    let edge = -Infinity;
    for (const k of l) { const half = items[k].size / 2; cross[k] = Math.max(want(k), edge + half + GAP); edge = cross[k] + half; }
    // Shift the layer so its total pull is balanced.
    const shift = l.reduce((s, k) => s + (want(k) - cross[k]), 0) / (l.length || 1);
    l.forEach((k) => { cross[k] += shift; });
  };
  layers.forEach((l) => pack(l, (k) => pos.get(k) * 120));
  for (let sweep = 0; sweep < 4; sweep++) {
    const downward = sweep % 2 === 0;
    for (const l of downward ? layers.slice(1) : layers.slice(0, -1).reverse()) {
      const nb = downward ? up : down;
      pack(l, (k) => nb[k].length ? nb[k].reduce((s, t) => s + cross[t], 0) / nb[k].length : cross[k]);
    }
  }
  const rankGap = graph.edges.some((e) => e.label) ? 68 : 52;
  const depthOf = layers.map((l) => Math.max(0, ...l.map((k) => items[k].depth)));
  const along = []; let acc = 0;
  depthOf.forEach((d, r) => { along[r] = acc + d / 2; acc += d + rankGap; });
  const minC = Math.min(...items.map((it, k) => cross[k] - it.size / 2));
  const M = 16;
  const coord = (k) => {
    const c = cross[k] - minC + M, a = along[items[k].rank] + M;
    return vertical ? { x: c, y: a } : { x: a, y: c };
  };
  let width = 0, height = 0;
  const placed = nodes.map((n, i) => { const p = coord(i); width = Math.max(width, p.x + n.w / 2 + M); height = Math.max(height, p.y + n.h / 2 + M); return { ...n, x: p.x, y: p.y }; });
  const flipV = graph.dir === "BT", flipH = graph.dir === "RL";
  const fx = (x) => flipH ? width - x : x, fy = (y) => flipV ? height - y : y;
  placed.forEach((n) => { n.x = fx(n.x); n.y = fy(n.y); });
  let loops = 0;
  const edges = visible.map((e, k) => {
    if (e.style === "invisible") return null;
    const a = placed[index.get(e.from)], b = placed[index.get(e.to)];
    if (e.from === e.to) {
      const x = a.x + a.w / 2, y = a.y;
      return { ...e, self: true, points: [{ x, y: y - 8 }, { x: x + 26, y: y - 8 }, { x: x + 26, y: y + 8 }, { x, y: y + 8 }], vertical };
    }
    const chain = chains[k];
    const mids = chain.slice(1, -1).map((d) => { const p = coord(d); return { x: fx(p.x), y: fy(p.y) }; });
    let pts = [a, ...(reversed.has(k) ? mids.reverse() : mids), b].map((p) => ({ x: p.x, y: p.y }));
    // Clip the ends to the node border facing the next point along the rank axis.
    const exit = (n, p) => vertical ? { x: n.x, y: n.y + (p.y > n.y ? n.h / 2 : -n.h / 2) } : { x: n.x + (p.x > n.x ? n.w / 2 : -n.w / 2), y: n.y };
    if (reversed.has(k)) {
      // Loop-back edge: out of the side, around everything between the two ranks, back in from the side.
      const lo = Math.min(rank[index.get(e.from)], rank[index.get(e.to)]), hi = Math.max(rank[index.get(e.from)], rank[index.get(e.to)]);
      const span = placed.filter((_, i) => rank[i] >= lo && rank[i] <= hi);
      const lane = 22 + 14 * (loops++);
      // Work in (u along the ranks, v across them); the lane runs past every box in between.
      const U = (n) => vertical ? n.y : n.x, V = (n) => vertical ? n.x : n.y;
      const depth = (n) => vertical ? n.h : n.w, cross = (n) => vertical ? n.w : n.h;
      const lanev = Math.max(...span.map((n) => V(n) + cross(n) / 2)) + lane;
      const pt = (u, v) => vertical ? { x: v, y: u } : { x: u, y: v };
      const outermost = (n) => placed.every((o, i) => rank[i] !== rank[index.get(n.id)] || o === n || V(o) + cross(o) / 2 <= V(n) + cross(n) / 2);
      const sign = Math.sign(U(a) - U(b)) || 1; // a is drawn after b
      const route = [];
      if (outermost(a)) route.push(pt(U(a), V(a) + cross(a) / 2), pt(U(a), lanev));
      // Off-centre ends keep the loop's arrow apart from the forward arrows at the same box.
      else { const u = U(a) + sign * (depth(a) / 2 + 14), v = V(a) + cross(a) / 4; route.push(pt(U(a) + sign * depth(a) / 2, v), pt(u, v), pt(u, lanev)); }
      if (outermost(b)) route.push(pt(U(b), lanev), pt(U(b), V(b) + cross(b) / 2));
      else { const u = U(b) - sign * (depth(b) / 2 + 14), v = V(b) + cross(b) / 4; route.push(pt(u, lanev), pt(u, v), pt(U(b) - sign * depth(b) / 2, v)); }
      if (vertical) width = Math.max(width, lanev + M); else height = Math.max(height, lanev + M);
      return { ...e, points: route, orthogonal: true, vertical };
    }
    const start = exit(a, pts[1]), end = exit(b, pts[pts.length - 2]);
    pts[0] = start; pts[pts.length - 1] = end;
    return { ...e, points: pts, vertical };
  }).filter(Boolean);
  edges.forEach((e) => {
    if (!e.label) return;
    const lines = wrapText(e.label, 140, measure);
    const p = e.points, n = p.length;
    const mid = n % 2 ? p[(n - 1) / 2] : { x: (p[n / 2 - 1].x + p[n / 2].x) / 2, y: (p[n / 2 - 1].y + p[n / 2].y) / 2 };
    e.labelBox = { x: mid.x, y: mid.y, lines, w: Math.max(...lines.map(measure)) + 12, h: lines.length * 16 + 6 };
  });
  return { kind: "flowchart", width: Math.ceil(width), height: Math.ceil(height), nodes: placed, edges, groups: graph.groups };
}

// Smooth path through layout points with tangents along the rank axis.
export function edgePath(e) {
  const p = e.points;
  const f = (n) => n.toFixed(1);
  if (e.self || e.orthogonal) {
    // Straight runs with rounded corners.
    let d = `M${f(p[0].x)},${f(p[0].y)}`;
    for (let i = 1; i < p.length - 1; i++) {
      const a = p[i - 1], c = p[i], b = p[i + 1];
      const r = Math.min(10, Math.hypot(c.x - a.x, c.y - a.y) / 2, Math.hypot(b.x - c.x, b.y - c.y) / 2);
      const ux = Math.sign(c.x - a.x), uy = Math.sign(c.y - a.y), vx = Math.sign(b.x - c.x), vy = Math.sign(b.y - c.y);
      d += ` L${f(c.x - ux * r)},${f(c.y - uy * r)} Q${f(c.x)},${f(c.y)} ${f(c.x + vx * r)},${f(c.y + vy * r)}`;
    }
    return d + ` L${f(p.at(-1).x)},${f(p.at(-1).y)}`;
  }
  let d = `M${p[0].x.toFixed(1)},${p[0].y.toFixed(1)}`;
  for (let i = 1; i < p.length; i++) {
    const a = p[i - 1], b = p[i];
    if (e.vertical) { const my = (a.y + b.y) / 2; d += ` C${a.x.toFixed(1)},${my.toFixed(1)} ${b.x.toFixed(1)},${my.toFixed(1)} ${b.x.toFixed(1)},${b.y.toFixed(1)}`; }
    else { const mx = (a.x + b.x) / 2; d += ` C${mx.toFixed(1)},${a.y.toFixed(1)} ${mx.toFixed(1)},${b.y.toFixed(1)} ${b.x.toFixed(1)},${b.y.toFixed(1)}`; }
  }
  return d;
}

// ---------- Mind map (drawn as a left-to-right tree) ----------
export function parseMindmap(source) {
  const lines = String(source).split("\n").filter((l) => l.trim() && !l.trim().startsWith("%%"));
  const nodes = [], edges = [], stack = [];
  for (const raw of lines.slice(1)) {
    if (/^\s*::icon\(/.test(raw) || /^\s*:::/.test(raw)) continue;
    const indent = raw.match(/^\s*/)[0].replace(/\t/g, "    ").length;
    const text = raw.trim();
    const tok = parseNodeToken(text);
    const label = tok && tok.label != null && tok.length === text.length ? tok.label : cleanLabel(text);
    const shape = tok && tok.label != null && tok.length === text.length ? tok.shape : "round";
    const id = "m" + nodes.length;
    while (stack.length && stack.at(-1).indent >= indent) stack.pop();
    const parent = stack.at(-1);
    if (!parent && nodes.length) throw new Error("A mind map has one root");
    nodes.push({ id, label: label || " ", shape: nodes.length ? shape : "round", order: nodes.length });
    if (parent) edges.push({ from: parent.id, to: id, label: "", style: "solid", arrow: false });
    stack.push({ id, indent });
  }
  if (!nodes.length) throw new Error("The mind map is empty");
  return { kind: "flowchart", dir: "LR", nodes, edges, groups: [] };
}

// ---------- Sequence diagram ----------
const MSG_RE = /^([^\s\-<>+]+?)\s*(<<-->>|<<->>|-->>|->>|-->|->|--x|-x|--\)|-\))\s*([+-]?)\s*([^:]+?)\s*:\s*([\s\S]*)$/;

export function parseSequence(source) {
  const lines = String(source).split("\n").map((l) => l.replace(/%%.*$/, "").trim()).filter(Boolean).slice(1);
  const actors = [], byId = new Map(), events = [], open = [];
  let autonumber = false, n = 0;
  const actor = (id, label, kind = "participant") => {
    let a = byId.get(id);
    if (!a) { a = { id, label: cleanLabel(label ?? id), kind }; byId.set(id, a); actors.push(a); }
    else if (label != null) { a.label = cleanLabel(label); a.kind = kind; }
    return a;
  };
  for (const line of lines) {
    let m;
    if ((m = /^(participant|actor)\s+(.+?)(?:\s+as\s+(.+))?$/.exec(line))) { actor(m[2].trim(), m[3] ?? m[2].trim(), m[1]); continue; }
    if (/^autonumber\b/.test(line)) { autonumber = true; continue; }
    if (/^(?:activate|deactivate|create|destroy|box|title|accTitle|accDescr|links?|properties|details)\b/.test(line)) { if (/^box\b/.test(line)) open.push({ box: true }); continue; }
    if ((m = /^(loop|alt|opt|par|critical|break|rect|group)\b\s*(.*)$/.exec(line))) { const ev = { type: "block", kind: m[1], label: m[1] === "rect" ? "" : cleanLabel(m[2]) }; events.push(ev); open.push(ev); continue; }
    if ((m = /^(else|and|option)\b\s*(.*)$/.exec(line))) { events.push({ type: "divider", kind: m[1], label: cleanLabel(m[2]) }); continue; }
    if (line === "end") { const b = open.pop(); if (b && !b.box) events.push({ type: "end" }); continue; }
    if ((m = /^note\s+(left of|right of|over)\s+([^:]+?)\s*:\s*(.*)$/i.exec(line))) {
      const ids = m[2].split(",").map((s) => s.trim()).filter(Boolean); ids.forEach((id) => actor(id));
      events.push({ type: "note", place: m[1].toLowerCase(), actors: ids, text: cleanLabel(m[3]) });
      continue;
    }
    if ((m = MSG_RE.exec(line))) {
      const from = actor(m[1].trim()).id, to = actor(m[4].trim()).id;
      const arrow = m[2];
      events.push({ type: "message", from, to, text: (autonumber ? `${++n}. ` : "") + cleanLabel(m[5]),
        dashed: arrow.startsWith("--") || arrow.startsWith("<<--"), head: /x$/.test(arrow) ? "cross" : /\)$/.test(arrow) ? "open" : />>$/.test(arrow) ? "filled" : "none",
        both: arrow.startsWith("<<") });
      continue;
    }
    throw new Error("Unrecognised sequence line");
  }
  if (!actors.length) throw new Error("The sequence diagram has no participants");
  while (open.length) { if (!open.pop().box) events.push({ type: "end" }); }
  return { kind: "sequence", actors, events };
}

export function layoutSequence(seq, measure = approxMeasure) {
  const M = 16, HEAD_H = 38;
  const actors = seq.actors.map((a) => { const lines = wrapText(a.label, 150, measure); return { ...a, lines, w: Math.max(96, Math.max(...lines.map(measure)) + 28), h: Math.max(HEAD_H, lines.length * LINE_H + 16) }; });
  const idx = new Map(actors.map((a, i) => [a.id, i]));
  const gaps = actors.slice(1).map((a, i) => (actors[i].w + a.w) / 2 + 36);
  const need = (i, j, w) => { // the distance between lifelines i<j must be at least w
    const have = gaps.slice(i, j).reduce((s, g) => s + g, 0);
    if (have < w) gaps[j - 1] += w - have;
  };
  let selfRight = 0;
  for (const ev of seq.events) {
    if (ev.type === "message") {
      const i = idx.get(ev.from), j = idx.get(ev.to), w = Math.min(Math.max(...wrapText(ev.text, 260, measure).map(measure)), 260) + 36;
      if (i === j) { if (i < gaps.length) need(i, i + 1, w + 20); else selfRight = Math.max(selfRight, w + 20); }
      else need(Math.min(i, j), Math.max(i, j), w);
    }
  }
  const xs = []; let x = M + actors[0].w / 2 + 8;
  actors.forEach((a, i) => { xs.push(x); x += gaps[i] ?? 0; });
  const headH = Math.max(...actors.map((a) => a.h));
  let y = M + headH + 18;
  const rows = [], stack = [];
  const left = M + 4, right = xs.at(-1) + actors.at(-1).w / 2 + Math.max(selfRight, 0) + 4;
  for (const ev of seq.events) {
    if (ev.type === "message") {
      const i = idx.get(ev.from), j = idx.get(ev.to);
      const lines = wrapText(ev.text, i === j ? 220 : Math.max(120, Math.abs(xs[j] - xs[i]) - 24), measure);
      const textH = lines.length * 16;
      if (i === j) { rows.push({ ...ev, x1: xs[i], x2: xs[i], y: y + textH + 4, lines, self: true }); y += textH + 46; }
      else { rows.push({ ...ev, x1: xs[i], x2: xs[j], y: y + textH + 4, lines }); y += textH + 28; }
    } else if (ev.type === "note") {
      const ids = ev.actors.map((id) => idx.get(id));
      const lines = wrapText(ev.text, 200, measure);
      const w = Math.max(...lines.map(measure)) + 20, h = lines.length * 16 + 14;
      let nx;
      if (ev.place === "over") { const a = Math.min(...ids), b = Math.max(...ids); const span = xs[b] - xs[a]; const ww = Math.max(w, span + 40); nx = (xs[a] + xs[b]) / 2 - ww / 2; rows.push({ ...ev, x: nx, y, w: ww, h, lines }); }
      else if (ev.place === "left of") { nx = xs[ids[0]] - 12 - w; rows.push({ ...ev, x: nx, y, w, h, lines }); }
      else { nx = xs[ids[0]] + 12; rows.push({ ...ev, x: nx, y, w, h, lines }); }
      y += h + 14;
    } else if (ev.type === "block") {
      const r = { ...ev, y, depth: stack.length, dividers: [] }; rows.push(r); stack.push(r); y += 30;
    } else if (ev.type === "divider") {
      const top = stack.at(-1); if (top) top.dividers.push({ y: y, label: ev.label }); y += 26;
    } else if (ev.type === "end") {
      const top = stack.pop(); if (top) { top.y2 = y + 2; } y += 14;
    }
  }
  stack.forEach((b) => { b.y2 = y; });
  const contentLeft = Math.min(left, ...rows.filter((r) => r.type === "note").map((r) => r.x - 4));
  const contentRight = Math.max(right, ...rows.filter((r) => r.type === "note").map((r) => r.x + r.w + 4));
  const shift = contentLeft < M ? M - contentLeft : 0;
  const bottom = y + 8;
  const placedActors = actors.map((a, i) => ({ ...a, x: xs[i] + shift, y: M, h: headH }));
  rows.forEach((r) => {
    if ("x1" in r) { r.x1 += shift; r.x2 += shift; }
    if ("x" in r) r.x += shift;
    if (r.type === "block") { r.x = contentLeft + shift + r.depth * 8; r.w = contentRight - contentLeft - r.depth * 16; }
  });
  return { kind: "sequence", width: Math.ceil(contentRight + shift + M), height: Math.ceil(bottom + M), actors: placedActors, rows, lifelineBottom: bottom };
}

// ---------- Block diagrams ----------
// Owner 2026-12-02 (screen recording): pipelines and system overviews read best as stacked blocks with a title and a
// short description, a small arrow between rows, side-by-side boxes for parallel parts and a card grid for a layer of
// components, the way online assistants show them. A flowchart takes this form when the rows say everything its
// arrows say: no decisions, no labelled or looping links, every link going one row down, and rows that are either
// fan-out/fan-in or complete or one-to-one between neighbours. Anything else keeps the box-and-arrow drawing.
const ICON_WORDS = [
  ["mic", /\b(?:mic(?:rophone)?|voice input|speech input|record(?:ing)?)\b/i],
  ["speaker", /\b(?:speakers?|audio output|speaker output|playback|sound)\b/i],
  ["shield", /\b(?:secur\w*|permissions?|auth\w*|login|sign[- ]?in|privacy|safety|encrypt\w*)\b/i],
  ["database", /\b(?:databases?|db|sqlite|storage|vector (?:index|store|db)|index(?:es)?|cache)\b/i],
  ["brain", /\b(?:llm|language model|models?|inference|reasoning|ai|brain|neural)\b/i],
  ["memory", /\b(?:memory|history|context)\b/i],
  ["search", /\b(?:search\w*|retriev\w*|query|queries|rag|rerank\w*|lookup)\b/i],
  ["globe", /\b(?:web|internet|online|browser|research|website|http\w*|url)\b/i],
  ["file", /\b(?:files?|documents?|docs?|pdfs?|chunks?|text)\b/i],
  ["image", /\b(?:images?|vision|camera|photos?|video|media|pictures?)\b/i],
  ["tool", /\b(?:tools?|plugins?|integrations?|actions?)\b/i],
  ["agent", /\b(?:agents?|workflows?|orchestrat\w*|planner|automation)\b/i],
  ["cpu", /\b(?:cpu|gpu|hardware|ram|vram|compute|infrastructure)\b/i],
  ["server", /\b(?:servers?|backend|api|services?|engine)\b/i],
  ["chat", /\b(?:chat|messages?|ui|user interface|interface|front\s?end|app)\b/i],
  ["user", /\b(?:users?|client|customer|person|you)\b/i],
  ["settings", /\b(?:settings|config\w*|preferences)\b/i],
  ["output", /\b(?:output|result|response|answer|report)\b/i],
];
export function blockIcon(text = "") {
  for (const [name, re] of ICON_WORDS) if (re.test(text)) return name;
  return "";
}

// "Title<br/>detail" or "Title — detail" becomes a bold title over a quieter description.
export function splitBlockLabel(label = "") {
  const lines = String(label).split("\n").map((l) => l.trim()).filter(Boolean);
  if (lines.length > 1) return { title: lines[0], detail: lines.slice(1).join(" ") };
  const one = lines[0] || "";
  const m = /^(.{2,48}?)\s+[—–-]\s+(.+)$/.exec(one);
  return m ? { title: m[1], detail: m[2] } : { title: one, detail: "" };
}

export function blockLayout(graph, title = "") {
  if (!graph || !["TD", "TB", "LR"].includes(graph.dir)) return null;
  const nodes = graph.nodes, n = nodes.length;
  if (n < 2 || n > 32) return null;
  if (nodes.some((v) => v.shape === "diamond" || v.shape === "hexagon")) return null;
  const edges = graph.edges.filter((e) => e.style !== "invisible");
  if (edges.some((e) => e.label || e.from === e.to || e.both)) return null;
  const index = new Map(nodes.map((v, i) => [v.id, i]));
  const seen = new Set(), pairs = [];
  for (const e of edges) { const k = e.from + "\u0000" + e.to; if (!seen.has(k)) { seen.add(k); pairs.push([index.get(e.from), index.get(e.to)]); } }
  if (!pairs.length) return null;
  // Topological order (a cycle means it is not a pipeline) and longest-path rows.
  const indeg = new Array(n).fill(0), out = nodes.map(() => []);
  for (const [a, b] of pairs) { indeg[b]++; out[a].push(b); }
  const order = [], queue = nodes.map((_, i) => i).filter((i) => !indeg[i]);
  const left = [...indeg];
  while (queue.length) { const v = queue.shift(); order.push(v); for (const t of out[v]) if (!--left[t]) queue.push(t); }
  if (order.length < n) return null;
  const rank = new Array(n).fill(0);
  for (const v of order) for (const t of out[v]) rank[t] = Math.max(rank[t], rank[v] + 1);
  if (pairs.some(([a, b]) => rank[b] !== rank[a] + 1)) return null; // a link that skips a row
  const depth = Math.max(...rank) + 1;
  if (depth < 2 && n > 1) return null;
  let rows = Array.from({ length: depth }, () => []);
  nodes.forEach((v, i) => rows[rank[i]].push(i));
  if (rows.some((r) => !r.length || r.length > 8)) return null;
  for (let r = 0; r < depth - 1; r++) if (rows[r].some((i) => !out[i].length)) return null; // a dead end mid-flow
  for (let r = 0; r < depth - 1; r++) {
    const A = rows[r], B = rows[r + 1];
    if (A.length === 1 || B.length === 1) continue;
    const links = pairs.filter(([a, b]) => rank[a] === r && rank[b] === r + 1);
    if (links.length === A.length * B.length) continue; // every box feeds every box
    // One-to-one lanes: order the next row under its partners.
    if (A.length === B.length && links.length === A.length && A.every((a) => links.filter(([x]) => x === a).length === 1) && B.every((b) => links.filter(([, y]) => y === b).length === 1)) {
      rows[r + 1] = A.map((a) => links.find(([x]) => x === a)[1]);
      continue;
    }
    return null;
  }
  const grid = rows.some((r) => r.length >= 3);
  const groupLabel = (r) => {
    const g = nodes[r[0]].group;
    return g != null && r.length > 1 && r.every((i) => nodes[i].group === g) ? (graph.groups[g]?.label || "") : "";
  };
  const endpointShape = (v) => v.shape === "stadium" || v.shape === "round" || v.shape === "circle";
  let band = 0;
  rows = rows.map((r, ri) => {
    const single = r.length === 1;
    const end = single && (ri === 0 || ri === depth - 1) && depth >= 3 && endpointShape(nodes[r[0]]);
    const kind = end ? "endpoint" : single ? (grid ? "band" : "step") : r.length >= 3 ? "cards" : "parallel";
    const items = r.map((i) => {
      const { title: head, detail } = splitBlockLabel(nodes[i].label);
      return { id: nodes[i].id, title: head, detail, icon: kind === "endpoint" || kind === "cards" ? blockIcon(nodes[i].label) : "" };
    });
    return { kind, items, label: groupLabel(r), tone: kind === "band" ? band++ % 4 : 0 };
  });
  return { kind: "blocks", title, architecture: grid, rows };
}

// Parse and lay out any supported diagram; throws on syntax this engine does not draw.
export function buildDiagram(input, measure = approxMeasure, { blocks = true } = {}) {
  const { title, body: source } = splitFrontmatter(input);
  const kind = diagramKind(source);
  if (kind === "flowchart") {
    const graph = parseFlowchart(source);
    return (blocks && blockLayout(graph, title)) || { ...layoutFlowchart(graph, measure), title };
  }
  if (kind === "mindmap") return { ...layoutFlowchart(parseMindmap(source), measure), mindmap: true, title };
  if (kind === "sequence") return { ...layoutSequence(parseSequence(source), measure), title };
  const error = new Error(`“${kind}” diagrams are not drawn offline yet`); error.unsupported = true; throw error;
}

export const DIAGRAM_FONT = FONT;
export const DIAGRAM_LINE = LINE_H;
