// App shell pieces (parity pass 2026-11-18): icon rail, profile menu, runtime status chip, home quick actions,
// sidebar Projects section and the composer tool menu. Behaviour follows common desktop chat apps; every label,
// icon choice and style here is Offline Studio's own (lucide icons, monochrome tokens).
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Menu as ActionMenu } from "@base-ui/react/menu";
import { Popover } from "@base-ui/react/popover";
import {
  BookOpen, Bot, Check, ChevronDown, ChevronRight, CircleUserRound, Cpu, FolderOpen, Globe, House, ImagePlus, Images,
  Info, Keyboard, Library, MessageCircleDashed, Moon, Paperclip, PanelLeftOpen, PowerOff, Search, Server,
  Settings2, ShieldCheck, Sun, Volume2, WandSparkles, X, Activity, Gauge, FileText,
} from "lucide-react";
import { measuredGiB } from "./presentation.js";
import { formatModelName } from "./uiLogic.js";

/* ---------- Icon rail ---------------------------------------------------------------------------------------- */

export const RAIL_DESTINATIONS = [
  { view: "chat", label: "Home", hint: "New chat · Ctrl N", Icon: House },
  { view: "images", label: "Images", hint: "Styles, templates and your images", Icon: Images },
  { view: "library", label: "Library", hint: "Your images and documents", Icon: Library },
  { view: "projects", label: "Projects", hint: "Chats grouped by project", Icon: FolderOpen },
  { view: "knowledge", label: "Knowledge", hint: "Files, research and memory", Icon: BookOpen },
  { view: "assistant", label: "Assistant", hint: "Control this PC", Icon: Bot },
];

export function Rail({ activeView, onNavigate, onHome, sidebarOpen, onExpandSidebar, profile, expanded = false, lead = null }) {
  const current = activeView === "documents" ? "library" : activeView === "studio" ? "images" : activeView;
  // One edge indicator slides between destinations (A2); focus-visible keeps its own ring.
  const top = useRef(null);
  const [mark, setMark] = useState(null);
  useLayoutEffect(() => {
    const item = top.current?.querySelector(".rail-button.nav-item.selected");
    setMark(item ? { y: item.offsetTop + item.offsetHeight / 2 - 9 } : null);
  }, [current, sidebarOpen]);
  // Open sidebar: the same destinations as labelled rows ("New chat" has its own button above them).
  if (expanded) return <nav className="side-nav side-primary" aria-label="Primary destinations">
    {lead}
    {RAIL_DESTINATIONS.filter(item => item.view !== "chat").map(({ view, label, hint, Icon }) => (
      <button key={view} type="button" className={"rail-button nav-item" + (current === view ? " selected" : "")} aria-current={current === view ? "page" : undefined}
        aria-label={label} data-hint={hint} onClick={() => onNavigate(view)}>
        <Icon size={17} strokeWidth={1.75} aria-hidden="true" /><span className="nav-label">{label}</span>
      </button>
    ))}
  </nav>;
  return <nav className="app-rail side-primary" aria-label="Primary destinations">
    <div className="rail-top" ref={top}>
      <span className={"rail-indicator" + (mark ? " is-visible" : "")} aria-hidden="true" style={mark ? { transform: `translateY(${mark.y}px)` } : undefined} />
      {!sidebarOpen && <button type="button" className="rail-button rail-expand" title="Open sidebar · Ctrl+B" aria-label="Open sidebar" onClick={onExpandSidebar}><PanelLeftOpen size={18} /></button>}
      {RAIL_DESTINATIONS.map(({ view, label, hint, Icon }) => (
        <button key={view} type="button" className={"rail-button nav-item" + (current === view ? " selected" : "")} aria-current={current === view ? "page" : undefined}
          title={label} aria-label={label} data-hint={hint} onClick={() => (view === "chat" ? onHome() : onNavigate(view))}>
          <Icon size={19} strokeWidth={1.8} />
          <span className="rail-tip" aria-hidden="true">{label}</span>
        </button>
      ))}
    </div>
    <div className="rail-bottom">{profile}</div>
  </nav>;
}

/* ---------- Profile menu ------------------------------------------------------------------------------------- */

