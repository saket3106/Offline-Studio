// Settings ▸ This PC (2026-12-13): "Optimize for this PC", the launch self-check and advice from the last run.
// The work happens in system_optimizer.py; this page asks for it by name and id only and shows the answers.
import React, { useEffect, useRef, useState } from "react";
import { CircleCheck, CircleX, ExternalLink, Gauge, RefreshCw, TriangleAlert, Undo2 } from "lucide-react";
import { PrefRow, showToast } from "./product.jsx";
import "./this-pc.css";

export const OPTIMIZER_EVENT = "studio:optimizer";
export const THIS_PC_SECTION = "This PC";

export function optimizerRequest(bridge, payload) {
  return new Promise((resolve, reject) => {
    if (!bridge?.optimizerRequest) return reject(new Error("This needs the desktop app."));
    const timer = setTimeout(() => reject(new Error("Offline Studio did not answer.")), 8000);
    try {
      bridge.optimizerRequest(JSON.stringify(payload), raw => {
        clearTimeout(timer);
        try { const r = JSON.parse(raw); r?.ok === false ? reject(new Error(r.error || "That didn’t work.")) : resolve(r); }
        catch { reject(new Error("Offline Studio answered in an unexpected way.")); }
      });
    } catch (e) { clearTimeout(timer); reject(e); }
  });
}

/** The launch toast: only when a check failed or a suggestion waits (fixes done automatically do not count). */
export function selfCheckNotice(value) {
  const n = Number(value?.attention || 0);
  return n > 0 ? `Self-check found ${n} thing${n === 1 ? "" : "s"} to look at.` : "";
}

const STATE_ICON = { ok: CircleCheck, warn: TriangleAlert, fail: CircleX };
const STATE_WORD = { ok: "OK", warn: "Needs a look", fail: "Problem" };
const openSection = section => window.dispatchEvent(new CustomEvent("studio:open-settings", { detail: section }));

function CheckRow({ check, busy, onRepair }) {
  const Icon = STATE_ICON[check.state] || CircleCheck;
  return <li className={`this-pc-check is-${check.state}`}>
    <Icon size={16} aria-label={STATE_WORD[check.state] || check.state} className="this-pc-state" />
    <div className="this-pc-text"><span className="this-pc-label">{check.label}</span><small>{check.detail}</small></div>
    {(check.repair || check.link || check.open) && <div className="this-pc-actions">
      {check.repair && <button type="button" className="secondary-button" disabled={!!busy} onClick={() => onRepair(check.id)}>{check.repair.label}</button>}
      {check.link && <a className="secondary-button" href={check.link} target="_blank" rel="noreferrer">{check.linkLabel || "Official page"} <ExternalLink size={13} aria-hidden="true" /></a>}
      {check.open && <button type="button" className="secondary-button" onClick={() => openSection(check.open)}>{check.openLabel || "Open"}</button>}
    </div>}
  </li>;
}

function SuggestionCard({ card, busy, canUndo, onRepair, onUndo, onDismiss }) {
  return <li className={`this-pc-card is-${card.severity || "info"}`}>
    <div className="this-pc-text"><span className="this-pc-label">{card.title}</span><small>{card.detail}</small></div>
    <div className="this-pc-actions">
      {card.applied
        ? <><span className="this-pc-done">Done automatically</span>{canUndo && card.fix?.id === "settings" && <button type="button" className="secondary-button" disabled={!!busy} onClick={onUndo}><Undo2 size={14} aria-hidden="true" /> Undo</button>}</>
        : card.fix && <button type="button" className="primary-button" disabled={!!busy} onClick={() => onRepair(card.id)}>{card.fix.label}</button>}
      {card.open && <button type="button" className="secondary-button" onClick={() => openSection(card.open)}>{card.openLabel || "Open"}</button>}
      <button type="button" className="secondary-button is-quiet" onClick={() => onDismiss(card.id)}>{card.fix && !card.applied ? "Not now" : "Dismiss"}</button>
    </div>
  </li>;
}

