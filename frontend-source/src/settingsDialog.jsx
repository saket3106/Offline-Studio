// The Settings window.
import React, { memo, useCallback, useEffect, useRef, useState } from "react";
import { Activity, AppWindow, FolderOpen, ImagePlus, Layers, Mic, ShieldCheck, SlidersHorizontal, Sun, WandSparkles, Cpu, Volume2, Globe, Mail, Brain, HardDrive, Monitor, Gauge, LoaderCircle, PowerOff, ArrowLeft, AlertCircle, ChevronRight, FileImage, Search, Square, Trash2, Play, Pause } from "lucide-react";
import { ThemedSelect, SettingsDisclosure } from "./controls.jsx";
import { showToast, preferenceRequest, AppearancePreferences, DesktopPreferences, DiagnosticsPreferences } from "./product.jsx";
import { switchedAway } from "./dialogDismiss.js";
import { diagNav } from "./diagnostics.js";
import { readUI, writeUI } from "./uiState.js";
import { ThemeSegment } from "./upgrade.jsx";
import { Dialog } from "@base-ui/react/dialog";
import { THIS_PC_SECTION } from "./thisPcCore.js";
import { settingsMatches } from "./presentation.js";
import { confirmDialog } from "./appDialogs.jsx";
import { keepLoadedOptions, keepLoadedValue } from "./settingsLogic.js";
import { ThisPcSettings, DataControls, ModelManager, KnowledgeWorkspace, InternetSettings, SearchSettings, RecoverySettings, MemoryControls, AnswerStyles } from "./lazyParts.jsx";
import { EmailSetup } from "./assistantCards.jsx";
import { call, modelDisplayName, parse, settingsRequest, writeTheme } from "./appCore.jsx";

async function readLocalSettings(bridge) {

  const result = parse(await settingsRequest(bridge, "getSettings"));

  if (!result || typeof result !== "object" || Array.isArray(result)) throw new Error("Settings could not be read. Check the desktop connection and reload saved values.");

  return result;

}

async function saveSettingsConfirmed(bridge, values) {

  if (!bridge?.saveSettings || !bridge?.statusChanged?.connect) throw new Error("The desktop cannot confirm a settings update. Please reconnect and retry.");

  let receive, timer;

  try {

    await new Promise((resolve, reject) => {

      receive = status => {

        if (status === "Settings saved locally") resolve();

        else if (String(status).startsWith("Settings error:")) reject(new Error(String(status)));

      };

      bridge.statusChanged.connect(receive);

      timer = window.setTimeout(() => reject(new Error("Save was not confirmed. Check the current settings before retrying.")), 12000);

      try { bridge.saveSettings(JSON.stringify(values)); } catch (error) { reject(error); }

    });

    const persisted = await readLocalSettings(bridge);

    if (Object.keys(values).some(key => !Object.prototype.hasOwnProperty.call(persisted, key))) {

      throw new Error("Save was acknowledged, but the persisted settings are incomplete. Reload saved values before retrying.");

    }

    return persisted;

  } finally {

    window.clearTimeout(timer);

    if (receive) bridge.statusChanged.disconnect(receive);

  }

}

// Runtime status and model paths live on the Models page (2026-11-15: five model sections were one too many);
// their old ids still open it.
// 2026-12-13 clean-up (owner: "apply all my suggestions"): image compute and enhancement live in Image generation,
// read aloud shares the Voice page and run diagnostics sits under Backup.
const SETTINGS_MERGED = { "Model Status": "Model Manager", "Local Models": "Model Manager", "Compute & RAM": "Image Generation", "Enhancement": "Image Generation", "Read Aloud": "Voice Input", "Diagnostics": "Backup & Diagnostics" };
const SETTINGS_SECTIONS = [

  ["Chat", "Models & chat", Cpu, "Which model answers, and how long it stays ready."],

  ["Model Manager", "Model library", Layers, "Find, download and manage the models on this computer."],

  ["Model Status", "Runtime status", Activity, "Read the actual state of your models and local resources."],

  ["Voice Input", "Voice", Mic, "Speech recognition, the wake word and the voice that reads answers aloud."],

  ["Read Aloud", "Read aloud", Volume2, "Voices, playback and listening preferences."],

  ["Memory", "Memory", Brain, "Review the instructions and context kept on this device."],

  ["Local Models", "Model paths", FolderOpen, "Connect the model files already on your computer."],

  ["Compute & RAM", "Compute & memory", SlidersHorizontal, "Balance image processing with available hardware."],

  ["Image Generation", "Image generation", WandSparkles, "How prompts are drawn, where images are saved and image compute."],

  ["Enhancement", "Enhancement", ImagePlus, "Local upscaling and image enhancement."],

  ["Internet", "Internet & privacy", Globe, "When answers may use the internet."],

  ["Email", "Email account", Mail, "Optional. Only used when you schedule an email; everything else stays offline."],

  ["Backup & Diagnostics", "Backup & diagnostics", ShieldCheck, "Protect local data, restore it, and record how each run went."],

  ["Data", "Data controls", HardDrive, "Storage on this computer, archived chats and your conversation history."],

  ["Appearance", "Appearance", Sun, "Make this workspace comfortable to use."],

  ["Desktop", "Desktop & startup", Monitor, "A shortcut from anywhere, starting at sign-in, and notifications."],

  ["This PC", "This PC", Gauge, "Tune Offline Studio to this computer and check that everything it needs is in place."],

  ["Diagnostics", "Run diagnostics", Activity, "A report of slow steps, freezes and errors in this run, ready to copy and share."]

];

const SETTINGS_GROUPS = [
  ["Models", ["Chat", "Model Manager"]],
  ["Voice & memory", ["Voice Input", "Memory"]],
  ["Creation", ["Image Generation"]],
  ["Accounts & privacy", ["Email", "Internet"]],
  ["Application & data", ["Appearance", "Desktop", "This PC", "Data", "Backup & Diagnostics"]],
].map(([group, keys]) => [group, keys.map(key => SETTINGS_SECTIONS.find(([id]) => id === key))]);
const SETTINGS_OPTIONS = SETTINGS_GROUPS.flatMap(([, rows]) => rows.map(([id, label]) => [id, label]));

function isInspectableModelSetting(name, value) {

  return ["gpt_oss_gguf", "vision_model", "vision_projector", "flux_model", "flux_encoder", "flux_vae"].includes(name) && /\.gguf$/i.test(String(value || "").trim());

}

const PROMPT_MODE_OPTIONS = [

  ["creative", "Creative (recommended)"],

  ["smart_enhance", "Enhance details"],

  ["original", "Use my words as written"]

];

const IMAGE_FORMAT_OPTIONS = [

  ["png", "PNG · lossless"],

  ["jpeg", "JPEG · smaller file"]

];