export function ProfileMenu({ theme, onTheme, onSettings, onModels, onShortcuts, onAbout, onMcp, onRuntime, onAgentDesk, agentAvailable, expanded = false, name = "" }) {
  const dark = theme !== "light";
  return <ActionMenu.Root>
    <ActionMenu.Trigger className={"rail-button rail-profile sidebar-settings-btn" + (expanded ? " is-expanded" : "")} title={expanded ? undefined : "Profile and settings"} aria-label="Profile and settings">{expanded
      ? <><span className="profile-avatar" aria-hidden="true">{name.trim() ? name.trim()[0].toUpperCase() : <CircleUserRound size={17} strokeWidth={1.7} />}</span><span className="profile-text"><strong>{name.trim() || "This computer"}</strong><small>Offline and private</small></span><Settings2 size={15} strokeWidth={1.75} className="profile-cog" aria-hidden="true" /></>
      : <CircleUserRound size={20} strokeWidth={1.7} />}</ActionMenu.Trigger>
    <ActionMenu.Portal><ActionMenu.Positioner side={expanded ? "top" : "right"} align={expanded ? "start" : "end"} sideOffset={expanded ? 6 : 10} collisionPadding={10} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup profile-menu" aria-label="Profile and settings">
      <div className="profile-menu-head" aria-hidden="true"><span className="profile-menu-avatar"><CircleUserRound size={18} /></span><span><strong>This computer</strong><small>Offline · private</small></span></div>
      <ActionMenu.Separator className="action-menu-separator" />
      <ActionMenu.Item onClick={onSettings}><Settings2 size={15} />Settings<span className="menu-hint">Ctrl ,</span></ActionMenu.Item>
      <ActionMenu.Item onClick={onModels}><Cpu size={15} />Models</ActionMenu.Item>
      <ActionMenu.Item onClick={() => onTheme(dark ? "light" : "dark")} title={dark ? "Switch to light theme" : "Switch to dark theme"}>{dark ? <Sun size={15} /> : <Moon size={15} />}{dark ? "Paper theme" : "Black theme"}</ActionMenu.Item>
      <ActionMenu.Separator className="action-menu-separator" />
      {agentAvailable && <ActionMenu.Item onClick={onAgentDesk}><ShieldCheck size={15} />Agent desk</ActionMenu.Item>}
      <ActionMenu.Item onClick={onMcp}><Server size={15} />Connected tools</ActionMenu.Item>
      <ActionMenu.Item onClick={onRuntime}><Activity size={15} />Runtime status</ActionMenu.Item>
      <ActionMenu.Separator className="action-menu-separator" />
      <ActionMenu.Item onClick={onShortcuts}><Keyboard size={15} />Keyboard shortcuts<span className="menu-hint">Ctrl /</span></ActionMenu.Item>
      <ActionMenu.Item onClick={onAbout}><Info size={15} />About Offline Studio</ActionMenu.Item>
    </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
  </ActionMenu.Root>;
}

/* ---------- Runtime status chip ------------------------------------------------------------------------------ */

/** One quiet chip in place of the row of read-outs: "Ready" or the live status; details live in its popover. */
// A5: one row per resident model, with measured RAM, estimated VRAM and its own Unload.
const RESIDENT_KIND = { chat: "Chat", vision: "Image understanding", image: "Image generation", speech: "Speech recognition" };
export function residentMemoryLine(row = {}) {
  const ram = measuredGiB(row.ramBytes), vram = measuredGiB(row.vramBytes);
  return [ram && `${ram} RAM`, vram && `${row.vramEstimated ? "≈" : ""}${vram} graphics`].filter(Boolean).join(" · ") || "Running";
}

