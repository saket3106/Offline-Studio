import React, { useEffect, useState, useSyncExternalStore } from "react";
import { Rocket, Zap, Mail, MessageCircle, X, ListChecks, ChevronDown } from "lucide-react";

// Local assistant action cards: preview → Confirm / Cancel. Nothing runs on this PC until the
// user confirms here or says "yes" in Live Voice. Cards come from bridge.assistantPlan and are
// updated by "assistantAction" events.

const TITLES = { launch: "Open app", power: "Power mode", email: "Email", whatsapp: "WhatsApp" };
const ICONS = { launch: Rocket, power: Zap, email: Mail, whatsapp: MessageCircle };
const toLocalInput = (seconds) => {
  if (!seconds) return "";
  const d = new Date(seconds * 1000); const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

export function mergeAssistantCard(cards, card) {
  if (!card?.id) return cards;
  const index = cards.findIndex((c) => c.id === card.id);
  if (index < 0) return [...cards, { ...card, createdAt: card.createdAt || Date.now() }].slice(-20);
  const next = cards.slice(); next[index] = { ...cards[index], ...card }; return next;
}

// Email account: connect once (the sign-in is tested before anything is saved), then scheduled
// emails are sent by this app at the chosen time with no Gmail window and no Send click.
export function EmailSetup({ onSave, account, compact = false }) {
  const [email, setEmail] = useState(account?.email || ""); const [password, setPassword] = useState(""); const [name, setName] = useState(account?.name || "");
  const [host, setHost] = useState(""); const [saving, setSaving] = useState(false); const [error, setError] = useState("");
  useEffect(() => { if (account?.email) setEmail(account.email); if (account?.name) setName(account.name); }, [account?.email, account?.name]);
  const connected = !!(account?.email && account?.passwordStored);
  const run = async (data) => {
    setSaving(true); setError("");
    const result = await onSave(data);
    setSaving(false); if (!result?.ok) setError(result?.error || "Could not connect the email account."); else setPassword("");
    return result;
  };
  if (connected) return (
    <div className="assistant-setup email-connected" role="group" aria-label="Email account">
      <p className="email-status"><span className="email-dot" aria-hidden="true"/>Connected as <strong>{account.email}</strong>{account.name ? ` · signs as ${account.name}` : ""}</p>
      <p className="assistant-note">Scheduled emails are sent automatically from this account at the chosen time while Offline Studio is running. No Gmail window, no Send button.</p>
      {!compact && <div className="assistant-actions"><button className="assistant-secondary" disabled={saving} onClick={() => run({ disconnect: true })}>{saving ? "Disconnecting…" : "Disconnect"}</button></div>}
      {error && <p className="assistant-error" role="alert">{error}</p>}
    </div>
  );
  const gmail = /@[^@\s]+\.[a-z]{2,}$/i.test(email.trim()) && !/@(outlook|hotmail|live|yahoo|icloud)\./i.test(email);
  return (
    <div className="assistant-setup" role="group" aria-label="Email account setup">
      <p className="assistant-note">Connect your email once to send and schedule emails automatically. The password is encrypted for this Windows user and only used to sign in to your mail server.</p>
      <div className="assistant-grid">
        <label>Your email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@gmail.com" autoComplete="off"/></label>
        <label>Your name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="Signs your emails"/></label>
        <label>App password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="16 letters, spaces are fine" autoComplete="new-password"/></label>
        <label>Mail server (optional)<input value={host} onChange={(e) => setHost(e.target.value)} placeholder="Leave empty, found automatically"/></label>
      </div>
      {gmail && <p className="assistant-note">Gmail and Google college/work accounts need an App Password, not your normal password: Google Account → Security → 2-Step Verification → App passwords. Create one named “Offline Studio” and paste it here.</p>}
      {error && <p className="assistant-error" role="alert">{error}</p>}
      <div className="assistant-actions"><button className="assistant-primary" disabled={saving || !email.trim() || !password.trim()} onClick={() => run({ email: email.trim(), password, name: name.trim(), ...(host.trim() ? { smtpHost: host.trim() } : {}) })}>{saving ? "Testing sign-in…" : "Connect & test"}</button></div>
    </div>
  );
}

function AssistantCard({ card, onExecute, onCancel, onDismiss, onSaveEmail, inTray = false }) {
  const [to, setTo] = useState(card.to || ""); const [subject, setSubject] = useState(card.subject || "");
  const [body, setBody] = useState(card.body || ""); const [when, setWhen] = useState(toLocalInput(card.sendAt));
  const [choice, setChoice] = useState(0); const [usePower, setUsePower] = useState(true);
  const [configured, setConfigured] = useState(!!card.configured);
  const [phone, setPhone] = useState(card.phone || ""); const [text, setText] = useState(card.text || "");
  useEffect(() => { if (card.status === "awaiting" && card.kind === "email") { setSubject(card.subject || ""); setBody(card.body || ""); setTo((v) => v || card.to || ""); } }, [card.status, card.subject, card.body]);
  useEffect(() => { if (!inTray && ["done", "cancelled"].includes(card.status)) { const t = setTimeout(() => onDismiss(card.id), 2500); return () => clearTimeout(t); } }, [card.status, inTray, card.id]);
  const awaiting = card.status === "awaiting"; const running = card.status === "running";
  const final = ["done", "scheduled", "cancelled"].includes(card.status);
  const confirm = () => {
    if (card.kind === "email") {
      const sendAt = when ? new Date(when).getTime() / 1000 : null;
      onExecute(card.id, { to, subject, body, sendAt });
    } else if (card.kind === "whatsapp") {
      onExecute(card.id, { to, phone, text, sendAt: when ? new Date(when).getTime() / 1000 : null });
    } else if (card.kind === "launch") onExecute(card.id, { appIndex: choice, power: usePower });
    else onExecute(card.id, {});
  };
  const openGmail = () => onExecute(card.id, { to, subject, body, sendAt: when ? new Date(when).getTime() / 1000 : null, via: "gmail" });
  const apps = card.kind === "launch" && card.app ? [card.app, ...(card.alternatives || [])] : [];
  const scheduled = (card.kind === "email" || card.kind === "whatsapp") && when && new Date(when).getTime() > Date.now() + 30000;
  const verb = card.kind === "whatsapp" ? (scheduled ? "Schedule" : "Open in WhatsApp") : card.kind === "email" ? (scheduled ? "Schedule" : "Send") : card.kind === "launch" ? (card.gaming ? "Play" : "Open") : "Switch";
  return (
    <section className={`assistant-card is-${card.status}${inTray ? " in-tray" : ""}`} aria-label={`${TITLES[card.kind] || "Action"}: ${card.summary || ""}`}>
      {!inTray && <header className="assistant-card-head">
        <span className="assistant-icon" aria-hidden="true">{React.createElement(ICONS[card.kind] || Zap, { size: 16, strokeWidth: 1.75 })}</span>
        <div className="assistant-head-text">
          <strong>{TITLES[card.kind] || "Action"}</strong>
          <span className="assistant-summary" role="status" aria-live="polite">{card.status === "drafting" ? "Writing your email with the local model…" : card.summary}</span>
        </div>
        <button className="assistant-close" aria-label="Dismiss" onClick={() => (awaiting || card.status === "drafting" ? onCancel(card.id) : onDismiss(card.id))}><X size={15} strokeWidth={1.75}/></button>
      </header>}
      {card.request && <p className="assistant-request">“{card.request}”</p>}
      {inTray && card.status === "drafting" && <p className="assistant-note" role="status">Writing your email with the local model…</p>}
      {card.kind === "launch" && apps.length > 1 && awaiting && (
        <div className="assistant-choices" role="radiogroup" aria-label="Which app">
          {apps.map((app, i) => (
            <label key={app.target} className={i === choice ? "is-selected" : ""}>
              <input type="radio" name={`app-${card.id}`} checked={i === choice} onChange={() => setChoice(i)}/>
              {app.name}<small>{app.source}</small>
            </label>
          ))}
        </div>
      )}
      {card.kind === "launch" && card.power && awaiting && (
        <label className="assistant-toggle"><input type="checkbox" checked={usePower} onChange={(e) => setUsePower(e.target.checked)}/>Gaming mode: {card.power.target?.name} power plan + Windows Game Mode</label>
      )}
      {card.kind === "email" && !final && (
        <div className="assistant-email">
          {!configured && (
            <details className="assistant-email-setup-toggle" open={!!card.sendAt || undefined}>
              <summary>{card.sendAt ? "To send this automatically at the scheduled time, connect your email" : "Send automatically without opening Gmail (connect your account)"}</summary>
              <EmailSetup onSave={async (data) => { const r = await onSaveEmail(data); if (r?.ok) setConfigured(true); return r; }}/>
            </details>
          )}
          <label>To<input type="email" value={to} onChange={(e) => setTo(e.target.value)} placeholder="name@example.com" disabled={!awaiting}/></label>
          <label>Subject<input value={subject} onChange={(e) => setSubject(e.target.value)} disabled={!awaiting}/></label>
          <label>Message<textarea rows={inTray ? 7 : 8} value={body} onChange={(e) => setBody(e.target.value)} disabled={!awaiting}/></label>
          <label>Send at (optional)<input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} disabled={!awaiting}/></label>
        </div>
      )}
      {card.kind === "whatsapp" && !final && (
        <div className="assistant-email">
          <label>To<input value={to} onChange={(e) => setTo(e.target.value)} placeholder="Name" disabled={!awaiting}/></label>
          <label>Phone (optional)<input type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91 98765 43210, or pick the chat in WhatsApp" disabled={!awaiting}/></label>
          <label>Message<textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} disabled={!awaiting}/></label>
          <label>Send at (optional)<input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} disabled={!awaiting}/></label>
          <p className="assistant-note">WhatsApp opens with the message typed in. You press Send there.</p>
        </div>
      )}
      {card.error && !final && <p className="assistant-error" role="alert">{card.error}</p>}
      {(awaiting || running || card.status === "drafting") && (
        <div className="assistant-actions">
          {card.kind === "email" && !configured
            ? <button className="assistant-primary" disabled={!awaiting || !body} onClick={openGmail}>{running ? "Working…" : scheduled ? "Schedule in Gmail" : "Open in Gmail"}</button>
            : <button className="assistant-primary" disabled={!awaiting || (card.kind === "email" && (!to || !body)) || (card.kind === "whatsapp" && !text.trim())} onClick={confirm}>{running ? "Working…" : verb}</button>}
          {card.kind === "email" && configured && <button className="assistant-secondary" disabled={!awaiting || !body} onClick={openGmail}>Open in Gmail</button>}
          <button className="assistant-secondary" disabled={running} onClick={() => onCancel(card.id)}>Cancel</button>
          {card.source === "voice" && awaiting && <span className="assistant-hint">or say “yes”</span>}
        </div>
      )}
    </section>
  );
}

