// Images page (parity Phase 4, brief §8.1–8.3): Explore / Templates / My images over the local FLUX pipeline.
// Templates are original and offline (src/data/image_templates/*.json). Card previews are rendered locally with
// the bundled FLUX model (tools/make_template_thumbs.py, DPR-matched 512/1024/2048 WebP); until they load the card shows a gradient. Nothing is downloaded. Generation goes through the same chat route as
// Image Studio, so progress, metadata and the Library keep working unchanged.
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Camera, Dices, Image as ImageIcon, Images, Lock, LockOpen, Palette, PenTool, Search, SlidersHorizontal,
  Sparkles, Mountain, Upload, X, ArrowUp, Brush, Eraser, Pencil, RotateCcw, Undo2, Redo2,
  ChevronDown, Gauge, MoreHorizontal, RectangleHorizontal,
} from "lucide-react";
import { humanImageTitle } from "./presentation.js";
import { SlidingTabs, tabListKeyDown } from "./controls.jsx";

/** E3: the three honest quality tiers (C2), shown as one chip inside the composer. */
export const IMAGE_TIERS = [["fast", "Fast · 1K", "Quickest"], ["quality", "Quality · 2K", "Sharper, takes longer"], ["ultra", "Ultra · 4K", "Most detail, slowest"]];
const LEGACY_TIER = { standard: "fast", detailed: "quality", high: "ultra", extreme: "ultra" };
const TIER_TO_LEVEL = { fast: "standard", quality: "detailed", ultra: "high" };
export const tierFromLevel = level => LEGACY_TIER[level] || (IMAGE_TIERS.some(([id]) => id === level) ? level : "fast");

/** Height-over-width of "16:9" or "1920x1080". */
export function ratioOf(value, fallback = 1) {
  const m = /(\d+(?:\.\d+)?)\s*[:x×]\s*(\d+(?:\.\d+)?)/.exec(String(value || ""));
  return m && Number(m[1]) > 0 ? Number(m[2]) / Number(m[1]) : fallback;
}

/** True masonry: each item goes into the currently shortest column, so the reading order stays left to right. */
export function masonryColumns(ratios, count) {
  const cols = Array.from({ length: Math.max(1, count) }, () => ({ h: 0, idx: [] }));
  ratios.forEach((r, i) => { const c = cols.reduce((a, b) => (b.h < a.h - 1e-6 ? b : a)); c.idx.push(i); c.h += r + 0.06; });
  return cols.map(c => c.idx);
}

function useColumnCount(ref, min, gap) {
  const [n, setN] = useState(3);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([entry]) => {
      const width = entry.contentRect.width;
      const compactMin = width < 560 ? Math.min(min, 140) : min;
      setN(Math.max(1, Math.floor((width + gap) / (compactMin + gap))));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [min, gap]);
  return n;
}

export function Masonry({ items, ratios, min = 220, gap = 14, className = "", label }) {
  const ref = useRef(null);
  const n = useColumnCount(ref, min, gap);
  const cols = masonryColumns(ratios, n);
  return <div ref={ref} className={"masonry " + className} role="list" aria-label={label} style={{ gap }}>
    {cols.map((idx, c) => <div key={c} className="masonry-col" role="none" style={{ gap }}>{idx.map(i => items[i])}</div>)}
  </div>;
}

/** Fades the top / bottom edge of a scroll area only when there is more content past that edge. */
function useEdgeFade(ref, deps = []) {
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => {
      const top = el.scrollTop > 2, bottom = el.scrollTop + el.clientHeight < el.scrollHeight - 2;
      el.dataset.edge = [top && "top", bottom && "bottom"].filter(Boolean).join(" ");
      el.closest(".images-page")?.classList.toggle("is-scrolled", top);
    };
    update();
    el.addEventListener("scroll", update, { passive: true });
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(update) : null;
    ro?.observe(el);
    return () => { el.removeEventListener("scroll", update); ro?.disconnect(); };
  }, deps);
}

/** A chip in the composer that opens a small list above it. */
function usePopover() {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const away = e => { if (!ref.current?.contains(e.target)) setOpen(false); };
    const esc = e => {
      if (e.key === "Escape") { e.stopPropagation(); setOpen(false); ref.current?.querySelector("button")?.focus(); return; }
      if ((e.key === "ArrowDown" || e.key === "ArrowUp") && ref.current?.contains(document.activeElement)) {
        const items = [...ref.current.querySelectorAll("button:not([disabled])")];
        if (items.length < 2) return;
        e.preventDefault();
        items[(items.indexOf(document.activeElement) + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
      }
    };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", esc, true);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", esc, true); };
  }, [open]);
  return { open, setOpen, ref };
}