export function StatusChip({ modelHealth = {}, busy, status, elapsedSeconds, messages = [], voiceMode, attention, onRuntime, onUnload, onUnloadModel }) {
  const [note, setNote] = useState(""), [ejecting, setEjecting] = useState(false);
  const ram = measuredGiB(modelHealth.freeRamBytes), gpu = measuredGiB(modelHealth.freeGpuBytes);
  const loaded = modelHealth.runtimeLoaded ?? modelHealth.loaded;
  const latest = [...messages].reverse().find(m => m.role === "assistant" && m.metrics);
  const speed = Number(latest?.metrics?.tokens_per_second);
  const used = Number(latest?.metrics?.prompt_tokens || 0) + Number(latest?.metrics?.generated_tokens || 0);
  const ctx = Number(modelHealth.effectiveContext || modelHealth.context || 0);
  const share = ctx > 0 && used > 0 ? Math.min(1, used / ctx) : null;
  const model = formatModelName(modelHealth.runtimeModelName || modelHealth.modelName).name;
  useEffect(() => { if (!note) return; const id = setTimeout(() => setNote(""), 4000); return () => clearTimeout(id); }, [note]);
  // PARITY A1: one waiting indicator. The answer row under the message names the blocking step; this chip keeps its
  // text and only pulses its dot while busy (no "Processing prompt", no second timer).
  // POLISH 2: live state without jargon. "Working" while anything runs (the step itself stays in the answer row).
  const label = note || (busy ? "Working" : attention || "Ready");
  const spoken = busy ? `${label}, working${status ? ` (${status})` : ""}` : label;
  const eject = async () => { setEjecting(true); try { await onUnload?.(); setNote("Models unloaded"); } catch (e) { setNote(String(e?.message || e)); } finally { setEjecting(false); } };
  const residents = Array.isArray(modelHealth.residentModels) ? modelHealth.residentModels : [];
  const ejectOne = async (row) => { setEjecting(true); try { await onUnloadModel?.(row.id); setNote(`${row.name} unloaded`); } catch (e) { setNote(String(e?.message || e)); } finally { setEjecting(false); } };
  return <Popover.Root>
    <Popover.Trigger className={"status-chip" + (busy ? " is-busy" : "") + (attention && !busy ? " is-attention" : "") + (share !== null && share > .85 ? " is-high" : "")} aria-label={`Local runtime: ${spoken}`} title="Local runtime">
      <span className={"status-chip-dot" + (loaded ? " is-loaded" : "")} aria-hidden="true" />
      <span className="status-chip-text">{label}</span>
    </Popover.Trigger>
    <Popover.Portal><Popover.Positioner side="bottom" align="end" sideOffset={8} collisionPadding={10} className="action-menu-positioner"><Popover.Popup className="status-popover" aria-label="Local runtime">
      <div className="status-popover-head"><strong>{model || "No model selected"}</strong><span>{loaded ? "Loaded on this computer" : "Not loaded"}</span></div>
      <dl className="status-popover-grid">
        <div><dt>Speed</dt><dd>{Number.isFinite(speed) && speed > 0 ? `${speed.toFixed(1)} tok/s` : "—"}</dd></div>
        <div><dt>Conversation length</dt><dd>{share !== null ? `${Math.round(share * 100)}%` : "—"}</dd></div>
        <div><dt>Memory free</dt><dd>{ram || "—"}</dd></div>
        <div><dt>Graphics memory free</dt><dd>{gpu || "—"}</dd></div>
      </dl>
      {residents.length > 0 && <ul className="status-popover-models" aria-label="Loaded models">{residents.map(row => <li key={row.id}>
        <span className="status-model-text"><strong>{formatModelName(row.name).name || row.name}</strong><span>{RESIDENT_KIND[row.kind] || "Model"} · {residentMemoryLine(row)}</span></span>
        {row.unloadable && <button type="button" onClick={() => ejectOne(row)} disabled={ejecting || busy || voiceMode} aria-label={`Unload ${formatModelName(row.name).name || row.name}`}>Unload</button>}
      </li>)}</ul>}
      <p className="status-popover-note"><ShieldCheck size={13} />Everything runs on this computer.</p>
      <div className="status-popover-actions">
        <button type="button" onClick={onRuntime}><Gauge size={14} />Model status</button>
        {loaded && <button type="button" onClick={eject} disabled={ejecting || busy || voiceMode} title={busy ? "Stop the answer before unloading" : "Unload models and free memory"}><PowerOff size={14} />Unload</button>}
      </div>
    </Popover.Popup></Popover.Positioner></Popover.Portal>
  </Popover.Root>;
}

/* ---------- Home quick actions ------------------------------------------------------------------------------- */

export const QUICK_ACTIONS = [
  { id: "image", label: "Create an image", note: "Draw or restyle a picture", Icon: ImagePlus },
  { id: "write", label: "Write or edit", note: "Drafts, replies and rewrites", Icon: WandSparkles },
  { id: "file", label: "Analyze a file", note: "PDFs, documents and photos", Icon: FileText },
  { id: "web", label: "Look something up", note: "Search the web with sources", Icon: Globe },
];

