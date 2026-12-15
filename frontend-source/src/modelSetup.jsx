/* What each part of Offline Studio needs, and the model that suits this PC (owner 2026-12-15: "all the features ...
   that needs models for working properly that should also be recommended in the new installed application").
   Shown on Models and in the first-run setup. */
import React, { useState } from "react";
import { ArrowDownToLine, AudioLines, Check, Cpu, Image as ImageIcon, MessageSquare, Mic } from "lucide-react";
import { InlineJob, size, unfinished } from "./downloads.jsx";

const base = p => String(p || "").split(/[\\/]/).pop().toLowerCase();
const ROLE = {
  engine: ["Graphics support", "Runs chat on this PC's graphics card", Cpu],
  chat: ["Chat", "Answers, writing, code and documents", MessageSquare],
  voiceChat: ["Live Voice and Assistant", "Talks back and works on this PC", AudioLines],
  voice: ["Speech", "Hears you in Live Voice, Assistant and dictation", Mic],
  images: ["Images", "Makes and edits pictures", ImageIcon],
};

/** One row per feature, in the order it is needed. A model that serves two features is listed once, under both names. */
export function setupRows(info) {
  if (!info?.tier || !Array.isArray(info.models)) return [];
  const t = info.tier, picks = [["engine", null], ["chat", t.chat], ["voiceChat", t.voiceChat], ["voice", t.voice], ["images", t.imageModel]];
  const rows = [];
  for (const [role, id] of picks) {
    const m = info.models.find(x => (role === "engine" ? x.kind === "engine" : !!id && x.id === id));
    if (!m) continue;
    const same = rows.find(r => r.id === m.id);
    if (same) same.roles.push(role); else rows.push({ ...m, role, roles: [role] });
  }
  return rows;
}

const SETTING = { chat: "gpt_oss_gguf", voiceChat: "assistant_model", voice: "voice_model_path", images: "flux_model" };
const USE = { chat: "useChat", voiceChat: "useAssistant", voice: "useVoice", images: "useImages" };

/** What the row's button does now. A feature already served by another working model counts as ready. */
export function setupAction(m, settings = {}, files = []) {
  const roles = (m.roles || [m.role]).filter(r => r !== "engine");
  // Live Voice and the Assistant share the chat model unless a separate one is chosen.
  const served = r => {
    // The app uses Whisper small by itself wherever turbo, the default, would run on the processor.
    if (r === "voice" && m.installed && m.id === "whisper-small" && ["", "ggml-large-v3-turbo-q5_0.bin"].includes(base(settings.voice_model_path))) return true;
    if (r === "voiceChat" && !settings.assistant_model) return served("chat"); const file = base(settings[SETTING[r]]); return !!file && (file === String(m.file || "").toLowerCase() && m.installed || files.some(f => base(f.path) === file));
  };
  if (roles.length && roles.every(served)) return { label: "Ready" };
  if (!m.installed || m.extrasMissing?.length) return m.enoughDisk ? { op: "download", label: "Download" } : { label: "Not enough disk space" };
  if (m.role === "engine") return { label: "Ready" };
  return { op: USE[roles.find(r => !served(r))], label: "Use" };
}

export function FeatureSetup({ info, settings, jobs, act, onUse, disabled = false }) {
  const [error, setError] = useState("");
  const files = info?.files || [];
  const rows = setupRows(info).map(m => ({ ...m, action: setupAction(m, settings, files), job: jobs.find(j => j.key === m.id && unfinished(j)) }));
  const missing = rows.filter(r => r.action.op === "download" && !r.job);
  const fail = e => setError(e?.message || String(e));
  const add = async list => { setError(""); for (const m of list) { try { await act({ op: "add", id: m.id }); } catch (e) { fail(e); return; } } };
  const bytes = missing.reduce((n, m) => n + (m.downloadBytes || m.bytes), 0);
  return <section className="feature-setup" aria-label="Models for each feature">
    <div className="models-section-head"><h2>For this PC</h2>
      {missing.length > 1 ? <button type="button" className="primary-button" disabled={disabled} onClick={() => add(missing)}><ArrowDownToLine size={15} aria-hidden="true" />Download all · {size(bytes)}</button>
        : !missing.length && rows.every(r => r.action.label === "Ready") ? <span className="feature-ready"><Check size={14} aria-hidden="true" />Every feature is ready</span> : null}
    </div>
    <ul className="feature-list">{rows.map(m => {
      const Icon = ROLE[m.role][2];
      return <li key={m.id} className={m.action.label === "Ready" ? "is-ready" : ""}>
        <span className="dl-kind" aria-hidden="true"><Icon size={18} strokeWidth={1.75} /></span>
        <div className="feature-main"><strong>{m.roles.map(r => ROLE[r][0]).join(" · ")}</strong>
          {m.job ? <InlineJob job={m.job} act={act} onError={setError} />
            : <small>{ROLE[m.role][1]}{m.role === "chat" && m.caps?.includes("vision") ? ". Also reads images" : ""}<br />{m.name}{m.action.op === "download" ? ` · ${size(m.downloadBytes || m.bytes)} from ${m.source}` : ""}</small>}
        </div>
        {!m.job && (m.action.op ? <button type="button" className="secondary-button" disabled={disabled} aria-label={`${m.action.label} ${m.name}`} onClick={() => m.action.op === "download" ? add([m]) : Promise.resolve(onUse(m, m.action.op)).catch(fail)}>{m.action.label}</button>
          : <span className="feature-state">{m.action.label === "Ready" && <Check size={14} aria-hidden="true" />}{m.action.label}</span>)}
      </li>;
    })}</ul>
    <p className="models-hint">Spoken replies and “Hey Studio” come with the app. Nothing to download.</p>
    {info?.tier?.image && !info.tier.image.ok && <p className="models-hint">{info.tier.image.reason}</p>}
    {error && <p className="settings-feedback is-error" role="alert">{error}</p>}
  </section>;
}
