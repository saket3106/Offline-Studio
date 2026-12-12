/* First-run welcome (2026-11-28): short steps on a fresh install — privacy + name, Black or Paper, this PC and the
   models that suit it (2026-12-01), what this computer is ready to do. Shown once (ui_welcome "pending" -> "done", saved with the appearance preferences) and only
   while there are no conversations yet; Help > Welcome tour opens it again any time. */
import React, { useEffect, useRef, useState } from "react";
import { Dialog } from "@base-ui/react/dialog";
import { ArrowLeft, ArrowRight, AudioLines, Bot, Check, Cpu, Image as ImageIcon, MessageSquare, ShieldCheck } from "lucide-react";
import { workspaceCall } from "./workspace.jsx";
import { downloadPercent } from "./models.jsx";
import { measuredGiB } from "./presentation.js";
import { formatModelName } from "./uiLogic.js";
import { preferenceRequest } from "./product.jsx";

/** The welcome opens by itself only on a fresh install: preferences read back "pending" and no chat has a message. */
export function shouldWelcome(preferences, chats, chatsLoaded) {
  if (!chatsLoaded || preferences?.ui_welcome !== "pending") return false;
  return (chats || []).every(chat => chat?.empty);
}

const KEEP_OPEN = new Set(["focus-out", "outside-press"]);

// "This PC" needs the workspace bridge (hardware read and downloads); without it the welcome keeps three steps.
const STEPS = ["Welcome", "Look", "This PC", "Ready"];
const stepsFor = bridge => (bridge?.workspaceRequest && bridge?.event ? STEPS : STEPS.filter(s => s !== "This PC"));
const CAPABILITIES = [
  [MessageSquare, "Chat", "Ask, write, plan and read your files."],
  [ImageIcon, "Images", "Create pictures or restyle a photo with a template."],
  [AudioLines, "Voice", "Talk hands-free and hear the answer."],
  [Bot, "Assistant", "Open apps, play music and send messages after you confirm."],
];


/* U6 of the any-PC plan (2026-12-01): "This PC" in the first-run welcome. It reads this computer's hardware once and
   offers the starter set that suits it: the chat engine when the PC needs it, the typed-chat model, the Live Voice
   model and speech recognition. Every download still asks in a native dialog (name, source, size) before going online,
   and a download keeps running if the welcome closes. */
const gib = n => `${(n / 1024 ** 3).toFixed(1)} GB`;
const base = p => String(p || "").split(/[\\/]/).pop().toLowerCase();
const ROLE = { engine: "Runs chat on this PC", chat: "Typed chat", voiceChat: "Live Voice and Assistant", voice: "Speech to text" };

/** The starter set for this PC, in the order it is needed: engine (when required), chat, Live Voice, speech. */
export function setupRows(info) {
  if (!info?.tier || !Array.isArray(info.models)) return [];
  const t = info.tier, picks = [["engine", null], ["chat", t.chat], ["voiceChat", t.voiceChat], ["voice", t.voice]];
  const rows = [];
  for (const [role, id] of picks) {
    const m = info.models.find(x => (role === "engine" ? x.kind === "engine" : x.id === id));
    if (m && !rows.some(r => r.id === m.id)) rows.push({ ...m, role });
  }
  return rows;
}

/** What the row's button does now. settings: gpt_oss_gguf (typed chat), assistant_model, voice_model_path. */
export function setupAction(m, settings = {}) {
  if (!m.installed || m.extrasMissing?.length) return m.enoughDisk ? { op: "download", label: "Download" } : { label: "Not enough disk space" };
  if (m.role === "engine") return { label: "Ready" };
  const file = String(m.file || "").toLowerCase();
  if (m.role === "voice") return base(settings.voice_model_path) === file ? { label: "In use" } : { op: "useVoice", label: "Use" };
  if (m.role === "voiceChat") return base(settings.assistant_model) === file ? { label: "In use" } : { op: "useAssistant", label: "Use" };
  return base(settings.gpt_oss_gguf) === file ? { label: "In use" } : { op: "useChat", label: "Use" };
}

const parse = v => { try { return JSON.parse(v) ?? {}; } catch { return {}; } };
const call = (b, m, ...a) => new Promise(r => (b?.[m] ? b[m](...a, r) : r(null)));

