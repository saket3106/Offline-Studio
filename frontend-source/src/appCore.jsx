// Small helpers the app shell, chat, images and settings share: bridge calls, settings reads and writes, icon buttons.
import React, { useEffect } from "react";
import { desktopCall } from "./dataAccess.js";
import { formatModelName, formatFileSize } from "./uiLogic.js";
import { File, FileImage, FileText, X } from "lucide-react";

export const fileUrl = (path = "") => {

  if (!path) return "";

  if (/^(file|data|https?):/i.test(path)) return path;

  return "file:///" + path.replace(/\\/g, "/").split("/").map((part, i) => i === 0 ? part : encodeURIComponent(part)).join("/");

};

// A bridge that returns nothing (null, undefined, "null" after a timeout or a missing method) yields the fallback, so
// callers that read r.ok / r.path never throw (F0.5 click probe found five such crashes).
export const parse = (value, fallback = null) => { try { const v = JSON.parse(value); return v ?? fallback; } catch { return fallback; } };

export const writeTheme = (value) => { try { localStorage.setItem("offline-gpt-theme", value); } catch { /* Python settings also persist the selected theme. */ } };
export const call = typeof desktopCall === "function" ? desktopCall : (bridge, method, ...args) => new Promise((resolve, reject) => {

  if (!bridge?.[method]) return resolve(null);

  try { bridge[method](...args, resolve); } catch (error) { reject(error); }

});

// assistantPlan and routeMessage may ask the chat model: they run off the window's thread and answer with an event.
let backgroundRequests = 0;
export const askInBackground = async (bridge, method, ...args) => {
  if (!bridge?.askInBackground || !bridge.event?.connect) return call(bridge, method, ...args);
  const id = `bg-${Date.now()}-${++backgroundRequests}`;
  let receive, timer;
  try {
    const reply = new Promise((resolve, reject) => {
      receive = (raw) => {
        if (typeof raw !== "string" || !raw.includes(id)) return;
        const event = parse(raw, {});
        if (event.type === "backgroundReply" && event.id === id) resolve(event.reply);
      };
      bridge.event.connect(receive);
      timer = window.setTimeout(() => reject(new Error("The request took too long.")), 45000);
    });
    const taken = parse(await call(bridge, "askInBackground", id, method, JSON.stringify(args)), {});
    return taken.ok ? await reply : JSON.stringify(taken);
  } finally { window.clearTimeout(timer); bridge.event.disconnect?.(receive); }
};

export const settingsRequest = async (bridge, method, ...args) => {

  if (!bridge?.[method]) throw new Error("The desktop connection is unavailable. Reopen settings after the application connects.");

  let timer;

  try {

    return await Promise.race([call(bridge, method, ...args), new Promise((_, reject) => {

      timer = window.setTimeout(() => reject(new Error("The desktop did not respond. Reload local settings before retrying.")), 12000);

    })]);

  } finally { window.clearTimeout(timer); }

};

export const copyLocalText = async (bridge, value) => {

  if (!value) return false;

  if (bridge?.copyText) {

    try {

      const result = parse(await call(bridge, "copyText", value), {});

      if (result?.ok === true) return true;

    } catch { /* Fall through to the browser clipboard. */ }

  }

  try {

    if (navigator.clipboard?.writeText) {

      await navigator.clipboard.writeText(value);

      return true;

    }

  } catch { /* Embedded file:// views may not expose the Clipboard API. */ }

  // QWebEngine can deny both the Qt bridge and Clipboard API in some focus

  // states. A temporary textarea provides a local, synchronous fallback.

  try {

    const textarea = document.createElement("textarea");

    textarea.value = value;

    textarea.setAttribute("readonly", "");

    textarea.style.position = "fixed";

    textarea.style.opacity = "0";

    textarea.style.pointerEvents = "none";

    document.body.appendChild(textarea);

    textarea.select();

    const copied = document.execCommand("copy");

    textarea.remove();

    return copied;

  } catch {

    return false;

  }

};

export function IconButton({ title, children, onClick, className = "", disabled = false, ...props }) {

  return <button type="button" className={"icon-button " + className} title={title} aria-label={title} onClick={onClick} disabled={disabled} {...props}>{children}</button>;

}

export function useDismissiblePanel(open, setOpen, panelRef) {

  useEffect(() => {

    if (!open) return undefined;

    const onPointerDown = (event) => { if (!panelRef.current?.contains(event.target)) setOpen(false); };

    const onKeyDown = (event) => { if (event.key === "Escape") { setOpen(false); panelRef.current?.querySelector("[aria-haspopup]")?.focus(); } };

    document.addEventListener("pointerdown", onPointerDown);

    document.addEventListener("keydown", onKeyDown);

    return () => {

      document.removeEventListener("pointerdown", onPointerDown);

      document.removeEventListener("keydown", onKeyDown);

    };

  }, [open, setOpen, panelRef]);

}

