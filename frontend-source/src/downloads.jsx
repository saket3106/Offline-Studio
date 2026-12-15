/* Model downloads (owner 2026-12-15: "not progress bar net speed also not proper like ... a proper download manager").
   One queue lives in the app (download_manager.py). Every place that shows a download (Models, the first-run setup, the
   sidebar) reads the same snapshot: pushed as "downloads" events, read once when the place opens. */
import React, { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDownToLine, Check, Image as ImageIcon, MessageSquare, Mic, Cpu, Pause, Play, X } from "lucide-react";
import { confirmDialog } from "./appDialogs.jsx";

const parse = v => { try { return JSON.parse(v) ?? {}; } catch { return {}; } };
export const gib = n => `${((n || 0) / 1024 ** 3).toFixed(1)} GB`;
export function size(n) { return (n || 0) >= 0.95 * 1024 ** 3 ? gib(n) : `${Math.max(n ? 1 : 0, Math.round((n || 0) / 1024 ** 2))} MB`; }
export function speedText(n) { return n > 0 ? (n >= 1e6 ? `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)} MB/s` : `${Math.max(1, Math.round(n / 1e3))} KB/s`) : ""; }
export function etaText(s) {
  if (!s || !Number.isFinite(s)) return "";
  if (s < 60) return "under a minute left";
  const minutes = Math.round(s / 60);
  return minutes < 60 ? `${minutes} min left` : `${Math.floor(minutes / 60)} h ${minutes % 60} min left`;
}
export const ACTIVE = new Set(["queued", "downloading", "verifying", "installing"]);
export const unfinished = job => !!job && job.state !== "done";
export function percentOf(job) { return job?.total ? Math.min(100, Math.floor(100 * job.done / job.total)) : 0; }

/** The line under a download's name: how much, how fast, how long, or why it stopped. */
export function jobText(job) {
  const amount = `${size(job.done)} of ${size(job.total)}`;
  if (job.state === "queued") return `Waiting for the current download · ${size(job.total)}`;
  if (job.state === "downloading") return [amount, speedText(job.speed) || "Connecting…", etaText(job.eta)].filter(Boolean).join(" · ");
  if (job.state === "verifying") return `Checking the file… ${job.checked || 0}%`;
  if (job.state === "installing") return "Setting it up…";
  if (job.state === "paused") return `Paused · ${amount}`;
  if (job.state === "failed") return job.error || "The download stopped.";
  return job.note || "Ready to use.";
}

export function downloadRequest(bridge, args) {
  return new Promise((resolve, reject) => {
    if (!bridge?.downloadRequest) return reject(new Error("Downloads need the desktop app."));
    const timer = setTimeout(() => reject(new Error("Offline Studio did not answer.")), 15000);
    try {
      bridge.downloadRequest(JSON.stringify(args), raw => {
        clearTimeout(timer);
        const r = parse(raw);
        r.ok ? resolve(r.value) : reject(new Error(r.error || "The download could not start."));
      });
    } catch (e) { clearTimeout(timer); reject(e); }
  });
}

/** {jobs, active, act(args)}: the app's download queue, live. act resolves to the new snapshot, or rejects with the reason. */
export function useDownloads(bridge) {
  const [snapshot, setSnapshot] = useState({ jobs: [], active: 0 });
  const alive = useRef(true);
  const take = useCallback(value => { if (alive.current && Array.isArray(value?.jobs)) setSnapshot({ jobs: value.jobs, active: value.active || 0 }); }, []);
  useEffect(() => {
    alive.current = true;
    const receive = raw => { const e = parse(raw); if (e.type === "downloads") take(e); };
    bridge?.event?.connect?.(receive);
    downloadRequest(bridge, { op: "list" }).then(take, () => {});
    return () => { alive.current = false; try { bridge?.event?.disconnect?.(receive); } catch {} };
  }, [bridge, take]);
  const act = useCallback(async args => { const value = await downloadRequest(bridge, args); take(value); return value; }, [bridge, take]);
  return { ...snapshot, act };
}

export async function cancelDownload(job, act) {
  if (job.state !== "queued" && job.done > 50e6 &&
    !await confirmDialog(`The ${size(job.done)} already downloaded will be deleted. Pause keeps it for later.`, { title: `Cancel ${job.name}?`, confirmLabel: "Cancel download", cancelLabel: "Keep", danger: true })) return;
  return act({ op: "cancel", id: job.id });
}

