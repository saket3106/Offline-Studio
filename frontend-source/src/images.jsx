// Images page (parity Phase 4, brief §8.1–8.3): Explore / Templates / My images over the local FLUX pipeline.
// Templates are original and offline (src/data/image_templates/*.json). Card art is drawn with CSS and lucide
// icons until local thumbnails exist; nothing is downloaded. Generation goes through the same chat route as
// Image Studio, so progress, metadata and the Library keep working unchanged.
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Camera, Dices, Image as ImageIcon, Images, Lock, LockOpen, Palette, PenTool, Search, SlidersHorizontal,
  Sparkles, Mountain, Upload, X, ArrowUp,
} from "lucide-react";
import { DETAIL_LEVELS } from "./Intelligence.jsx";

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

/** The chat request the Images composer sends: same "Create a WxH image of …" form Image Studio uses. */
export function imageRequestText({ text = "", style = null, headline = "", aspect = "16:9", level = "standard" }) {
  const body = style ? fillTemplate(style, { subject: text, text: headline }) : String(text).trim();
  if (!body) return "";
  const size = aspectSize(aspect);
  const shape = { "1024x576": "landscape", "768x768": "square", "576x1024": "portrait" }[size];
  // Above Standard the Detail level chooses the resolution, so only the shape is named (as Image Studio does).
  return level && level !== "standard" && shape ? "Create a " + shape + " image of " + body : "Create a " + size + " image of " + body;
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

export function TemplateCard({ template, selected, onPick, compact = false }) {
  const Icon = CATEGORY_ICON[template.category] || Sparkles;
  return <button type="button" className={"image-card" + (selected ? " is-selected" : "") + (compact ? " is-compact" : "")}
    style={{ ...coverStyle(template), aspectRatio: compact ? undefined : aspectRatioCss(template.aspect) }}
    aria-pressed={!!selected} title={template.title + " · " + (IMAGE_CATEGORIES[template.category] || "")} onClick={() => onPick(template)}>
    <span className="image-card-art" aria-hidden="true"><Icon size={compact ? 20 : 30} strokeWidth={1.4} /></span>
    <span className="image-card-title">{template.title}</span>
  </button>;
}

/** Horizontal strip under the chat composer while "Create image" is active (brief §8.2). */
export function ImageTemplateStrip({ selected, onPick, onClose }) {
  const [tab, setTab] = useState("explore");
  const shown = IMAGE_TEMPLATES.filter(t => t.tab === tab);
  return <div className="image-strip" role="region" aria-label="Image styles" onKeyDown={e => { if (e.key === "Escape") { e.stopPropagation(); onClose?.(); } }}>
    <div className="image-strip-tabs" role="tablist">
      {[["explore", "Explore"], ["templates", "Templates"]].map(([id, name]) =>
        <button key={id} type="button" role="tab" aria-selected={tab === id} className={tab === id ? "is-active" : ""} onClick={() => setTab(id)}>{name}</button>)}
    </div>
    <div className="image-strip-row">
      {shown.map(t => <TemplateCard key={t.id} compact template={t} selected={selected?.id === t.id} onPick={onPick} />)}
    </div>
  </div>;
}

/** Removable style chip shown in a composer once a template is chosen. */
export function StyleChip({ style, onRemove }) {
  if (!style) return null;
  return <span className="composer-tool-chip image-style-chip" data-tool="style"><Palette size={14} strokeWidth={2} aria-hidden="true" /><span>{style.title}</span>
    <button type="button" className="composer-tool-chip-x" aria-label={`Remove style ${style.title}`} title="Remove style" onClick={onRemove}><X size={12} /></button></span>;
}

const KIND_FILTERS = [["all", "All"], ["generated", "Generated"], ["edited", "Edited"], ["upscaled", "Upscaled"]];

function MyImages({ images, onPreview, onLibrary }) {
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("all");
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return [...images].filter(i => i.fileExists !== false)
      .filter(i => kind === "all" || imageKind(i) === kind)
      .filter(i => !q || [i.userPrompt, i.prompt, i.displayName, i.model].join(" ").toLowerCase().includes(q))
      .sort((a, b) => (b.created || 0) - (a.created || 0));
  }, [images, query, kind]);
  const groups = useMemo(() => groupImagesByDate(shown), [shown]);
  return <div className="my-images">
    <div className="my-images-bar">
      <label className="my-images-search"><Search size={14} aria-hidden="true" /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search by prompt" aria-label="Search my images" /></label>
      <div className="my-images-filters" role="group" aria-label="Filter images">
        {KIND_FILTERS.map(([id, name]) => <button key={id} type="button" aria-pressed={kind === id} className={"filter-chip" + (kind === id ? " is-active" : "")} onClick={() => setKind(id)}>{name}</button>)}
      </div>
      <button type="button" className="secondary-button" onClick={onLibrary}><Images size={15} /> Open in Library</button>
    </div>
    {!images.length && <div className="images-empty"><ImageIcon size={28} strokeWidth={1.4} /><p>Images you create or edit appear here.</p></div>}
    {!!images.length && !shown.length && <div className="images-empty"><p>No image matches.</p></div>}
    {groups.map(group => <section key={group.label} className="my-images-group" aria-label={group.label}>
      <h3>{group.label}</h3>
      <div className="my-images-grid">
        {group.items.map(i => {
          const src = fileUrl(i.thumbnailUnavailable ? i.path : (i.thumbnail || i.path));
          const title = i.userPrompt || i.prompt || i.displayName || "Image";
          return <button key={i.id} type="button" className="my-image" title={title} onClick={() => onPreview?.(i.path, i.finalDimensions)}>
            <img loading="lazy" decoding="async" src={src} alt={title} />
            {imageKind(i) !== "generated" && <span className="my-image-kind">{imageKind(i) === "edited" ? "Edited" : "Upscaled"}</span>}
          </button>;
        })}
      </div>
    </section>)}
  </div>;
}