// Shown as words, saved as the token count the engine uses. A value saved by hand stays listed.
const contextOptions = (saved) => [2048, 4096, 8192, 16384, ...([2048, 4096, 8192, 16384].includes(Number(saved) || 16384) ? [] : [Number(saved)])].sort((a, b) => a - b)
  .map((n) => [String(n), `About ${(Math.round(n * .75 / 500) * 500).toLocaleString()} words`]);

const HARDWARE_PROFILE_OPTIONS = [

  ["eco", "Eco · lightest on memory"],

  ["balanced", "Balanced (recommended)"],

  ["performance", "Performance · longest conversations"],

  ["custom", "Custom · you choose each setting"]

];

const BACKEND_OPTIONS = [

  ["auto", "Automatic · detected GPU"],

  ["cuda0", "NVIDIA CUDA · GPU 0"],

  ["vulkan0", "Vulkan GPU"],

  ["cpu", "CPU · slow fallback"]

];

const MEMORY_PROFILE_OPTIONS = [

  ["low", "Memory safe · disk backed"],

  ["balanced", "Balanced · GPU + RAM"],

  ["performance", "Fast · more GPU memory"]

];

const LANGUAGE_OPTIONS = [

  ["auto", "English (default)"],

  ["detect", "Detect automatically"],

  ["hi", "Hindi"],

  ["mr", "Marathi"],

  ["es", "Spanish"],

  ["fr", "French"],

  ["de", "German"],

  ["it", "Italian"],

  ["pt", "Portuguese"],

  ["ja", "Japanese"],

  ["ko", "Korean"],

  ["zh", "Chinese"]

];

const END_SILENCE_OPTIONS = [["quick", "Quick · 0.5 s"], ["balanced", "Balanced · 0.7 s"], ["patient", "Patient · 1.1 s"]];

export function settingPlaceholder(hint = "", type = "text", browseKind = null) {
  const text = String(hint || "");
  const m = text.match(/(\d[\d,.]*)\s+default\b/i) || text.match(/\bdefault(?::|\s+is)?\s*(\d[\d,.]*|[A-Za-z][^).;,]{0,24})/i);
  if (m && m[1]) return "Default: " + m[1].trim();
  if (/0\s*=\s*automatic|leave at 0/i.test(text)) return "Automatic";
  if (browseKind) return browseKind === "directory" || browseKind === "folder" ? "Not set · choose a folder" : "Not set · choose a file";
  return type === "number" ? "Automatic" : "";
}

const SettingField = memo(function SettingField({

  label,

  name,

  hint,

  type = "text",

  browseKind = null,

  options = null,

  disabled = false,

  value,

  onChange,

  onBrowse,

  onInspect = null,

  inspection = null,

placeholder = "",
max = undefined,
toggle = null
}) {
  // Two-state settings ([onValue, offValue]) are a switch, not an On/Off menu.
  if (toggle) {
    // [onValue, offValue, valueWhenUnset]: an unset value shows what the backend will do.
    const on = String(value === undefined || value === null || value === "" ? (toggle[2] ?? toggle[1]) : value) === String(toggle[0]);
    return <div className="setting-field is-toggle"><span className="field-label">{label}</span>{hint && <small>{hint}</small>}<button type="button" role="switch" aria-label={label} aria-checked={on} disabled={disabled} className={`pref-switch${on ? " is-on" : ""}`} onClick={() => onChange?.(name, on ? toggle[1] : toggle[0])}><span /></button></div>;
  }

  const currentValue = options ? (value !== undefined ? value : options[0]?.[0] ?? "") : (value ?? "");
  // POLISH 2: an empty field shows what it will use, never a blank box.
  const shownPlaceholder = placeholder || settingPlaceholder(hint, type, browseKind);

  return (

    <label className="setting-field">

      <span className="field-label">{label}</span>

      {options ? (

        <ThemedSelect label={label} name={name} disabled={disabled} value={currentValue}

          options={options} onChange={next => onChange?.(name, next)} />

      ) : (

        <div className="setting-input-row">

          <input

            disabled={disabled}

            type={type}
            max={max}

            value={currentValue}
            placeholder={shownPlaceholder}

            onChange={(e) =>

              onChange?.(name, type === "number" ? Number(e.target.value) : e.target.value)

            }

          />

          {browseKind && (

            <button

              type="button"

              className="browse-button"

              onClick={(e) => {

                e.preventDefault();

                onBrowse?.(name, browseKind);

              }}

            >

              {browseKind === "directory" ? "Choose folder" : "Browse"}

            </button>

          )}

          {onInspect && currentValue && (

            <button

              type="button"

              className="browse-button"

              title="Inspect GGUF metadata"

              onClick={(e) => {

                e.preventDefault();

                onInspect?.(name, currentValue);

              }}

            >

              Inspect

            </button>

          )}

        </div>

      )}

      {inspection && (

        <div className="model-inspection-badge">

          {inspection.error ? (

            <span className="inspection-warning">⚠ {inspection.error}</span>

          ) : (

            <span className="inspection-ok">

              ✓ {inspection.metadata?.['general.architecture'] || 'GGUF'} · {inspection.tensorCount} tensors · {inspection.metadata?.[`${inspection.metadata?.['general.architecture']}.context_length`] || '4096'} ctx

              {inspection.warnings?.length > 0 ? ` (${inspection.warnings.join(', ')})` : ''}

            </span>

          )}

        </div>

      )}

      {hint && <small>{hint}</small>}

    </label>

  );

});

