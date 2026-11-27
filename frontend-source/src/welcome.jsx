/* First-run welcome (2026-11-28): three short steps on a fresh install — privacy + name, Black or Paper, what this
   computer is ready to do. Shown once (ui_welcome "pending" -> "done", saved with the appearance preferences) and only
   while there are no conversations yet; Help > Welcome tour opens it again any time. */
import React, { useEffect, useRef, useState } from "react";
import { Dialog } from "@base-ui/react/dialog";
import { ArrowLeft, ArrowRight, AudioLines, Bot, Image as ImageIcon, MessageSquare, ShieldCheck } from "lucide-react";
import { measuredGiB } from "./presentation.js";
import { formatModelName } from "./uiLogic.js";
import { preferenceRequest } from "./product.jsx";

/** The welcome opens by itself only on a fresh install: preferences read back "pending" and no chat has a message. */
export function shouldWelcome(preferences, chats, chatsLoaded) {
  if (!chatsLoaded || preferences?.ui_welcome !== "pending") return false;
  return (chats || []).every(chat => chat?.empty);
}

const STEPS = ["Welcome", "Look", "Ready"];
const CAPABILITIES = [
  [MessageSquare, "Chat", "Ask, write, plan and read your files."],
  [ImageIcon, "Images", "Create pictures or restyle a photo with a template."],
  [AudioLines, "Voice", "Talk hands-free and hear the answer."],
  [Bot, "Assistant", "Open apps, play music and send messages after you confirm."],
];

function ThemeCard({ value, label, hint, active, onPick }) {
  return <button type="button" role="radio" aria-checked={active} className={"welcome-theme" + (active ? " is-active" : "")} onClick={() => onPick(value)}>
    <span className={"welcome-theme-preview is-" + value} aria-hidden="true"><i /><b /><b /><em /></span>
    <span className="welcome-theme-label">{label}</span><small>{hint}</small>
  </button>;
}

export function WelcomeDialog({ open, onClose, bridge, modelHealth = {}, theme = "dark", onTheme, name = "" }) {
  const [step, setStep] = useState(0);
  const [draftName, setDraftName] = useState(name);
  const nameRef = useRef(null);
  useEffect(() => { if (open) { setStep(0); setDraftName(name || ""); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (open && step === 0) requestAnimationFrame(() => nameRef.current?.focus()); }, [open, step]);

  const finish = () => {
    const values = { ui_welcome: "done" };
    const cleaned = draftName.trim();
    if (cleaned !== (name || "").trim()) values.ui_user_name = cleaned;
    preferenceRequest(bridge, "saveAppearancePreferences", JSON.stringify(values)).catch(() => {});
    onClose?.();
  };
  const last = step === STEPS.length - 1;
  const model = modelHealth.modelSelectionState === "missing-model" ? "" : formatModelName(String(modelHealth.runtimeModelName || modelHealth.modelName || "")).name;
  const ram = measuredGiB(modelHealth.freeRamBytes), gpu = measuredGiB(modelHealth.freeGpuBytes);

  return <Dialog.Root open={open} onOpenChange={next => { if (!next) finish(); }}>
    <Dialog.Portal>
      <Dialog.Backdrop className="dialog-overlay welcome-overlay" />
      <Dialog.Popup className="welcome-dialog" aria-describedby="welcome-step-text">
        <header className="welcome-top">
          <ol className="welcome-dots" aria-label={`Step ${step + 1} of ${STEPS.length}`}>
            {STEPS.map((label, i) => <li key={label} className={i === step ? "is-current" : i < step ? "is-done" : ""} aria-current={i === step ? "step" : undefined}><span className="sr-only">{label}</span></li>)}
          </ol>
          <button type="button" className="welcome-skip" onClick={() => finish()}>Skip</button>
        </header>

        <div className="welcome-body" key={step}>
          {step === 0 && <>
            <span className="welcome-mark" aria-hidden="true"><ShieldCheck size={22} /></span>
            <Dialog.Title className="welcome-title">Welcome to Offline Studio</Dialog.Title>
            <p id="welcome-step-text" className="welcome-text">Everything runs on this computer. What you write, say and show never leaves it, and works without the internet.</p>
            <label className="welcome-field"><span>What should I call you?</span>
              <input ref={nameRef} className="pref-input" type="text" maxLength={40} value={draftName} placeholder="Your name (optional)" onChange={e => setDraftName(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); setStep(1); } }} />
            </label>
          </>}
          {step === 1 && <>
            <Dialog.Title className="welcome-title">Pick a look</Dialog.Title>
            <p id="welcome-step-text" className="welcome-text">You can switch any time with Ctrl Shift T.</p>
            <div className="welcome-themes" role="radiogroup" aria-label="Theme">
              <ThemeCard value="dark" label="Black" hint="Pure black, easy at night" active={theme === "dark"} onPick={onTheme} />
              <ThemeCard value="light" label="Paper" hint="Bright and calm by day" active={theme === "light"} onPick={onTheme} />
            </div>
          </>}
          {step === 2 && <>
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