// Background progress (writing, scheduled, sending, done) shows as a small toast at the top right;
// only cards that need the user (review, missing address) stay in the chat.
export const isToast = (card) => ["running", "scheduled", "done", "cancelled"].includes(card.status) || (card.status === "drafting" && !!card.sendAt);

function Toast({ card, onCancel, onDismiss }) {
  const Icon = ICONS[card.kind] || Mail;
  useEffect(() => {
    if (card.status !== "done" && card.status !== "cancelled") return undefined;
    const timer = setTimeout(() => onDismiss(card.id), 2500); return () => clearTimeout(timer);
  }, [card.status, card.id]);
  const title = card.status === "drafting" ? "Writing email…" : card.status === "running" ? "Working…"
    : card.status === "scheduled" ? (card.kind === "email" ? "Email scheduled" : "Scheduled") : card.status === "cancelled" ? "Cancelled" : card.kind === "email" ? "Email sent" : "Done";
  const when = card.sendAt ? new Date(card.sendAt * 1000).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" }) : "";
  const line = card.status === "scheduled" && card.kind === "email" ? `To ${card.to}${when ? ` · ${when}` : ""}` : (card.summary || card.to || "");
  return (
    <div className={`assistant-toast is-${card.status}`} role="status">
      <span className="assistant-toast-icon" aria-hidden="true">{card.status === "drafting" || card.status === "running" ? <span className="assistant-toast-spin"/> : <Icon size={15}/>}</span>
      <div className="assistant-toast-text"><strong>{title}</strong><small title={line}>{line}</small></div>
      {card.status === "scheduled" && <button className="assistant-toast-action" onClick={() => onCancel(card.id)}>Undo</button>}
      <button className="assistant-toast-close" aria-label="Dismiss" onClick={() => onDismiss(card.id)}><X size={13}/></button>
    </div>
  );
}