export function ProgressBar({ job }) {
  const checking = job.state === "verifying", percent = checking ? job.checked || 0 : percentOf(job);
  return <span className={"dl-bar is-" + job.state} role="progressbar" aria-label={`${checking ? "Checking" : "Downloading"} ${job.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-valuetext={jobText(job)}>
    <span style={{ transform: `scaleX(${percent / 100})` }} />
  </span>;
}

export function JobButtons({ job, act, onError }) {
  const run = p => Promise.resolve(p).catch(e => onError?.(e.message));
  const stopped = job.state === "paused" || job.state === "failed";
  return <span className="dl-buttons">
    {stopped && <button type="button" className="dl-icon" title="Resume" aria-label={`Resume ${job.name}`} onClick={() => run(act({ op: "resume", id: job.id }))}><Play size={15} aria-hidden="true" /></button>}
    {(job.state === "queued" || job.state === "downloading" || job.state === "verifying") && <button type="button" className="dl-icon" title="Pause" aria-label={`Pause ${job.name}`} onClick={() => run(act({ op: "pause", id: job.id }))}><Pause size={15} aria-hidden="true" /></button>}
    {job.state !== "installing" && <button type="button" className="dl-icon" title="Cancel download" aria-label={`Cancel ${job.name}`} onClick={() => run(cancelDownload(job, act))}><X size={15} aria-hidden="true" /></button>}
  </span>;
}

/** The download itself, wherever its model is listed: bar, percent, speed and the buttons. */
export function InlineJob({ job, act, onError }) {
  return <div className={"dl-inline is-" + job.state}>
    <ProgressBar job={job} />
    <div className="dl-line"><span className="dl-text" title={jobText(job)}>{jobText(job)}</span>{job.state !== "verifying" && job.state !== "installing" && <b>{percentOf(job)}%</b>}<JobButtons job={job} act={act} onError={onError} /></div>
  </div>;
}

const KIND_ICON = { chat: MessageSquare, image: ImageIcon, voice: Mic, engine: Cpu };
export function KindIcon({ kind, size: px = 18 }) { const Icon = KIND_ICON[kind] || ArrowDownToLine; return <span className="dl-kind" aria-hidden="true"><Icon size={px} strokeWidth={1.75} /></span>; }

export function DownloadsPanel({ jobs, act, onError, onDiscover }) {
  const open = jobs.filter(unfinished), done = jobs.filter(j => j.state === "done").reverse();
  const speed = open.reduce((n, j) => n + (j.speed || 0), 0);
  if (!jobs.length) return <div className="models-empty"><ArrowDownToLine size={22} aria-hidden="true" /><strong>No downloads</strong><p>Models you download appear here, with their speed and progress. A download keeps running while you use the rest of the app.</p><button type="button" className="primary-button" onClick={onDiscover}>Find a model</button></div>;
  return <div className="dl-panel">
    {!!open.length && <section aria-label="Downloading"><div className="models-section-head"><h2>Downloading</h2><span>{speedText(speed)}</span></div>
      <ul className="dl-list">{open.map(job => <li key={job.id} className="dl-item"><KindIcon kind={job.kind} /><div className="dl-main"><div className="dl-title"><strong>{job.name}</strong><small>from {job.source}</small></div><InlineJob job={job} act={act} onError={onError} /></div></li>)}</ul></section>}
    {!!done.length && <section aria-label="Finished"><div className="models-section-head"><h2>Finished</h2><button type="button" className="text-action" onClick={() => act({ op: "clear" }).catch(e => onError?.(e.message))}>Clear list</button></div>
      <ul className="dl-list">{done.map(job => <li key={job.id} className="dl-item is-done"><KindIcon kind={job.kind} /><div className="dl-main"><div className="dl-title"><strong>{job.name}</strong><small>{size(job.total)}</small></div><small className="dl-note"><Check size={13} aria-hidden="true" />{jobText(job)}</small></div></li>)}</ul></section>}
  </div>;
}

/** Sidebar: shown only while something downloads or waits for the user. Opens Models > Downloads. */
export function DownloadIndicator({ bridge, expanded = false, onOpen }) {
  const { jobs } = useDownloads(bridge);
  const open = jobs.filter(unfinished);
  if (!open.length) return null;
  const job = open.find(j => ACTIVE.has(j.state) && j.state !== "queued") || open.find(j => j.state === "queued") || open[0];
  const percent = percentOf(job), stopped = !ACTIVE.has(job.state), ring = 2 * Math.PI * 8;
  const line = job.state === "failed" ? "Stopped" : job.state === "paused" ? `Paused · ${percent}%` : job.state === "verifying" ? "Checking the file…" : [`${percent}%`, speedText(job.speed)].filter(Boolean).join(" · ");
  const label = `${job.name}: ${line}${open.length > 1 ? `, and ${open.length - 1} more` : ""}`;
  return <button type="button" className={"dl-indicator" + (expanded ? " is-expanded" : " rail-button") + (stopped ? " is-stopped" : "")} aria-label={`Downloads. ${label}`} title={expanded ? undefined : label} onClick={onOpen}>
    <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8" /><circle className="is-done" cx="10" cy="10" r="8" strokeDasharray={ring} strokeDashoffset={ring * (1 - percent / 100)} /></svg>
    {expanded && <span className="dl-indicator-text"><strong>{job.name}</strong><small>{line}{open.length > 1 ? ` · ${open.length - 1} more` : ""}</small></span>}
  </button>;
}