export function ComposerChip({ label, icon, value, options, onChange, disabled = false }) {
  const { open, setOpen, ref } = usePopover();
  const current = options.find(([id]) => id === value);
  return <div className="composer-chip-wrap" ref={ref}>
    <button type="button" className="composer-chip" disabled={disabled} aria-haspopup="true" aria-expanded={open} aria-label={label + ": " + (current?.[1] || value)} title={label}
      onClick={() => setOpen(o => !o)}>{icon}<span>{current?.[1] || value}</span><ChevronDown size={13} aria-hidden="true" /></button>
    {open && <div className="composer-chip-menu" role="radiogroup" aria-label={label}>
      {options.map(([id, name, note]) => <button key={id} type="button" role="radio" aria-checked={value === id} className="composer-chip-option"
        onClick={() => { onChange(id); setOpen(false); }}><span>{name}</span>{note && <small>{note}</small>}</button>)}
    </div>}
  </div>;
}

function SeedMenu({ locked, seed, onToggle, onNew }) {
  const { open, setOpen, ref } = usePopover();
  return <div className="composer-chip-wrap" ref={ref}>
    <button type="button" className="composer-chip icon-only" aria-haspopup="true" aria-expanded={open} aria-label="More options" title="More options" onClick={() => setOpen(o => !o)}>
      <MoreHorizontal size={16} aria-hidden="true" /></button>
    {open && <div className="composer-chip-menu is-end" role="group" aria-label="More options">
      <button type="button" className="composer-chip-option" aria-pressed={locked} onClick={onToggle}>
        <span>{locked ? <Lock size={13} aria-hidden="true" /> : <LockOpen size={13} aria-hidden="true" />} {locked ? "Seed " + seed : "Random seed"}</span>
        <small>{locked ? "The same seed repeats a composition" : "A new seed each time; click to lock one"}</small></button>
      {locked && <button type="button" className="composer-chip-option" aria-label="New random seed" onClick={onNew}><span><Dices size={13} aria-hidden="true" /> New random seed</span></button>}
    </div>}
  </div>;
}

const modules = import.meta.glob("./data/image_templates/*.json", { eager: true, import: "default" });
const CATEGORY_ORDER = ["art", "scenes", "people", "design"];
export const IMAGE_TEMPLATES = Object.values(modules)
  .filter(t => t && t.id && t.prompt)
  .sort((a, b) => CATEGORY_ORDER.indexOf(a.category) - CATEGORY_ORDER.indexOf(b.category) || a.title.localeCompare(b.title));

export const IMAGE_CATEGORIES = { art: "Art styles", scenes: "Scenes", people: "People", design: "Design" };
const CATEGORY_ICON = { art: Palette, scenes: Mountain, people: Camera, design: PenTool };

/** Aspect chips (brief §8.1). Sizes are ones the backend's size parser accepts verbatim. */
export const IMAGE_ASPECTS = [
  { ratio: "1:1", size: "768x768" }, { ratio: "3:4", size: "768x1024" }, { ratio: "4:3", size: "1024x768" },
  { ratio: "9:16", size: "576x1024" }, { ratio: "16:9", size: "1024x576" }, { ratio: "21:9", size: "1280x544" },
];
export const aspectSize = ratio => (IMAGE_ASPECTS.find(a => a.ratio === ratio) || IMAGE_ASPECTS[4]).size;

