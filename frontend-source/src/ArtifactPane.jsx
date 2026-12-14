import React, { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, CodeXml, Columns2, ExternalLink, Eye, FilePen, FileText, Globe, RotateCw, X } from "lucide-react";
import { PdfEditorPane } from "./PdfEditorPane.jsx";
import { PanelResizeHandle } from "./upgrade.jsx";
import { tabListKeyDown } from "./controls.jsx";

// Languages the pane can render. Everything else still opens, as code only.
const PREVIEWABLE = new Set(["html", "htm", "svg", "xml"]);
export function canPreview(lang, source = "") {
  const l = String(lang || "").toLowerCase();
  if (l === "xml") return /^\s*(<\?xml[^>]*>\s*)?<svg[\s>]/i.test(source);
  return PREVIEWABLE.has(l);
}

/** Show or hide the side panel (Ctrl+Shift+B, View > Toggle side panel). */
export function toggleSidePanel() {
  window.dispatchEvent(new Event("studio:side-panel"));
}

const TABS = [["code", "Code", CodeXml], ["sources", "Sources", Globe], ["files", "Files", FileText]];

// The panel's index: everything in this chat that can be looked at beside it.
function SidePanelIndex({ items, tab, setTab, onCode, onSource, onFile, onEditPdf }) {
  const list = items?.[tab] || [];
  const empty = { code: "Code from answers in this chat appears here.", sources: "Web pages an answer used appear here.", files: "Files you attached or the app created appear here." }[tab];
  return <div className="side-index">
    <div className="side-tabs" role="tablist" aria-label="Side panel sections" onKeyDown={tabListKeyDown}>
      {TABS.map(([key, text, Icon]) => <button key={key} type="button" role="tab" aria-selected={tab === key} tabIndex={tab === key ? 0 : -1} className={tab === key ? "is-active" : ""} onClick={() => setTab(key)}>
        <Icon size={14} aria-hidden="true" /><span>{text}</span>{items?.[key]?.length > 0 && <small>{items[key].length}</small>}
      </button>)}
    </div>
    <div className="side-list" role="tabpanel" aria-label={TABS.find(([k]) => k === tab)?.[1]}>
      {!list.length && <p className="side-empty">{empty}</p>}
      {tab === "code" && list.map(item => <button key={item.id} type="button" className="side-item" onClick={() => onCode(item)}>
        <CodeXml size={15} aria-hidden="true" /><span><strong>{(item.lang || "code").toUpperCase()} · {item.lines} {item.lines === 1 ? "line" : "lines"}</strong><small>{item.preview}</small></span>
      </button>)}
      {tab === "sources" && list.map((item, i) => <button key={item.id} type="button" className="side-item" onClick={() => onSource(item)} title="Open the recorded source">
        <span className="side-index-no" aria-hidden="true">{i + 1}</span><span><strong>{item.title}</strong><small>{item.domain}{item.excerpt ? " · " + item.excerpt : ""}</small></span><ExternalLink size={13} aria-hidden="true" />
      </button>)}
      {tab === "files" && list.map(item => <div key={item.path} className="side-file-row">{/\.pdf$/i.test(item.path) && onEditPdf && <button type="button" className="artifact-icon side-file-edit" onClick={() => onEditPdf(item.path)} title="Edit this PDF beside the chat" aria-label={`Edit ${item.name}`}><FilePen size={15} /></button>}<button type="button" className="side-item" onClick={() => onFile(item)} title={item.path}>
        <FileText size={15} aria-hidden="true" /><span><strong>{item.name}</strong><small>{item.from === "you" ? "You attached" : "From an answer"}</small></span><ExternalLink size={13} aria-hidden="true" />
      </button></div>)}
    </div>
  </div>;
}

/** Open a PDF in the editor pane beside the chat. */
export function openPdfEditor(path) {
  window.dispatchEvent(new CustomEvent("studio:pdf-editor", { detail: { path } }));
}

/** Ask the shell to show a code artifact beside the chat. */
export function openArtifact(detail) {
  window.dispatchEvent(new CustomEvent("studio:artifact", { detail }));
}