export function ImagesPage({ images = [], busy = false, detail = null, onGenerate, onUploadPhoto, onOpenStudio, onPreview, onLibrary, initialTab = "explore" }) {
  const [tab, setTab] = useState(initialTab);
  const [text, setText] = useState("");
  const [headline, setHeadline] = useState("");
  const [style, setStyle] = useState(null);
  const [aspect, setAspect] = useState("16:9");
  const [seedLocked, setSeedLocked] = useState(false);
  const [seed, setSeed] = useState("");
  const field = useRef(null);
  const pick = template => {
    setStyle(s => (s?.id === template.id ? null : template));
    if (template.aspect) setAspect(template.aspect);
    requestAnimationFrame(() => field.current?.focus());
  };
  const textSlot = style?.slots?.find(s => s.key === "text");
  const request = imageRequestText({ text, style, headline, aspect, level: detail?.level });
  const canSend = !busy && !!text.trim();
  const generate = () => {
    if (!canSend) return;
    const options = { seed: seedLocked && /^\d+$/.test(seed) ? Number(seed) : null, negative: style?.negative || "" };
    onGenerate?.(request, options);
  };
  const randomSeed = () => String((crypto.getRandomValues(new Uint32Array(1))[0] % 2147483646) + 1);
  useEffect(() => { if (tab !== "my") requestAnimationFrame(() => field.current?.focus()); }, []);
  const shown = IMAGE_TEMPLATES.filter(t => t.tab === tab);
  return <section className="workspace-view images-page" aria-label="Images">
    <header className="images-head">
      <h1>Images</h1>
      <div className="images-tabs" role="tablist" aria-label="Images sections">
        {[["explore", "Explore"], ["templates", "Templates"], ["my", "My images"]].map(([id, name]) =>
          <button key={id} type="button" role="tab" aria-selected={tab === id} className={tab === id ? "is-active" : ""} onClick={() => setTab(id)}>{name}</button>)}
      </div>
      <button type="button" className="secondary-button images-advanced" onClick={onOpenStudio} title="Advanced studio · Ctrl Shift I"><SlidersHorizontal size={15} /> Advanced studio</button>
    </header>
    <div className="images-body">
      {tab === "my" ? <MyImages images={images} onPreview={onPreview} onLibrary={onLibrary} /> :
        <div className="images-grid" role="list">
          {tab === "explore" && <button type="button" role="listitem" className="image-card image-upload-tile" onClick={() => onUploadPhoto?.(style ? fillTemplate(style, { subject: "the photo", text: headline }) : "")}>
            <span className="image-card-art" aria-hidden="true"><Upload size={28} strokeWidth={1.4} /></span>
            <span className="image-card-title">Upload a photo</span>
            <span className="image-card-note">{style ? "Apply " + style.title + " to your photo" : "Edit or restyle your own picture"}</span>
          </button>}
          {shown.map(t => <div key={t.id} role="listitem"><TemplateCard template={t} selected={style?.id === t.id} onPick={pick} /></div>)}
        </div>}
    </div>
    <form className="images-composer" onSubmit={e => { e.preventDefault(); generate(); }}>
      <div className="images-composer-box">
        {style && <StyleChip style={style} onRemove={() => setStyle(null)} />}
        <textarea ref={field} rows={1} value={text} aria-label="Describe a new image" placeholder={style ? "What should the " + style.title.toLowerCase() + " show?" : "Describe a new image"}
          onChange={e => setText(e.target.value)} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); generate(); } }} />
        {textSlot && <input className="images-slot" value={headline} onChange={e => setHeadline(e.target.value)} placeholder={textSlot.label + " (optional)"} aria-label={textSlot.label} maxLength={80} />}
        <button type="submit" className="send-button" disabled={!canSend} aria-label="Generate image" title="Generate"><ArrowUp size={18} /></button>
      </div>
      <div className="images-composer-chips">
        <div className="images-chip-group" role="radiogroup" aria-label="Aspect ratio">
          {IMAGE_ASPECTS.map(a => <button key={a.ratio} type="button" role="radio" aria-checked={aspect === a.ratio} className={"filter-chip" + (aspect === a.ratio ? " is-active" : "")} onClick={() => setAspect(a.ratio)} title={a.size.replace("x", " × ")}>{a.ratio}</button>)}
        </div>
        {detail?.ready && <div className="images-chip-group" role="radiogroup" aria-label="Quality">
          {DETAIL_LEVELS.map(([id, name, tip]) => <button key={id} type="button" role="radio" aria-checked={detail.level === id} className={"filter-chip" + (detail.level === id ? " is-active" : "")} title={tip} disabled={busy} onClick={() => detail.change(id)}>{name.replace("Extremely detailed", "Extreme")}</button>)}
        </div>}
        <div className="images-chip-group images-seed">
          <button type="button" className={"filter-chip" + (seedLocked ? " is-active" : "")} aria-pressed={seedLocked} onClick={() => { if (!seedLocked && !seed) setSeed(randomSeed()); setSeedLocked(!seedLocked); }}
            title={seedLocked ? "The same seed repeats a composition" : "A new seed each time; click to lock one"}>{seedLocked ? <Lock size={13} /> : <LockOpen size={13} />} {seedLocked ? "Seed " + seed : "Random seed"}</button>
          {seedLocked && <button type="button" className="filter-chip" aria-label="New random seed" title="New random seed" onClick={() => setSeed(randomSeed())}><Dices size={13} /></button>}
        </div>
      </div>
    </form>
  </section>;
}
