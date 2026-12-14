// PDF editor pane (2026-12-14): the PDF beside the chat, edited by clicking it. Every edit is a new version kept by
// pdf_editor.py, so Undo, Redo and the history list never touch the original file. Positions come from the page
// itself: the text boxes drawn here are the PDF's own text (or the OCR of a scanned page), in page points.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, FileOutput, FilePlus2, ImagePlus, Redo2, RotateCw, Save, Trash2, Type, Undo2, X } from "lucide-react";
import { SelectField } from "./controls.jsx";
import { showToast } from "./product.jsx";
import "./pdf-editor.css";
import { PDF_EDITOR_EVENT } from "./pdfEditorCore.js";

export { PDF_EDITOR_EVENT };
let sequence = 0;

const fileUrl = (path = "") => (/^(file|data|blob|https?):/i.test(path) ? path
  : "file:///" + path.replace(/\\/g, "/").split("/").map((part, i) => (i === 0 ? part : encodeURIComponent(part))).join("/"));

/** One request to the editor; work on the PDF answers later with a pdfEditor event carrying the same req id. */
export function pdfRequest(bridge, op, args = {}) {
  return new Promise((resolve, reject) => {
    if (!bridge?.pdfEditor) return reject(new Error("Editing a PDF needs the desktop app."));
    const req = `pdf${Date.now().toString(36)}${++sequence}`;
    const immediate = op === "pickImage" || op === "pickPdfs";
    let timer = null;
    const done = () => { clearTimeout(timer); window.removeEventListener(PDF_EDITOR_EVENT, onEvent); };
    const onEvent = (event) => {
      const d = event.detail || {};
      if (d.req !== req) return;
      done();
      d.ok === false ? reject(new Error(d.error || "That didn’t work.")) : resolve(d.value);
    };
    if (!immediate) {
      window.addEventListener(PDF_EDITOR_EVENT, onEvent);
      timer = setTimeout(() => { done(); reject(new Error("Offline Studio did not answer in time.")); }, 120000);
    }
    try {
      bridge.pdfEditor(JSON.stringify({ op, req, ...args }), (raw) => {
        let r;
        try { r = JSON.parse(raw); } catch { done(); return reject(new Error("Offline Studio answered in an unexpected way.")); }
        if (r?.ok === false) { done(); return reject(new Error(r.error || "That didn’t work.")); }
        if (immediate) resolve(r);
      });
    } catch (e) { done(); reject(e); }
  });
}

const box = (rect, scale) => ({ left: rect[0] * scale, top: rect[1] * scale, width: Math.max(4, (rect[2] - rect[0]) * scale), height: Math.max(4, (rect[3] - rect[1]) * scale) });