export function requestComposerTool(tool, text = "") {
  window.dispatchEvent(new CustomEvent("studio:composer-tool", { detail: { tool, text } }));
}

// E1: the clicked chip glides into the composer (a ghost copy; the real tool chip appears inside the composer).
function flyChip(chip) {
  try {
    const target = document.querySelector(".composer-wrap > .composer-shell");
    if (!chip || !target || matchMedia("(prefers-reduced-motion: reduce)").matches || !chip.animate) return;
    const from = chip.getBoundingClientRect(), to = target.getBoundingClientRect();
    const ghost = chip.cloneNode(true);
    ghost.classList.add("home-quick-action-ghost"); ghost.setAttribute("aria-hidden", "true");
    Object.assign(ghost.style, { position: "fixed", left: from.left + "px", top: from.top + "px", width: from.width + "px", margin: 0, pointerEvents: "none", zIndex: 60 });
    document.body.appendChild(ghost);
    const dx = to.left + 52 - from.left, dy = to.top + (to.height - from.height) / 2 - from.top;
    const run = ghost.animate([{ transform: "translate(0,0) scale(1)", opacity: 1 }, { transform: `translate(${dx}px,${dy}px) scale(.86)`, opacity: 0 }],
      { duration: 220, easing: "cubic-bezier(.2,.8,.2,1)" });
    run.onfinish = run.oncancel = () => ghost.remove();
    setTimeout(() => ghost.remove(), 320);  // background windows may never fire onfinish
  } catch { /* decorative only */ }
}

/** Chat timestamps arrive as epoch seconds from the backend, as milliseconds or as date text. */
export function chatTime(value) {
  const number = typeof value === "number" ? value : /^\d+(\.\d+)?$/.test(String(value || "")) ? Number(value) : NaN;
  if (Number.isFinite(number)) return number < 1e10 ? number * 1000 : number;
  return Date.parse(value || "") || 0;
}

/** "Today", "Yesterday", a weekday within the week, otherwise a short date. */
export function chatDay(value, now = new Date()) {
  const time = chatTime(value);
  if (!time) return "";
  const date = new Date(time);
  const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const age = Math.round((day(now) - day(date)) / 86400000);
  if (age <= 0) return "Today";
  if (age === 1) return "Yesterday";
  return date.toLocaleDateString(undefined, age < 7 ? { weekday: "long" } : { day: "numeric", month: "short" });
}

/** The newest real conversations, one click from the home screen. */
export function RecentChats({ chats = [], onOpen, onSearch, disabled = false }) {
  const recent = chats.filter((chat) => chat?.id && !chat.isDraftGroup && chat.title && chat.title !== "New chat")
    .slice().sort((a, b) => chatTime(b.updated) - chatTime(a.updated)).slice(0, 3);
  if (!recent.length) return null;
  return <section className="home-recent" aria-labelledby="home-recent-title">
    <div className="home-recent-head"><h2 id="home-recent-title">Pick up where you left off</h2>{onSearch && <button type="button" onClick={onSearch}>Search all</button>}</div>
    <ul>{recent.map((chat) => <li key={chat.id}><button type="button" disabled={disabled} onClick={() => onOpen(chat.id)}>
      <span>{chat.title}</span><time>{chatDay(chat.updated)}</time></button></li>)}</ul>
  </section>;
}

export function QuickActions() {
  return <div className="home-quick-actions" role="group" aria-label="Quick actions">
    {QUICK_ACTIONS.map(({ id, label, note, Icon }) => <button key={id} type="button" className="home-quick-action" aria-label={label}
      onClick={(event) => { flyChip(event.currentTarget); requestComposerTool(id); }}>
      <Icon size={18} strokeWidth={1.7} aria-hidden="true" /><span>{label}</span><small>{note}</small></button>)}
  </div>;
}

/* ---------- Composer tools --------------------------------------------------------------------------------- */

export const COMPOSER_TOOLS = {
  web: { label: "Web search", Icon: Globe, placeholder: "Search the web…" },
  image: { label: "Create image", Icon: ImagePlus, placeholder: "Describe an image…" },
  write: { label: "Write or edit", Icon: WandSparkles, placeholder: "What should I write or edit? Who is it for?" },
};