export function ThisPcSettings({ bridge }) {
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState("");
  const [progress, setProgress] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    optimizerRequest(bridge, { op: "status" })
      .then(r => { if (!alive.current) return; setStatus(r.status); if (r.status?.running) setBusy("check"); })
      .catch(e => alive.current && setError(e.message));
    const onEvent = e => {
      const ev = e.detail || {};
      if (!alive.current) return;
      if (ev.state === "progress") { setProgress({ message: ev.message, fraction: ev.fraction }); return; }
      setBusy(""); setProgress(null);
      if (ev.status) setStatus(ev.status);
      if (ev.state === "failed") { setError(ev.error || "That didn’t work."); return; }
      setError("");
      if (ev.op === "optimize") setResult(ev.value || null);
      if (ev.op === "repair") showToast("Fixed");
      if (ev.op === "undo") { setResult(null); showToast("Settings put back"); }
    };
    window.addEventListener(OPTIMIZER_EVENT, onEvent);
    return () => { alive.current = false; window.removeEventListener(OPTIMIZER_EVENT, onEvent); };
  }, [bridge]);
  const start = async (op, target = "") => {
    setError(""); setBusy(op);
    if (op === "optimize") setProgress({ message: "Starting", fraction: 0 });
    try { await optimizerRequest(bridge, { op, target }); }
    catch (e) { if (alive.current) { setBusy(""); setProgress(null); setError(e.message); } }
  };
  const dismiss = async id => {
    try { const r = await optimizerRequest(bridge, { op: "dismiss", target: id }); if (alive.current) setStatus(r.status); }
    catch (e) { if (alive.current) setError(e.message); }
  };
  const changes = result?.changes || status?.changes || [];
  const hardware = result?.hardware || status?.hardware || [];
  const tuned = !!(result || status?.optimizedAt);
  const percent = Math.round((progress?.fraction || 0) * 100);
  const checks = status?.checks || [];
  const cards = status?.cards || [];
  const problems = checks.filter(c => c.state !== "ok").length;
  return (
    <section className="appearance-workbench this-pc" aria-label="This PC">
      <div className="pref-list">
        <h3 className="pref-group">Optimize for this PC</h3>
        <PrefRow label="Optimize for this PC" hint={status?.optimizedAt
          ? `Last tuned ${status.optimizedAt}${status.auto ? " after a hardware change" : ""}. It runs again by itself when the graphics card, its driver or the memory changes.`
          : "Measures the graphics card, processor, memory and disk (under 30 seconds), then picks the fastest settings that fit. Chats and files are not touched."}>
          {busy === "optimize"
            ? <button type="button" className="secondary-button" onClick={() => optimizerRequest(bridge, { op: "cancel" }).catch(() => {})}>Cancel</button>
            : <button type="button" className="primary-button this-pc-optimize" disabled={!!busy || !status} onClick={() => start("optimize")}><Gauge size={15} aria-hidden="true" /> Optimize</button>}
        </PrefRow>
        {busy === "optimize" && <div className="this-pc-progress">
          <div className="this-pc-bar" role="progressbar" aria-label="Optimizing" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}><span style={{ width: `${percent}%` }} /></div>
          <small aria-live="polite">{progress?.message || "Starting"}</small>
        </div>}
        {hardware.length > 0 && <div className="this-pc-hardware" aria-label="This PC's hardware">{hardware.map(line => <span key={line}>{line}</span>)}</div>}
        {tuned && busy !== "optimize" && <div className="this-pc-summary" aria-label="What changed">
          {changes.length
            ? <><p className="this-pc-summary-title">{changes.length === 1 ? "1 setting changed" : `${changes.length} settings changed`}</p>
              <ul>{changes.map(c => <li key={c.key}>
                <span className="this-pc-label">{c.label}</span>
                <span className="this-pc-change"><span className="this-pc-before">{c.before}</span><span aria-hidden="true"> → </span><span className="visually-hidden"> to </span><strong>{c.after}</strong></span>
                {c.why && <small>{c.why}</small>}
              </li>)}</ul></>
            : <p className="this-pc-summary-title">Your settings already fit this PC. Nothing was changed.</p>}
          {status?.canUndo && <button type="button" className="secondary-button" disabled={!!busy} onClick={() => start("undo")}><Undo2 size={14} aria-hidden="true" /> Undo</button>}
        </div>}

        <h3 className="pref-group">Self-check</h3>
        <PrefRow label="Check this PC" hint={`${status?.checkedAt ? `Last checked ${status.checkedAt}` : "Not checked yet"}. Runs each time Offline Studio starts; it never downloads or installs anything.`}>
          <button type="button" className="secondary-button" disabled={!!busy || !status} onClick={() => start("check")}><RefreshCw size={14} aria-hidden="true" /> {busy === "check" ? "Checking…" : "Check now"}</button>
        </PrefRow>
        {checks.length > 0 && <>
          <p className="this-pc-verdict" aria-live="polite">{problems ? `${problems} of ${checks.length} checks need a look.` : `All ${checks.length} checks passed.`}</p>
          <ul className="this-pc-checks">{checks.map(c => <CheckRow key={c.id} check={c} busy={busy} onRepair={id => start("repair", id)} />)}</ul>
        </>}

        {cards.length > 0 && <>
          <h3 className="pref-group">From your last session</h3>
          <ul className="this-pc-cards">{cards.map(card => <SuggestionCard key={card.id} card={card} busy={busy} canUndo={!!status?.canUndo}
            onRepair={id => start("repair", id)} onUndo={() => start("undo")} onDismiss={dismiss} />)}</ul>
        </>}
      </div>
      {error && <p role="alert" className="settings-feedback is-error">{error}</p>}
    </section>
  );
}