// ---------------------------------------------------------------- task tray
// Owner request 2026-11-13: action cards no longer sit in the middle of the chat. Every task (email,
// WhatsApp, app launch, power mode, PC-assistant run) lives in one tray at the top right: a header
// button with a count, and a panel to view, edit, confirm, stop, cancel and clear tasks. A task that
// needs the user opens the panel by itself; progress still shows as small toasts when it is closed.
const NEEDS_USER = ["awaiting", "drafting"];
const ACTIVE = ["awaiting", "drafting", "running", "planning", "scheduled"];
const STATUS_LABEL = { awaiting: "Needs you", drafting: "Writing", running: "Working", planning: "Planning", scheduled: "Scheduled",
  done: "Done", cancelled: "Cancelled", error: "Failed", not_found: "Not found", stopped: "Stopped" };
export const taskRank = (status) => (NEEDS_USER.includes(status) ? 0 : ACTIVE.includes(status) ? 1 : 2);
// The app stamps a card in seconds, the page in milliseconds: "498793 h ago" (real app 2026-12-17).
export const cardTime = (value) => (value > 0 && value < 1e11 ? value * 1000 : value || 0);
const ago = (ms) => { const s = Math.max(0, Math.round((Date.now() - ms) / 1000)); return s < 60 ? "just now" : s < 3600 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`; };

// While a TaskTray is mounted it owns the toasts; AssistantCards then leaves them out (no duplicate stacks, and
// its dismiss would delete the card for good while the tray only hides the toast).
let trayCount = 0; const trayListeners = new Set();
const trayChanged = (delta) => { trayCount += delta; trayListeners.forEach((l) => l()); };
const subscribeTray = (l) => { trayListeners.add(l); return () => trayListeners.delete(l); };
const trayMounted = () => trayCount > 0;

export function TaskTray({ cards = [], runs = [], renderRun, onExecute, onCancel, onDismiss, onSaveEmail, onStopRun, onDismissRun, onHideToast }) {
  useEffect(() => { trayChanged(1); return () => trayChanged(-1); }, []);
  const [open, setOpen] = useState(false); const [expanded, setExpanded] = useState(null);
  const known = React.useRef(new Set(cards.map((c) => c.id))); const root = React.useRef(null);
  const items = [
    ...cards.map((card) => ({ id: card.id, type: "card", card, status: card.status, at: cardTime(card.createdAt),
      title: TITLES[card.kind] || "Action", line: card.status === "drafting" ? "Writing with the local model…" : (card.summary || card.request || ""), Icon: ICONS[card.kind] || Zap })),
    ...runs.map((run) => ({ id: run.id, type: "run", run, status: run.status, at: (run.startedAt || 0) * 1000,
      title: "PC assistant", line: run.request || "", Icon: Zap })),
  ].sort((a, b) => taskRank(a.status) - taskRank(b.status) || b.at - a.at);
  const attention = items.filter((i) => NEEDS_USER.includes(i.status)).length;
  const active = items.filter((i) => ACTIVE.includes(i.status)).length;
  // A new task that needs the user opens the tray on it.
  useEffect(() => {
    const fresh = cards.find((c) => !known.current.has(c.id) && NEEDS_USER.includes(c.status));
    cards.forEach((c) => known.current.add(c.id));
    if (fresh) { setOpen(true); setExpanded(fresh.id); }
  }, [cards]);
  useEffect(() => {
    if (!open) return undefined;
    const key = (e) => { if (e.key === "Escape") setOpen(false); };
    const click = (e) => { if (root.current && !root.current.contains(e.target) && !e.target.closest?.(".assistant-toasts")) setOpen(false); };
    document.addEventListener("keydown", key); document.addEventListener("mousedown", click);
    return () => { document.removeEventListener("keydown", key); document.removeEventListener("mousedown", click); };
  }, [open]);
  const finished = items.filter((i) => taskRank(i.status) === 2);
  const clearFinished = () => finished.forEach((i) => (i.type === "card" ? onDismiss(i.id) : onDismissRun?.(i.id)));
  const remove = (item) => {
    if (item.type === "run") return ACTIVE.includes(item.status) ? onStopRun?.(item.id) : onDismissRun?.(item.id);
    return ["awaiting", "drafting", "scheduled"].includes(item.status) ? onCancel(item.id) : onDismiss(item.id);
  };
  const toasts = open ? [] : cards.filter((c) => isToast(c) && !c.toastHidden);
  return (
    <div className="task-tray" ref={root}>
      <button type="button" className={`icon-button task-tray-button${attention ? " needs-you" : active ? " is-active" : ""}${!items.length && !open ? " is-empty" : ""}`} aria-expanded={open} aria-haspopup="dialog" aria-label="Tasks"
        title={attention ? `${attention} task${attention > 1 ? "s" : ""} need${attention > 1 ? "" : "s"} you` : active ? `${active} task${active > 1 ? "s" : ""} running` : "Background tasks"}
        onClick={() => setOpen((v) => !v)}>
        <ListChecks size={18} strokeWidth={1.75}/>
        {(attention || active) > 0 && <span className="task-tray-badge" aria-hidden="true">{attention || active}</span>}
      </button>
      {open && (
        <div className="task-panel" role="dialog" aria-label="Tasks">
          <header className="task-panel-head">
            <div><strong>Tasks</strong><small>{items.length ? `${active} active · ${finished.length} finished` : "Nothing yet"}</small></div>
            {finished.length > 0 && <button type="button" className="task-link" onClick={clearFinished} aria-label="Clear all completed">Clear all completed</button>}
            <button type="button" className="assistant-close" aria-label="Close tasks" onClick={() => setOpen(false)}><X size={15} strokeWidth={1.75}/></button>
          </header>
          {!items.length && <p className="task-empty">Ask for something to do, like “email Sam the report”, “open Spotify” or “turn on gaming mode”. It shows up here for you to check, change or cancel.</p>}
          <ul className="task-list">
            {items.map((item) => {
              const isOpen = expanded === item.id;
              return (
                <li key={item.id} className={`task-item is-${item.status}${isOpen ? " is-open" : ""}`}>
                  <div className="task-row">
                    <button type="button" className="task-row-main" aria-expanded={isOpen} onClick={() => setExpanded(isOpen ? null : item.id)}>
                      <span className="task-icon" aria-hidden="true">{["running", "planning", "drafting"].includes(item.status) ? <span className="assistant-toast-spin"/> : React.createElement(item.Icon, { size: 15, strokeWidth: 1.75 })}</span>
                      <span className="task-text"><strong>{item.title}</strong><small title={item.line}>{item.line}</small></span>
                      <span className={`task-pill is-${item.status}`}>{STATUS_LABEL[item.status] || item.status}</span>
                      {item.at > 0 && <span className="task-time">{ago(item.at)}</span>}
                      <ChevronDown size={15} className="task-chevron" aria-hidden="true"/>
                    </button>
                    <button type="button" className="task-remove" onClick={() => remove(item)}
                      aria-label={item.type === "run" && ACTIVE.includes(item.status) ? "Stop task" : ["awaiting", "drafting", "scheduled"].includes(item.status) ? "Cancel task" : "Remove task"}
                      title={item.type === "run" && ACTIVE.includes(item.status) ? "Stop" : ["awaiting", "drafting", "scheduled"].includes(item.status) ? "Cancel" : "Remove"}>
                      <X size={14} strokeWidth={1.75}/>
                    </button>
                  </div>
                  {isOpen && <div className="task-detail">
                    {item.type === "card"
                      ? <AssistantCard card={item.card} inTray onExecute={onExecute} onCancel={onCancel} onDismiss={onDismiss} onSaveEmail={onSaveEmail}/>
                      : renderRun?.(item.run)}
                  </div>}
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {toasts.length > 0 && <div className="assistant-toasts" aria-live="polite">{toasts.map((card) => <Toast key={card.id} card={card} onCancel={onCancel} onDismiss={(id) => onHideToast?.(id)}/>)}</div>}
    </div>
  );
}

export function AssistantCards({ cards, onExecute, onCancel, onDismiss, onSaveEmail }) {
  const trayOwnsToasts = useSyncExternalStore(subscribeTray, trayMounted, () => false);
  if (!cards?.length) return null;
  const toasts = trayOwnsToasts ? [] : cards.filter(isToast), inline = cards.filter((c) => !isToast(c));
  return (
    <>
      {toasts.length > 0 && <div className="assistant-toasts" aria-live="polite">{toasts.map((card) => <Toast key={card.id} card={card} onCancel={onCancel} onDismiss={onDismiss}/>)}</div>}
      {inline.length > 0 && <div className="assistant-cards" aria-label="Assistant actions">
        {inline.map((card) => <AssistantCard key={card.id} card={card} onExecute={onExecute} onCancel={onCancel} onDismiss={onDismiss} onSaveEmail={onSaveEmail}/>)}
      </div>}
    </>
  );
}