/** Text the backend routes on: the web prefix the chat route already honours, and an image request. */
export function applyComposerTool(tool, value) {
  const text = String(value || "").trim();
  if (!text) return text;
  if (tool === "write") return /^help me write\s*:/i.test(text) ? text : "Help me write: " + text;
  if (tool === "web") return /^search\s+the\s+web\b/i.test(text) ? text : "Search the web: " + text;
  if (tool === "image") return /^(?:create|generate|draw|make|paint|render|design)\b.*\b(?:image|picture|photo|illustration|drawing|logo|poster|wallpaper|art)\b/i.test(text) ? text : "Create an image of " + text.replace(/^(?:an?\s+image\s+of\s+)/i, "");
  return text;
}

export function ToolChip({ tool, onRemove }) {
  const spec = COMPOSER_TOOLS[tool];
  if (!spec) return null;
  const { Icon, label } = spec;
  return <span className="composer-tool-chip" data-tool={tool}><Icon size={14} strokeWidth={2} aria-hidden="true" /><span>{label}</span>
    <button type="button" className="composer-tool-chip-x" aria-label={`Remove ${label}`} title={`Remove ${label}`} onClick={onRemove}><X size={12} /></button></span>;
}

/** The + menu: a filterable list of things to add or do. Items with `checked` are toggles. */
export function PlusMenuList({ items, onClose }) {
  const [query, setQuery] = useState("");
  const shown = useMemo(() => { const q = query.trim().toLowerCase(); return q ? items.filter(i => (i.label + " " + (i.description || "")).toLowerCase().includes(q)) : items; }, [items, query]);
  const field = useRef(null);
  useEffect(() => { const id = requestAnimationFrame(() => field.current?.focus()); return () => cancelAnimationFrame(id); }, []);
  const move = (event) => {
    if (event.key === "Escape") { event.preventDefault(); onClose(); return; }
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const nodes = [...event.currentTarget.querySelectorAll('[role="menuitem"],[role="menuitemcheckbox"]')];
    if (!nodes.length) return;
    const current = nodes.indexOf(document.activeElement);
    const index = event.key === "Home" ? 0 : event.key === "End" ? nodes.length - 1 : current < 0 ? (event.key === "ArrowUp" ? nodes.length - 1 : 0) : (current + (event.key === "ArrowUp" ? -1 : 1) + nodes.length) % nodes.length;
    nodes[index]?.focus();
  };
  return <div className="plus-menu" onKeyDown={move}>
    <label className="plus-menu-search"><Search size={14} aria-hidden="true" /><input ref={field} value={query} onChange={e => setQuery(e.target.value)} placeholder="Search tools" aria-label="Search tools"
      onKeyDown={e => { if (e.key === "Enter" && shown[0]) { e.preventDefault(); shown[0].run(); } }} /></label>
    {shown.map(item => <button key={item.id} type="button" role={item.checked === undefined ? "menuitem" : "menuitemcheckbox"} aria-checked={item.checked === undefined ? undefined : !!item.checked}
      className="plus-menu-item" disabled={item.disabled} onClick={item.run}>
      <item.Icon size={16} strokeWidth={1.8} aria-hidden="true" />
      <span className="plus-menu-label">{item.label}</span>
      {item.description && <span className="plus-menu-desc">{item.description}</span>}
      {item.checked && <Check size={15} className="plus-menu-tick" aria-hidden="true" />}
    </button>)}
    {!shown.length && <p className="plus-menu-empty">No tool matches “{query}”.</p>}
  </div>;
}

export const PLUS_ICONS = { Paperclip, ImagePlus, Globe, FolderOpen, WandSparkles, Volume2, BookOpen };

/* ---------- Effort --------------------------------------------------------------------------------------------- */

// Per chat; Settings > Models & chat holds the default (which may be Auto: chosen per question).
export const EFFORT_LEVELS = [
  ["auto", "Auto", "Chosen for each question"],
  ["off", "Off", "Answers straight away"],
  ["low", "Low", "Shortest thinking"],
  ["medium", "Medium", "Balanced"],
  ["high", "High", "Thinks longer; slower"],
];
const EFFORT_LABEL = { auto: "Auto", off: "Off", low: "Low", medium: "Medium", high: "High" };