/** Fills a template. An empty optional slot drops its whole comma clause; an empty subject keeps a neutral word. */
export function fillTemplate(template, slots = {}) {
  let prompt = String(template?.prompt || "");
  for (const slot of template?.slots || []) {
    const value = String(slots[slot.key] || "").trim().replace(/["{}]/g, "");
    if (value) prompt = prompt.split("{" + slot.key + "}").join(value);
    else if (slot.key === "subject") prompt = prompt.split("{subject}").join("a subject of your choice");
    else prompt = prompt.replace(new RegExp(",\\s*[^,]*\"\\{" + slot.key + "\\}\"[^,]*", "g"), "").split("{" + slot.key + "}").join("");
  }
  return prompt.replace(/\s{2,}/g, " ").trim();
}

/** B1/B2: the structured half of an image request. The text the user typed is sent as it is (and shown as it is in
 * the chat); the backend's ImageBrief reads sizes and formats from it, then applies these chips and the template. */
export function imageBriefOptions({ style = null, aspect = "", aspectChanged = false, level = "", levelChanged = false, headline = "" } = {}) {
  const out = { aspect_changed: !!aspectChanged, tier_changed: !!levelChanged };
  if (aspect) out.aspect = aspect;
  if (level) out.tier = level;
  if (headline && String(headline).trim()) out.headline = String(headline).trim();
  if (style) out.template = { id: style.id, title: style.title, style: style.style || style.prompt, aspect: style.aspect, negative: style.negative || "",
    photo_strength: Number(style.reference_strength) || 0,
    preview_subject: style.preview_subject || "", text_layer: !!style.text_layer, text_place: style.text_place || "", text_face: style.text_face || "" };
  return out;
}

/** Library images grouped for My images: Today, Yesterday, This week, then by month. */
export function groupImagesByDate(images, now = Date.now()) {
  const day = 86400000, start = new Date(now); start.setHours(0, 0, 0, 0);
  const today = start.getTime();
  const label = ts => {
    const t = Number(ts) > 1e12 ? Number(ts) : Number(ts) * 1000;
    if (t >= today) return "Today";
    if (t >= today - day) return "Yesterday";
    if (t >= today - 6 * day) return "This week";
    return new Date(t).toLocaleDateString(undefined, { month: "long", year: "numeric" });
  };
  const groups = [];
  for (const image of images) {
    const name = label(image.created || 0);
    const last = groups[groups.length - 1];
    if (last && last.label === name) last.items.push(image); else groups.push({ label: name, items: [image] });
  }
  return groups;
}

export function imageKind(image) {
  const op = String(image?.operation || "").toLowerCase();
  if (image?.upscaled || /upscal|enhanc/.test(op)) return "upscaled";
  if (image?.parentId || (op && !/generate/.test(op))) return "edited";
  return "generated";
}

const fileUrl = (path = "") => !path ? "" : /^(file:|data:image\/)/.test(path) ? path
  : "file:///" + path.replace(/\\/g, "/").split("/").map((part, i) => (i === 0 ? part : encodeURIComponent(part))).join("/");

/** Card art: an original gradient per template, from its id, with the category icon. No external images. */
function coverStyle(template) {
  let h = 0; for (const ch of template.id) h = (h * 31 + ch.charCodeAt(0)) % 360;
  return { "--card-h1": h, "--card-h2": (h + 48) % 360 };
}
const aspectRatioCss = ratio => ratio.replace(":", " / ");

/** Locally rendered template previews, loaded once on demand; until then (or if missing) the card keeps its gradient. */
let thumbCache = null;
const decodedThumbs = new Set();
/** E6: warm the template previews on idle so the Images page paints them with its route fade, not after it. */
export function warmTemplateThumbs(limit = 24) {
  return import("./imageThumbs.js").then(m => {
    thumbCache = thumbCache || m.default || {};
    Object.values(thumbCache).slice(0, limit).forEach(t => {
      const img = new Image(); img.decoding = "async"; img.src = t.src;
      (img.decode ? img.decode() : Promise.resolve()).then(() => decodedThumbs.add(t.src)).catch(() => {});
    });
  }).catch(() => {});
}
export function useTemplateThumbs() {
  const [thumbs, setThumbs] = useState(thumbCache || {});
  useEffect(() => {
    if (thumbCache) return undefined;
    let alive = true;
    import("./imageThumbs.js").then(m => { thumbCache = m.default || {}; if (alive) setThumbs(thumbCache); }).catch(() => {});
    return () => { alive = false; };
  }, []);
  return thumbs;
}

export function TemplateCard({ template, selected, onPick, compact = false, thumb = "" }) {
  const Icon = CATEGORY_ICON[template.category] || Sparkles;
  const [loaded, setLoaded] = useState(() => !!thumb && decodedThumbs.has(typeof thumb === "string" ? thumb : thumb.src));
  return <button type="button" className={"image-card" + (selected ? " is-selected" : "") + (compact ? " is-compact" : "")}
    style={{ ...coverStyle(template), aspectRatio: compact ? undefined : aspectRatioCss(template.aspect) }}
    aria-pressed={!!selected} title={template.title + " · " + (IMAGE_CATEGORIES[template.category] || "")} onClick={() => onPick(template)}>
    <span className="image-card-art" aria-hidden="true"><Icon size={compact ? 20 : 30} strokeWidth={1.4} /></span>
    {thumb && <img className={"image-card-thumb" + (loaded ? " is-loaded" : "")} src={typeof thumb === "string" ? thumb : thumb.src}
      srcSet={typeof thumb === "string" ? undefined : thumb.srcSet || undefined} sizes={compact ? "120px" : "(max-width: 720px) 50vw, 260px"}
      alt="" aria-hidden="true" decoding="async" loading="lazy" onLoad={() => setLoaded(true)} />}
    <span className="image-card-title">{template.title}</span>
  </button>;
}

/** Horizontal strip under the chat composer while "Create image" is active (brief §8.2). */
export function ImageTemplateStrip({ selected, onPick, onClose }) {
  const [tab, setTab] = useState("explore");
  const shown = IMAGE_TEMPLATES.filter(t => t.tab === tab);
  const thumbs = useTemplateThumbs();
  return <div className="image-strip" role="region" aria-label="Image styles" onKeyDown={e => { if (e.key === "Escape") { e.stopPropagation(); onClose?.(); } }}>
    <div className="image-strip-tabs" role="tablist" onKeyDown={tabListKeyDown}>
      {[["explore", "Explore"], ["templates", "Templates"]].map(([id, name]) =>
        <button key={id} type="button" role="tab" aria-selected={tab === id} tabIndex={tab === id ? 0 : -1} className={tab === id ? "is-active" : ""} onClick={() => setTab(id)}>{name}</button>)}
    </div>
    <div className="image-strip-row">
      {shown.map(t => <TemplateCard key={t.id} compact template={t} thumb={thumbs[t.id]} selected={selected?.id === t.id} onPick={onPick} />)}
    </div>
  </div>;
}

/** Styles that can redraw someone's own photo: no mock-ups, no lettering layouts, no other subject. */
const NOT_FOR_PHOTOS = new Set(["interior-design", "aerial-view", "product-photo", "icon-set", "app-mockup", "packaging", "tshirt-mockup", "underwater"]);
const PHOTO_FIRST = ["hand-painted-anime", "watercolour", "pencil-sketch", "paper-cut-out", "avatar-3d", "caricature", "claymation-figure", "studio-headshot", "cinematic-still"];
export const PHOTO_STYLES = IMAGE_TEMPLATES.filter(t => !t.text_layer && !NOT_FOR_PHOTOS.has(t.id))
  .map((t, i) => [PHOTO_FIRST.includes(t.id) ? PHOTO_FIRST.indexOf(t.id) : 100 + i, t]).sort((a, b) => a[0] - b[0]).map(([, t]) => t);

/** One row above the message box while a photo is attached: tap a style, press Send. */
export function PhotoStyleStrip({ selected, onPick, onClose }) {
  const thumbs = useTemplateThumbs();
  const row = useRef(null);
  const turn = e => { if (row.current && Math.abs(e.deltaY) > Math.abs(e.deltaX)) row.current.scrollLeft += e.deltaY; };
  return <div className="image-strip photo-styles" role="region" aria-label="Styles for this photo" onKeyDown={e => { if (e.key === "Escape") { e.stopPropagation(); onClose?.(); } }}>
    <div className="photo-styles-head"><span>{selected ? `${selected.title}: press Send to apply` : "Apply a style to this photo"}</span>
      <button type="button" className="composer-tool-chip-x" aria-label="Hide styles" title="Hide styles" onClick={onClose}><X size={14} /></button></div>
    <div className="image-strip-row" ref={row} onWheel={turn}>
      {PHOTO_STYLES.map(t => <TemplateCard key={t.id} compact template={t} thumb={thumbs[t.id]} selected={selected?.id === t.id} onPick={onPick} />)}
    </div>
  </div>;
}

/** Removable style chip shown in a composer once a template is chosen. */
export function StyleChip({ style, onRemove }) {
  if (!style) return null;
  return <span className="composer-tool-chip image-style-chip" data-tool="style"><Palette size={14} strokeWidth={2} aria-hidden="true" /><span>{style.title}</span>
    <button type="button" className="composer-tool-chip-x" aria-label={`Remove style ${style.title}`} title="Remove style" onClick={onRemove}><X size={12} /></button></span>;
}


/** Mask strokes are kept in image-relative units, so the mask can be drawn at any size. White = change. */
export function drawMask(canvas, strokes, width, height) {
  canvas.width = width; canvas.height = height;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#000"; ctx.fillRect(0, 0, width, height);
  ctx.lineCap = "round"; ctx.lineJoin = "round";
  for (const s of strokes) {
    if (!s?.points?.length) continue;
    ctx.strokeStyle = ctx.fillStyle = s.erase ? "#000" : "#fff";
    ctx.lineWidth = s.r * 2 * width;
    ctx.beginPath();
    if (s.points.length === 1) { ctx.arc(s.points[0][0] * width, s.points[0][1] * height, s.r * width, 0, Math.PI * 2); ctx.fill(); continue; }
    s.points.forEach(([x, y], i) => (i ? ctx.lineTo(x * width, y * height) : ctx.moveTo(x * width, y * height)));
    ctx.stroke();
  }
}

/** Image editor (brief §8.5): paint the area to change (Select & edit) or describe a whole-image edit. */
export const EDITOR_MAX_SIDE = 16384, EDITOR_MAX_PIXELS = 50_000_000;
export function editorLimitMessage(size) {
  if (!size || (size.w <= EDITOR_MAX_SIDE && size.h <= EDITOR_MAX_SIDE && size.w * size.h <= EDITOR_MAX_PIXELS)) return "";
  return `This image is ${size.w.toLocaleString("en-US")} × ${size.h.toLocaleString("en-US")} pixels, more than editing supports (16,384 pixels a side, 50 megapixels). Resize it first with Versions & local image tools.`;
}
export function ImageEditor({ image, busy = false, onApply, onClose }) {
  const [mode, setMode] = useState("select");
  const [prompt, setPrompt] = useState("");
  const [size, setSize] = useState(40);
  const [feather, setFeather] = useState(4);
  const [erase, setErase] = useState(false);
  // POLISH P0 (editor crash): strokes live in a ref as vector paths and the overlay canvas is redrawn at most once per
  // animation frame. React state changes only on stroke start/end, so pointer moves never queue state updaters (the
  // old updater read drawing.current lazily and could append null after pointer-up, which threw on the next draw).
  const strokesRef = useRef([]), redoRef = useRef([]), frame = useRef(0);
  const [strokes, setStrokesState] = useState([]);
  const [natural, setNatural] = useState(null);
  const overlay = useRef(null), picture = useRef(null), drawing = useRef(null);
  const paint = () => {
    frame.current = 0;
    const canvas = overlay.current, img = picture.current;
    if (!canvas || !img) return;
    const box = img.getBoundingClientRect(), w = Math.max(1, Math.round(box.width)), h = Math.max(1, Math.round(box.height));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, w, h);
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    const all = drawing.current ? [...strokesRef.current, drawing.current] : strokesRef.current;
    for (const s of all) {
      if (!s?.points?.length) continue;
      ctx.globalCompositeOperation = s.erase ? "destination-out" : "source-over";
      ctx.strokeStyle = ctx.fillStyle = "#fff";
      ctx.lineWidth = s.r * 2 * w;
      ctx.beginPath();
      if (s.points.length === 1) { ctx.arc(s.points[0][0] * w, s.points[0][1] * h, s.r * w, 0, Math.PI * 2); ctx.fill(); continue; }
      s.points.forEach(([x, y], i) => (i ? ctx.lineTo(x * w, y * h) : ctx.moveTo(x * w, y * h)));
      ctx.stroke();
    }
    ctx.globalCompositeOperation = "source-over";
  };
  const schedule = () => { if (!frame.current) frame.current = (window.requestAnimationFrame || (fn => setTimeout(fn, 16)))(paint); };
  const commit = (next) => { strokesRef.current = next; setStrokesState(next); schedule(); };
  const setStrokes = (next) => { redoRef.current = []; commit(typeof next === "function" ? next(strokesRef.current) : next); };
  const undo = () => { const s = strokesRef.current; if (!s.length) return; redoRef.current = [...redoRef.current, s[s.length - 1]].slice(-50); commit(s.slice(0, -1)); };
  const redo = () => { const r = redoRef.current; if (!r.length) return; redoRef.current = r.slice(0, -1); commit([...strokesRef.current, r[r.length - 1]]); };
  useEffect(() => { schedule(); }, [natural, mode]);
  // The overlay must follow the picture when the window or the stage resizes.
  useEffect(() => {
    const img = picture.current;
    if (!img || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => schedule());
    ro.observe(img);
    return () => ro.disconnect();
  }, []);
  // Modal focus: remember what opened the editor and give focus back when it closes.
  const root = useRef(null), opener = useRef(typeof document === "undefined" ? null : document.activeElement);
  useEffect(() => { const back = opener.current; return () => { if (back && back !== document.body && document.contains(back)) back.focus?.(); }; }, []);
  useEffect(() => () => { if (frame.current) (window.cancelAnimationFrame || clearTimeout)(frame.current); }, []);
  const point = e => { const r = overlay.current.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / (r.width || 1))), Math.min(1, Math.max(0, (e.clientY - r.top) / (r.height || 1)))]; };
  const down = e => {
    if (mode !== "select" || drawing.current || (e.button ?? 0) !== 0) return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    const r = overlay.current.getBoundingClientRect();
    drawing.current = { erase, r: size / 2 / (r.width || 1), points: [point(e)] };
    schedule();
  };
  const move = e => { if (!drawing.current) return; drawing.current.points.push(point(e)); schedule(); };
  const up = () => {
    const stroke = drawing.current;
    drawing.current = null;
    if (stroke?.points?.length) setStrokes(s => [...s, stroke]);
  };
  const painted = strokes.some(s => !s.erase);
  // F5: the backend refuses images past 16,384 px a side or 50 MP; say so here instead of failing after submit.
  const tooLarge = editorLimitMessage(natural);
  const ready = !busy && !tooLarge && !!prompt.trim() && (mode === "whole" || (painted && !!natural));
  const apply = () => {
    if (!ready) return;
    if (mode === "whole") { onApply?.({ kind: "whole", prompt: prompt.trim() }); return; }
    const scale = Math.min(1, 2048 / Math.max(natural.w, natural.h));
    const canvas = document.createElement("canvas");
    drawMask(canvas, strokes, Math.max(1, Math.round(natural.w * scale)), Math.max(1, Math.round(natural.h * scale)));
    onApply?.({ kind: "region", prompt: prompt.trim(), mask: canvas.toDataURL("image/png"), feather });
  };
  return <div className="image-editor" ref={root} role="dialog" aria-modal="true" aria-label="Edit image" onKeyDown={e => {
    if (e.key === "Tab" && root.current) {
      const stops = [...root.current.querySelectorAll('button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])')].filter(n => n.tabIndex >= 0);
      if (stops.length) {
        const first = stops[0], last = stops[stops.length - 1], at = document.activeElement;
        if (e.shiftKey && (at === first || !root.current.contains(at))) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && (at === last || !root.current.contains(at))) { e.preventDefault(); first.focus(); }
      }
      return;
    }
    if (e.key === "Escape") { e.stopPropagation(); onClose?.(); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && e.target.tagName !== "INPUT") { e.preventDefault(); e.shiftKey ? redo() : undo(); }
  }}>
    <div className="image-editor-head">
      <div className="images-tabs" role="tablist" aria-label="Edit mode" onKeyDown={tabListKeyDown}>
        {[["select", "Select & edit"], ["whole", "Edit whole image"]].map(([id, name]) =>
          <button key={id} type="button" role="tab" aria-selected={mode === id} tabIndex={mode === id ? 0 : -1} className={mode === id ? "is-active" : ""} onClick={() => setMode(id)}>{name}</button>)}
      </div>
      <div className="image-editor-head-actions">
        <button type="button" className="image-editor-apply" disabled={!ready} onClick={apply}>Apply edit</button>
        <button type="button" className="composer-tool-chip-x image-editor-close" aria-label="Close editor" title="Close · Esc" onClick={onClose}><X size={16} /></button>
      </div>
    </div>
    <div className="image-editor-stage">
      <div className="image-editor-frame">
        <img ref={picture} src={fileUrl(image.path)} alt="Image being edited" draggable={false} onLoad={e => setNatural({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })} />
        <canvas ref={overlay} className={"image-editor-mask" + (mode === "select" ? " is-active" : "")} aria-label="Selection" role="img"
          onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onLostPointerCapture={up} />
      </div>
    </div>
    {mode === "select" && <div className="image-editor-tools" role="toolbar" aria-label="Selection tools">
      <button type="button" className={"filter-chip" + (!erase ? " is-active" : "")} aria-pressed={!erase} onClick={() => setErase(false)}><Brush size={13} /> Brush</button>
      <button type="button" className={"filter-chip" + (erase ? " is-active" : "")} aria-pressed={erase} onClick={() => setErase(true)}><Eraser size={13} /> Eraser</button>
      <label className="image-editor-range">Size<input type="range" min="8" max="160" value={size} onChange={e => setSize(Number(e.target.value))} aria-label="Brush size" /></label>
      <label className="image-editor-range">Feather<input type="range" min="0" max="20" value={feather} onChange={e => setFeather(Number(e.target.value))} aria-label="Edge feather" /></label>
      <button type="button" className="filter-chip" disabled={!strokes.length} onClick={undo} aria-label="Undo stroke" title="Undo · Ctrl Z"><Undo2 size={13} /></button>
      <button type="button" className="filter-chip" disabled={!redoRef.current.length} onClick={redo} aria-label="Redo stroke" title="Redo · Ctrl Shift Z"><Redo2 size={13} /></button>
      <button type="button" className="filter-chip" disabled={!strokes.length} onClick={() => setStrokes([])}><RotateCcw size={13} /> Clear</button>
    </div>}
    {tooLarge && <p className="image-editor-limit" role="alert">{tooLarge}</p>}
    <form className="images-composer-box image-editor-prompt" onSubmit={e => { e.preventDefault(); apply(); }}>
      <input value={prompt} onChange={e => setPrompt(e.target.value)} aria-label="Edit instruction" autoFocus
        placeholder={mode === "select" ? (painted ? "What should the selected area become?" : "Paint over the part to change, then describe it") : "Describe the change, e.g. make it a winter evening"} />
      <button type="submit" className="send-button" disabled={!ready} aria-label="Apply edit" title="Apply edit"><ArrowUp size={18} /></button>
    </form>
  </div>;
}