const ModelStatusSection = memo(function ModelStatusSection({ modelHealth = {}, busy = false, bridge = null }) {

  const size = (bytes) => !Number.isFinite(Number(bytes)) || Number(bytes) <= 0 ? "Unavailable" : `${(Number(bytes) / 1024 ** 3).toFixed(1)} GB`;

  const failed = modelHealth.loadState === "error" || modelHealth.testState === "failed";

  const checking = modelHealth.loadState === "loading" || modelHealth.testState === "testing";

  const visionChecking = modelHealth.visionTestState === "testing";

  const activeLayers = modelHealth.inferenceMode || "Automatic GPU placement";

  const layerDetail = `${modelHealth.effectiveContext ?? modelHealth.context ?? 2048} token context · up to ${modelHealth.maxOutputTokens ?? 1200} answer tokens`;

  const missing = modelHealth.modelSelectionState === "missing-model";

  const title = missing ? "Select a local model to begin" : failed ? "Model needs attention" : checking ? "Checking local model…" : modelHealth.loaded ? `${modelDisplayName(modelHealth)} is loaded and ready` : modelHealth.testState === "passed" ? "Last response test passed" : modelHealth.modelExists && modelHealth.runtimePresent ? "Model files are ready to check" : "Model setup is incomplete";

  const message = modelHealth.lastError || (missing ? modelHealth.modelSelectionMessage : modelHealth.testMessage) || modelHealth.modelSelectionMessage || "Run a short local response test to verify model loading and generation.";

  return (

    <section className="settings-section model-health-section">

      <div className="section-kicker"><Activity size={15} /> Local model health</div>

      <div className={`model-health-banner ${missing ? "" : failed ? "is-error" : checking ? "is-checking" : modelHealth.loaded || modelHealth.testState === "passed" ? "is-ready" : ""}`}>

        <span className="model-health-indicator" />

        <div><strong>{title}</strong><p>{message}</p></div>

      </div>

      <div className="model-health-grid">

        <div className="model-health-card"><small>GGUF model file</small><strong>{modelHealth.modelExists ? (modelHealth.modelInspection?.architecture ? `${modelHealth.modelInspection.architecture} · Available` : "Unverified file") : "Missing"}</strong><span>{modelHealth.modelInspection?.contextLength ? `${modelHealth.modelInspection.contextLength} ctx · ` : ""}{size(modelHealth.modelSizeBytes)}{modelHealth.modelPath ? ` · ${modelHealth.modelPath.split(/[\\/]/).pop()}` : ""}</span></div>

        <div className="model-health-card"><small>Chat engine</small><strong>{modelHealth.runtimePresent ? "Offline Studio engine available" : "Not found"}</strong><span>{modelHealth.gpuBackendPresent ? "Bundled llama.cpp runtime · automatic placement" : "Bundled runtime files are incomplete"}</span></div>

        <div className="model-health-card"><small>Free system RAM</small><strong>{size(modelHealth.freeRamBytes)}</strong><span>of {size(modelHealth.totalRamBytes)} · {size(modelHealth.pagefileAvailableBytes)} extra memory on disk</span></div>

        <div className="model-health-card"><small>Free GPU memory</small><strong>{size(modelHealth.freeGpuBytes)}</strong><span>The chat model, vision model, and FLUX release the GPU before the next model loads.</span></div>

        <div className="model-health-card"><small>Memory lifecycle mode</small><strong>{modelHealth.lifecycleMode === "low_ram" ? "Low RAM" : modelHealth.lifecycleMode === "fast" ? "Fast resident" : "Balanced (Auto)"}</strong><span>{modelHealth.lifecycleMode === "low_ram" ? "Unloads immediately after each turn" : modelHealth.lifecycleMode === "fast" ? "Retained across chats when memory safety allows" : `Idle keep-alive timeout: ${modelHealth.keepaliveSeconds ?? 90}s`}</span></div>

        <div className="model-health-card"><small>Current model state</small><strong>{missing ? "No model chosen" : checking ? "Loading" : failed ? "Needs attention" : modelHealth.loaded ? "Loaded" : "Not loaded"}</strong><span>{missing ? modelHealth.modelSelectionMessage : modelHealth.loaded ? "Reused across messages and chats" : (modelHealth.lastUnloadReason || "Idle or waiting for request")}</span></div>

        <div className="model-health-card"><small>Inference settings</small><strong>{activeLayers}</strong><span>{layerDetail}</span></div>

        <div className="model-health-card"><small>Vision + OCR model</small><strong>{modelHealth.visionAvailable ? "Qwen3-VL ready" : modelHealth.visionState === "runtime-unavailable" ? "Local runtime unavailable" : modelHealth.visionState === "missing-projector" ? "Vision projector missing" : modelHealth.visionState === "misconfigured" ? "Vision model not configured" : "Qwen3-VL not installed"}</strong><span>{modelHealth.visionModelKey || modelHealth.visionMessage || "Qwen3-VL-8B · Q4_K_M"}{modelHealth.visionModelSizeBytes ? ` · ${size(modelHealth.visionModelSizeBytes)}` : ""}</span></div>

      </div>

      {modelHealth.testTime && <div className="model-health-last-test"><span>Last response test · {modelHealth.testState}</span><time>{modelHealth.testTime}</time>{modelHealth.testAnswer && <p>{modelHealth.testAnswer}</p>}</div>}

      {modelHealth.visionTestTime && <div className="model-health-last-test"><span>Last vision + OCR test · {modelHealth.visionTestState}</span><time>{modelHealth.visionTestTime}</time><p>{modelHealth.visionTestMessage}</p>{modelHealth.visionTestAnswer && <p>{modelHealth.visionTestAnswer}</p>}</div>}

      <div className="model-health-actions"><button type="button" className="primary-button" disabled={busy || checking || !modelHealth.modelExists || !modelHealth.runtimePresent} onClick={() => bridge?.testModel?.()}>{checking ? <><LoaderCircle size={15} className="spin" /> Testing locally…</> : "Test this model"}</button><button type="button" className="secondary-button" disabled={busy || visionChecking || !modelHealth.visionAvailable} onClick={() => bridge?.testVisionModel?.()}>{visionChecking ? <><LoaderCircle size={15} className="spin" /> Testing image input + OCR…</> : "Test local vision + OCR"}</button><button type="button" className="secondary-button" disabled={busy} title="Unload the chat and vision model and speech recognition now" onClick={async () => { const r = parse(await call(bridge, "unloadModels"), {}); showToast(r.ok ? "All models unloaded" : (r.error || "Could not unload models")); }}><PowerOff size={15} /> Free up memory</button><small>{modelHealth.visionMessage || "Qwen3-VL reads images and scanned pages; no separate OCR model is needed."} Chat and FLUX models are released before another model takes GPU memory.</small></div>

    </section>

  );

});

