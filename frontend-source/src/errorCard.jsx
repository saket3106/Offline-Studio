// A6: one error card for every chat, image and tool error. One row with the icon and a title, one human sentence
// under it, inline "Try again" and "Details". Details shows the diagnostic ID and copies it. No raw "Error:" prefix.
import React, { useState } from "react";
import { AlertCircle, RotateCcw, ChevronDown, Copy, Check } from "lucide-react";

const PREFIX = /^\s*(?:Task could not finish\.?\s*)?(?:Error:|Image engine error:|Vision error:|Document error:|(?:GPT-OSS|Local model) prompt planning error:|Routing error:)\s*/i;
const DIAGNOSTIC = /\s*(?:\(?\s*(?:Diagnostic|Reference|Ref|ID)\s*[:#]\s*([A-Za-z0-9][\w-]{5,})\s*\)?\.?)\s*$/i;

// Known internal wordings -> one plain sentence. Anything else keeps its own first sentence.
const HUMAN = [
  [/ran out of time|timed out|took too long/i, "The local model took too long, so the answer was stopped."],
  [/exhausted its response budget|response budget/i, "The answer ran out of room before it finished."],
  [/not running|engine is not running|failed to start|could not start/i, "The local model isn’t running. It restarts when you try again."],
  [/out of memory|not enough (?:memory|ram|vram)|cuda.*memory|allocate/i, "There wasn’t enough free memory on this PC to finish."],
  [/cancel+ed/i, "It was stopped before it finished."],
  [/bridge unavailable/i, "This part of Offline Studio isn’t ready yet."],
  [/read-only UI fixture/i, "Not available in this preview."],
  [/finished without a visible (?:final )?answer|empty (?:visible )?answer/i, "The model finished without writing an answer."],
];

const TITLES = { chat: "Couldn’t finish the answer", image: "Couldn’t make the image", vision: "Couldn’t read the image", document: "Couldn’t read the document", tool: "Couldn’t finish that step" };

export function errorKind(text = "") {
  const t = String(text || "");
  if (/^\s*Image engine error:/i.test(t)) return "image";
  if (/^\s*Vision error:/i.test(t)) return "vision";
  if (/^\s*Document error:/i.test(t)) return "document";
  return "chat";
}

/** {title, explanation, diagnostic} for an error string. */
export function describeError(text = "", kind = null) {
  const raw = String(text || "").trim();
  const k = kind || errorKind(raw);
  let body = raw.replace(PREFIX, "").trim();
  let diagnostic = "";
  const d = DIAGNOSTIC.exec(body);
  if (d) { diagnostic = d[1]; body = body.slice(0, d.index).trim(); }
  body = body.replace(/\s*Fix in Settings ▸ [A-Za-z ]+[.\s]*$/m, "").trim();
  const known = HUMAN.find(([re]) => re.test(body));
  let explanation = known ? known[1] : (body.split(/(?<=[.!?])\s+/)[0] || "Something went wrong.");
  if (!/[.!?…]$/.test(explanation)) explanation += ".";
  explanation = explanation.charAt(0).toUpperCase() + explanation.slice(1);
  return { title: TITLES[k] || TITLES.chat, explanation, diagnostic, detail: known && body !== explanation ? body : "" };
}

/** E7: a toast or inline message never shows tracebacks, exception class names, file paths or error codes. */
const TECHNICAL = /Traceback|\b[A-Z]\w*(?:Error|Exception)\b\s*:|\[Errno|\berrno\b|HRESULT|0x[0-9a-f]{6,}|\bstack trace\b|\bat line \d|\b[A-Za-z]:\\\S+|\/[\w.-]+\/[\w./-]+\.\w{2,4}|\{"[^"]*":|\bundefined\b|\bnull\b|\bNaN\b/;
export function plainError(text = "", fallback = "Something went wrong. Please try again.") {
  const raw = String(text || "").trim();
  if (!raw) return fallback;
  const body = raw.replace(PREFIX, "").replace(DIAGNOSTIC, "").trim();
  const known = HUMAN.find(([re]) => re.test(body));
  if (known) return known[1];
  if (TECHNICAL.test(body) || body.length > 160) return fallback;
  return raw;
}

export function ErrorCard({ text = "", kind = null, title = null, onRetry = null, retryLabel = "Try again", extra = null, compact = false, className = "" }) {
  const info = describeError(text, kind);
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const hasDetails = !!(info.diagnostic || info.detail);
  const copy = async () => {
    try { await navigator.clipboard?.writeText(info.diagnostic || info.detail); setCopied(true); setTimeout(() => setCopied(false), 1600); } catch { /* clipboard unavailable: the ID stays selectable */ }
  };
  return <div className={`error-card${compact ? " is-compact" : ""} ${className}`.trim()} role="alert">
    <div className="error-card-head"><AlertCircle size={16} aria-hidden="true" /><strong>{title || info.title}</strong></div>
    <p className="error-card-text">{info.explanation}</p>
    {(onRetry || hasDetails || extra) && <div className="error-card-actions">
      {onRetry && <button type="button" className="error-card-button is-primary" onClick={onRetry}><RotateCcw size={13} aria-hidden="true" />{retryLabel}</button>}
      {hasDetails && <button type="button" className="error-card-button" aria-expanded={open} onClick={() => setOpen(v => !v)}>Details<ChevronDown size={13} aria-hidden="true" className={open ? "is-open" : undefined} /></button>}
      {extra}
    </div>}
    {open && hasDetails && <div className="error-card-details">
      {info.detail && <p>{info.detail}</p>}
      {info.diagnostic && <div className="error-card-id"><span>Diagnostic ID</span><code>{info.diagnostic}</code><button type="button" className="error-card-button" onClick={copy} aria-label="Copy diagnostic ID">{copied ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}{copied ? "Copied" : "Copy"}</button></div>}
    </div>}
  </div>;
}