const KIND_FILTERS = [["all", "All"], ["generated", "Generated"], ["edited", "Edited"], ["upscaled", "Upscaled"]];

function MyImages({ images, onPreview, onLibrary, onEdit, onCreate }) {
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("all");
  const available = useMemo(() => images.filter(i => i.fileExists !== false), [images]);
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return [...available]
      .filter(i => kind === "all" || imageKind(i) === kind)
      .filter(i => !q || [i.userPrompt, i.prompt, i.displayName, i.model].join(" ").toLowerCase().includes(q))
      .sort((a, b) => (b.created || 0) - (a.created || 0));
  }, [available, query, kind]);
  const groups = useMemo(() => groupImagesByDate(shown), [shown]);
  return <div className="my-images">
    <div className="my-images-bar">
      <label className="my-images-search"><Search size={14} aria-hidden="true" /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search prompts, names, or models" aria-label="Search my images" /></label>
      <div className="my-images-filters" role="group" aria-label="Filter images">
        {KIND_FILTERS.map(([id, name]) => <button key={id} type="button" aria-pressed={kind === id} className={"filter-chip" + (kind === id ? " is-active" : "")} onClick={() => setKind(id)}>{name}</button>)}
      </div>
      <span className="my-images-count" role="status" aria-live="polite">{shown.length.toLocaleString()} {shown.length === 1 ? "image" : "images"} shown</span>
      <button type="button" className="secondary-button" onClick={onLibrary}><Images size={15} /> Open in Library</button>
    </div>
    {!available.length && <div className="images-empty"><ImageIcon size={28} strokeWidth={1.4} /><p>{images.length ? "No images are available on this device." : "Images you create or edit appear here."}</p>{onCreate && <button type="button" className="empty-cta" onClick={onCreate}>Create an image</button>}</div>}
    {!!available.length && !shown.length && <div className="images-empty"><p>No images match these filters.</p><button type="button" className="empty-cta" onClick={() => { setQuery(""); setKind("all"); }}>Clear filters</button></div>}
    {groups.map(group => <section key={group.label} className="my-images-group" aria-label={group.label}>
      <h2>{group.label}</h2>
      <Masonry className="my-images-grid" label={group.label} min={180} gap={10} ratios={group.items.map(i => ratioOf(i.finalDimensions || (i.width && i.height ? i.width + "x" + i.height : ""), 1))} items={
        group.items.map(i => {
          const src = fileUrl(i.thumbnailUnavailable ? i.path : (i.thumbnail || i.path));
          const title = i.userPrompt || i.prompt || i.displayName || "Image";
          const ratio = ratioOf(i.finalDimensions || (i.width && i.height ? i.width + "x" + i.height : ""), 1);
          return <div key={i.id} className="my-image" role="listitem" style={{ aspectRatio: String(1 / ratio) }}>
            <button type="button" className="my-image-open" title={title} onClick={() => onPreview?.(i.path, i.finalDimensions, title)}>
              <img loading="lazy" decoding="async" src={src} alt={title} />
              <span className="my-image-caption" aria-hidden="true">{humanImageTitle(title) || "Image"}</span>
            </button>
            {imageKind(i) !== "generated" && <span className="my-image-kind">{imageKind(i) === "edited" ? "Edited" : "Upscaled"}</span>}
            {onEdit && <button type="button" className="my-image-edit" aria-label="Edit image" title="Edit" onClick={() => onEdit(i)}><Pencil size={14} /></button>}
          </div>;
        })} />
    </section>)}
  </div>;
}