export function PdfEditorPane({ bridge, path, onClose }) {
  const [doc, setDoc] = useState(null);
  const [pageNo, setPageNo] = useState(1);
  const [page, setPage] = useState(null);
  const [busy, setBusy] = useState("Opening the PDF…");
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null); // a span being edited
  const [draft, setDraft] = useState("");
  const [mode, setMode] = useState(null); // {kind:"picture", image} or {kind:"text"}
  const [drag, setDrag] = useState(null);
  const [typing, setTyping] = useState(null); // {x, y} for new text
  const [width, setWidth] = useState(480);
  const stage = useRef(null);
  const input = useRef(null);

  const run = useCallback(async (label, op, args) => {
    setBusy(label); setError("");
    try { return await pdfRequest(bridge, op, args); }
    catch (e) { setError(e.message); return null; }
    finally { setBusy(""); }
  }, [bridge]);

  useEffect(() => {
    let live = true;
    (async () => {
      const state = await run("Opening the PDF…", "open", { path });
      if (live && state) { setDoc(state); setPageNo(1); }
    })();
    return () => { live = false; };
  }, [path, run]);

  const total = doc?.pages?.length || 0;
  const scanned = !!doc?.pages?.[pageNo - 1]?.scanned;
  useEffect(() => {
    if (!doc) return;
    let live = true;
    setSelected(null); setTyping(null);
    (async () => {
      const value = await run(scanned ? "Reading the scanned page…" : "Loading page…", "page", { id: doc.id, page: Math.min(pageNo, doc.pages.length), dpi: 120 });
      if (live && value) setPage(value);
    })();
    return () => { live = false; };
  }, [doc, pageNo, scanned, run]);

  useEffect(() => {
    const el = stage.current;
    if (!el) return undefined;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(240, entry.contentRect.width - 24)));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  useEffect(() => { if (selected || typing) requestAnimationFrame(() => input.current?.focus()); }, [selected, typing]);

  const scale = page ? Math.min(2, width / page.width) : 1;
  const edit = async (label, edit) => {
    const state = await run(label, "apply", { id: doc.id, edit: { page: pageNo, ...edit } });
    if (state) { setDoc(state); setPageNo((n) => Math.min(n, state.pages.length)); }
    setSelected(null); setTyping(null); setMode(null); setDrag(null);
    return state;
  };
  const step = async (op, label, extra = {}) => {
    const state = await run(label, op, { id: doc.id, ...extra });
    if (state) { setDoc(state); setPageNo((n) => Math.min(n, state.pages.length)); }
  };
  const saveCopy = async (pages) => {
    const value = await run(pages ? "Saving the page…" : "Saving a copy…", pages ? "extract" : "save", { id: doc.id, pages });
    if (value?.path) showToast(pages ? `Page saved as ${value.path.split(/[\\/]/).pop()}` : `Saved as ${value.path.split(/[\\/]/).pop()}`, { label: "Open", run: () => bridge?.openFile?.(value.path) });
  };
  const pickPicture = async () => {
    const r = await run("", "pickImage");
    if (r?.path) setMode({ kind: "picture", image: r.path });
  };
  const addPdfs = async () => {
    const r = await run("", "pickPdfs");
    if (r?.paths?.length) await edit("Adding the PDFs…", { type: "merge", paths: r.paths });
  };
  const point = (event) => {
    const r = event.currentTarget.getBoundingClientRect();
    return [(event.clientX - r.left) / scale, (event.clientY - r.top) / scale];
  };
  const onDown = (event) => {
    if (mode?.kind === "picture") { const p = point(event); setDrag({ from: p, to: p }); event.preventDefault(); }
    else if (mode?.kind === "text") { const [x, y] = point(event); setTyping({ x, y }); setDraft(""); setMode(null); }
    else { setSelected(null); setTyping(null); }
  };
  const onMove = (event) => { if (drag) setDrag({ ...drag, to: point(event) }); };
  const onUp = () => {
    if (!drag) return;
    const [a, b] = [drag.from, drag.to];
    const rect = [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])];
    if (rect[2] - rect[0] < 12 || rect[3] - rect[1] < 12) { // a click: a picture of the usual size centred there
      rect[0] = a[0] - 70; rect[1] = a[1] - 35; rect[2] = a[0] + 70; rect[3] = a[1] + 35;
    }
    edit("Placing the picture…", { type: "place_image", image: mode.image, rect });
  };
  const versions = doc?.versions || [];

  return <div className="pdf-editor" onKeyDown={(e) => { if (e.key === "Escape" && (selected || mode || typing)) { e.preventDefault(); e.stopPropagation(); setSelected(null); setMode(null); setTyping(null); setDrag(null); } }}>
    <header className="artifact-header pdf-editor-header">
      <div className="artifact-title">
        <strong title={doc?.source}>{doc?.name || "PDF"}</strong>
        <small>{total ? `${total} page${total === 1 ? "" : "s"} · ${doc.at ? `${doc.at} edit${doc.at === 1 ? "" : "s"}` : "original"} · the original file stays unchanged` : "Opening…"}</small>
      </div>
      <button type="button" className="artifact-icon" disabled={!doc || !doc.at || !!busy} onClick={() => step("undo", "Undoing…")} title="Undo (Ctrl+Z)" aria-label="Undo"><Undo2 size={15} /></button>
      <button type="button" className="artifact-icon" disabled={!doc || doc.at >= versions.length - 1 || !!busy} onClick={() => step("redo", "Redoing…")} title="Redo" aria-label="Redo"><Redo2 size={15} /></button>
      <SelectField className="pdf-history" aria-label="Version history" value={doc?.at ?? 0} disabled={!doc || versions.length < 2 || !!busy}
        onChange={(e) => step("restore", "Restoring…", { version: Number(e.target.value) })}>
        {(versions.length ? versions : [{ n: 0 }]).map((v) => <option key={v.n} value={v.n}>{v.n ? `${v.n}. ${v.label}` : "Original"}</option>)}
      </SelectField>
      <button type="button" className="text-action pdf-save" disabled={!doc || !!busy} onClick={() => saveCopy(null)} title="Save this version as a new PDF"><Save size={14} />Save copy</button>
      <button type="button" className="artifact-icon" onClick={onClose} title="Close the PDF (Esc)" aria-label="Close the PDF editor"><X size={16} /></button>
    </header>
    <div className="pdf-toolbar" role="toolbar" aria-label="Page tools">
      <button type="button" className="artifact-icon" disabled={pageNo <= 1} onClick={() => setPageNo(pageNo - 1)} aria-label="Previous page" title="Previous page"><ChevronLeft size={15} /></button>
      <span className="pdf-page-no" aria-live="polite">{total ? `${pageNo} / ${total}` : "–"}</span>
      <button type="button" className="artifact-icon" disabled={pageNo >= total} onClick={() => setPageNo(pageNo + 1)} aria-label="Next page" title="Next page"><ChevronRight size={15} /></button>
      <span className="pdf-sep" aria-hidden="true" />
      <button type="button" className="artifact-icon" disabled={!doc || !!busy} onClick={() => edit("Rotating…", { type: "rotate", degrees: 90 })} title="Rotate this page" aria-label="Rotate this page"><RotateCw size={15} /></button>
      <button type="button" className="artifact-icon" disabled={!doc || pageNo <= 1 || !!busy} onClick={async () => { if (await edit("Moving the page…", { type: "move_page", to: pageNo - 1 })) setPageNo(pageNo - 1); }} title="Move this page earlier" aria-label="Move this page earlier"><ArrowUp size={15} /></button>
      <button type="button" className="artifact-icon" disabled={!doc || pageNo >= total || !!busy} onClick={async () => { if (await edit("Moving the page…", { type: "move_page", to: pageNo + 1 })) setPageNo(pageNo + 1); }} title="Move this page later" aria-label="Move this page later"><ArrowDown size={15} /></button>
      <button type="button" className="artifact-icon" disabled={!doc || total < 2 || !!busy} onClick={() => edit("Deleting the page…", { type: "delete_pages", pages: [pageNo] })} title="Delete this page (Undo brings it back)" aria-label="Delete this page"><Trash2 size={15} /></button>
      <button type="button" className="artifact-icon" disabled={!doc || !!busy} onClick={() => saveCopy([pageNo])} title="Save this page as its own PDF" aria-label="Save this page as its own PDF"><FileOutput size={15} /></button>
      <button type="button" className="artifact-icon" disabled={!doc || !!busy} onClick={addPdfs} title="Add PDFs at the end" aria-label="Add PDFs at the end"><FilePlus2 size={15} /></button>
      <span className="pdf-sep" aria-hidden="true" />
      <button type="button" className={"artifact-icon" + (mode?.kind === "picture" ? " is-active" : "")} disabled={!doc || !!busy} onClick={pickPicture} title="Add a picture, photo, signature or stamp" aria-label="Add a picture, photo, signature or stamp"><ImagePlus size={15} /></button>
      <button type="button" className={"artifact-icon" + (mode?.kind === "text" ? " is-active" : "")} disabled={!doc || !!busy} onClick={() => setMode(mode?.kind === "text" ? null : { kind: "text" })} title="Add text: click where it goes" aria-label="Add text"><Type size={15} /></button>
    </div>
    {mode?.kind === "picture" && <div className="pdf-hint" role="status">
      <span>Drag a box on the page where <b>{mode.image.split(/[\\/]/).pop()}</b> goes, or click to place it.</span>
      <button type="button" className="text-action" onClick={() => edit("Finding a box for it…", { type: "place_image", image: mode.image, where: "box" })}>Put it in a box on this page</button>
      <button type="button" className="text-action" onClick={() => setMode(null)}>Cancel</button>
    </div>}
    {mode?.kind === "text" && <div className="pdf-hint" role="status"><span>Click where the text goes.</span><button type="button" className="text-action" onClick={() => setMode(null)}>Cancel</button></div>}
    {error && <div className="pdf-error" role="alert"><span>{error}</span><button type="button" className="artifact-icon" onClick={() => setError("")} aria-label="Dismiss"><X size={14} /></button></div>}
    <div className="pdf-stage" ref={stage}>
      {busy && <div className="pdf-busy" role="status">{busy}</div>}
      {page && <div className={"pdf-page" + (mode ? " is-placing" : "")} style={{ width: page.width * scale, height: page.height * scale }}
        onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp}>
        <img src={fileUrl(page.image)} alt={`Page ${page.n}`} draggable={false} width={page.width * scale} height={page.height * scale} />
        {!mode && page.spans.map((span, i) => <button key={i} type="button" className={"pdf-span" + (selected?.i === i ? " is-selected" : "")}
          style={box(span.rect, scale)} title={span.text} aria-label={`Edit “${span.text}”`}
          onMouseDown={(e) => e.stopPropagation()} onClick={() => { setSelected({ ...span, i }); setDraft(span.text); setTyping(null); }} />)}
        {drag && <div className="pdf-drag" style={box([Math.min(drag.from[0], drag.to[0]), Math.min(drag.from[1], drag.to[1]), Math.max(drag.from[0], drag.to[0]), Math.max(drag.from[1], drag.to[1])], scale)} />}
        {selected && <form className="pdf-inline" style={{ left: selected.rect[0] * scale, top: selected.rect[1] * scale - 2 }}
          onMouseDown={(e) => e.stopPropagation()}
          onSubmit={(e) => { e.preventDefault(); if (draft.trim() && draft !== selected.text) edit("Changing the text…", { type: "edit_text", old: selected.text, new: draft, rect: selected.rect, kind: selected.kind }); else setSelected(null); }}>
          <input ref={input} value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="New text"
            style={{ fontSize: Math.max(12, Math.min(22, (selected.size || 11) * scale)), width: Math.max(180, (selected.rect[2] - selected.rect[0]) * scale + 40) }} />
          <div className="pdf-inline-actions">
            <button type="submit" className="text-action">Replace</button>
            <button type="button" className="text-action" onClick={() => edit("Removing the text…", { type: "delete_text", old: selected.text, rect: selected.rect, kind: selected.kind })}>Remove</button>
            <button type="button" className="text-action" onClick={() => edit("Blacking it out…", { type: "delete_text", mode: "redact", old: selected.text, rect: selected.rect, kind: selected.kind })}>Black out</button>
          </div>
        </form>}
        {typing && <form className="pdf-inline" style={{ left: typing.x * scale, top: typing.y * scale - 14 }} onMouseDown={(e) => e.stopPropagation()}
          onSubmit={(e) => { e.preventDefault(); if (draft.trim()) edit("Adding the text…", { type: "add_text", text: draft, x: typing.x, y: typing.y + 4, size: 11 }); }}>
          <input ref={input} value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Text to add" placeholder="Type, then Enter" style={{ width: 200 }} />
        </form>}
      </div>}
      {page && !page.spans.length && !mode && !busy && <p className="pdf-note">{scanned ? "No readable text was found on this scanned page." : "This page has no text to edit. You can still add pictures and text."}</p>}
    </div>
  </div>;
}
