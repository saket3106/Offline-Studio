/* First-run setup (2026-11-28; full screen since 2026-12-15). One opaque screen with a fixed frame: nothing behind it is
   blurred, moved or faded while it is open, and a step never changes its size. The blurred backdrop over the live app, the
   card that grew with each step and the step that slid in again on every update were what flickered on other PCs.
   Shown once (ui_welcome "pending" -> "done", saved with the appearance preferences) and only while there are no
   conversations yet; Help > Welcome tour opens it again any time. */
import React, { useEffect, useRef, useState } from "react";
import { onDismiss } from "./dialogDismiss.js";
import { Dialog } from "@base-ui/react/dialog";
import { ArrowLeft, ArrowRight, AudioLines, Bot, Image as ImageIcon, MessageSquare } from "lucide-react";
import { workspaceCall } from "./workspaceCore.jsx";
import { useDownloads, unfinished } from "./downloads.jsx";
import { FeatureSetup, setupRows, setupAction } from "./modelSetup.jsx";
import { gpuSummary } from "./models.jsx";
import { preferenceRequest } from "./product.jsx";
import { shouldWelcome } from "./welcomeCore.js";

/** The welcome opens by itself only on a fresh install: preferences read back "pending" and no chat has a message. */
export { shouldWelcome, setupRows, setupAction };

// "Models" needs the workspace bridge (hardware read and downloads); without it the setup keeps three steps.
const STEPS = ["Welcome", "Look", "Models", "Ready"];
const stepsFor = bridge => (bridge?.workspaceRequest && bridge?.event ? STEPS : STEPS.filter(s => s !== "Models"));
const CAPABILITIES = [
  [MessageSquare, "Chat", "Ask, write, plan and read your files."],
  [ImageIcon, "Images", "Create pictures or restyle a photo with a template."],
  [AudioLines, "Voice", "Talk hands-free and hear the answer."],
  [Bot, "Assistant", "Open apps, play music and send messages after you confirm."],
];
const parse = v => { try { return JSON.parse(v) ?? {}; } catch { return {}; } };
const call = (b, m, ...a) => new Promise(r => (b?.[m] ? b[m](...a, r) : r(null)));
const gib = n => `${(n / 1024 ** 3).toFixed(0)} GB`;

/** This computer, and the model each feature needs. Downloads go on while the rest of the app is used. */
export function SetupStep({ bridge, info, onInfo, downloads }) {
  const [settings, setSettings] = useState({});
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const readSettings = async () => { const s = parse(await call(bridge, "getSettings")); if (alive.current) setSettings(s); };
  const read = async () => {
    try { const r = await workspaceCall(bridge, "modelLibrary", { operation: "hardware" }); if (alive.current) onInfo?.(r.value); }
    catch (e) { if (alive.current) setError(e.message); }
  };
  useEffect(() => { if (!info) read(); readSettings(); }, [bridge]);
  useEffect(() => {
    const receive = raw => { if (parse(raw).type === "modelsChanged") { read(); readSettings(); } };
    bridge?.event?.connect?.(receive);
    return () => { try { bridge?.event?.disconnect?.(receive); } catch {} };
  }, [bridge]);
  const use = async (m, op) => {
    setWorking(true);
    const req = args => workspaceCall(bridge, "modelLibrary", args);
    try {
      if (op === "useChat") { const ref = await req({ operation: "import", path: m.path }); await req({ operation: "select", id: ref.value.id }); }
      else await req({ operation: op, id: m.id });
      await readSettings(); await read();
    } finally { if (alive.current) setWorking(false); }
  };
  if (!info) return error ? <p className="welcome-note is-error" role="alert">{error}</p>
    : <div className="list-skeleton hub-skeleton" role="status" aria-label="Looking at this computer">{Array.from({ length: 4 }, (_, i) => <span key={i} className="skeleton-row" />)}</div>;
  const { hardware: hw = {}, tier } = info;
  return <>
    <p className="welcome-pc">{[tier.label, hw.gpus?.length ? gpuSummary(hw.gpus) : hw.cpu?.name, hw.ram?.total && `${gib(hw.ram.total)} memory`].filter(Boolean).join(" · ")}</p>
    {tier.needsNvidiaPack && <p className="welcome-note">This PC has an NVIDIA graphics card, but some of Offline Studio’s files for it are missing, so models run on the processor. Download Offline Studio again and replace its folder (your chats and settings are kept) to use the graphics card.</p>}
    {tier.needsCpuEngine && <p className="welcome-note">This processor has no AVX2, so chat needs the graphics support below.</p>}
    <FeatureSetup info={info} settings={settings} jobs={downloads.jobs} act={downloads.act} onUse={use} disabled={working} />
  </>;
}