export const SettingsDialog = memo(function SettingsDialog({ bridge, open, setOpen, theme, setTheme, busy, modelHealth, setModelHealth, initialSection = "Chat", onOpenChat }) {

  const [settingsSearch,setSettingsSearch]=useState("");
  const [settings, setSettings] = useState({});
  const settingsSavedSnapshot=useRef(null);
  const settingsDirty=settingsSavedSnapshot.current!==null&&JSON.stringify(settings)!==settingsSavedSnapshot.current;

  const [voiceDevices, setVoiceDevices] = useState([]);

  const [speech, setSpeech] = useState({});

  const [speechError, setSpeechError] = useState("");

  const [loadingSettings, setLoadingSettings] = useState(false);

  const [settingsAvailable, setSettingsAvailable] = useState(false);
  const [slowLoad, setSlowLoad] = useState(false);

  const [savingSettings, setSavingSettings] = useState(false);

  const [settingsError, setSettingsError] = useState("");

  const [discardPrompt, setDiscardPrompt] = useState(false);

  const [settingsReload, setSettingsReload] = useState(0);

  const [activeSection, setActiveSection] = useState("Chat");
  const [libraryTab, setLibraryTab] = useState("");
  useEffect(() => { if (open) diagNav("settings/" + activeSection); }, [activeSection, open]);

  const [memories, setMemories] = useState([]);

  const [newMemory, setNewMemory] = useState("");

  const [loadingMemories, setLoadingMemories] = useState(false);
  const [suggested, setSuggested] = useState([]);
  const [memoryNote, setMemoryNote] = useState("");
  const [editingMemory, setEditingMemory] = useState(null);

  const themeAtOpen = useRef(theme);

  const settingsPage = useRef(null);
  const settingsPopup = useRef(null);

  useEffect(() => { if (open) {themeAtOpen.current = theme;setSettingsSearch("");} }, [open]);

  useEffect(() => { if (settingsPage.current) settingsPage.current.scrollTop = 0; }, [activeSection]);

  useEffect(() => { if (!open) return;

    let active = true;

    setActiveSection(SETTINGS_MERGED[initialSection] || (SETTINGS_SECTIONS.some(([id]) => id === initialSection) ? initialSection : "Chat"));

    // E6: values read on idle (below) stay on screen while they refresh, so opening does not reflow mid-animation.
    setLoadingSettings(true); if (!settingsSavedSnapshot.current) setSettingsAvailable(false); setSettingsError("");
    const slow = setTimeout(() => { if (active) setSlowLoad(true); }, 400);

    readLocalSettings(bridge).then(value => { if (active) { setSettings(value);settingsSavedSnapshot.current=JSON.stringify(value); setSettingsAvailable(true); } }).catch(error => { if (active) setSettingsError(error.message); }).finally(() => { clearTimeout(slow); if (active) { setLoadingSettings(false); setSlowLoad(false); } });

    call(bridge, "getModelStatus").then((v) => setModelHealth(parse(v, {}) || {}));

    call(bridge, "getSpeechStatus").then(v=>setSpeech(parse(v,{})));

    navigator.mediaDevices?.enumerateDevices?.().then((devices) => setVoiceDevices(devices.filter((d) => d.kind === "audioinput").map((d, index) => ({ id: d.deviceId, name: d.label || `Microphone ${index + 1}` })))).catch(() => setVoiceDevices([]));

    return () => { active = false; clearTimeout(slow); };

  }, [open, bridge, initialSection, settingsReload]);

  // E6 pre-mount: read settings once on idle so the first open paints real values inside its 180 ms entrance.
  useEffect(() => {
    let active = true;
    const t = setTimeout(() => { if (settingsSavedSnapshot.current) return; readLocalSettings(bridge).then(value => { if (active && !settingsSavedSnapshot.current) { setSettings(value); settingsSavedSnapshot.current = JSON.stringify(value); setSettingsAvailable(true); } }).catch(() => {}); }, 1200);
    return () => { active = false; clearTimeout(t); };
  }, [bridge]);

  useEffect(()=>{

    if(!open || !bridge?.event)return;

    const receive=raw=>{const e=parse(raw,{});if(e.type==="speechPlayback")setSpeech(e.playback || {});};

    bridge.event.connect(receive);return ()=>bridge.event.disconnect(receive);

  },[open,bridge]);

  const setSpeechPreference=async values=>{

    const result=parse(await call(bridge,"speechSettings",JSON.stringify(values)),{});

    setSpeechError(result.ok ? "" : result.error || "Voice setting could not be saved.");

    if(result.ok)setSettings(old=>({...old,...(values.voice ? {kokoro_voice:values.voice} : {}),...(values.speed ? {speech_speed:values.speed} : {}),...(values.provider ? {speech_engine:values.provider} : {})}));

  };

  const loadMemories = async () => {

    setLoadingMemories(true);

    const raw = await call(bridge, "getMemories");

    setMemories(parse(raw, []) || []);

    setLoadingMemories(false);
    setSuggested(parse(await call(bridge, "memoryAction", JSON.stringify({ op: "suggestions" })), {})?.suggestions || []);

  };

  const memoryAction = async (args) => {
    const result = parse(await call(bridge, "memoryAction", JSON.stringify(args)), {}) || {};
    setMemoryNote(result.ok ? "" : result.error || "That could not be saved.");
    if (result.ok) setEditingMemory(null);
    loadMemories();
  };

  useEffect(() => {

    if (open && activeSection === "Memory") {

      loadMemories();

    }

  }, [open, activeSection]);

  const addMemoryItem = async (e) => {

    e.preventDefault();

    if (!newMemory.trim()) return;

    const added = parse(await call(bridge, "addMemory", newMemory.trim(), "instruction"), {}) || {};
    setMemoryNote(added.ok === false ? added.error : added.replaced ? "Saved. It replaces what was saved before about the same thing." : "");

    if (added.ok !== false) setNewMemory("");

    loadMemories();

  };

  const deleteMemoryItem = async (mid) => {

    await call(bridge, "deleteMemory", mid);

    loadMemories();

  };

  const clearAllMemoryItems = async () => {

    if (await confirmDialog("Offline Studio will no longer use past instructions across chats.", { title: "Clear all memories?", confirmLabel: "Clear memories", danger: true })) {

      await call(bridge, "clearAllMemories");

      loadMemories();

    }

  };

  const update = useCallback((key, value) => {

    setSettings((s) => {

      const next = { ...s, [key]: value };

      if (key === "flux_quality_preset") {

        const presetSteps = { fast: 14, balanced: 20, quality: 28 };

        if (presetSteps[value]) next.flux_steps = presetSteps[value];

      }

      return next;

    });

  }, []);

  const browse = useCallback(async (key, kind = "file") => {

    const raw = await call(bridge, "choosePath", kind);

    const result = typeof raw === "string" ? parse(raw, null) : raw;

    if (result?.path) update(key, result.path);

  }, [bridge, update]);

  const save = async (auto = false) => {

    if (savingSettings || loadingSettings || !settingsAvailable) return false;
    const sentJson = JSON.stringify(settings);

    setSavingSettings(true); setSettingsError("");

    try {

      // Internet & privacy saves itself through the intelligence settings; never resend a stale copy here.
      const { intelligence_mode: _mode, research_permission: _permission, ...rest } = settings;
      const requested = { ...rest, theme };

      const persisted = await saveSettingsConfirmed(bridge, requested);

      const adjusted = Object.keys(requested).some(key => JSON.stringify(requested[key]) !== JSON.stringify(persisted[key]));

      settingsSavedSnapshot.current=JSON.stringify(persisted);setSettings(current=>JSON.stringify(current)===sentJson?persisted:current);autoFailed.current=null;

      if (["dark", "light"].includes(persisted.theme)) { setTheme(persisted.theme); writeTheme(persisted.theme); themeAtOpen.current = persisted.theme; }

      if (auto) showToast(adjusted ? "Saved · some values were adjusted for this PC" : "Settings saved");
      return true;

    } catch (error) { autoFailed.current = sentJson; setSettingsError(error.message || "Settings could not be saved. Your edits are preserved."); return false; }

    finally { setSavingSettings(false); }

  };

  const autoFailed = useRef(null);
  const saveRef = useRef(save); saveRef.current = save;
  useEffect(() => {
    if (!open || !settingsDirty || savingSettings || loadingSettings || !settingsAvailable) return;
    if (autoFailed.current === JSON.stringify(settings)) return;
    const timer = setTimeout(() => saveRef.current(true), 900);
    return () => clearTimeout(timer);
  }, [settings, open, settingsDirty, savingSettings, loadingSettings, settingsAvailable]);

  const [inspectedInfo, setInspectedInfo] = useState({});

  const inspectModelFile = useCallback(async (key, path) => {

    if (!path) return;

    try {

      const raw = await call(bridge, "inspectModel", path);

      const res = typeof raw === "string" ? parse(raw, null) : raw;

      if (res?.ok && res.result) {

        setInspectedInfo((prev) => ({ ...prev, [key]: res.result }));

      } else {

        setInspectedInfo((prev) => ({ ...prev, [key]: { error: res?.error || "Inspection failed" } }));

      }

    } catch (err) {

      setInspectedInfo((prev) => ({ ...prev, [key]: { error: String(err) } }));

    }

  }, [bridge]);

  const field = (label, name, extra = {}) => {

    const isGguf = isInspectableModelSetting(name, settings[name]);

    return (

      <SettingField

        key={name}

        label={label}

        name={name}

        value={settings[name]}

        onChange={update}

        onBrowse={browse}

        onInspect={isGguf ? inspectModelFile : null}

        inspection={inspectedInfo[name]}

        {...extra}

      />

    );

  };

  const sectionInfo = SETTINGS_SECTIONS.find(([id]) => id === activeSection) || SETTINGS_SECTIONS[0];

  const matchingGroups = SETTINGS_GROUPS.map(([group, rows]) => [
    group,
    rows.filter(row => settingsMatches(row, settingsSearch) || SETTINGS_SECTIONS.some(alias =>
      SETTINGS_MERGED[alias[0]] === row[0] && settingsMatches(alias, settingsSearch))),
  ]).filter(([, rows]) => rows.length);

  const requestSettingsClose = next => {
    if (savingSettings) return;
    if (!next && settingsDirty) { save(true).then(ok => ok ? setOpen(false) : setDiscardPrompt(true)); return; }
    setOpen(next);
  };

  return <Dialog.Root open={open} onOpenChange={(next, details) => { if (!next && switchedAway(details)) { details.cancel?.(); return; } requestSettingsClose(next); }}>

    <Dialog.Portal><Dialog.Backdrop className="dialog-overlay" />

      <Dialog.Popup className="settings-dialog" ref={settingsPopup} initialFocus={settingsPopup}>

        <div className="dialog-top"><button type="button" disabled={savingSettings} className="settings-back" aria-label="Back to app (close settings)" title="Close settings (Esc)" onClick={() => requestSettingsClose(false)}><ArrowLeft size={16} aria-hidden="true" /><span>Back to app</span></button><div><Dialog.Title className="dialog-title">Settings</Dialog.Title><Dialog.Description className="visually-hidden">Manage models, voice, appearance and local data.</Dialog.Description></div></div>

        <div className="settings-layout">

          <nav className="settings-nav" aria-label="Settings sections">
            <div className="settings-compact-picker">
              <span>Section</span>
              <ThemedSelect label="Settings section" value={activeSection} options={SETTINGS_OPTIONS} onChange={setActiveSection} />
            </div>
            <label className="settings-search">
              <Search size={15} aria-hidden="true" />
              <input aria-label="Search settings" value={settingsSearch} placeholder="Find a section…"
                onChange={event => setSettingsSearch(event.target.value)}
                onKeyDown={event => {
                  if (event.key === "Enter" && matchingGroups.length) {
                    event.preventDefault();
                    setActiveSection(matchingGroups[0][1][0][0]);
                    settingsPage.current?.focus();
                  }
                }} />
            </label>
            {matchingGroups.map(([group, rows]) => <div className="settings-nav-group" role="group" aria-label={group} key={group}>
              <span className="settings-nav-group-label">{group}</span>
              {rows.map(([section, label, Icon]) => <button key={section}
                className={activeSection === section ? "active" : ""}
                aria-current={activeSection === section ? "page" : undefined}
                aria-controls="settings-page" onClick={() => setActiveSection(section)}>
                <Icon size={16} aria-hidden="true" /><span>{label}</span>
              </button>)}
            </div>)}
            {!matchingGroups.length && <p className="settings-no-results" role="status">No matching section. Try “voice”, “models” or “appearance”.</p>}
          </nav>

          <div id="settings-page" role="region" aria-labelledby="settings-page-title" tabIndex={-1} ref={settingsPage} className="settings-content" aria-busy={loadingSettings || savingSettings}>

            <div className="settings-page-heading"><h2 id="settings-page-title">{sectionInfo[1]}</h2><p>{sectionInfo[3]}</p></div>

            {loadingSettings && slowLoad && <p className="settings-feedback" role="status"><LoaderCircle size={15} /> Reading local settings…</p>}

            {settingsError && <div className="settings-feedback is-error" role="alert"><AlertCircle size={16} /><span>{settingsError}</span><button type="button" className="secondary-button" onClick={() => setSettingsReload(value => value + 1)}>Reload</button></div>}

            <fieldset className="settings-fields" disabled={(loadingSettings && !settingsSavedSnapshot.current) || !settingsAvailable}>

            {activeSection === "Chat" && <section className="settings-section"><div className="section-kicker"><Activity size={15} /> Local chat</div>

              <div className="settings-row settings-default-model"><div><span className="field-label">Default model</span><small>New chats use this model.</small></div><button type="button" className="secondary-button" onClick={() => setActiveSection("Model Manager")}>{modelDisplayName(modelHealth) || "Choose a model"}<ChevronRight size={14} aria-hidden="true" /></button></div>

              <AnswerStyles bridge={bridge} />

              {settings.model_lifecycle_mode !== "low_ram" && field("Load model at startup", "model_warm_start", { toggle: ["on", "off", "on"], hint: "Loads the chat model in the background so the first answer starts without a wait. When off, it loads with your first message." })}
              {/* The old Performance profile is one choice here: After each answer = low memory, Never = keep it ready. */}
              {field("Unload after idle", "model_keepalive_seconds", { options: keepLoadedOptions(settings.model_keepalive_seconds), value: keepLoadedValue(settings), onChange: (_name, next) => { if (next === "low_ram") update("model_lifecycle_mode", "low_ram"); else { update("model_lifecycle_mode", "balanced"); update("model_keepalive_seconds", Number(next)); } }, hint: "How long the chat model stays loaded after your last answer. Never keeps it ready but holds its memory; After each answer frees memory straight away." })}

              <SettingsDisclosure title="Model files (advanced)" hint="File paths, conversation memory and where the model runs.">

              {field("Model file", "gpt_oss_gguf", { browseKind: "file", hint: "The model file on this computer." })}

              {field("Hardware profile", "hardware_profile", { options: HARDWARE_PROFILE_OPTIONS, hint: "How much memory and processor the assistant may use." })}

              {field("Conversation memory", "chat_context", { options: contextOptions(settings.chat_context), value: String(settings.chat_context || 16384), onChange: (name, next) => update(name, Number(next)), hint: "How much of a chat the model reads back. The longest suits most PCs; a model that cannot hold it uses what fits." })}

              {field("Runs on", "chat_gpu", {options:[["auto","Automatic"],["cpu","Processor only"]],hint:"Automatic uses the graphics card when it helps. Processor only is slower but works without one."})}
              {field("Graphics engine", "chat_engine", {options:[["auto","Automatic"],["bundled","Built-in (NVIDIA or processor)"],["vulkan","Vulkan (AMD or Intel graphics)"]],hint:"Automatic uses Vulkan only on AMD or Intel graphics, after its download in Model library."})}

              {field("System prompt file", "chat_system_prompt_path", { browseKind: "file", hint: "A Markdown file that sets how the assistant behaves." })}

              </SettingsDisclosure>

            </section>}

            {activeSection === "Model Manager" && <ModelManager bridge={bridge} busy={busy} onTab={setLibraryTab} onHealth={setModelHealth} onSelection={value=>setSettings(old=>({...old,chat_backend:value.chat_backend,gpt_oss_gguf:value.gpt_oss_gguf,chat_model:value.chat_model}))} />}

            {activeSection === "Voice Input" && <section className="settings-section"><div className="section-kicker"><Mic size={15} /> Local Whisper speech to text</div>

              {field("Language", "voice_language", { options: LANGUAGE_OPTIONS, hint: "Choose a speech language or enable automatic detection for multilingual recordings." })}

              {field("Microphone", "voice_device", { options: [["", "Default system microphone"], ...voiceDevices.map((device) => [device.id, device.name])], hint: voiceDevices.length ? "Microphones are captured by the local app and never uploaded." : "The default input is used if Windows does not expose named devices yet." })}

              {field("Wake word", "wake_word", { toggle: ["on", "off"], value: settings.wake_word === "on" ? "on" : "off", onChange: (name, next) => { update(name, next); bridge?.setWakeWord?.(next === "on", () => {}); }, hint: "Say “Hey Studio” to start Live Voice, and “stop” to end. Listening stays on this computer." })}

              <PcActionsSetting bridge={bridge}/>

              {field("Names and words", "voice_vocabulary", { placeholder: "e.g. Karan Aujla, Antigravity", hint: "Optional. Open apps and common names are recognized automatically; add any other names here, separated by commas." })}

              {field("Reply speed", "voice_end_silence", { options: END_SILENCE_OPTIONS, onChange: (name, next) => { update(name, next); update("voice_transcription_mode", "streaming"); }, hint: "How long you can pause before your turn is sent. In a voice conversation you can also hold the space bar while you talk and let go to send." })}

              {field("Wait when I think", "voice_thinking_pause", { toggle: ["on", "off"], value: settings.voice_thinking_pause === "off" ? "off" : "on", hint: "A sentence that is clearly not finished, like “Set a timer for…”, gets a longer pause." })}

            </section>}

            {activeSection === "Voice Input" && <section className="settings-section"><div className="section-kicker"><AppWindow size={15} /> Studio Live</div>

              {field("See the app in front", "live_desktop", { toggle: ["on", "off"], value: settings.live_desktop === "on" ? "on" : "off", hint: "Studio may read the window you are using when you ask about it: “Which app is this?”, “Read this page”. Nothing is stored or sent." })}

              {field("Use apps for me", "live_control", { toggle: ["on", "off"], value: settings.live_control === "on" ? "on" : "off", disabled: settings.live_desktop !== "on", hint: settings.live_desktop === "on" ? "Studio may click, type and scroll when you say so: “Click Save”, “Scroll down”. It asks before deleting, sending, buying or installing, and never fills in passwords." : "Turn on “See the app in front” first." })}

              {settings.live_desktop === "on" && settings.live_control === "on" && field("Use the real mouse", "live_mouse", { toggle: ["on", "off"], value: settings.live_mouse === "off" ? "off" : "on", hint: "Your mouse pointer moves to what you name and clicks it, so you see every step. Move the mouse yourself to pause it. Off: buttons are pressed without the mouse." })}

              {settings.live_desktop === "on" && field("Read windows from a picture", "live_vision", { toggle: ["on", "off"], value: settings.live_vision === "off" ? "off" : "on", hint: "For windows that draw their own text, like games and images. Only when you ask, only that window, never saved. Password fields are hidden first." })}

              {settings.live_desktop === "on" && field("Private apps", "live_excluded_apps", { placeholder: "e.g. WhatsApp, Diary", hint: "Apps and window titles Studio never looks at, separated by commas. Password managers, banking pages and private browser windows are always left out." })}

            </section>}

            {activeSection === "Voice Input" && <section className="settings-section">

              <div className="section-kicker"><Volume2 size={15}/> Offline read aloud</div>

              <label className="setting-field"><span className="field-label">Voice engine</span><ThemedSelect label="Voice engine" value={speech.provider || "kokoro"} onChange={provider=>setSpeechPreference({provider})} options={[["kokoro", speech.kokoroInstalled ? "Kokoro · natural" : "Kokoro · files missing", !speech.kokoroInstalled], ["sapi", "Windows voices"]]} /></label>

              <label className="setting-field"><span className="field-label">Reading speed</span><ThemedSelect label="Reading speed" value={String(speech.speed || 1)} onChange={speed=>setSpeechPreference({speed:Number(speed)})} options={[.75,1,1.25,1.5,1.75,2].map(v=>[String(v),`${v}×`])} /></label>

              <div className="voice-list-head"><span className="field-label">Voice</span><small>Used for read aloud and voice conversations. Preview plays a short sample.</small></div>
              <div className="voice-list" role="list" aria-label="Installed voices">{(speech.voiceOptions || []).map(voice=><div className={(speech.defaultVoice || speech.voice)===voice.id ? "voice-option is-selected" : "voice-option"} key={voice.id} role="listitem"><label><input type="radio" name="default-speech-voice" checked={(speech.defaultVoice || speech.voice)===voice.id} onChange={()=>setSpeechPreference({voice:voice.id})}/><span>{voice.label}</span></label>{speech.provider==="kokoro" && <button type="button" title={`Preview ${voice.label}`} onClick={async()=>{const result=parse(await call(bridge,"previewVoice",voice.id),{});setSpeechError(result.ok ? "" : result.error);}}><Play size={13}/> Preview</button>}</div>)}</div>

              {["loading","speaking","paused"].includes(speech.state) && <div className="voice-preview-controls"><span>{speech.state==="loading" ? "Preparing voice…" : "Voice preview / playback"}</span><button type="button" title={speech.state==="paused" ? "Resume speech" : "Pause speech"} onClick={()=>bridge?.controlSpeech?.(speech.state==="paused" ? "resume" : "pause")}>{speech.state==="paused" ? <Play size={14}/> : <Pause size={14}/>}</button><button type="button" title="Stop speech" onClick={()=>bridge?.controlSpeech?.("stop")}><Square size={14}/></button></div>}

              {speechError && <p role="alert" className="speech-error">{speechError}</p>}

              <p className="voice-description">The first playback takes a moment while the voice loads.</p>

            </section>}

            {activeSection === "Memory" && <section className="settings-section memory-section">
              <h3 className="pref-group">About you</h3>
              <p className="settings-section-intro">Facts and wishes you want remembered. Chat, voice and tasks use the ones a question is about. Saying “remember that …” adds one.</p>

              <form className="memory-form" onSubmit={addMemoryItem}>

                <input className="memory-input" aria-label="New memory" value={newMemory} onChange={(e) => setNewMemory(e.target.value)} placeholder="For example: keep answers short" />

                <button type="submit" className="primary-button" disabled={!newMemory.trim()}>Add</button>

              </form>

              {memoryNote && <p className="settings-section-intro" role="status">{memoryNote}</p>}
              {field("Offer to remember", "memory_suggestions", { toggle: ["on", "off", "on"], hint: "Asks when you mention something lasting about yourself or keep asking for the same style. Nothing is used until you say yes; Temporary chats are never read." })}
              {suggested.length > 0 && <div className="memory-list" aria-label="Suggested memories">
                <p className="settings-section-intro">Remember these? Nothing is used until you say yes.</p>
                {suggested.map((m) => <div key={m.id} className="memory-item">
                  <div className="memory-text" title={`You wrote: “${m.quote}”`}>{m.text}</div>
                  <button type="button" className="text-button" onClick={() => memoryAction({ op: "confirm", id: m.id })}>Remember</button>
                  <button type="button" className="text-button" onClick={() => memoryAction({ op: "refuse", id: m.id })}>No</button>
                </div>)}
              </div>}
              <div className="memory-list">

                {memories.length > 0 ? memories.map((m) => <div key={m.id} className="memory-item">

                  {editingMemory?.id === m.id ? <input className="memory-input" aria-label="Correct this memory" autoFocus value={editingMemory.text} onChange={(e) => setEditingMemory({ id: m.id, text: e.target.value })}
                    onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); memoryAction({ op: "correct", ...editingMemory }); } if (e.key === "Escape") { e.stopPropagation(); setEditingMemory(null); } }} onBlur={() => setEditingMemory(null)} />
                    : <button type="button" className="memory-text memory-edit" title="Click to correct" onClick={() => setEditingMemory({ id: m.id, text: m.text })}>{m.text}</button>}

                  {m.expires ? <span className="memory-badge">until {new Date(m.expires * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</span> : null}

                  <button type="button" className="history-action-btn delete" onClick={() => deleteMemoryItem(m.id)} title="Delete memory"><Trash2 size={14} /></button>

                </div>) : <div className="memory-empty">{loadingMemories ? "Loading memories…" : "Nothing saved yet."}</div>}

              </div>

              {memories.length > 0 && <div className="memory-danger-row"><button type="button" className="clear-memories-btn" onClick={clearAllMemoryItems}>Clear all memories</button></div>}

              {/* Was the Knowledge page's Memory tab (2026-12-13): preferences, project facts and saved research steps. */}
              <MemoryControls bridge={bridge}/>
              <h3 className="pref-group">Saved facts</h3>
              <KnowledgeWorkspace bridge={bridge} busy={busy} only="memory"/>

            </section>}

            {activeSection === "Model Manager" && libraryTab === "installed" && <section className="settings-section" id="settings-model-files"><SettingsDisclosure title="Model files (advanced)" hint="Vision, projector, image model, VAE and engine paths.">

              {field("Vision model file", "vision_model", { browseKind: "file", hint: "Reads images and scanned PDF pages." })}

              {field("Vision projector", "vision_projector", { browseKind: "file", hint: "The matching projector file for the vision model." })}

              {field("Vision context window", "vision_context", { type: "number", hint: "4096 suits an 8 GB graphics card. The model unloads after image reading." })}

              {field("Image model", "flux_model", { browseKind: "file", hint: "The model that draws new images." })}

              {field("Image text encoder", "flux_encoder", { browseKind: "file", hint: "Turns your prompt into something the image model understands." })}

              {field("Image VAE", "flux_vae", { browseKind: "file", hint: "Turns the drawing into the final pixels." })}

              {field("Image engine (sd-cli)", "sd_cli", { browseKind: "file", hint: "The bundled image engine." })}

              {field("Speech recognition model", "voice_model_path", { browseKind: "file", hint: "Leave empty to use the built-in speech model. It stays loaded after the first use." })}

              {field("Upscaler model", "flux_upscaler", { browseKind: "file", hint: "Optional local model used for requested 4K output and image enhancement." })}

            </SettingsDisclosure></section>}

            {activeSection === "Model Manager" && <section className="settings-section settings-diagnostics"><SettingsDisclosure title="Diagnostics" hint="Test & benchmark, test local vision + OCR, and free up memory."><ModelStatusSection modelHealth={modelHealth} busy={busy} bridge={bridge} /></SettingsDisclosure></section>}

            {activeSection === "Internet" && <section className="settings-section"><div className="section-kicker"><Globe size={15} /> Internet & privacy</div><InternetSettings bridge={bridge}/><SettingsDisclosure title="Search engine and limits (advanced)" hint="Which search engine is used and how much is read."><SearchSettings bridge={bridge} busy={busy}/></SettingsDisclosure></section>}
            {activeSection === "Email" && <section className="settings-section"><div className="section-kicker"><Mail size={15} /> Email account</div><EmailAccountSettings bridge={bridge}/></section>}
            {activeSection === "Image Generation" && <section className="settings-section"><div className="section-kicker"><FileImage size={15} /> Image generation & intelligence</div>

              {field("Prompt style", "image_prompt_mode", { options: PROMPT_MODE_OPTIONS, hint: "How much the assistant adds to your prompt before drawing." })}

              {/* Size, detail and quality are chosen per image in the Images message box (quality chip, aspect chips). */}
              {field("Image format", "image_output_format", { options: IMAGE_FORMAT_OPTIONS, hint: "PNG keeps every detail. JPEG files are smaller." })}
              {String(settings.image_output_format || "png").toLowerCase().startsWith("jp") && field("JPEG quality", "image_jpeg_quality", { type: "number", placeholder: "Default: 96", hint: "90–100 looks best." })}

              {field("Image save folder", "image_output_directory", { browseKind: "directory", placeholder: "Default: the app's images folder" })}

              {field("Enhancement passes", "upscale_repeats", { type: "number", placeholder: "Default: 1", hint: "Used for 4K output and Enhance. One pass is enough for 4K. You can run up to 4." })}

              <SettingsDisclosure title="Image compute (advanced)" hint="Automatic is right on almost every PC. Change these only to troubleshoot.">

              {field("Compute backend", "flux_backend", { options: BACKEND_OPTIONS, hint: "Automatic selects an available accelerator. NVIDIA CUDA uses your NVIDIA graphics card." })}

              {field("Image memory profile", "flux_memory", { options: MEMORY_PROFILE_OPTIONS, hint: "Memory safe uses the GPU for computation while keeping model weights on disk; recommended for 8 GB VRAM." })}

              {field("Processor threads", "flux_threads", { type: "number", placeholder: "Automatic", hint: "Leave empty or 0 to let the app choose." })}

              </SettingsDisclosure>

            </section>}

            {activeSection === "Backup & Diagnostics" && <><RecoverySettings bridge={bridge} settings={settings} update={update} busy={busy}/><DiagnosticsPreferences bridge={bridge} /></>}
            {activeSection === "Data" && <DataControls bridge={bridge} busy={busy} onOpenChat={onOpenChat}/>}

            {activeSection === "Desktop" && <DesktopPreferences bridge={bridge} />}
            {activeSection === THIS_PC_SECTION && <ThisPcSettings bridge={bridge} />}
            {activeSection === "Appearance" && <><AppearancePreferences bridge={bridge} themeControl={<ThemeSegment bare tiles onTheme={r=>{setTheme(r);writeTheme(r);themeAtOpen.current=r;preferenceRequest(bridge,"saveAppearancePreferences",JSON.stringify({theme:r})).catch(()=>{});}}/>} onSaved={p=>{setSettings(v=>({...v,...p}));if(settingsSavedSnapshot.current!==null){try{settingsSavedSnapshot.current=JSON.stringify({...JSON.parse(settingsSavedSnapshot.current),...p});}catch{}}if(["dark","light"].includes(p.theme)&&readUI("themeMode",null)!=="auto"){writeUI("themeMode",p.theme);window.dispatchEvent(new Event("offline-studio-display"));}setTheme(p.theme);writeTheme(p.theme);themeAtOpen.current=p.theme;}}/></>}

            </fieldset>

          </div>

        </div>

        <div className="dialog-footer"><span className={`local-footnote autosave-state${settingsError ? " is-error" : ""}`} role="status">{savingSettings || settingsDirty ? <><LoaderCircle size={14} className="spin" />Saving…</> : settingsError ? "Not saved: fix the value above" : <><ShieldCheck size={14} />Saved automatically</>}</span></div>

        {discardPrompt && <div className="settings-discard-prompt" role="alertdialog" aria-modal="true" aria-labelledby="discard-settings-title"><div className="settings-discard-card"><strong id="discard-settings-title">Discard unsaved changes?</strong><p>Your saved preferences will remain unchanged.</p><div><button type="button" className="secondary-button" onClick={() => setDiscardPrompt(false)}>Keep editing</button><button type="button" className="primary-button" onClick={() => { setDiscardPrompt(false); setOpen(false); }}>Discard changes</button></div></div></div>}

      </Dialog.Popup>

    </Dialog.Portal>

  </Dialog.Root>;

});