export function EffortMenu({ value, own = "", defaultLevel = "auto", onChange, disabled }) {
  // The trigger always names the option that carries the check mark.
  const current = EFFORT_LABEL[value] ? value : "auto";
  const label = EFFORT_LABEL[current];
  return <ActionMenu.Root>
    <ActionMenu.Trigger className="effort-chip" disabled={disabled} title="Thinking effort · Ctrl Shift M" aria-label={`Thinking effort: ${label}`}><span>{label}</span><ChevronDown size={12} className="effort-chip-caret" aria-hidden="true" /></ActionMenu.Trigger>
    <ActionMenu.Portal><ActionMenu.Positioner side="top" align="end" sideOffset={8} collisionPadding={10} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup effort-menu" aria-label="Thinking effort">
      <div className="effort-menu-head">Thinking effort</div>
      {/* "auto" clears this chat's own level, so it is listed only when the default itself is Auto. */}
      {EFFORT_LEVELS.filter(([id]) => id !== "auto" || defaultLevel === "auto").map(([id, text, note]) => <ActionMenu.Item key={id} onClick={() => onChange(id)} className={id === current ? "is-current" : ""}>
        <span className="effort-menu-label">{text}<small>{note}</small></span>{id === current && <Check size={15} aria-hidden="true" />}
      </ActionMenu.Item>)}
      {own && defaultLevel !== "auto" && <ActionMenu.Item onClick={() => onChange("auto")} className="effort-menu-default"><span className="effort-menu-label">Use default<small>{EFFORT_LABEL[defaultLevel] || "Auto"} · set in Settings</small></span></ActionMenu.Item>}
      <p className="effort-menu-note">Saved for this chat. Some models always think a little.</p>
    </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
  </ActionMenu.Root>;
}

/* ---------- Sidebar Projects section ----------------------------------------------------------------------------- */

export function ProjectsSection({ projects = [], chats = [], activeChat, activeProject = "", onOpenProject, onOpenChat, onAllProjects }) {
  const [open, setOpen] = useState(() => { try { return localStorage.getItem("offlinegpt-ui-sidebarProjects") !== "false"; } catch { return true; } });
  useEffect(() => { try { localStorage.setItem("offlinegpt-ui-sidebarProjects", String(open)); } catch { /* storage unavailable */ } }, [open]);
  if (!projects.length) return null;
  const byProject = new Map();
  for (const chat of chats) if (chat.projectId) { const list = byProject.get(chat.projectId) || []; list.push(chat); byProject.set(chat.projectId, list); }
  return <section className="sidebar-projects" aria-label="Projects">
    <button type="button" className="sidebar-section-head" aria-expanded={open} onClick={() => setOpen(v => !v)}><span>Projects</span><ChevronRight size={13} className="sidebar-section-caret" aria-hidden="true" /></button>
    {open && <div className="sidebar-project-list">
      {projects.slice(0, 6).map(project => <div key={project.id} className="sidebar-project">
        <button type="button" className={"sidebar-project-row" + (project.id === activeProject ? " active" : "")} aria-current={project.id === activeProject ? "page" : undefined} onClick={() => onOpenProject(project.id)} title={project.name}><FolderOpen size={15} aria-hidden="true" /><span className="truncate">{project.name}</span></button>
        {(byProject.get(project.id) || []).slice(0, 3).map(chat => <button key={chat.id} type="button" className={"sidebar-project-chat" + (chat.id === activeChat ? " active" : "")} onClick={() => onOpenChat(chat.id)} title={chat.title || "New chat"}><span className="truncate">{chat.title || "New chat"}</span></button>)}
      </div>)}
      {projects.length > 6 && <button type="button" className="sidebar-project-more" onClick={onAllProjects}>All projects</button>}
    </div>}
  </section>;
}

/* ---------- Response feedback (stored on this computer only) ---------------------------------------------------- */