export function ImagesPage({ images = [], busy = false, detail = null, onGenerate, onUploadPhoto, onOpenStudio, onPreview, onLibrary, onEdit, initialTab = "explore" }) {
  const [editing, setEditing] = useState(null);
  const [tab, setTab] = useState(initialTab);
  const [text, setText] = useState("");
  const [headline, setHeadline] = useState("");
  const [style, setStyle] = useState(null);
  const [aspect, setAspect] = useState("16:9");
  const [aspectTouched, setAspectTouched] = useState(false);
  const [seedLocked, setSeedLocked] = useState(false);
  const [seed, setSeed] = useState("");
  const [tier, setTier] = useState(() => tierFromLevel(detail?.level));
  const [tierTouched, setTierTouched] = useState(false);
  useEffect(() => { if (detail?.ready && !tierTouched) setTier(tierFromLevel(detail.level)); }, [detail?.ready, detail?.level]);
  const body = useRef(null);
  const field = useRef(null);
  const thumbs = useTemplateThumbs();
  const pick = template => {
    setStyle(s => (s?.id === template.id ? null : template));
    if (template.aspect) setAspect(template.aspect);
    setAspectTouched(false);
    requestAnimationFrame(() => field.current?.focus());
  };
  const textSlot = style?.slots?.find(s => s.key === "text");
  const canSend = !busy && !!text.trim();
  const generate = () => {
    if (!canSend) return;
    const options = { seed: seedLocked && /^\d+$/.test(seed) ? Number(seed) : null, negative: "",
      brief: imageBriefOptions({ style, aspect, aspectChanged: aspectTouched, level: tier, levelChanged: tierTouched, headline }) };
    onGenerate?.(text.trim(), options);
    setAspectTouched(false);
  };
  const randomSeed = () => String((crypto.getRandomValues(new Uint32Array(1))[0] % 2147483646) + 1);
  useEffect(() => { if (tab !== "my") requestAnimationFrame(() => field.current?.focus()); }, []);
  const shown = IMAGE_TEMPLATES.filter(t => t.tab === tab);
  useEdgeFade(body, [tab]);
  const changeTier = id => { setTier(id); setTierTouched(true); if (detail?.ready && TIER_TO_LEVEL[id] && !busy) detail.change?.(TIER_TO_LEVEL[id]); };
  const exploreItems = [
    ...(tab === "explore" ? [<div key="upload" role="listitem"><button type="button" className="image-card image-upload-tile" onClick={() => onUploadPhoto?.(style ? fillTemplate(style, { subject: "the photo", text: headline }) : "", style)}>
      <span className="image-card-art" aria-hidden="true"><Upload size={28} strokeWidth={1.4} /></span>
      <span className="image-card-title">Upload a photo</span>
      <span className="image-card-note">{style ? "Apply " + style.title + " to your photo" : "Edit or restyle your own picture"}</span>
    </button></div>] : []),
    ...shown.map(t => <div key={t.id} role="listitem"><TemplateCard template={t} thumb={thumbs[t.id]} selected={style?.id === t.id} onPick={pick} /></div>),
  ];
  const exploreRatios = [...(tab === "explore" ? [0.8] : []), ...shown.map(t => ratioOf(t.aspect, 1))];
  return <section className="workspace-view images-page" aria-label="Images">
    <header className="images-head">
      <h1>Images</h1>
      <SlidingTabs label="Images sections" value={tab} options={[["explore", "Explore"], ["templates", "Templates"], ["my", "My images"]]} onChange={setTab} className="images-tabs" />
      <button type="button" className="secondary-button images-advanced" onClick={onOpenStudio} title="Advanced studio · Ctrl Shift I"><SlidersHorizontal size={15} /> Advanced studio</button>
    </header>
    <div className="images-body" ref={body}>
      {tab === "my" ? <MyImages images={images} onPreview={onPreview} onLibrary={onLibrary} onEdit={onEdit ? setEditing : null} onCreate={() => { setTab("explore"); requestAnimationFrame(() => document.querySelector(".images-composer-box textarea, .images-composer-box input")?.focus()); }} /> :
        <Masonry className="images-grid" label={tab === "explore" ? "Explore styles" : "Templates"} min={200} gap={14} items={exploreItems} ratios={exploreRatios} />}
    </div>
    {editing && <ImageEditor image={editing} busy={busy} onClose={() => setEditing(null)} onApply={request => { const image = editing; setEditing(null); onEdit?.(image, request); }} />}
    <form className="images-composer" onSubmit={e => { e.preventDefault(); generate(); }}>
      <div className="images-composer-box">
        {style && <StyleChip style={style} onRemove={() => setStyle(null)} />}
        <textarea ref={field} rows={1} value={text} aria-label="Describe a new image" placeholder={style ? "What should the " + style.title.toLowerCase() + " show?" : "Describe a new image"}
          onChange={e => setText(e.target.value)} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); generate(); } }} />
        {textSlot && <input className="images-slot" value={headline} onChange={e => setHeadline(e.target.value)} placeholder={textSlot.label + " (optional)"} aria-label={textSlot.label} maxLength={80} />}
        <div className="images-composer-tools">
          <ComposerChip label="Aspect ratio" icon={<RectangleHorizontal size={14} aria-hidden="true" />} value={aspect}
            options={IMAGE_ASPECTS.map(a => [a.ratio, a.ratio, a.size.replace("x", " × ")])} onChange={r => { setAspect(r); setAspectTouched(true); }} />
          <ComposerChip label="Quality" icon={<Gauge size={14} aria-hidden="true" />} value={tier} options={IMAGE_TIERS} onChange={changeTier} disabled={busy} />
          <SeedMenu locked={seedLocked} seed={seed} onToggle={() => { if (!seedLocked && !seed) setSeed(randomSeed()); setSeedLocked(!seedLocked); }} onNew={() => setSeed(randomSeed())} />
        </div>
        <button type="submit" className="send-button" disabled={!canSend} aria-label="Generate image" title="Generate"><ArrowUp size={18} /></button>
      </div>
    </form>
  </section>;
}
