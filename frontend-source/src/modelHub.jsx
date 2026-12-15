/* Models > Hugging Face: every model there that this PC can run (owner 2026-12-15: "a proper full flegged hugging face
   model library"). Opening this tab is what goes online; only the search words are sent. hub_library.py does the reading. */
import React, { useCallback, useEffect, useRef, useState } from "react";
import { ChevronDown, Gauge, LoaderCircle, Search } from "lucide-react";
import { workspaceCall } from "./workspaceCore.jsx";
import { confirmDialog } from "./appDialogs.jsx";
import { SelectField } from "./controls.jsx";
import { InlineJob, KindIcon, gib, size, unfinished } from "./downloads.jsx";

export const count = n => n >= 1e6 ? `${(n / 1e6).toFixed(1)}M` : n >= 1e3 ? `${Math.round(n / 1e3)}K` : String(n || 0);
export function ago(day, now = Date.now()) {
  const days = Math.floor((now - Date.parse(day)) / 864e5);
  if (!Number.isFinite(days)) return "";
  return days < 1 ? "today" : days < 30 ? `${days} ${days === 1 ? "day" : "days"} ago` : days < 365 ? `${Math.floor(days / 30)} mo ago` : `${Math.floor(days / 365)} y ago`;
}
const weights = n => n >= 1e9 ? `${(n / 1e9).toFixed(n < 1e10 ? 1 : 0)}B` : n ? `${Math.round(n / 1e6)}M` : "";
const CAP = { vision: "Reads images", coding: "Code", image: "Makes images" };

export function Fit({ fit }) {
  return fit ? <span className={"model-fit is-" + fit.level}><Gauge size={12} aria-hidden="true" />{fit.label}{fit.speed ? ` · ${fit.speed}` : ""}</span> : null;
}

export function confirmTooLarge(name) {
  return confirmDialog(`${name} needs more memory than this PC has. It may be very slow or fail to start.`, { title: "Download anyway?", confirmLabel: "Download" });
}

function Versions({ bridge, repo, jobs, act }) {
  const [info, setInfo] = useState(null), [error, setError] = useState(""), [all, setAll] = useState(false);
  useEffect(() => {
    let live = true;
    workspaceCall(bridge, "modelLibrary", { operation: "hubFiles", repo }).then(r => live && setInfo(r.value), e => live && setError(e.message));
    return () => { live = false; };
  }, [bridge, repo]);
  if (!info) return error ? <p className="settings-feedback is-error" role="alert">{error}</p> : <p className="models-hint" role="status"><LoaderCircle size={14} className="spin" aria-hidden="true" /> Reading the versions…</p>;
  if (!info.versions.length) return <p className="models-hint">This model has no single-file version that can be downloaded here.</p>;
  const jobFor = v => jobs.find(j => j.key === `${repo}/${v.file}`);
  const first = info.versions.filter(v => v.recommended || v.installed || unfinished(jobFor(v)));
  const shown = all || !first.length ? info.versions : first;
  const add = async v => {
    setError("");
    if (v.fit?.level === "too-large" && !await confirmTooLarge(info.name)) return;
    try { await act({ op: "add", repo, file: v.file }); } catch (e) { setError(e.message); }
  };
  return <div className="hub-versions">
    <ul>{shown.map(v => {
      const job = jobFor(v), here = v.installed || job?.state === "done";
      return <li key={v.file}><div className="hub-version-main"><span className="hub-version-name"><strong>{v.quant}</strong>{v.recommended && <span className="model-rec-badge">Best for this PC</span>}</span>
        {unfinished(job) ? <InlineJob job={job} act={act} onError={setError} /> : <span className="model-row-tags"><span className="model-row-size">{gib(v.bytes)}</span><Fit fit={v.fit} /></span>}</div>
        {!unfinished(job) && (here ? <span className="feature-state">On this PC</span> : <button type="button" className={v.recommended ? "primary-button" : "secondary-button"} disabled={!info.usable} onClick={() => add(v)} aria-label={`Download ${info.name} ${v.quant}`}>Download</button>)}</li>;
    })}</ul>
    {!!info.extraBytes && <p className="models-hint">Its {info.extraNames.join(" and ")} ({size(info.extraBytes)}) downloads with it.</p>}
    {info.versions.length > shown.length && <button type="button" className="text-action" onClick={() => setAll(true)}>Show all {info.versions.length} versions</button>}
    {all && <p className="models-hint">A higher number keeps more of the original quality and needs more memory.</p>}
    {!info.usable && <p className="models-hint">This version of Offline Studio cannot run this model.</p>}
    {error && <p className="settings-feedback is-error" role="alert">{error}</p>}
  </div>;
}