export function SetupStep({ bridge, info, onInfo }) {
  const [settings, setSettings] = useState({});
  const [running, setRunning] = useState("");
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const pending = useRef("");
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const readSettings = async () => { const s = parse(await call(bridge, "getSettings")); if (alive.current) setSettings(s); };
  const read = async refresh => {
    try { const r = await workspaceCall(bridge, "modelLibrary", { operation: "hardware", ...(refresh ? { refresh: true } : {}) }); if (alive.current) onInfo?.(r.value); }
    catch (e) { if (alive.current) setError(e.message); }
  };
  useEffect(() => { if (!info) read(false); readSettings(); }, [bridge]);
  useEffect(() => {
    const receive = raw => { const e = parse(raw); if (e.type === "workspaceProgress" && e.requestId === pending.current) setProgress(e.message || ""); };
    bridge?.event?.connect?.(receive);
    return () => { try { bridge?.event?.disconnect?.(receive); } catch {} };
  }, [bridge]);

  const run = async (m, op) => {
    if (running) return;
    setRunning(m.id); setProgress(""); setError("");
    const req = args => workspaceCall(bridge, "modelLibrary", args, id => { pending.current = id; });
    try {
      if (op === "download") {
        const r = await req({ operation: "download", id: m.id });
        // A fresh PC has nothing chosen yet: put the new model straight to the use it was recommended for.
        if (m.role === "chat" && r.value?.reference?.id && !settings.gpt_oss_gguf) await req({ operation: "select", id: r.value.reference.id });
        if (m.role === "voice" && !settings.voice_model_path) await req({ operation: "useVoice", id: m.id });
        if (m.role === "voiceChat" && !settings.assistant_model) await req({ operation: "useAssistant", id: m.id });
      } else if (op === "useChat") {
        const ref = await req({ operation: "import", path: m.path });
        await req({ operation: "select", id: ref.value.id });
      } else {
        await req({ operation: op, id: m.id });
      }
      await readSettings(); await read(true);
    } catch (e) { if (alive.current) setError(e.message); }
    finally { pending.current = ""; if (alive.current) { setRunning(""); setProgress(""); } }
  };

  if (!info) return <p className="welcome-text" role="status">{error || "Looking at this computer…"}</p>;
  const { hardware: hw = {}, tier } = info, rows = setupRows(info), percent = downloadPercent(progress);
  return <>
    <dl className="welcome-machine" aria-label="This computer">
      <div><dt>Processor</dt><dd>{hw.cpu?.name || "Unknown"}</dd></div>
      {hw.ram?.total ? <div><dt>Memory</dt><dd>{gib(hw.ram.total)}</dd></div> : null}
      <div><dt>Chat runs on</dt><dd>{tier.engine}</dd></div>
    </dl>
    {tier.needsNvidiaPack && <p className="welcome-note">This PC has an NVIDIA graphics card, but some of Offline Studio’s files for it are missing, so models run on the processor. Download Offline Studio again and replace its folder (your chats and settings are kept) to use the graphics card.</p>}
    {tier.needsCpuEngine && <p className="welcome-note">This processor has no AVX2, so chat needs the engine below.</p>}
    <ul className="welcome-setup" aria-label="Recommended for this PC">
      {rows.map(m => { const a = setupAction(m, settings), busy = running === m.id; return <li key={m.id}>
        <span className="welcome-setup-name"><strong>{m.name}</strong><small>{ROLE[m.role]} · {m.installed && !m.extrasMissing?.length ? "on this PC" : gib(m.downloadBytes || m.bytes)}</small>
          {busy && percent != null && <span className="model-download-progress" role="progressbar" aria-label={`Downloading ${m.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}><span style={{ width: percent + "%" }} /></span>}
        </span>
        {a.op ? <button type="button" className="welcome-setup-action" disabled={!!running} onClick={() => run(m, a.op)}>{busy ? (a.op === "download" ? "Downloading…" : "Working…") : a.label}</button>
          : <span className="welcome-setup-state">{a.label === "In use" || a.label === "Ready" ? <Check size={14} aria-hidden="true" /> : <Cpu size={14} aria-hidden="true" />}{a.label}</span>}
      </li>; })}
    </ul>
    {error && <p className="welcome-note is-error" role="alert">{error}</p>}
  </>;
}

function ThemeCard({ value, label, hint, active, onPick }) {
  return <button type="button" role="radio" aria-checked={active} className={"welcome-theme" + (active ? " is-active" : "")} onClick={() => onPick(value)}>
    <span className={"welcome-theme-preview is-" + value} aria-hidden="true"><i /><b /><b /><em /></span>
    <span className="welcome-theme-label">{label}</span><small>{hint}</small>
  </button>;
}

export function WelcomeDialog({ open, onClose, bridge, modelHealth = {}, theme = "dark", onTheme, name = "" }) {
  const [step, setStep] = useState(0);
  const [draftName, setDraftName] = useState(name);
  const [pcInfo, setPcInfo] = useState(null);
  const steps = stepsFor(bridge), current = steps[step];
  const nameRef = useRef(null);
  useEffect(() => { if (open) { setStep(0); setDraftName(name || ""); } }, [open]);
  useEffect(() => { if (open && step === 0) requestAnimationFrame(() => nameRef.current?.focus()); }, [open, step]);

  const finish = () => {
    const values = { ui_welcome: "done" };
    const cleaned = draftName.trim();
    if (cleaned !== (name || "").trim()) values.ui_user_name = cleaned;
    preferenceRequest(bridge, "saveAppearancePreferences", JSON.stringify(values)).catch(() => {});
    onClose?.();
  };
  const last = step === steps.length - 1;
  const model = modelHealth.modelSelectionState === "missing-model" ? "" : formatModelName(String(modelHealth.runtimeModelName || modelHealth.modelName || "")).name;
  const ram = measuredGiB(modelHealth.freeRamBytes), gpu = measuredGiB(modelHealth.freeGpuBytes);

  // Shown once, so only Skip, Start or Escape end it: the dialog also closes when focus leaves the window or on a stray
  // click outside, and on a fresh install that saved "done" before anyone saw it (1.3.0 download test, 2026-12-12).
  return <Dialog.Root open={open} onOpenChange={(next, details) => { if (next) return; if (KEEP_OPEN.has(details?.reason)) { details.cancel?.(); return; } finish(); }}>
    <Dialog.Portal>
      <Dialog.Backdrop className="dialog-overlay welcome-overlay" />
      <Dialog.Popup className="welcome-dialog" aria-describedby="welcome-step-text">
        <header className="welcome-top">
          <ol className="welcome-dots" aria-label={`Step ${step + 1} of ${steps.length}`}>
            {steps.map((label, i) => <li key={label} className={i === step ? "is-current" : i < step ? "is-done" : ""} aria-current={i === step ? "step" : undefined}><span className="sr-only">{label}</span></li>)}
          </ol>
          <button type="button" className="welcome-skip" onClick={() => finish()}>Skip</button>
        </header>

        <div className="welcome-body" key={step}>
          {current === "Welcome" && <>
            <span className="welcome-mark" aria-hidden="true"><ShieldCheck size={22} /></span>
            <Dialog.Title className="welcome-title">Welcome to Offline Studio</Dialog.Title>
            <p id="welcome-step-text" className="welcome-text">Everything runs on this computer. What you write, say and show never leaves it, and works without the internet.</p>
            <label className="welcome-field"><span>What should I call you?</span>
              <input ref={nameRef} className="pref-input" type="text" maxLength={40} value={draftName} placeholder="Your name (optional)" onChange={e => setDraftName(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); setStep(1); } }} />
            </label>
          </>}
          {current === "Look" && <>
            <Dialog.Title className="welcome-title">Pick a look</Dialog.Title>
            <p id="welcome-step-text" className="welcome-text">You can switch any time with Ctrl Shift T.</p>
            <div className="welcome-themes" role="radiogroup" aria-label="Theme">
              <ThemeCard value="dark" label="Black" hint="Pure black, easy at night" active={theme === "dark"} onPick={onTheme} />
              <ThemeCard value="light" label="Paper" hint="Bright and calm by day" active={theme === "light"} onPick={onTheme} />
            </div>
          </>}
          {current === "This PC" && <>
            <Dialog.Title className="welcome-title">Set up this PC{pcInfo?.tier?.label ? <small className="welcome-tier">{pcInfo.tier.label}</small> : null}</Dialog.Title>
            <p id="welcome-step-text" className="welcome-text">These models suit this computer. Each download asks first and keeps going if you close this.</p>
            <SetupStep bridge={bridge} info={pcInfo} onInfo={setPcInfo} />
          </>}
          {current === "Ready" && <>
            <Dialog.Title className="welcome-title">{draftName.trim() ? `Ready when you are, ${draftName.trim()}` : "Ready when you are"}</Dialog.Title>
            <p id="welcome-step-text" className="welcome-text">Models load the first time you ask, so the first answer takes a little longer.</p>
            <ul className="welcome-capabilities">
              {CAPABILITIES.map(([Icon, title, text]) => <li key={title}><Icon size={18} aria-hidden="true" /><span><strong>{title}</strong><small>{text}</small></span></li>)}
            </ul>
            <dl className="welcome-machine" aria-label="This computer">
              <div><dt>Chat model</dt><dd>{model || "Choose one in Settings"}</dd></div>
              {ram && <div><dt>Memory free</dt><dd>{ram}</dd></div>}
              {gpu && <div><dt>Graphics memory free</dt><dd>{gpu}</dd></div>}
            </dl>
          </>}
        </div>

        <footer className="welcome-actions">
          {step > 0 ? <button type="button" className="welcome-back" onClick={() => setStep(s => s - 1)}><ArrowLeft size={16} aria-hidden="true" />Back</button> : <span />}
          <button type="button" className="welcome-next" onClick={() => last ? finish() : setStep(s => s + 1)}>{last ? "Start" : "Continue"}{!last && <ArrowRight size={16} aria-hidden="true" />}</button>
        </footer>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