// The preview runs in an opaque-origin sandbox (no same-origin, no network): scripts may run
// inside HTML frames, but they cannot reach the app, the bridge, files, or the internet.
// SVG and XML previews run no scripts at all.
const CSP_BASE = "default-src 'none'; img-src data: blob:; media-src data: blob:; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; form-action 'none'";
const CSP = CSP_BASE + "; script-src 'unsafe-inline'";
const CSP_NO_SCRIPT = CSP_BASE + "; script-src 'none'";
export const isMarkupPreview = (lang) => { const l = String(lang || "").toLowerCase(); return l === "svg" || l === "xml"; };
const META_REFRESH = /<meta\b[^>]*http-equiv\s*=\s*["']?\s*refresh\b[^>]*>/gi;
export function previewDocument(lang, source) {
  const noScript = isMarkupPreview(lang);
  const meta = `<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${noScript ? CSP_NO_SCRIPT : CSP}"><meta name="viewport" content="width=device-width,initial-scale=1">`;
  const text = String(source || "").replace(META_REFRESH, "");
  if (noScript) {
    return `<!doctype html><html><head>${meta}<style>html,body{margin:0;height:100%;background:#fff}body{display:grid;place-items:center}svg{max-width:100%;max-height:100vh;height:auto}</style></head><body>${text}</body></html>`;
  }
  // Our own <head> comes first, so no comment or script in the source can displace the policy;
  // the parser folds the author's <html>/<head> into it.
  return `<!doctype html><html><head>${meta}</head>${text}`;
}

const VIEWS = [["preview", "Preview", Eye], ["code", "Code", CodeXml], ["split", "Split", Columns2]];

export function ArtifactPane({ chatId = "", onOpen, items = null, onOpenSource, onOpenFile, bridge = null }) {
  const [artifact, setArtifact] = useState(null);
  const [pdfPath, setPdfPath] = useState("");
  // A preview belongs to the chat it was opened from; another chat starts without it.
  const openedIn = useRef(chatId);
  useEffect(() => { const before = openedIn.current; openedIn.current = chatId; if (before && before !== chatId) setArtifact(null); }, [chatId]);
  const [indexOpen, setIndexOpen] = useState(false);
  const [tab, setTab] = useState("code");
  const shown = useRef(false);
  const [view, setView] = useState("preview");
  const [reload, setReload] = useState(0);
  const pane = useRef(null);
  const returnFocus = useRef(null);
  useEffect(() => {
    const show = (event) => {
      const d = event.detail || {};
      returnFocus.current = document.activeElement;
      setPdfPath("");
      setArtifact({ lang: String(d.lang || "").toLowerCase(), source: String(d.source || ""), title: d.title || "" });
      setView(canPreview(d.lang, d.source) ? "preview" : "code");
      setReload((n) => n + 1);
      onOpen?.();
      requestAnimationFrame(() => pane.current?.querySelector(".artifact-views [aria-checked=true]")?.focus());
    };
    const hide = () => { setArtifact(null); setIndexOpen(false); setPdfPath(""); };
    const editPdf = (event) => {
      const p = String(event.detail?.path || "");
      if (!p) return;
      returnFocus.current = document.activeElement;
      setPdfPath(p);
      onOpen?.();
    };
    window.addEventListener("studio:pdf-editor", editPdf);
    // Ctrl+Shift+B: open the index (or close whatever the panel shows).
    const toggle = () => {
      if (shown.current) { setArtifact(null); setIndexOpen(false); setPdfPath(""); const back = returnFocus.current; if (back && document.contains(back)) requestAnimationFrame(() => back.focus()); return; }
      returnFocus.current = document.activeElement;
      setIndexOpen(true);
      onOpen?.();
      requestAnimationFrame(() => pane.current?.querySelector(".side-tabs [aria-selected=true]")?.focus());
    };
    window.addEventListener("studio:artifact", show);
    window.addEventListener("studio:artifact-close", hide);
    window.addEventListener("studio:side-panel", toggle);
    return () => { window.removeEventListener("studio:artifact", show); window.removeEventListener("studio:artifact-close", hide); window.removeEventListener("studio:side-panel", toggle); window.removeEventListener("studio:pdf-editor", editPdf); };
  }, [onOpen]);
  shown.current = !!artifact || indexOpen || !!pdfPath;
  const previewable = artifact && canPreview(artifact.lang, artifact.source);
  const doc = useMemo(() => (previewable ? previewDocument(artifact.lang, artifact.source) : ""), [artifact, previewable]);
  const close = () => {
    setArtifact(null);
    setIndexOpen(false);
    const back = returnFocus.current;
    if (back && document.contains(back)) requestAnimationFrame(() => back.focus());
  };
  if (pdfPath) return (
    <aside ref={pane} className="artifact-pane pdf-pane" aria-label="PDF editor"
      onKeyDown={(e) => { if (e.key === "Escape" && !e.defaultPrevented) { e.preventDefault(); setPdfPath(""); const back = returnFocus.current; if (back && document.contains(back)) requestAnimationFrame(() => back.focus()); } }}>
      <PanelResizeHandle variable="--artifact-width" storageKey="artifactWidth" min={440} max={1100} side="left" />
      <PdfEditorPane key={pdfPath} bridge={bridge} path={pdfPath} onClose={() => setPdfPath("")} />
    </aside>
  );
  if (!artifact && indexOpen) return (
    <aside ref={pane} className="artifact-pane side-panel" aria-label="Side panel"
      onKeyDown={(e) => { if (e.key === "Escape" && !e.defaultPrevented) { e.preventDefault(); close(); } }}>
      <PanelResizeHandle variable="--artifact-width" storageKey="artifactWidth" min={440} max={1100} side="left" />
      <header className="artifact-header">
        <div className="artifact-title"><strong>This chat</strong><small>Code, sources and files</small></div>
        <button type="button" className="artifact-icon" onClick={close} title="Close side panel (Ctrl+Shift+B)" aria-label="Close side panel"><X size={16} /></button>
      </header>
      <SidePanelIndex items={items} tab={tab} setTab={setTab}
        onCode={(item) => { setArtifact({ lang: item.lang, source: item.source, title: "", fromIndex: true }); setView(canPreview(item.lang, item.source) ? "preview" : "code"); setReload((n) => n + 1); }}
        onSource={(item) => onOpenSource?.(item)} onFile={(item) => onOpenFile?.(item)} onEditPdf={(p) => setPdfPath(p)} />
    </aside>
  );
  if (!artifact) return null;
  const views = previewable ? VIEWS : VIEWS.filter(([v]) => v === "code");
  const lines = artifact.source.split("\n").length;
  const label = (artifact.lang || "code").toUpperCase();
  return (
    <aside ref={pane} className={"artifact-pane view-" + view} aria-label="Code preview"
      onKeyDown={(e) => { if (e.key === "Escape" && !e.defaultPrevented) { e.preventDefault(); close(); } }}>
      <PanelResizeHandle variable="--artifact-width" storageKey="artifactWidth" min={440} max={1100} side="left" />
      <header className="artifact-header">
        {artifact.fromIndex && <button type="button" className="artifact-icon" onClick={() => { setArtifact(null); setIndexOpen(true); }} title="Back to this chat’s code, sources and files" aria-label="Back to the side panel list"><ArrowLeft size={16} /></button>}
        <div className="artifact-title">
          <strong>{artifact.title || (previewable ? "Live preview" : "Code")}</strong>
          <small>{label} · {lines} {lines === 1 ? "line" : "lines"}{previewable ? " · sandboxed, offline" : ""}</small>
        </div>
        <div className="artifact-views" role="radiogroup" aria-label="Pane layout"
          onKeyDown={(e) => {
            const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
            if (!step) return;
            e.preventDefault();
            const order = views.map(([v]) => v), next = order[(order.indexOf(view) + step + order.length) % order.length];
            setView(next); e.currentTarget.querySelector(`[data-view="${next}"]`)?.focus();
          }}>
          {views.map(([v, text, Icon]) => (
            <button key={v} type="button" role="radio" data-view={v} aria-checked={view === v} tabIndex={view === v ? 0 : -1}
              className={view === v ? "is-active" : ""} onClick={() => setView(v)} title={text}>
              <Icon size={14} aria-hidden="true" /><span>{text}</span>
            </button>
          ))}
        </div>
        {previewable && <button type="button" className="artifact-icon" onClick={() => setReload((n) => n + 1)} title="Reload preview" aria-label="Reload preview"><RotateCw size={15} /></button>}
        <button type="button" className="artifact-icon" onClick={close} title="Close preview (Esc)" aria-label="Close preview"><X size={16} /></button>
      </header>
      <div className="artifact-body">
        {previewable && view !== "code" && (
          <iframe key={reload} className="artifact-frame" title={`${label} preview`} sandbox={isMarkupPreview(artifact.lang) ? "" : "allow-scripts"} referrerPolicy="no-referrer" srcDoc={doc} />
        )}
        {view !== "preview" && (
          <pre className="artifact-code" tabIndex={0} aria-label={`${label} source`}><code>{artifact.source}</code></pre>
        )}
      </div>
    </aside>
  );
}
