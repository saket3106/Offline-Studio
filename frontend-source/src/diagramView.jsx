import React, { useMemo, useRef, useState } from "react";
import { Check, Code2, Copy, Download, Network } from "lucide-react";
import { buildDiagram, edgePath, approxMeasure, DIAGRAM_FONT, DIAGRAM_LINE } from "./diagram.js";

// Canvas text metrics when a DOM is present (labels fit their boxes); the estimate otherwise.
let canvasMeasure = null;
function measurer() {
  if (canvasMeasure !== null) return canvasMeasure || approxMeasure;
  try {
    const ctx = typeof document !== "undefined" && document.createElement("canvas").getContext("2d");
    if (ctx && typeof ctx.measureText === "function" && ctx.measureText("abc").width > 0) {
      const family = getComputedStyle(document.body).fontFamily || "sans-serif";
      ctx.font = `500 ${DIAGRAM_FONT}px ${family}`;
      const cache = new Map();
      canvasMeasure = (t) => { const s = String(t); let w = cache.get(s); if (w == null) { w = Math.ceil(ctx.measureText(s).width) + 1; if (cache.size < 2000) cache.set(s, w); } return w; };
      return canvasMeasure;
    }
  } catch { /* fall through */ }
  canvasMeasure = false;
  return approxMeasure;
}

const KIND_LABEL = { flowchart: "Flowchart", sequence: "Sequence", mindmap: "Mind map" };

function Lines({ lines, x, y, lineHeight = DIAGRAM_LINE, className }) {
  const top = y - ((lines.length - 1) * lineHeight) / 2;
  return <text className={className} x={x} y={top} textAnchor="middle" dominantBaseline="central">
    {lines.map((l, i) => <tspan key={i} x={x} y={top + i * lineHeight}>{l}</tspan>)}
  </text>;
}

function NodeShape({ n }) {
  const x = n.x - n.w / 2, y = n.y - n.h / 2;
  if (n.shape === "diamond") return <polygon className="dg-node" points={`${n.x},${y} ${x + n.w},${n.y} ${n.x},${y + n.h} ${x},${n.y}`} />;
  if (n.shape === "circle") return <circle className="dg-node" cx={n.x} cy={n.y} r={n.w / 2} />;
  if (n.shape === "hexagon") return <polygon className="dg-node" points={`${x + 12},${y} ${x + n.w - 12},${y} ${x + n.w},${n.y} ${x + n.w - 12},${y + n.h} ${x + 12},${y + n.h} ${x},${n.y}`} />;
  const r = n.shape === "stadium" ? n.h / 2 : n.shape === "round" ? 14 : n.shape === "database" ? 10 : 9;
  return <>
    <rect className="dg-node" x={x} y={y} width={n.w} height={n.h} rx={r} />
    {n.shape === "subroutine" && <path className="dg-node-line" d={`M${x + 7},${y} V${y + n.h} M${x + n.w - 7},${y} V${y + n.h}`} />}
    {n.shape === "database" && <path className="dg-node-line" d={`M${x},${y + 8} Q${n.x},${y + 18} ${x + n.w},${y + 8}`} />}
  </>;
}

function Flowchart({ d, uid }) {
  return <>
    <defs>
      <marker id={`${uid}-arrow`} viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="10" markerHeight="10" orient="auto-start-reverse"><path className="dg-arrowhead" d="M0,0 L10,5 L0,10 z" /></marker>
    </defs>
    <g className="dg-edges">
      {d.edges.map((e, i) => <path key={i} className={`dg-edge dg-${e.style}`} d={edgePath(e)} markerEnd={e.arrow ? `url(#${uid}-arrow)` : undefined} markerStart={e.both ? `url(#${uid}-arrow)` : undefined} />)}
    </g>
    <g className="dg-nodes">
      {d.nodes.map((n) => <g key={n.id} className={`dg-shape dg-${n.shape}`}><NodeShape n={n} /><Lines className="dg-label" lines={n.lines} x={n.x} y={n.y} /></g>)}
    </g>
    <g className="dg-edge-labels">
      {d.edges.filter((e) => e.labelBox).map((e, i) => { const b = e.labelBox; return <g key={i}><rect className="dg-edge-label-bg" x={b.x - b.w / 2} y={b.y - b.h / 2} width={b.w} height={b.h} rx={5} /><Lines className="dg-edge-label" lines={b.lines} x={b.x} y={b.y} lineHeight={16} /></g>; })}
    </g>
  </>;
}