// Saved in the app database through the bridge (getMessageFeedback / setMessageFeedback): the web view's
// localStorage is not kept between launches. Ratings saved there by older builds are moved over once.
const FEEDBACK_KEY = "offlinegpt-ui-responseFeedback";
const feedbackCache = new Map();
const feedbackListeners = new Set();
let feedbackBridge = null;
const notifyFeedback = () => feedbackListeners.forEach(listener => listener());
const legacyFeedback = () => { try { return JSON.parse(localStorage.getItem(FEEDBACK_KEY) || "{}") || {}; } catch { return {}; } };
export function initFeedback(bridge) {
  feedbackBridge = bridge || null;
  if (!bridge?.getMessageFeedback) { for (const [id, value] of Object.entries(legacyFeedback())) feedbackCache.set(id, value); notifyFeedback(); return; }
  bridge.getMessageFeedback(raw => {
    let saved = {};
    try { const result = JSON.parse(raw); if (result?.ok) saved = result.feedback || {}; } catch { /* keep what we have */ }
    for (const [id, value] of Object.entries(saved)) feedbackCache.set(id, value);
    const legacy = legacyFeedback();
    for (const [id, value] of Object.entries(legacy)) if (!feedbackCache.has(id) && (value === "up" || value === "down")) { feedbackCache.set(id, value); bridge.setMessageFeedback?.(id, value, () => {}); }
    if (Object.keys(legacy).length) { try { localStorage.removeItem(FEEDBACK_KEY); } catch { /* storage unavailable */ } }
    notifyFeedback();
  });
}
export function readFeedback(id) { return feedbackCache.get(String(id)) || ""; }
export function writeFeedback(id, value) {
  const key = String(id), next = value === "up" || value === "down" ? value : "";
  if (next) feedbackCache.set(key, next); else feedbackCache.delete(key);
  notifyFeedback();
  if (feedbackBridge?.setMessageFeedback) feedbackBridge.setMessageFeedback(key, next, () => {});
  else { try { const all = legacyFeedback(); if (next) all[key] = next; else delete all[key]; localStorage.setItem(FEEDBACK_KEY, JSON.stringify(all)); } catch { /* storage unavailable */ } }
}
const subscribeFeedback = (listener) => { feedbackListeners.add(listener); return () => feedbackListeners.delete(listener); };
export function useFeedback(id) { return useSyncExternalStore(subscribeFeedback, () => (id ? readFeedback(id) : "")); }

export { MessageCircleDashed };

/* ---------- Hover tooltips --------------------------------------------------------------------------------------- */

// POLISH 2: icon-only buttons get one shared tooltip that fades in (120 ms) after a short hover, instead of the
// browser's unstyled title box. The title moves to data-tip while shown and comes back on leave, so screen
// readers and tests still see it. Keyboard focus shows it too.
const TIP_SELECTOR = ".icon-button[title], .rail-button[title], .lightbox-btn[title], .image-action-btn.icon-only[title], .composer-tool-button[title]";
export function HoverTooltips() {
  const [tip, setTip] = useState(null);
  useEffect(() => {
    let timer = 0, owner = null;
    const restore = () => { if (owner?.dataset.tip !== undefined) { owner.setAttribute("title", owner.dataset.tip); delete owner.dataset.tip; } owner = null; };
    const hide = () => { clearTimeout(timer); restore(); setTip(null); };
    const show = (el, delay) => {
      if (el === owner) return;
      hide();
      const text = el.getAttribute("title");
      if (!text) return;
      owner = el; el.dataset.tip = text; el.removeAttribute("title");
      timer = setTimeout(() => {
        if (owner !== el || !el.isConnected) return;
        const r = el.getBoundingClientRect();
        const below = r.bottom + 40 < innerHeight;
        setTip({ text, x: Math.min(innerWidth - 12, Math.max(12, r.left + r.width / 2)), y: below ? r.bottom + 6 : r.top - 6, below });
      }, delay);
    };
    const over = e => { const el = e.target.closest?.(TIP_SELECTOR) || (owner && e.target.closest?.("[data-tip]") === owner ? owner : null); if (el) show(el, 450); else if (owner) hide(); };
    const focus = e => { const el = e.target.closest?.(TIP_SELECTOR); if (el && el.matches(":focus-visible")) show(el, 0); };
    document.addEventListener("pointerover", over, true);
    document.addEventListener("focusin", focus, true);
    document.addEventListener("focusout", hide, true);
    document.addEventListener("pointerdown", hide, true);
    window.addEventListener("blur", hide);
    return () => { hide(); document.removeEventListener("pointerover", over, true); document.removeEventListener("focusin", focus, true); document.removeEventListener("focusout", hide, true); document.removeEventListener("pointerdown", hide, true); window.removeEventListener("blur", hide); };
  }, []);
  if (!tip) return null;
  return <div className={"hover-tip" + (tip.below ? " is-below" : " is-above")} role="tooltip" style={{ left: tip.x, top: tip.y }}>{tip.text}</div>;
}