function ThemeCard({ value, label, hint, active, onPick }) {
  return <button type="button" role="radio" aria-checked={active} className={"welcome-theme" + (active ? " is-active" : "")} onClick={() => onPick(value)}>
    <span className={"welcome-theme-preview is-" + value} aria-hidden="true"><i /><b /><b /><em /></span>
    <span className="welcome-theme-label">{label}</span><small>{hint}</small>
  </button>;
}

export function WelcomeDialog({ open, onClose, bridge, theme = "dark", onTheme, name = "" }) {
  const [step, setStep] = useState(0);
  const [draftName, setDraftName] = useState(name);
  const [pcInfo, setPcInfo] = useState(null);
  const steps = stepsFor(bridge), current = steps[step];
  const nameRef = useRef(null), body = useRef(null);
  const downloads = useDownloads(bridge), running = downloads.jobs.filter(unfinished).length;
  useEffect(() => { if (open) { setStep(0); setDraftName(name || ""); } }, [open]);
  useEffect(() => { body.current?.scrollTo?.(0, 0); if (open && step === 0) requestAnimationFrame(() => nameRef.current?.focus({ preventScroll: true })); }, [open, step]);

  const finish = () => {
    const values = { ui_welcome: "done" };
    const cleaned = draftName.trim();
    if (cleaned !== (name || "").trim()) values.ui_user_name = cleaned;
    preferenceRequest(bridge, "saveAppearancePreferences", JSON.stringify(values)).catch(() => {});
    onClose?.();
  };
  const last = step === steps.length - 1;
  // Shown once, so only Skip, Start or Escape end it (see dialogDismiss.js).
  return <Dialog.Root open={open} onOpenChange={onDismiss(() => finish(), { outside: false })}>
    <Dialog.Portal>
      <Dialog.Popup className="welcome-screen" aria-describedby="welcome-step-text">
        <header className="welcome-top"><span className="welcome-brand">Offline Studio</span>
          <ol className="welcome-dots" aria-label={`Step ${step + 1} of ${steps.length}`}>
            {steps.map((label, i) => <li key={label} className={i === step ? "is-current" : i < step ? "is-done" : ""} aria-current={i === step ? "step" : undefined}><span className="sr-only">{label}</span></li>)}
          </ol>
          <button type="button" className="welcome-skip" onClick={() => finish()}>Skip</button>
        </header>

        <div className="welcome-body" ref={body}><div className="welcome-step">
          {current === "Welcome" && <>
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
          {current === "Models" && <>
            <Dialog.Title className="welcome-title">Choose your models</Dialog.Title>
            <p id="welcome-step-text" className="welcome-text">These suit this computer. Downloads continue while you use the app, and you can change them later in Models.</p>
            <SetupStep bridge={bridge} info={pcInfo} onInfo={setPcInfo} downloads={downloads} />
          </>}
          {current === "Ready" && <>
            <Dialog.Title className="welcome-title">{draftName.trim() ? `Ready when you are, ${draftName.trim()}` : "Ready when you are"}</Dialog.Title>
            <p id="welcome-step-text" className="welcome-text">{running ? `${running} ${running === 1 ? "model is" : "models are"} still downloading. Follow the progress in the sidebar.` : "Models load the first time you ask, so the first answer takes a little longer."}</p>
            <ul className="welcome-capabilities">
              {CAPABILITIES.map(([Icon, title, text]) => <li key={title}><Icon size={18} aria-hidden="true" /><span><strong>{title}</strong><small>{text}</small></span></li>)}
            </ul>
          </>}
        </div></div>

        <footer className="welcome-actions">
          {step > 0 ? <button type="button" className="welcome-back" onClick={() => setStep(s => s - 1)}><ArrowLeft size={16} aria-hidden="true" />Back</button> : <span />}
          <button type="button" className="welcome-next" onClick={() => last ? finish() : setStep(s => s + 1)}>{last ? "Start" : "Continue"}{!last && <ArrowRight size={16} aria-hidden="true" />}</button>
        </footer>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