function Sequence({ d, uid }) {
  return <>
    <defs>
      <marker id={`${uid}-filled`} viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="10" markerHeight="10" orient="auto-start-reverse"><path className="dg-arrowhead" d="M0,0 L10,5 L0,10 z" /></marker>
      <marker id={`${uid}-open`} viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="10" markerHeight="10" orient="auto-start-reverse"><path className="dg-edge" d="M0,0 L10,5 L0,10" fill="none" /></marker>
      <marker id={`${uid}-cross`} viewBox="0 0 10 10" refX="5" refY="5" markerUnits="userSpaceOnUse" markerWidth="11" markerHeight="11" orient="auto"><path className="dg-edge" d="M1,1 L9,9 M9,1 L1,9" /></marker>
    </defs>
    {d.rows.filter((r) => r.type === "block").map((b, i) => <g key={"b" + i} className="dg-block">
      <rect className="dg-block-frame" x={b.x} y={b.y} width={b.w} height={(b.y2 ?? b.y + 30) - b.y} rx={8} />
      <text className="dg-block-kind" x={b.x + 10} y={b.y + 15} dominantBaseline="central">{b.kind}{b.label ? <tspan className="dg-block-label">{"  " + b.label}</tspan> : null}</text>
      {b.dividers.map((v, j) => <g key={j}><line className="dg-block-divider" x1={b.x} x2={b.x + b.w} y1={v.y + 4} y2={v.y + 4} />{v.label && <text className="dg-block-label" x={b.x + 10} y={v.y + 16} dominantBaseline="central">{v.label}</text>}</g>)}
    </g>)}
    {d.actors.map((a) => <line key={"l" + a.id} className="dg-lifeline" x1={a.x} x2={a.x} y1={a.y + a.h} y2={d.lifelineBottom} />)}
    {d.actors.map((a) => <g key={"a" + a.id} className="dg-shape"><rect className="dg-node dg-actor" x={a.x - a.w / 2} y={a.y} width={a.w} height={a.h} rx={9} /><Lines className="dg-label dg-actor-label" lines={a.lines} x={a.x} y={a.y + a.h / 2} /></g>)}
    {d.rows.map((r, i) => {
      if (r.type === "note") return <g key={i}><rect className="dg-note" x={r.x} y={r.y} width={r.w} height={r.h} rx={6} /><Lines className="dg-note-text" lines={r.lines} x={r.x + r.w / 2} y={r.y + r.h / 2} lineHeight={16} /></g>;
      if (r.type !== "message") return null;
      const head = r.head === "none" ? undefined : `url(#${uid}-${r.head})`;
      const textY = r.y - 8 - (r.lines.length - 1) * 16;
      if (r.self) {
        const top = r.y - 6;
        return <g key={i}><path className={`dg-edge${r.dashed ? " dg-dotted" : ""}`} d={`M${r.x1},${top} H${r.x1 + 34} V${top + 22} H${r.x1 + 2}`} markerEnd={head} fill="none" />
          <text className="dg-message" x={r.x1 + 42} y={textY} dominantBaseline="auto">{r.lines.map((l, j) => <tspan key={j} x={r.x1 + 42} dy={j ? 16 : 0}>{l}</tspan>)}</text></g>;
      }
      const dir = r.x2 > r.x1 ? 1 : -1, mx = (r.x1 + r.x2) / 2;
      return <g key={i}><line className={`dg-edge${r.dashed ? " dg-dotted" : ""}`} x1={r.x1 + dir * 2} x2={r.x2 - dir * 3} y1={r.y} y2={r.y} markerEnd={head} markerStart={r.both ? head : undefined} />
        <text className="dg-message" x={mx} y={textY} textAnchor="middle">{r.lines.map((l, j) => <tspan key={j} x={mx} dy={j ? 16 : 0}>{l}</tspan>)}</text></g>;
    })}
  </>;
}

let diagramSeq = 0;