export function HubBrowser({ bridge, jobs, act }) {
  const [words, setWords] = useState(""), [query, setQuery] = useState(""), [kind, setKind] = useState("chat"), [sort, setSort] = useState("trending"), [fits, setFits] = useState(true);
  const [found, setFound] = useState(null), [loading, setLoading] = useState(false), [error, setError] = useState(""), [open, setOpen] = useState("");
  const turn = useRef(0);
  const load = useCallback(async () => {
    const mine = ++turn.current;
    setLoading(true); setError("");
    try { const r = await workspaceCall(bridge, "modelLibrary", { operation: "hubSearch", query, kind, sort, fits }); if (mine === turn.current) setFound(r.value); }
    catch (e) { if (mine === turn.current) { setFound(null); setError(e.message); } }
    finally { if (mine === turn.current) setLoading(false); }
  }, [bridge, query, kind, sort, fits]);
  useEffect(() => { load(); return () => { turn.current++; }; }, [load]);
  useEffect(() => { const t = setTimeout(() => setQuery(words.trim()), 450); return () => clearTimeout(t); }, [words]);
  const results = found?.results || [], hidden = found?.hidden || 0;
  return <section aria-label="Hugging Face models" aria-busy={loading}>
    <div className="hub-controls">
      <label className="models-search"><Search size={16} aria-hidden="true" /><input type="search" aria-label="Search Hugging Face" placeholder="Search Hugging Face" value={words} onChange={e => setWords(e.target.value)} onKeyDown={e => { if (e.key === "Enter") setQuery(words.trim()); }} /></label>
      <div className="models-segment" role="group" aria-label="Kind of model">{[["chat", "Chat"], ["image", "Images"]].map(([id, label]) => <button type="button" key={id} aria-pressed={kind === id} onClick={() => setKind(id)}>{label}</button>)}</div>
      <SelectField aria-label="Sort by" value={sort} onChange={e => setSort(e.target.value)}><option value="trending">Trending</option><option value="downloads">Most downloaded</option><option value="new">Newest</option></SelectField>
      <label className="models-check"><input type="checkbox" checked={fits} onChange={e => setFits(e.target.checked)} />Only what this PC can run</label>
    </div>
    {error && <div className="settings-feedback is-error" role="alert"><span>{error}</span> <button type="button" className="secondary-button" onClick={load}>Try again</button></div>}
    {loading && !found && <div className="list-skeleton hub-skeleton" aria-label="Loading models">{Array.from({ length: 6 }, (_, i) => <span key={i} className="skeleton-row" />)}</div>}
    {found && !results.length && !loading && <div className="models-empty"><strong>Nothing found</strong><p>{hidden ? `${hidden} ${hidden === 1 ? "model needs" : "models need"} more than this PC has. Turn off “Only what this PC can run” to see ${hidden === 1 ? "it" : "them"}.` : "Try other words, for example a model family such as Qwen or Gemma."}</p></div>}
    {!!results.length && <ul className={"model-rows" + (loading ? " is-stale" : "")}>{results.map(m => {
      const shown = open === m.repo;
      return <li key={m.repo} className={"model-row" + (shown ? " is-open" : "")}>
        <button type="button" className="model-row-head" aria-expanded={shown} onClick={() => setOpen(shown ? "" : m.repo)}>
          <KindIcon kind={m.kind} />
          <span className="model-row-main"><strong>{m.name}</strong>
            <small>{[m.publisher, weights(m.params) && `${weights(m.params)} weights`, `${count(m.downloads)} downloads`, ago(m.updated) && `updated ${ago(m.updated)}`].filter(Boolean).join(" · ")}</small>
            <span className="model-row-tags">{m.usable ? <Fit fit={m.fit} /> : <span className="model-fit is-too-large">{m.reason}</span>}{(m.caps || []).filter(c => CAP[c]).map(c => <span className="model-tag" key={c}>{CAP[c]}</span>)}{m.gated && <span className="model-tag">Needs an account</span>}</span></span>
          <span className="model-row-size">{m.approxBytes ? `about ${gib(m.approxBytes)}` : ""}</span><ChevronDown size={16} className="model-row-chevron" aria-hidden="true" />
        </button>
        {shown && <Versions bridge={bridge} repo={m.repo} jobs={jobs} act={act} />}
      </li>;
    })}</ul>}
    {!!hidden && !!results.length && <p className="models-hint">{hidden} more {hidden === 1 ? "model is" : "models are"} too large for this PC or cannot run here.</p>}
    <p className="models-hint">Models are published on Hugging Face by their makers under their own licences. Only your search words are sent there.</p>
  </section>;
}