// Settings > Email account: the one place to connect, check and disconnect the sending account.
// The Assistant page merged into chat and Live Voice (2026-12-13): its one lasting choice lives in Settings › Voice.
export function PcActionsSetting({ bridge }) {
  const [auto, setAuto] = useState(null);
  useEffect(() => { let live = true; call(bridge, "assistantSettings").then(raw => { const s = parse(raw, null); if (live && s && typeof s === "object") setAuto(s.autoLowRisk !== false); }).catch(() => {}); return () => { live = false; }; }, [bridge]);
  const change = async (_name, next) => { const on = next === "on"; setAuto(on); const r = parse(await call(bridge, "saveAssistantSettings", JSON.stringify({autoLowRisk: on})), {}); if (r?.ok === false) setAuto(!on); };
  return <SettingField label="Run everyday PC actions without asking" name="assistant_auto_low_risk" value={auto === false ? "off" : "on"} toggle={["on", "off"]} disabled={auto === null} onChange={change} hint="Everyday actions like opening apps, media and volume run straight away. Riskier ones, like shutting down, always ask first."/>;
}

function EmailAccountSettings({ bridge }) {
  const [account, setAccount] = useState(null), [failed, setFailed] = useState(false), [attempt, setAttempt] = useState(0);
  // Resolve to the form or to a plain error with Retry; never sit on "Loading" (no reply within 8 s counts as failed).
  useEffect(() => {
    let live = true; setFailed(false);
    const timer = setTimeout(() => { if (live) setFailed(true); }, 8000);
    call(bridge, "assistantSettings").then(raw => { const s = parse(raw, null); if (!live) return; clearTimeout(timer); if (s && s.ok !== false) setAccount(s); else setFailed(true); }).catch(() => { if (live) { clearTimeout(timer); setFailed(true); } });
    return () => { live = false; clearTimeout(timer); };
  }, [bridge, attempt]);
  const save = async data => { const r = parse(await call(bridge, "saveAssistantSettings", JSON.stringify(data)), {}); if (r?.ok && r.settings) setAccount(r.settings); return r; };
  if (!account && failed) return <div className="settings-inline-state" role="alert"><p>Email settings couldn’t be read right now.</p><button type="button" className="settings-secondary-button" onClick={() => setAttempt(a => a + 1)}>Try again</button></div>;
  if (!account) return <div className="settings-inline-state" aria-busy="true" aria-label="Loading email settings"><span className="skeleton-line" style={{width: "60%"}}/><span className="skeleton-line" style={{width: "40%"}}/></div>;
  const outbox = (account.outbox || []).filter(i => i.status === "scheduled" || i.status === "failed");
  return <>
    <EmailSetup account={account} onSave={save}/>
    {outbox.length > 0 && <div className="settings-field"><span className="settings-label">Scheduled</span>{outbox.map(i => <p className="assistant-note" key={i.id}>{new Date(i.sendAt * 1000).toLocaleString()} · {i.to} · {i.subject}{i.status === "failed" ? ` · failed: ${i.error || ""}` : ""}</p>)}</div>}
  </>;
}