export function DiagramBlock({ source, streaming = false, onCopy, onSave }) {
  const [view, setView] = useState("diagram");
  const [copied, setCopied] = useState(false);
  const svgRef = useRef(null);
  const uid = useMemo(() => "dg" + (++diagramSeq), []);
  const built = useMemo(() => {
    if (streaming) return null;
    try { return { d: buildDiagram(source, measurer()) }; } catch (error) { return { error }; }
  }, [source, streaming]);
  const d = built?.d;
  const title = d ? (d.mindmap ? KIND_LABEL.mindmap : KIND_LABEL[d.kind]) : "Diagram";
  const copy = async () => { if (await onCopy?.(source)) { setCopied(true); window.setTimeout(() => setCopied(false), 1400); } };
  const saveSvg = () => {
    const svg = svgRef.current; if (!svg) return;
    const clone = svg.cloneNode(true);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    // Inline the theme colours so the file looks the same outside the app.
    const style = document.createElementNS("http://www.w3.org/2000/svg", "style");
    const cs = getComputedStyle(svg);
    style.textContent = [".dg-node{fill:" + cs.getPropertyValue("--dg-node-bg") + ";stroke:" + cs.getPropertyValue("--dg-stroke") + "}",
      "text{fill:" + cs.getPropertyValue("--dg-text") + ";font:13px sans-serif}", ".dg-edge,.dg-lifeline,.dg-block-frame,.dg-node-line{fill:none;stroke:" + cs.getPropertyValue("--dg-edge") + "}",
      ".dg-arrowhead{fill:" + cs.getPropertyValue("--dg-edge") + "}", ".dg-dotted,.dg-lifeline{stroke-dasharray:5 4}", ".dg-note{fill:" + cs.getPropertyValue("--dg-note-bg") + "}",
      ".dg-edge-label-bg{fill:" + cs.getPropertyValue("--dg-canvas") + "}"].join("\n");
    clone.insertBefore(style, clone.firstChild);
    onSave?.("diagram.svg", new XMLSerializer().serializeToString(clone));
  };
  const header = <div className="code-block-header diagram-header">
    <span className="code-lang-tag diagram-tag"><Network size={13} aria-hidden="true" />{title}</span>
    <div className="code-toolbar-actions">
      {d && <button type="button" className="code-copy-btn" aria-pressed={view === "code"} onClick={() => setView((v) => v === "code" ? "diagram" : "code")} title={view === "code" ? "Show diagram" : "Show diagram source"} aria-label={view === "code" ? "Show diagram" : "Show diagram source"}>{view === "code" ? <Network size={14} aria-hidden="true" /> : <Code2 size={14} aria-hidden="true" />}</button>}
      <button type="button" className="code-copy-btn" onClick={copy} aria-label={copied ? "Diagram source copied" : "Copy diagram source"} title="Copy diagram source">{copied ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}<span>{copied ? "Copied" : "Copy"}</span></button>
      {d && view === "diagram" && <button type="button" className="code-copy-btn" onClick={saveSvg} aria-label="Download diagram as SVG" title="Download as SVG"><Download size={14} aria-hidden="true" /></button>}
    </div>
  </div>;
  if (streaming) return <div className="code-block diagram-block diagram-pending" role="status">{header}<div className="diagram-placeholder"><span className="activity-spinner" aria-hidden="true" />Drawing diagram…</div></div>;
  if (!d || view === "code") return <div className="code-block diagram-block">
    {header}
    {!d && <div className="diagram-note" role="note">{built?.error?.unsupported ? built.error.message + "; showing its source." : "This diagram could not be drawn; showing its source."}</div>}
    <pre tabIndex={0} aria-label="Diagram source"><code>{source}</code></pre>
  </div>;
  const minWidth = Math.min(d.width, Math.max(320, d.width * 0.62));
  return <div className="code-block diagram-block">
    {header}
    <div className="diagram-scroll" tabIndex={0} aria-label={`${title} diagram, scroll for more`}>
      <svg ref={svgRef} className="diagram-svg" role="img" aria-label={`${title} diagram`} viewBox={`0 0 ${d.width} ${d.height}`} width={d.width} style={{ maxWidth: "100%", minWidth }} preserveAspectRatio="xMidYMin meet">
        {d.kind === "sequence" ? <Sequence d={d} uid={uid} /> : <Flowchart d={d} uid={uid} />}
      </svg>
    </div>
  </div>;
}