export function modelDisplayName(modelHealth = {}) {

  if (modelHealth.modelSelectionState === "missing-model") return "Select a model";

  const value = String(modelHealth.modelName || "Local model");
  return typeof formatModelName === "function" ? formatModelName(value).name : value;

}

export function FilePill({ file, onRemove }) {

  const ext = (file.name || "").split(".").pop()?.toLowerCase();

  const isImage = ["png", "jpg", "jpeg", "webp", "bmp"].includes(ext);

  const Icon = isImage ? FileImage : ["pdf", "doc", "docx", "pptx", "xlsx", "csv", "txt", "md", "rtf"].includes(ext) ? FileText : File;

  const pasted = file.kind === "Pasted text";
  const thumb = file.preview || (isImage && file.path ? fileUrl(file.path) : "");
  const detail = file.pending
    ? (Number.isFinite(file.progress) ? `Attaching… ${Math.round(file.progress * 100)}%` : "Attaching…")
    : [pasted ? "Pasted text" : (file.kind || ext?.toUpperCase() || "File"), formatFileSize(file.size), pasted && file.lines ? `${file.lines} lines` : ""].filter(Boolean).join(" · ");
  return <div className={`file-pill ${thumb ? "file-pill-image" : ""}${file.pending ? " is-pending" : ""}`} title={file.name}>

    {thumb ? <span className="file-thumbnail"><img src={thumb} alt="" /></span> : <span className="file-icon"><Icon size={16} /></span>}

    <span className="file-meta"><strong>{pasted ? "Pasted text" : file.name}</strong><small>{detail}</small></span>

    {file.pending && <span className="file-progress" aria-hidden="true"><span style={{ width: `${Math.round((Number.isFinite(file.progress) ? file.progress : .35) * 100)}%` }} /></span>}

    {onRemove && <IconButton title={file.pending ? "Cancel attachment" : "Remove attachment"} onClick={onRemove}><X size={15} /></IconButton>}

  </div>;

}

export function unwrapOuterPromptEnvelope(text) {

  if (!text || typeof text !== "string") return text;

  const trimmed = text.trim();

  const fenceMatch = trimmed.match(/^(`{3,}|~{3,})([a-zA-Z0-9_-]*)\s*\n([\s\S]*?)\n\1$/);

  if (fenceMatch) {

    const lang = (fenceMatch[2] || "").toLowerCase();

    const body = fenceMatch[3];

    const hasInnerFences = /(`{3,}|~{3,})/.test(body);

    const hasNumberedTasks = /(?:^|\n)\s*(?:Task|Question|Part)?\s*\d+[.)]/i.test(body);

    const isDocLang = !lang || ["markdown", "md", "text", "txt"].includes(lang);

    if (hasInnerFences || hasNumberedTasks || isDocLang) {

      return body.trim();

    }

  }

  return text;

}

// One short word for what the app is doing before the first token arrives.
export const replyPhase = (status) => /load|starting|engine/i.test(status || "") ? "Loading model" : /search|web/i.test(status || "") ? "Searching" : /reading|retriev|document|file/i.test(status || "") ? "Reading" : /image/i.test(status || "") ? "Preparing image" : /stop/i.test(status || "") ? "Stopping" : "Thinking";

export function ActivityIndicator() {

  return <span className="activity-spinner" aria-hidden="true" />;

}

export function formatDuration(seconds) {

  const safe = Math.max(0, Math.floor(Number(seconds) || 0));

  const hours = Math.floor(safe / 3600);

  const minutes = Math.floor((safe % 3600) / 60);

  const remainder = safe % 60;

  if (hours) return `${hours}h ${String(minutes).padStart(2, "0")}m`;

  if (minutes) return `${minutes}m ${String(remainder).padStart(2, "0")}s`;

  return `${remainder}s`;

}

export function stripUiControlArtifacts(value) {

  const lines = String(value || "").match(/[^\n]*\n|[^\n]+$/g) || [];

  let fenceChar = "";

  let fenceSize = 0;

  let hasVisibleContent = false;

  return lines.filter((line) => {

    const body = line.replace(/[\r\n]+$/, "");

    const artifact = body.trim().toLowerCase();

    if (!fenceChar && (artifact === "svgcopy" || (hasVisibleContent && ["svg", "copy"].includes(artifact)))) return false;

    const fence = body.match(/^[ \t]*(`{3,}|~{3,})/);

    if (fence) {

      const marker = fence[1];

      if (!fenceChar) { fenceChar = marker[0]; fenceSize = marker.length; }

      else if (marker[0] === fenceChar && marker.length >= fenceSize) { fenceChar = ""; fenceSize = 0; }

    }

    if (body.trim()) hasVisibleContent = true;

    return true;

  }).join("");

}
