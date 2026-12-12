import {createDesktopAdapter,desktopCall,CONTRACT_ERROR_EVENT,actionLabel} from "./dataAccess.js";
import { onDismiss, switchedAway } from "./dialogDismiss.js";
import {installDiagnostics,diagNav} from "./diagnostics.js";
import {markdownToPlainText,spokenPrefix,attachmentOnlyPrompt,errorRecovery,chatRunReply,collapseDraftChats,formatModelName,linkCitations,answerWithSources,shouldShowSources,usedMemorySources,memorySourceLabel,protectDunders,readableMath,stabilizeStreamingMarkdown,thoughtSeconds,researchStep,researchLabel,markMath,MATH_MARK,tableToMarkdown,tableToCsv,codeFileName,isLongPaste,formatFileSize,lastEditableUserIndex,sidePanelItems,supportsThinking,CHAT_RENDER_WINDOW,chatRenderStart,followsEnd,canQueueMessage} from "./uiLogic.js";
import {useUIState,useVirtualGrid,applyLocalDisplay,readUI,writeUI} from "./uiState.js";
import {ResponseDrawer,DiagnosticValue,SourceChip,ThemeSegment,PanelResizeHandle,AboutDialog,VirtualChatList} from "./upgrade.jsx";
import React, { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { createRoot } from "react-dom/client";

import { Dialog } from "@base-ui/react/dialog";

import { Menu as ActionMenu } from "@base-ui/react/menu";

import { AnimatePresence, motion, MotionConfig } from "motion/react";

import ReactMarkdown from "react-markdown";
import { usePresence } from "./presence.js";
// F0: a bridge contract break in the shipped app is logged by dataAccess.js and shown here, never silent.
if (typeof window !== "undefined") window.addEventListener(CONTRACT_ERROR_EVENT, (e) => showToast(`Couldn’t ${actionLabel(e?.detail?.action)}. Details are in the app log.`, typeof e?.detail?.retry === "function" ? { label: "Retry", run: e.detail.retry } : null));

import remarkGfm from "remark-gfm";

import { rehypePlugins, safeUrl } from "./markdownSafety.js";
import { cachedTokens, highlightTokens, shikiLanguage } from "./highlight.js";

import { ArrowLeft,
  Server, BookOpen, Bot,

  Activity, AudioLines, AlertCircle, ArrowDown, ArrowUp, ArrowUpRight, Check, ChevronDown, ChevronRight, Copy, Download,

  ExternalLink, Eye, File, FileImage, FileText, FolderOpen, ImagePlus, Images, Info, Layers, LoaderCircle,

  Maximize2, Minimize2, Menu, MessageSquare, Mic, MicOff, Moon, MoreHorizontal, PanelLeftClose, Pencil,

  Plus, PowerOff, RotateCcw, Search, Settings2, ShieldCheck, SlidersHorizontal, Sparkles, Square, Sun, Trash2,

  WandSparkles, X, ZoomIn, ZoomOut, Cpu, Volume2, VolumeX, Play, Pause, Pin, Bookmark, BookmarkCheck, Bell, Globe, WifiOff, Mail, WrapText,

  Keyboard, Upload, SquarePen, HardDrive, Archive, Monitor } from "lucide-react";

import {AskAboutSelection,quoteForComposer} from "./askSelection.jsx";
import "./styles.css";
import "./product.css";
import "./refinement.css";
import "./tokens.css";
import "./upgrade.css";
import "./premium.css";
import "./polish.css";
import "./studio.css";
import "./finish.css";
import "./design.css";
import "./theme.css";
import "./elevate.css";
import { settingsMatches, imageDisplayName, humanImageTitle, imageMetaLine, libraryTitle, libraryMetaLine } from "./presentation.js";
import {groupVersionFamilies,libraryViewState} from "./libraryView.js";
import {ImagesPage,ImageTemplateStrip,StyleChip,imageBriefOptions,warmTemplateThumbs} from "./images.jsx";
import {ErrorCard} from "./errorCard.jsx";
import {WorkspaceMenu,PresentationContext,usePresentation,preferenceRequest,AppearancePreferences,DesktopPreferences,DiagnosticsPreferences,readNotifyDone,ContextInspector,CommandPalette,ImageStudio,HeaderTelemetry,ToastHost,showToast,ShortcutsDialog,timeGreeting,homeGreeting} from "./product.jsx";
import { SpeechEndpoint, acceptsSession, voiceDeadline, endpointOptions } from "./voiceCapture.js";
import {VoiceBar,VoiceInputMeter,VoiceOrb,voiceLevels,useVoiceSessionCues} from "./VoiceSession.jsx";
import {DataControls} from "./dataControls.jsx";
import {ArtifactPane,openArtifact,canPreview,toggleSidePanel} from "./ArtifactPane.jsx";
import {AppMenuBar,HelpDialog} from "./menus.jsx";
import {startBargeInMonitor,smoothLiveState,PcmCarry,resampleInt16} from "./bargeIn.js";
import {startWakeListener,chunkPcm,pcmToBase64,playChime,queueWakeBurst,wakeRetryDelay,WAKE_WATCHDOG_MS,WAKE_FOLLOW_UP_MS,WAKE_ERROR_END_MS,LIVE_START_WAIT_MS} from "./wakeWord.js";
import {createSpeechOutput} from "./speechOutput.js";
import {AssistantCards,mergeAssistantCard,EmailSetup,TaskTray} from "./assistantCards.jsx";
import {AssistantWorkspace,RunCard,mergeRun} from "./assistantWorkspace.jsx";
import {ChatBulkBar,ChatRenameInput} from "./sidebarControls.jsx";
import {Rail,ProfileMenu,StatusChip,ToolChip,COMPOSER_TOOLS,applyComposerTool,PlusMenuList,PLUS_ICONS,EffortMenu,ProjectsSection,HoverTooltips,useFeedback,initFeedback,writeFeedback,MessageCircleDashed} from "./shell.jsx";
import {ThumbsUp,ThumbsDown} from "lucide-react";
import { DiagramBlock } from "./diagramView.jsx";
import "./diagram.css";
import "./parity.css";
import "./home.css";
import "./chat-surface.css";
import "./images-page.css";
import "./shell.css";
import "./pages.css";
import "./redesign.css";
import "./workbench.css";
import "./welcome.css";
import "./polish-final.css";
import {WelcomeDialog,shouldWelcome} from "./welcome.jsx";
import {AppDialogHost,confirmDialog,promptDialog} from "./appDialogs.jsx";

// E1: the first home of a session shows the time-of-day greeting; each later new chat rotates to the next variant.
const greetingTurns = { chat: undefined, n: -1 };
function greetingTurnFor(chatId) { if (greetingTurns.chat !== chatId) { greetingTurns.chat = chatId; greetingTurns.n += 1; } return greetingTurns.n; }

const PRODUCT_NAME = "Offline Studio";
// PARITY D3: scroll position per chat for this session (absent = follow the newest message).
const chatScrollPositions = new Map();

import { SettingsDisclosure, ThemedSelect, SelectField, MenuButton } from "./controls.jsx";
import {DETAIL_LEVELS,InternetSettings,useImageDetail,ResearchPanel,KnowledgeWorkspace} from "./Intelligence.jsx";

import { AgentWorkspacePanel, MCPServersManagerPanel, AgentExecutionTraceView, AgentLiveSteps } from "./agent.jsx";

import { ModelManager } from "./models.jsx";

import {DocumentWorkspace,RecoverySettings,LocalImageTools,workspaceCall,MemoryControls,ProjectWorkspace,useSlow} from "./workspace.jsx";



const fileUrl = (path = "") => {

  if (!path) return "";

  if (/^(file|data|https?):/i.test(path)) return path;

  return "file:///" + path.replace(/\\/g, "/").split("/").map((part, i) => i === 0 ? part : encodeURIComponent(part)).join("/");

};

// A bridge that returns nothing (null, undefined, "null" after a timeout or a missing method) yields the fallback, so
// callers that read r.ok / r.path never throw (F0.5 click probe found five such crashes).
const parse = (value, fallback = null) => { try { const v = JSON.parse(value); return v ?? fallback; } catch { return fallback; } };

// The display mode (Settings › Appearance, profile menu) wins over the older single-key theme, so start-up never flips.
const readTheme = () => { try { const mode = JSON.parse(localStorage.getItem("offlinegpt-ui-themeMode") || "null"); if (mode === "dark" || mode === "light") return mode; return localStorage.getItem("offline-gpt-theme") || "dark"; } catch { return "dark"; } };

const writeTheme = (value) => { try { localStorage.setItem("offline-gpt-theme", value); } catch { /* Python settings also persist the selected theme. */ } };
const ASSISTANT_HISTORY_KEY = "offline-studio-assistant-history";
const ASSISTANT_FINISHED = new Set(["done", "error", "failed", "skipped", "cancelled", "stopped"]);
const isStoredAssistantRun = run => run && ["assistant", "assistant-voice"].includes(run.source) && ASSISTANT_FINISHED.has(run.status);
const readAssistantHistory = () => { try { const rows = JSON.parse(localStorage.getItem(ASSISTANT_HISTORY_KEY) || "[]"); return Array.isArray(rows) ? rows.filter(isStoredAssistantRun).slice(0, 40) : []; } catch { return []; } };
const writeAssistantHistory = (runs) => { try { localStorage.setItem(ASSISTANT_HISTORY_KEY, JSON.stringify((runs || []).filter(isStoredAssistantRun).slice(0, 40))); } catch { /* history is a convenience */ } };

// Keep the helper executable in the deterministic Node contract tests too;
// the real desktop path always supplies the shared data-access implementation.
// Real app 13zj: Knowledge and Assistant had an empty top bar while every other page named itself.
const VIEW_TITLES = {assistant:"Assistant",knowledge:"Knowledge",library:"Library",documents:"Documents",projects:"Projects",studio:"Image studio",models:"Models"};
const call = typeof desktopCall === "function" ? desktopCall : (bridge, method, ...args) => new Promise((resolve, reject) => {

  if (!bridge?.[method]) return resolve(null);

  try { bridge[method](...args, resolve); } catch (error) { reject(error); }

});

const settingsRequest = async (bridge, method, ...args) => {

  if (!bridge?.[method]) throw new Error("The desktop connection is unavailable. Reopen settings after the application connects.");

  let timer;

  try {

    return await Promise.race([call(bridge, method, ...args), new Promise((_, reject) => {

      timer = window.setTimeout(() => reject(new Error("The desktop did not respond. Reload local settings before retrying.")), 12000);

    })]);

  } finally { window.clearTimeout(timer); }

};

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
const SETTINGS_MERGED = { "Model Status": "Model Manager", "Local Models": "Model Manager" };
const SETTINGS_SECTIONS = [

  ["Chat", "Models & chat", Cpu, "Choose your local engine and shape how it responds."],

  ["Model Manager", "Model library", Layers, "Your local models, their files and their runtime status."],

  ["Model Status", "Runtime status", Activity, "Read the actual state of your models and local resources."],

  ["Voice Input", "Voice input", Mic, "Microphone capture and local speech recognition."],

  ["Read Aloud", "Read aloud", Volume2, "Voices, playback and listening preferences."],

  ["Memory", "Memory", Layers, "Review the instructions and context kept on this device."],

  ["Local Models", "Model paths", FolderOpen, "Connect the model files already on your computer."],

  ["Compute & RAM", "Compute & memory", SlidersHorizontal, "Balance image processing with available hardware."],

  ["Image Generation", "Image generation", WandSparkles, "Prompt direction, quality and output preferences."],

  ["Enhancement", "Enhancement", ImagePlus, "Local upscaling and image enhancement."],

  ["Internet", "Internet & privacy", Globe, "When answers may use the internet."],

  ["Email", "Email account", Mail, "Optional. Only used when you schedule an email; everything else stays offline."],

  ["Backup & Diagnostics", "Backup & recovery", ShieldCheck, "Protect local data and inspect recovery information."],

  ["Data", "Data controls", HardDrive, "Storage on this computer, archived chats and your conversation history."],

  ["Appearance", "Appearance", Sun, "Make this workspace comfortable to use."],

  ["Desktop", "Desktop & startup", Monitor, "A shortcut from anywhere, starting at sign-in, and notifications."],

  ["Diagnostics", "Run diagnostics", Activity, "A report of slow steps, freezes and errors in this run, ready to copy for an assistant."]

];

const SETTINGS_GROUPS = [
  ["Models & performance", ["Chat", "Model Manager", "Compute & RAM"]],
  ["Voice & memory", ["Voice Input", "Read Aloud", "Memory"]],
  ["Creation", ["Image Generation", "Enhancement"]],
  ["Accounts & privacy", ["Email", "Internet"]],
  ["Application & data", ["Appearance", "Desktop", "Data", "Backup & Diagnostics", "Diagnostics"]],
].map(([group, keys]) => [group, keys.map(key => SETTINGS_SECTIONS.find(([id]) => id === key))]);
const SETTINGS_OPTIONS = SETTINGS_GROUPS.flatMap(([, rows]) => rows.map(([id, label]) => [id, label]));

const copyLocalText = async (bridge, value) => {

  if (!value) return false;

  if (bridge?.copyText) {

    try {

      const result = parse(await call(bridge, "copyText", value), {});

      if (result?.ok === true) return true;

    } catch { /* Fall through to the browser clipboard. */ }

  }

  try {

    if (navigator.clipboard?.writeText) {

      await navigator.clipboard.writeText(value);

      return true;

    }

  } catch { /* Embedded file:// views may not expose the Clipboard API. */ }

  // QWebEngine can deny both the Qt bridge and Clipboard API in some focus

  // states. A temporary textarea provides a local, synchronous fallback.

  try {

    const textarea = document.createElement("textarea");

    textarea.value = value;

    textarea.setAttribute("readonly", "");

    textarea.style.position = "fixed";

    textarea.style.opacity = "0";

    textarea.style.pointerEvents = "none";

    document.body.appendChild(textarea);

    textarea.select();

    const copied = document.execCommand("copy");

    textarea.remove();

    return copied;

  } catch {

    return false;

  }

};



function useDesktopBridge() {
  const [bridge, setBridge] = useState(null);

  useEffect(() => {
    let mounted = true;
    let attempts = 0;
    const init = () => {
      if (!mounted) return;
      if (import.meta.env.DEV && new URLSearchParams(location.search).has("mock")) { import("./mockAdapter.js").then(({createMockAdapter})=>{if(mounted){const fixture=createMockAdapter();window.__offlineStudioFixture=fixture;const b=createDesktopAdapter(fixture);window.offlineBridge=b;setBridge(b);}});return;}
      if (window.qt?.webChannelTransport && window.QWebChannel) {
        new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
          if (!mounted) return;
          const b = createDesktopAdapter(channel.objects.offline);
          window.desktopBridge = b;
          window.offlineBridge = b;
          window.bridgeRef = b;
          setBridge(b);
        });
      } else if (attempts < 180) {
        // 3 s of quick tries, then once a second for two minutes: a PC busy starting up is slow, not broken.
        attempts++;
        if (attempts === 70 && window.qt) showToast("Still connecting to the app…");
        setTimeout(init, attempts < 60 ? 50 : 1000);
      }
    };
    init();
    return () => { mounted = false; };
  }, []);
  useEffect(() => { if (bridge) installDiagnostics(bridge); }, [bridge]);

  return bridge;
}





function IconButton({ title, children, onClick, className = "", disabled = false, ...props }) {

  return <button type="button" className={"icon-button " + className} title={title} aria-label={title} onClick={onClick} disabled={disabled} {...props}>{children}</button>;

}



function useDismissiblePanel(open, setOpen, panelRef) {

  useEffect(() => {

    if (!open) return undefined;

    const onPointerDown = (event) => { if (!panelRef.current?.contains(event.target)) setOpen(false); };

    const onKeyDown = (event) => { if (event.key === "Escape") { setOpen(false); panelRef.current?.querySelector("[aria-haspopup]")?.focus(); } };

    document.addEventListener("pointerdown", onPointerDown);

    document.addEventListener("keydown", onKeyDown);

    return () => {

      document.removeEventListener("pointerdown", onPointerDown);

      document.removeEventListener("keydown", onKeyDown);

    };

  }, [open, setOpen, panelRef]);

}



function modelHealthSummary(modelHealth = {}) {

  if (modelHealth.modelSelectionState === "missing-model" || modelHealth.loadState === "missing-model") return { label: "Select a model", tone: "idle" };

  if (["error", "failed"].includes(modelHealth.loadState) || modelHealth.testState === "failed" || (modelHealth.lastError && !modelHealth.loaded && modelHealth.testState !== "passed")) return { label: "Needs attention", tone: "error" };

  if (["loading", "testing"].includes(modelHealth.loadState) || modelHealth.testState === "testing") return { label: "Loading model", tone: "loading" };

  if (modelHealth.loaded) return { label: "Model ready", tone: "ready" };

  if (modelHealth.runtimePresent === false) return { label: "Engine missing", tone: "error" };

  if (modelHealth.runtimePresent) return { label: "Not loaded yet", tone: "idle" };

  return { label: "Checking local model", tone: "idle" };

}



function modelDisplayName(modelHealth = {}) {

  if (modelHealth.modelSelectionState === "missing-model") return "Select a model";

  const value = String(modelHealth.modelName || "Local model");
  return typeof formatModelName === "function" ? formatModelName(value).name : value;

}



function formatBytes(bytes) {

  const value = Number(bytes);

  if (!Number.isFinite(value) || value <= 0) return "";

  return value >= 1024 ** 3 ? `${(value / 1024 ** 3).toFixed(1)} GB` : `${(value / 1024 ** 2).toFixed(0)} MB`;

}



function ModelSelector({ modelHealth, currentChat, bridge, busy = false, onRefresh, onOpenSettings, onOpenChat }) {

  const [open, setOpen] = useState(false);
  const modelPresence = usePresence(open);

  const [availableModels, setAvailableModels] = useState([]);

  const [chatModel, setChatModel] = useState("");

  const [switching, setSwitching] = useState(false);

  const [selectionError, setSelectionError] = useState("");
  const modelChatRef = useRef(currentChat);
  modelChatRef.current = currentChat;
  const modelRefreshEpoch = useRef(0);

  const panelRef = useRef(null);

  useDismissiblePanel(open, setOpen, panelRef);

  const health = modelHealthSummary(modelHealth);

  const loadedModelName = modelHealth.runtimeLoaded ? (modelHealth.runtimeModelName || "Loaded local model") : modelHealth.loaded ? modelDisplayName(modelHealth) : "Not loaded yet";

  const stateText = modelHealth.loadState ? String(modelHealth.loadState).replace(/[-_]+/g, " ") : health.label;

  const context = Number(modelHealth.effectiveContext || modelHealth.context);



  const fetchModels = async () => {
    const epoch = ++modelRefreshEpoch.current;
    const chat = currentChat;
    const applicable = () => epoch === modelRefreshEpoch.current && chat === modelChatRef.current;

    try {

      if (bridge?.listLocalModels) {

        const raw = await call(bridge, "listLocalModels");

        const res = parse(raw, {});

        if (!res.ok) throw new Error(res.error || "Local models could not be read.");
        if (applicable() && Array.isArray(res.models)) setAvailableModels(res.models);

      }

      if (currentChat && bridge?.getChatModel) {

        const cm = await call(bridge, "getChatModel", currentChat);

        if (applicable()) setChatModel(cm || "");

      } else if (applicable()) setChatModel("");

    } catch (error) { if (applicable()) setSelectionError(error?.message || "Local models could not be read."); }

  };

  useEffect(() => {
    setChatModel(""); setSelectionError(""); fetchModels();
    return () => { modelRefreshEpoch.current++; };
  }, [bridge, currentChat]);



  const handleSelectModel = async (modelId) => {

    if (busy || switching || !currentChat || !bridge?.setChatModel) return;

    setSwitching(true);
    setSelectionError("");
    const chat = currentChat;

    try {

      const result = parse(await call(bridge, "setChatModel", chat, modelId), {});
      if (!result?.ok) throw new Error(result?.error || "Conversation model was not changed.");

      if (modelChatRef.current === chat) setChatModel(modelId);

      onRefresh?.();

    } catch (error) { if (modelChatRef.current === chat) setSelectionError(error?.message || "Conversation model was not changed."); }
    finally {

      setSwitching(false);

    }

  };



  const handleNewChatWithModel = async (modelId) => {

    if (busy || switching || !bridge?.newChatWithModel) return;

    setSwitching(true); setSelectionError("");
    try {
      const id = await call(bridge, "newChatWithModel", modelId);
      if (!id) throw new Error("The conversation could not be created. Finish the current task and retry.");
      if (onOpenChat && await onOpenChat(id) === false) throw new Error("The new conversation could not be opened. Select it from history and retry.");
      setOpen(false); onRefresh?.();
    } catch (error) { setSelectionError(error?.message || "The conversation could not be created."); }
    finally { setSwitching(false); }

  };



  // Find active display title

  const activeModel = availableModels.find(m => m.id === chatModel || m.path === chatModel);

  const currentDisplay = activeModel?.name || (chatModel ? chatModel.split(/[\\/]/).pop() : modelDisplayName(modelHealth));



  return <div className="model-selector" ref={panelRef}>

    <button type="button" className="model-chip" title={`Active: ${currentDisplay} (Loaded: ${loadedModelName})`} aria-label={`Current model: ${currentDisplay}`} aria-haspopup="dialog" aria-expanded={open} onClick={() => { const next = !open; setOpen(next); if (next) { fetchModels(); onRefresh?.(); } }}>



      <span>{currentDisplay}</span>{(()=>{const q=formatModelName(activeModel?.path||chatModel||modelHealth.modelPath||modelHealth.modelName||"").quant;return q?<span className="model-quant" title={`Quantization ${q}`}>{q}</span>:null})()}<ChevronDown size={13} />

    </button>

    {modelPresence.mounted && <section className={"model-popover" + (modelPresence.closing ? " is-closing" : "")} role="dialog" aria-label="Current local model" {...modelPresence.props}>

      <div className="popover-heading">

        <div>

          <strong>{currentDisplay}</strong>

          <small>{chatModel ? "Chosen for this chat" : "Default for new chats"}</small>

        </div>

      </div>

      <div className="popover-details">

        <div><span>In memory now</span><strong>{loadedModelName}</strong></div>

        {stateText.toLowerCase() !== loadedModelName.toLowerCase() && <div><span>Status</span><strong>{stateText.charAt(0).toUpperCase() + stateText.slice(1)}</strong></div>}

        {context > 0 && <div><span>Conversation length limit</span><strong>{context.toLocaleString()} tokens</strong></div>}

      </div>



      {selectionError && <p className="settings-feedback is-error" role="alert">{selectionError}</p>}
      {availableModels.length > 0 && <div className="model-selector-list">

        <div className="model-selector-heading">{currentChat ? "Model for this chat" : "Model for the next chat"}</div>

        <button

          type="button"

          className={`model-option-btn ${!chatModel ? 'is-active' : ''}`}

          aria-pressed={!chatModel}

          onClick={() => currentChat ? handleSelectModel("") : handleNewChatWithModel("")}

          disabled={switching || busy}

        >

          <span className="model-option-text"><span className="truncate">Follow Settings</span><small>{modelHealth.modelName ? `Currently ${modelDisplayName(modelHealth)}` : "No default chosen yet"}</small></span>

          {!chatModel && <Check size={13} />}

        </button>

        {availableModels.map(m => {

          const isSelected = chatModel === m.id || chatModel === m.path;

          const isDefault = !!modelHealth.modelName && formatModelName(m.name || m.path || "").name === modelDisplayName(modelHealth);
          return <div key={m.id} className="model-option-row">

            <button

              type="button"

              className={`model-option-btn ${isSelected ? 'is-active' : ''}`}

              aria-pressed={isSelected}

              onClick={() => currentChat ? handleSelectModel(m.path || m.id) : handleNewChatWithModel(m.path || m.id)}

              disabled={switching || busy || !m.selectable || m.fileState !== "present"}
              title={m.selectionWarning}

            >

              <span className="model-option-text"><span className="truncate">{formatModelName(m.name || m.path || "").name || m.name}{isDefault && <span className="model-default-badge">Default</span>}</span>

              <small>{[m.architecture, m.quantizationLabel, Number(m.fileBytes) > 0 ? `${(Number(m.fileBytes) / 1024 ** 3).toFixed(1)} GB` : ""].filter(Boolean).join(" · ")}</small></span>{isSelected && <Check size={13} aria-hidden="true" />}

            </button>

            <button

              type="button"

              title="New chat with this model"
              disabled={switching || busy || !m.selectable || m.fileState !== "present"}

              aria-label={`New chat with ${formatModelName(m.name || m.path || "").name || m.name}`} className="icon-button model-option-new"

              onClick={() => handleNewChatWithModel(m.path || m.id)}

            >

              <Plus size={13} />

            </button>

          </div>;

        })}

      </div>}



      <div className="model-popover-actions">

        <button type="button" className="popover-action" onClick={() => { setOpen(false); onOpenSettings?.(); }}>Open model settings <ArrowUpRight size={14} /></button>

      </div>

    </section>}

  </div>;

}



function LocalStatus({ modelHealth, onRefresh, onOpenSettings }) {

  const [open, setOpen] = useState(false);

  const panelRef = useRef(null);

  useDismissiblePanel(open, setOpen, panelRef);

  const health = modelHealthSummary(modelHealth);

  const modelName = modelDisplayName(modelHealth);

  const context = Number(modelHealth.effectiveContext || modelHealth.context);

  const freeRam = formatBytes(modelHealth.freeRamBytes);

  const totalRam = formatBytes(modelHealth.totalRamBytes);

  const freeGpu = formatBytes(modelHealth.freeGpuBytes);

  return <div className="local-status" ref={panelRef}>

    <button type="button" className="local-card" aria-haspopup="dialog" aria-expanded={open} onClick={() => { const next = !open; setOpen(next); if (next) onRefresh?.(); }}>

      <span className={`online-dot state-${health.tone}`} />

      <span className="local-card-copy"><strong>{health.label}</strong><small>{modelName} · No cloud calls</small></span>

      <ChevronRight size={15} />

    </button>

    {open && <section className="local-popover" role="dialog" aria-label="Local model status">

      <div className="popover-heading"><div><strong>Local workspace</strong><small>Private · running on this device</small></div><span className={`health-badge state-${health.tone}`}>{health.label}</span></div>

      <div className="popover-details">

        {modelHealth.modelName && <div><span>Model</span><strong title={modelHealth.modelName}>{modelHealth.modelName}</strong></div>}

        {modelHealth.engineName && <div><span>Runtime</span><strong>{modelHealth.engineName}</strong></div>}

        {context > 0 && <div><span>Context</span><strong>{context.toLocaleString()} tokens</strong></div>}

        {(freeRam || totalRam) && <div><span>Available RAM</span><strong>{freeRam || "Unavailable"}{totalRam ? ` of ${totalRam}` : ""}</strong></div>}

        {freeGpu && <div><span>Available GPU</span><strong>{freeGpu}</strong></div>}

        {modelHealth.inferenceMode && <div><span>Inference mode</span><strong>{modelHealth.inferenceMode}</strong></div>}

        {modelHealth.lastError && <div className="popover-error"><span>Last error</span><strong>{modelHealth.lastError}</strong></div>}

      </div>

      <button type="button" className="popover-action" onClick={() => { setOpen(false); onOpenSettings?.(); }}>Open model status <ArrowUpRight size={14} /></button>

    </section>}

  </div>;

}



function FilePill({ file, onRemove }) {

  const ext = (file.name || "").split(".").pop()?.toLowerCase();

  const isImage = ["png", "jpg", "jpeg", "webp", "bmp"].includes(ext);

  const Icon = isImage ? FileImage : ["pdf", "doc", "docx", "pptx", "txt", "md", "rtf"].includes(ext) ? FileText : File;

  const pasted = file.kind === "Pasted text";
  const thumb = file.preview || (isImage && file.path ? fileUrl(file.path) : "");
  const detail = file.pending
    ? (Number.isFinite(file.progress) ? `Attaching… ${Math.round(file.progress * 100)}%` : "Attaching…")
    : [pasted ? "Pasted text" : (file.kind || ext?.toUpperCase() || "File"), formatFileSize(file.size), pasted && file.lines ? `${file.lines} lines` : ""].filter(Boolean).join(" · ");
  return <div className={`file-pill ${thumb ? "file-pill-image" : ""}${file.pending ? " is-pending" : ""}`} title={file.name}>

    {thumb ? <span className="file-thumbnail"><img src={thumb} alt="" /></span> : <span className="file-icon"><Icon size={16} /></span>}

    <span className="file-meta"><strong>{pasted ? "Pasted text" : file.name}</strong><small>{detail}</small></span>

    {file.pending && <span className="file-progress" aria-hidden="true"><span style={{ width: `${Math.round((Number.isFinite(file.progress) ? file.progress : .35) * 100)}%` }} /></span>}

    {onRemove && <IconButton title={file.pending ? "Cancel attachment" : "Remove attachment"} onClick={onRemove}><X size={15} /></IconButton>}

  </div>;

}



function MessageAttachment({ value, bridge }) {

  if (!value || value === "{}" || value === "[]" || (typeof value === "object" && Object.keys(value).length === 0)) return null;

  const file = typeof value === "string" ? { path: value, name: value.split(/[\\/]/).pop() } : value;

  if (!file || !file.name || !file.name.trim() || file.name === "{}" || file.name === "[]") return null;

  if (/\.(png|jpe?g|webp|bmp)$/i.test(file.path || file.name || "")) return <button type="button" className="message-image-attachment" onClick={() => bridge?.openImage?.(file.path)} title="Open attached image"><img loading="lazy" decoding="async" src={fileUrl(file.path)} alt={file.name || "Attached image"} /><span>{file.name}</span></button>;

  return <FilePill file={{ ...file, kind: file.kind || "Attached file" }} />;

}



function groupChatsByDate(chatList) {

  const pinned = [];

  const unpinned = [];

  for (const chat of chatList) {

    if (chat.pinned) pinned.push(chat);

    else unpinned.push(chat);

  }



  // If there are few unpinned chats, consolidate into a single clean 'Recent' section

  // to avoid noisy fragmentation where every chat gets its own heading.

  if (unpinned.length <= 6) {

    const sections = [];

    if (pinned.length) sections.push({ title: "Pinned", items: pinned });

    if (unpinned.length) sections.push({ title: "Recent", items: unpinned });

    return sections;

  }



  const groups = {

    today: [],

    yesterday: [],

    previous7Days: [],

    previous30Days: [],

    older: [],

  };



  const now = new Date();

  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();

  const startOfYesterday = startOfToday - 86400000;

  const startOf7Days = startOfToday - 6 * 86400000;

  const startOf30Days = startOfToday - 29 * 86400000;



  for (const chat of unpinned) {

    let t = chat.updated;

    if (typeof t === "number") {

      if (t < 10000000000) t = t * 1000;

    } else if (typeof t === "string") {

      const parsed = Date.parse(t);

      if (!isNaN(parsed)) t = parsed;

      else {

        const num = Number(t);

        t = !isNaN(num) ? (num < 10000000000 ? num * 1000 : num) : 0;

      }

    } else {

      t = 0;

    }



    if (t >= startOfToday) {

      groups.today.push(chat);

    } else if (t >= startOfYesterday) {

      groups.yesterday.push(chat);

    } else if (t >= startOf7Days) {

      groups.previous7Days.push(chat);

    } else if (t >= startOf30Days) {

      groups.previous30Days.push(chat);

    } else {

      groups.older.push(chat);

    }

  }



  const sections = [];

  if (pinned.length) sections.push({ title: "Pinned", items: pinned });

  if (groups.today.length) sections.push({ title: "Today", items: groups.today });

  if (groups.yesterday.length) sections.push({ title: "Yesterday", items: groups.yesterday });

  if (groups.previous7Days.length) sections.push({ title: "Previous 7 days", items: groups.previous7Days });

  if (groups.previous30Days.length) sections.push({ title: "Previous 30 days", items: groups.previous30Days });

  if (groups.older.length) sections.push({ title: "Older", items: groups.older });



  return sections;

}



function imagePreviewStyle(dimensions = "") {

  const match=String(dimensions).match(/(\d+)\s*[×x]\s*(\d+)/);

  const ratio=match && Number(match[2])>0 ? Number(match[1])/Number(match[2]) : 16/9;

  return {"--image-ratio":ratio, aspectRatio:String(ratio)};

}



function LuminousDotField({ paused = false }) {

  const canvasRef = useRef(null);



  useEffect(() => {

    const canvas = canvasRef.current;

    if (!canvas) return;

    const ctx = canvas.getContext("2d", { alpha: false });

    if (!ctx) return;



    let animId = null;

    let startTime = performance.now();

    const prefersReducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;



    const render = (now) => {

      if (paused) return;

      const t = prefersReducedMotion ? 0 : (now - startTime) * 0.001;



      const rect = canvas.getBoundingClientRect();

      const dpr = Math.min(window.devicePixelRatio || 1, 2);

      const w = Math.max(10, Math.floor(rect.width * dpr));

      const h = Math.max(10, Math.floor(rect.height * dpr));



      if (canvas.width !== w || canvas.height !== h) {

        canvas.width = w;

        canvas.height = h;

      }



      // Obsidian background

      ctx.fillStyle = "#07090D";

      ctx.fillRect(0, 0, w, h);



      // Grid dimensions

      const spacing = 12 * dpr;

      const dotRadius = 1.35 * dpr;

      const cols = Math.ceil(w / spacing) + 1;

      const rows = Math.ceil(h / spacing) + 1;

      const startX = (w - (cols - 1) * spacing) / 2;

      const startY = (h - (rows - 1) * spacing) / 2;

      const cx = w * 0.5;

      const cy = h * 0.5;

      const maxDist = Math.hypot(cx, cy) || 1;



      for (let r = 0; r < rows; r++) {

        const y = startY + r * spacing;

        for (let c = 0; c < cols; c++) {

          const x = startX + c * spacing;



          // Diagonal wave 1 (30 deg)

          const p1 = (x * 0.866 + y * 0.5) / (85 * dpr) - t * 2.2;

          const w1 = Math.sin(p1) * 0.5 + 0.5;



          // Diagonal counter-wave 2 (-40 deg)

          const p2 = (x * 0.766 - y * 0.642) / (120 * dpr) + t * 1.5;

          const w2 = Math.cos(p2) * 0.5 + 0.5;



          // Radial expansion wave from center

          const dist = Math.hypot(x - cx, y - cy);

          const p3 = dist / (95 * dpr) - t * 2.6;

          const w3 = Math.cos(p3) * 0.5 + 0.5;



          // Center vignette

          const vignette = 1 - Math.min(1, Math.pow(dist / maxDist, 1.8) * 0.6);



          // Monochrome brightness: soft grey to brilliant white

          const lum = Math.min(0.98, Math.max(0.08, (0.10 + w1 * 0.40 + w2 * 0.30 + w3 * 0.20) * vignette));

          const grey = Math.round(lum * 255);



          ctx.fillStyle = `rgb(${grey}, ${grey}, ${grey})`;

          ctx.beginPath();

          ctx.arc(x, y, dotRadius, 0, Math.PI * 2);

          ctx.fill();

        }

      }



      if (!prefersReducedMotion && !paused) {

        animId = requestAnimationFrame(render);

      }

    };



    animId = requestAnimationFrame(render);



    return () => {

      if (animId) cancelAnimationFrame(animId);

    };

  }, [paused]);



  return <canvas ref={canvasRef} className="luminous-canvas" aria-hidden="true" />;

}



function ImageGenerationProgress({ status = "", prompt = "", userPrompt = "", dimensions, progress, bridge, elapsedSeconds = 0 }) {

  const surface = useRef(null);

  const [visible, setVisible] = useState(true);



  useEffect(() => {

    let inView = true;

    const update = () => setVisible(inView && !document.hidden);

    const observer = new IntersectionObserver((entries) => {

      inView = entries[0]?.isIntersecting;

      update();

    });

    if (surface.current) observer.observe(surface.current);

    document.addEventListener("visibilitychange", update);

    return () => {

      observer.disconnect();

      document.removeEventListener("visibilitychange", update);

    };

  }, []);



  const states = {

    QUEUED: "Waiting to begin",

    PREPARING: "Preparing your image",

    LOADING_MODEL: "Loading local image engine",

    SAMPLING: "Creating the composition",

    DECODING: "Revealing the details",

    UPSCALING: "Refining the resolution",

    SAVING: "Saving your image",

    COMPLETED: "Your image is ready",

    FAILED: "Generation failed",

    CANCELLED: "Stopped"

  };



  const state = progress?.state || "PREPARING";

  const percent = ["SAMPLING", "UPSCALING"].includes(state) && Number.isFinite(progress?.percent) ? Math.min(99, progress.percent) : null;

  const stepInfo = Number.isFinite(progress?.completedSteps) && progress?.totalSteps ? `Step ${progress.completedSteps} / ${progress.totalSteps}` : null;



  return (

    <div className="image-gen-card" ref={surface} style={imagePreviewStyle(dimensions)} role="status" data-image-state={state} data-motion={visible ? "running" : "paused"}>

      <div className="generation-surface">

        <LuminousDotField paused={!visible} />

        <div className="generation-topline">

          <span>{states[state] || "Preparing your image"}</span>

          <IconButton title="Stop image generation" onClick={() => bridge?.stop?.()}>

            <Square size={13} fill="currentColor" />

          </IconButton>

        </div>

        <div className="generation-bottomline">

          <time>{formatDuration(elapsedSeconds)}</time>

          {stepInfo ? (

            <span className="stage-percentage">{stepInfo}</span>

          ) : percent != null ? (

            <span className="stage-percentage">{percent}% <small>{state === "SAMPLING" ? "sampling" : "upscaling"}</small></span>

          ) : (

            <span className="generation-indeterminate" aria-label="Progress is indeterminate">

              Working <ActivityIndicator />

            </span>

          )}

        </div>

        {percent != null && (

          <div className="image-gen-progress-track">

            <div role="progressbar" aria-label="Current image stage progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow={percent} className="image-gen-progress-fill" style={{ width: `${percent}%` }} />

          </div>

        )}

      </div>

      <details className="generation-details">

        <summary>Generation details</summary>

        <p>{status}</p>

        {dimensions && <p>Output: {dimensions}</p>}

        {prompt && <p>{prompt}</p>}

        {userPrompt && userPrompt !== prompt && <p>Request: {userPrompt}</p>}

      </details>

    </div>

  );

}



function ImageLightbox({ imagePath, dimensions, title = "", prompt = "", onClose, onSave, onCopy, onReveal, onPrompt }) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const fileName = imageDisplayName(imagePath);
  const human = title || humanImageTitle(prompt) || fileName;
  const ask = (text) => { onPrompt?.(text, imagePath); onClose(); };

  const [zoom, setZoom] = useState(1);

  const [copied, setCopied] = useState(false);

  const [copyError, setCopyError] = useState("");

  const copyTimer = useRef(0);

  useEffect(() => () => window.clearTimeout(copyTimer.current), []);



  useEffect(() => {

    const handleKeyDown = (e) => {

      if (e.key === "Escape") onClose();

      if (e.key === "+" || e.key === "=") setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)));

      if (e.key === "-") setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)));

      if (e.key === "0") setZoom(1);

    };

    window.addEventListener("keydown", handleKeyDown);

    return () => window.removeEventListener("keydown", handleKeyDown);

  }, [onClose]);



  const handleCopy = async () => {

    setCopied(false); setCopyError("");

    try {

      if (!onCopy) throw new Error("Image clipboard access is unavailable.");

      const result = parse(await onCopy(imagePath), {});

      if (!result?.ok) throw new Error(result?.error || "The image could not be copied.");

      setCopied(true);

      window.clearTimeout(copyTimer.current);

      copyTimer.current = window.setTimeout(() => setCopied(false), 1500);

    } catch (error) { setCopyError(error.message || "The image could not be copied."); }

  };



  return (

    <Dialog.Root open onOpenChange={onDismiss(() => onClose())}><Dialog.Portal>

      <Dialog.Backdrop className="lightbox-backdrop" />

      <Dialog.Popup className="lightbox-dialog">

        <Dialog.Title className="sr-only">Full-resolution image preview</Dialog.Title>

        <Dialog.Description className="sr-only">Inspect the saved image. Use zoom controls, scroll to pan, or press Escape to close.</Dialog.Description>

        {detailsOpen && <dl className="lightbox-details" aria-label="Image details">
          <div><dt>File</dt><dd><code>{fileName}</code></dd></div>
          {dimensions && <div><dt>Size</dt><dd>{dimensions}</dd></div>}
          {prompt && <div><dt>Request</dt><dd>{prompt}</dd></div>}
        </dl>}
        <div className="lightbox-topbar">

          <div className="lightbox-info">

            <span className="lightbox-filename" title={human}>{[human, dimensions].filter(Boolean).join(" · ")}</span>

          </div>

          <div className="lightbox-controls">

            <button type="button" className="lightbox-btn" title="Zoom in (+)" onClick={() => setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)))}>

              <ZoomIn size={15} />

            </button>

            <span className="lightbox-zoom-indicator">{Math.round(zoom * 100)}%</span>

            <button type="button" className="lightbox-btn" title="Zoom out (-)" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))}>

              <ZoomOut size={15} />

            </button>

            <button type="button" className="lightbox-btn" title="Reset zoom (0)" onClick={() => setZoom(1)}>

              1:1

            </button>

            <div className="lightbox-divider" />

            <button type="button" className="lightbox-btn" title="Copy image bitmap" onClick={handleCopy}>

              {copied ? <Check size={15} className="text-success" /> : <Copy size={15} />}

              <span>{copied ? "Copied" : "Copy"}</span>

            </button>

            {onPrompt && <button type="button" className="lightbox-btn" title="Edit this image" onClick={() => ask("Edit this image: ")}><Pencil size={15} /><span>Edit</span></button>}
            {onPrompt && <button type="button" className="lightbox-btn" title="Create variations" onClick={() => ask(`Create a variation of this image with varied composition and lighting: ${prompt || ""}`)}><SlidersHorizontal size={15} /><span>Variations</span></button>}
            {onPrompt && <button type="button" className="lightbox-btn" title="Upscale to 4K" onClick={() => ask("Upscale this image to 4K")}><Maximize2 size={15} /><span>Upscale</span></button>}
            <button type="button" className="lightbox-btn" title="Image details" aria-expanded={detailsOpen} onClick={() => setDetailsOpen(v => !v)}><Info size={15} /><span>Details</span></button>
            <button type="button" className="lightbox-btn" title="Save copy to disk" onClick={() => onSave?.(imagePath)}>

              <Download size={15} />

              <span>Save as…</span>

            </button>

            <button type="button" className="lightbox-btn" title="Show in Windows Explorer" onClick={() => onReveal?.(imagePath)}>

              <FolderOpen size={15} />

              <span>Folder</span>

            </button>

            <button type="button" className="lightbox-btn lightbox-close" title="Close (Esc)" onClick={onClose}>

              <X size={16} />

            </button>

          </div>

        </div>

        {copyError && <p className="image-result-error" role="alert">{copyError}</p>}

        <div className="lightbox-viewport">

          <img

            src={fileUrl(imagePath)}

            alt={imageDisplayName(imagePath, title)}

            style={{ transform: `scale(${zoom})`, transition: "transform 0.15s ease-out" }}

            className="lightbox-image"

          />

        </div>

      </Dialog.Popup>

    </Dialog.Portal></Dialog.Root>

  );

}



function imageSizeFromPixels(width, height) {

  if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height) || width <= 0 || height <= 0) return null;

  return { width, height, label: `${width} × ${height}`, is4K: Math.max(width, height) >= 3840 && Math.min(width, height) >= 2160 };

}

function isInspectableModelSetting(name, value) {

  return ["gpt_oss_gguf", "vision_model", "vision_projector", "flux_model", "flux_encoder", "flux_vae"].includes(name) && /\.gguf$/i.test(String(value || "").trim());

}



// One page failing must never blank the whole window: show a calm recovery card instead.
class ViewBoundary extends React.Component {
  constructor(props) { super(props); this.state = { failed: false, details: "" }; }
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error, info) {
    // POLISH P0: never fail silently; the stack goes to the app log and can be copied from the recovery card.
    const details = `${error?.name || "Error"}: ${error?.message || error}\n${error?.stack || ""}\nComponent stack:${info?.componentStack || ""}`.slice(0, 8000);
    this.setState({ details });
    console.error("View failed to render", error, info?.componentStack);
    try { window.offlineBridge?.logFrontendError?.(details, () => {}); } catch { /* logging must not throw */ }
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return <section className="view-recovery" role="alert">
      <AlertCircle size={22} aria-hidden="true"/>
      <h2>This page couldn’t open</h2>
      <p>Your chats and files are safe. Try again, or go back to your conversation.</p>
      <div className="view-recovery-actions">
        <button type="button" className="primary-button" onClick={() => this.setState({ failed: false })}>Try again</button>
        <button type="button" className="text-action" onClick={() => { this.setState({ failed: false }); this.props.onHome?.(); }}>Back to chat</button>
        {this.state.details && <button type="button" className="text-action" onClick={() => { navigator.clipboard?.writeText(this.state.details).then(() => showToast("Error details copied"), () => showToast("The clipboard is unavailable.")); }}>Copy details</button>}
      </div>
      {this.state.details && <p className="view-recovery-note">The details were saved to the app log.</p>}
    </section>;
  }
}

const BRIEF_ASPECTS = ["1:1", "4:3", "3:4", "16:9", "9:16", "21:9"];
const BRIEF_TIERS = [["fast", "Fast · 1K"], ["quality", "Quality · 2K"], ["ultra", "Ultra · 4K"]];
/** B3: how the request was read (shape, size, style), each changeable, then one click to make it again that way. */
function BriefChips({ brief, onRegenerate, disabled }) {
  const [aspect, setAspect] = useState(brief.aspect || "16:9");
  const [tier, setTier] = useState(brief.tier || "fast");
  const changed = aspect !== brief.aspect || tier !== brief.tier;
  const other = (brief.chips || []).filter(c => c.key !== "aspect" && c.key !== "tier");
  return <div className="brief-chips" aria-label="How the request was read">
    <ThemedSelect className="brief-chip" label="Shape" name="brief-aspect" value={aspect} onChange={setAspect} options={BRIEF_ASPECTS.map(a => [a, a])} />
    <ThemedSelect className="brief-chip" label="Size" name="brief-tier" value={tier} onChange={setTier} options={BRIEF_TIERS} />
    {other.map(c => <span key={c.key} className="brief-chip is-static">{c.label}</span>)}
    <button type="button" className="brief-regenerate" disabled={disabled} onClick={() => onRegenerate(aspect, tier)}><RotateCcw size={13} aria-hidden="true" />{changed ? "Regenerate with these settings" : "Regenerate"}</button>
  </div>;
}

function ImageResultCard({ message, bridge, onOpenLightbox, canRegenerate, onPrefillPrompt }) {

  const imageArrival=useRef(performance.now()),imagePaintReported=useRef(false);

  const paths = message.images?.length ? message.images : [message.attachment || message.path || ""].filter(Boolean);

  const [copiedPath, setCopiedPath] = useState(null);

  const [promptOpen, setPromptOpen] = useState(false);

  const [promptCopied, setPromptCopied] = useState(false);

  const [imageSizes, setImageSizes] = useState({});

  const [actionError, setActionError] = useState("");

  const feedbackTimers = useRef({});

  useEffect(() => () => Object.values(feedbackTimers.current).forEach(window.clearTimeout), []);



  if (!paths.length) return null;



  const promptText = message.prompt || "";



  const handleCopyImage = async (path, e) => {

    e?.stopPropagation();

    if (!path) return;

    setCopiedPath(null); setActionError("");

    try {

      const raw = await call(bridge, "copyImage", path);

      const res = parse(raw, {});

      if (res?.ok) {

        setActionError("");

        setCopiedPath(path);

        window.clearTimeout(feedbackTimers.current.copy);

        feedbackTimers.current.copy = window.setTimeout(() => setCopiedPath(null), 1500);

      } else setActionError(res?.error || "The image could not be copied. Try Save as instead.");

    } catch { setActionError("The image could not be copied. Try Save as instead."); }

  };



  const handleReveal = (path, e) => {

    e?.stopPropagation();

    bridge?.revealFile?.(path);

  };



  const handleSave = (path, e) => {

    e?.stopPropagation();

    bridge?.saveImage?.(path);

  };



  const handleCopyPrompt = async (e) => {

    e?.stopPropagation();

    if (!promptText) return;

    setPromptCopied(false); setActionError("");

    try {

      if (!await copyLocalText(bridge, promptText)) { setActionError("The prompt could not be copied. Please retry."); return; }

      setActionError("");

      setPromptCopied(true);

      window.clearTimeout(feedbackTimers.current.prompt);

      feedbackTimers.current.prompt = window.setTimeout(() => setPromptCopied(false), 1500);

    } catch {}

  };



  const verifiedSize = imageSizes[paths[0]];

  const dims = verifiedSize?.label || "";



  const engineLabel = message.metrics?.model || (message.imageAction === "resize_image" ? "Local image resize" : message.imageAction === "enhance_image" ? "Local image enhancement" : "Local image");

  const imageFormat = /\.(jpe?g)$/i.test(paths[0]) ? "JPEG" : /\.webp$/i.test(paths[0]) ? "WebP" : "PNG";



  return (

    <div className="image-result-card" style={imagePreviewStyle(dims || message.dimensions)}>

      <div className="image-result-gallery">

        {paths.map((path) => (

          <div className="image-result-frame" key={path}>

            <div className="image-preview-wrapper" style={imagePreviewStyle(imageSizes[path]?.label || message.dimensions)} onClick={() => onOpenLightbox?.(path, String(imageSizes[path]?.label || message.dimensions || "").replace(/\s*x\s*/, " × "), message.userPrompt || message.prompt || "")}>

              <div className="image-dot-field image-result-reveal" aria-hidden="true"><span/><i/></div>

              <img

                loading="lazy"

                decoding="async"

                src={fileUrl(path)}

                alt={path.split(/[\\/]/).pop() || "Generated result"}

                onLoad={(e)=>{const size=imageSizeFromPixels(e.currentTarget.naturalWidth,e.currentTarget.naturalHeight);if(size)setImageSizes(old=>({...old,[path]:size}));e.currentTarget.classList.add("image-loaded");e.currentTarget.parentElement.classList.add("image-revealed");if(!imagePaintReported.current){imagePaintReported.current=true;requestAnimationFrame(()=>requestAnimationFrame(()=>bridge?.recordRendering?.(JSON.stringify({requestId:message.requestId||message.id,imageRenderDelayMs:performance.now()-imageArrival.current}))));}}}

                onError={e=>{e.currentTarget.parentElement.classList.add("image-revealed");setActionError("The saved image could not be read. Use Show in folder to find it.");}}

                className="image-preview"

              />

              <div className="image-hover-overlay image-card-actions" onClick={(e) => e.stopPropagation()}>
                <button type="button" className="overlay-btn" onClick={() => onOpenLightbox?.(path, String(imageSizes[path]?.label || message.dimensions || "").replace(/\s*x\s*/, " × "), message.userPrompt || message.prompt || "")}><Maximize2 size={14} aria-hidden="true" />Open</button>
                <button type="button" className="overlay-btn" onClick={() => onPrefillPrompt?.("Edit this image: ", path)}><Pencil size={14} aria-hidden="true" />Edit</button>
                <button type="button" className="overlay-btn" onClick={() => onPrefillPrompt?.(`Create a variation of this image with varied composition and lighting: ${message.userPrompt || message.prompt || ""}`, path)}><SlidersHorizontal size={14} aria-hidden="true" />Variations</button>
                <button type="button" className="overlay-btn" onClick={() => onPrefillPrompt?.("Upscale this image to 4K", path)}><Maximize2 size={14} aria-hidden="true" />Upscale</button>
                <button type="button" className="overlay-btn" onClick={(e) => handleSave(path, e)}><Download size={14} aria-hidden="true" />Download</button>
                <ActionMenu.Root>
                  <ActionMenu.Trigger className="overlay-btn icon-only" aria-label="More image actions" title="More"><MoreHorizontal size={15} aria-hidden="true" /></ActionMenu.Trigger>
                  <ActionMenu.Portal><ActionMenu.Positioner side="bottom" align="end" sideOffset={6} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup" aria-label="More image actions">
                    <ActionMenu.Item onClick={(e) => handleCopyImage(path, e)}>{copiedPath === path ? <Check size={15} /> : <Copy size={15} />}{copiedPath === path ? "Copied" : "Copy image"}</ActionMenu.Item>
                    <ActionMenu.Item onClick={(e) => handleReveal(path, e)}><FolderOpen size={15} />Show in folder</ActionMenu.Item>
                    {canRegenerate && <ActionMenu.Item onClick={() => bridge?.retryLastMessage?.()}><RotateCcw size={15} />Regenerate</ActionMenu.Item>}
                    {promptText && <ActionMenu.Item onClick={() => setPromptOpen(o => !o)}><Info size={15} />{promptOpen ? "Hide prompt & details" : "Prompt & details"}</ActionMenu.Item>}
                  </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
                </ActionMenu.Root>
              </div>

            </div>



            <p className="image-result-meta">{imageMetaLine({dims: imageSizes[path]?.label || message.dimensions, tier: message.imageBrief?.tier || message.metrics?.image_brief?.tier || message.metrics?.quality_tier, seconds: path === paths[0] ? Number(message.duration) : 0})}</p>

          </div>

        ))}

      </div>



      {actionError && <p className="image-result-error" role="alert">{actionError}</p>}

      {message.notice && <div className="image-result-notice"><Info size={14} /><span>{message.notice}</span></div>}



      {promptText && (

        <div className="image-prompt-accordion">

          {promptOpen && (

            <div className="prompt-accordion-body">{dims && <p className="image-original-request-text">{dims} · {imageFormat}{message.metrics?.upscaled ? " · Upscaled" : ""}</p>}
              {message.userPrompt && <p className="image-original-request-text"><span>Original request</span>{message.userPrompt}</p>}
              {message.imageBrief?.chips?.length > 0 && <BriefChips brief={message.imageBrief} disabled={!canRegenerate}
                onRegenerate={(aspect, tier) => onPrefillPrompt?.(message.userPrompt || "", null, { autoSend: true, brief: { aspect, aspect_changed: true, tier, tier_changed: true } })} />}

              <p className="prompt-text">{promptText}</p>

              <button type="button" className="prompt-copy-btn" onClick={handleCopyPrompt} title="Copy prompt">

                {promptCopied ? <Check size={13} /> : <Copy size={13} />}

                <span>{promptCopied ? "Copied" : "Copy prompt"}</span>

              </button>

            </div>

          )}

        </div>

      )}

    </div>

  );

}



function ImageDetailsViewer({ image, onClose, bridge, onSelectChat, onPrefillPrompt, onOpenLightbox, onDeleted, onVariationStarted }) {

  const [copiedImage, setCopiedImage] = useState(false);

  const [copiedPrompt, setCopiedPrompt] = useState(false);

  const [deleting, setDeleting] = useState(false);



  useEffect(() => {

    const handleKeyDown = (e) => {

      if (e.key === "Escape") onClose();

    };

    window.addEventListener("keydown", handleKeyDown);

    return () => window.removeEventListener("keydown", handleKeyDown);

  }, [onClose]);



  if (!image) return null;



  const imagePath = image.path || image.image_path || "";

  const filename = imagePath.split(/[\\/]/).pop() || "image.png";

  const userPromptText = image.userPrompt || image.user_prompt || "";

  const plannedPromptText = image.prompt || image.planned_prompt || "";

  const dims = image.finalDimensions || image.dimensions || "";

  const nativeDims = image.nativeDimensions || image.native_dimensions || "";

  const isUpscaled = !!(image.upscaled || (nativeDims && dims && nativeDims !== dims));

  const honestDims = isUpscaled && nativeDims ? `${dims} (Native ${nativeDims} · ${image.generationSettings?.upscalingMethod || "Upscaler unavailable"})` : dims;

  const dateStr = image.created ? new Date(image.created * 1000).toLocaleString() : "";

  const fileSizeStr = image.fileSize ? `${(image.fileSize / (1024 * 1024)).toFixed(2)} MB` : "";



  const handleCopyImage = async () => {

    if (!imagePath) return;

    try {

      const raw = await call(bridge, "copyImage", imagePath);

      const res = parse(raw, {});

      if (res?.ok) {

        setCopiedImage(true);

        window.setTimeout(() => setCopiedImage(false), 1500);

      }

    } catch {}

  };



  const handleCopyPrompt = async () => {

    const text = plannedPromptText || userPromptText;

    if (!text) return;

    try {

      if (await copyLocalText(bridge, text)) {

        setCopiedPrompt(true);

        window.setTimeout(() => setCopiedPrompt(false), 1500);

      }

    } catch {}

  };



  const handleSave = () => {

    if (imagePath) bridge?.saveImage?.(imagePath);

  };



  const handleReveal = () => {

    if (imagePath) bridge?.revealFile?.(imagePath);

  };



  const handleVariation = () => {

    const p = userPromptText || plannedPromptText;

    onPrefillPrompt?.(`Create a variation of this image with varied composition and lighting: ${p}`, imagePath);

    onClose();

  };



  const handleOpenChat = () => {

    const cid = image.chatId || image.chat_id;

    if (cid) {

      onSelectChat?.(cid);

      onClose();

    }

  };



  const handleDelete = async (deleteFile = false) => {

    const promptMsg = deleteFile

      ? "Move this image file to Windows Recycle Bin? Shared files are protected."

      : "Move this image to Library Trash? Original files and version metadata will remain recoverable.";

    if (!(await confirmDialog(promptMsg, { title: deleteFile ? "Move to Recycle Bin?" : "Move to Trash?", confirmLabel: deleteFile ? "Move to Recycle Bin" : "Move to Trash", danger: true }))) return;

    setDeleting(true);

    try {

      const result=parse(await call(bridge, "deleteLibraryImage", image.id, deleteFile),{});

      if(!result.ok) throw new Error(result.error||"The Library item could not be removed; its record was retained.");

      onDeleted?.(image.id);

      onClose();

    } catch (e) {

      showToast(e.message || "The image could not be moved.");

    } finally {

      setDeleting(false);

    }

  };



  return (

    <div className="image-details-modal" onClick={onClose} role="dialog" aria-label="Image details">

      <div className="image-details-main" onClick={(e) => e.stopPropagation()}>

        <div className="image-details-topbar">

          <span style={{ fontSize: 13, fontWeight: 600, color: "rgb(var(--foreground))" }}>{filename}</span>

          <button type="button" className="details-btn" onClick={onClose} title="Close (Esc)"><X size={16} /></button>

        </div>

        <div className="image-details-viewport" onClick={() => onOpenLightbox?.(imagePath, dims)} style={{ cursor: "zoom-in" }}>

          <img src={fileUrl(imagePath)} alt={filename} />

        </div>

      </div>

      <div className="image-details-sidebar" onClick={(e) => e.stopPropagation()}>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>

          <h3>Image specifications</h3>

          <button type="button" className="details-btn" style={{ padding: "4px 8px" }} onClick={onClose}><X size={15} /></button>

        </div>



        {userPromptText && (

          <div>

            <div className="details-section-title">Your request</div>

            <div className="details-text-box">{userPromptText}</div>

          </div>

        )}



        {plannedPromptText && (

          <div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>

              <div className="details-section-title" style={{ margin: 0 }}>Prompt style</div>

              <button type="button" className="details-btn" style={{ padding: "2px 8px", fontSize: 11 }} onClick={handleCopyPrompt}>

                {copiedPrompt ? <Check size={12} className="text-success" /> : <Copy size={12} />}

                <span>{copiedPrompt ? "Copied" : "Copy"}</span>

              </button>

            </div>

            <div className="details-text-box">{plannedPromptText}</div>

          </div>

        )}



        <div>

          <div className="details-section-title">How it was made</div>

          <div className="details-meta-grid">

            <div className="details-meta-item"><span>Prompt mode</span><strong>{{original:"Original prompt",smart_enhance:"Smart enhance",creative_direction:"Creative direction",creative:"Creative direction",creative_director:"Creative direction"}[image.promptMode] || "Not recorded"}</strong></div>

            <div className="details-meta-item"><span>Quality preset</span><strong>{{fast:"Fast",balanced:"Balanced",quality:"Quality"}[image.qualityPreset] || "Not recorded"}</strong></div>

            {Number.isFinite(image.generationDurationSeconds) && <div className="details-meta-item"><span>Generation duration</span><strong>{formatDuration(image.generationDurationSeconds)}</strong></div>}

            <div className="details-meta-item">

              <span>Resolution</span>

              <strong>{honestDims || "Standard"}</strong>

            </div>

            <div className="details-meta-item">

              <span>Model engine</span>

              <strong>{image.model || "Unavailable"}</strong>

            </div>

            {isUpscaled && (

              <div className="details-meta-item">

                <span>Upscaler</span>

                <strong>{image.generationSettings?.upscalingMethod || "Unavailable"}</strong>

              </div>

            )}

            {image.seed != null && image.seed !== "" && image.seed !== -1 && (

              <div className="details-meta-item">

                <span>Seed</span>

                <strong>{image.seed}</strong>

              </div>

            )}

            {image.steps && (

              <div className="details-meta-item">

                <span>Steps</span>

                <strong>{image.steps}</strong>

              </div>

            )}

            {fileSizeStr && (

              <div className="details-meta-item">

                <span>File size</span>

                <strong>{fileSizeStr}</strong>

              </div>

            )}

            {dateStr && (

              <div className="details-meta-item" style={{ gridColumn: "span 2" }}>

                <span>Created</span>

                <strong>{dateStr}</strong>

              </div>

            )}

          </div>

        </div>



        <LocalImageTools key={(image.id||image.path)+':'+(image.maskPath||'')} bridge={bridge} image={image} onUpdated={()=>bridge?.refreshLibrary?.(false)} onVariationStarted={()=>{onClose();onVariationStarted?.();}}/>

        <div className="details-action-buttons">

          <button type="button" className="details-btn primary" onClick={handleCopyImage}>

            {copiedImage ? <Check size={14} /> : <Copy size={14} />}

            <span>{copiedImage ? "Copied" : "Copy image"}</span>

          </button>

          <button type="button" className="details-btn" onClick={handleSave}>

            <Download size={14} />

            <span>Save as…</span>

          </button>

          <button type="button" className="details-btn" onClick={handleReveal}>

            <FolderOpen size={14} />

            <span>Show in Windows Folder</span>

          </button>

          <button type="button" className="details-btn" onClick={handleVariation}>

            <SlidersHorizontal size={14} />

            <span>Create variation</span>

          </button>

          {(image.chatId || image.chat_id) && (

            <button type="button" className="details-btn" onClick={handleOpenChat}>

              <MessageSquare size={14} />

              <span>Open in Chat Conversation</span>

            </button>

          )}

          <button type="button" className="details-btn danger" onClick={() => handleDelete(false)} disabled={deleting}>

            <Trash2 size={14} />

            <span>Move to Trash</span>

          </button>

        </div>

      </div>

    </div>

  );

}



function LibraryImageMenu({menu,onClose,onAction}) {

  const ref=useRef(null);

  useEffect(()=>{

    ref.current?.querySelector('button')?.focus();

    const dismiss=event=>{if(!ref.current?.contains(event.target))onClose();};

    window.addEventListener('pointerdown',dismiss);window.addEventListener('resize',onClose);

    return()=>{window.removeEventListener('pointerdown',dismiss);window.removeEventListener('resize',onClose);menu.trigger?.focus();};

  },[]);

  const actions=menu.image.hidden?['Open','Show details','Compare versions','Download','Rename','Restore','Delete permanently']:['Open','Edit','Rename','Download','Show details','Compare versions','Delete'];

  return <div ref={ref} role="menu" aria-label="Image actions" className="library-context-menu" style={{left:Math.max(8,Math.min(menu.x,window.innerWidth-230)),top:Math.max(8,Math.min(menu.y,window.innerHeight-330))}} onClick={e=>e.stopPropagation()} onKeyDown={event=>{

    const items=[...ref.current.querySelectorAll('button:not(:disabled)')],index=items.indexOf(document.activeElement);

    if(event.key==='Escape'||event.key==='Tab'){event.preventDefault();onClose();}

    if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)){event.preventDefault();items[event.key==='Home'?0:event.key==='End'?items.length-1:(index+(event.key==='ArrowDown'?1:-1)+items.length)%items.length]?.focus();}

  }}>{actions.map(action=><button key={action} role="menuitem" disabled={menu.busy||(menu.image.fileExists===false&&['Open','Edit','Download'].includes(action))} onClick={()=>{onClose();onAction(action,menu.image);}}>{action}</button>)}</div>;

}



function ImageLibrary({ images = [], loading = false, onRefresh, bridge, onSelectChat, onPrefillPrompt, onOpenLightbox, onVariationStarted, requestedImage, onRequestedConsumed, onNewImage, onEditPhoto }) {

  const [searchQuery, setSearchQuery] = useState(()=>libraryViewState.searchQuery);

  const [kindFilter,setKindFilter]=useState(()=>libraryViewState.kindFilter);

  const [menu,setMenu]=useState(null);

  const [comparison,setComparison]=useState(null);

  const [sortBy, setSortBy] = useState(()=>libraryViewState.sortBy);

  const [selectedImage, setSelectedImage] = useState(null);

  useEffect(()=>{if(requestedImage){setSelectedImage(requestedImage);onRequestedConsumed?.();}},[requestedImage]);

  const [localImages, setLocalImages] = useState(images);

  const [selectionMode,setSelectionMode]=useState(false);

  const [selectedIds,setSelectedIds]=useState([]);

  const [bulkJob,setBulkJob]=useState("");

  const [bulkMessage,setBulkMessage]=useState("");

  const [visibility,setVisibility]=useState(()=>libraryViewState.visibility);

  const [viewLoading,setViewLoading]=useState(false);

  const [recovery,setRecovery]=useState({operations:[],pendingCount:0});

  const [showRecovery,setShowRecovery]=useState(false);
  const gridScroll=useRef(null);
  const lastFilters=useRef([searchQuery,sortBy,kindFilter,visibility].join('\0'));
  useEffect(()=>{const next=[searchQuery,sortBy,kindFilter,visibility].join('\0');if(lastFilters.current!==next){lastFilters.current=next;libraryViewState.scrollTop=0;if(gridScroll.current)gridScroll.current.scrollTop=0;}},[searchQuery,sortBy,kindFilter,visibility]);
  useEffect(()=>{Object.assign(libraryViewState,{searchQuery,sortBy,kindFilter,visibility});},[searchQuery,sortBy,kindFilter,visibility]);
  useLayoutEffect(()=>{if(gridScroll.current)gridScroll.current.scrollTop=libraryViewState.scrollTop;},[localImages]);

  const viewRequest=useRef(0);
  // Real app 13zj: depending on `images` reloaded the whole 427 KB view again whenever the app-wide list arrived.
  const imagesRef=useRef(images);imagesRef.current=images;

  const loadCurrentView=useCallback(async()=>{

    const ticket=++viewRequest.current;

    if(!bridge?.getLibraryView){setLocalImages(imagesRef.current);return;}

    setViewLoading(true);

    try{

      const result=parse(await call(bridge,'getLibraryView',visibility),{});

      if(ticket!==viewRequest.current)return;

      if(!result.ok)throw new Error(result.error||'Library view could not load.');

      setLocalImages(result.images||[]);setRecovery(result.recovery||{operations:[],pendingCount:0});

      setSelectedIds(ids=>ids.filter(id=>(result.images||[]).some(image=>image.id===id)));

    }catch(error){if(ticket===viewRequest.current)setBulkMessage(error.message);}

    finally{if(ticket===viewRequest.current)setViewLoading(false);}

  },[bridge,visibility]);



  useEffect(() => {

    loadCurrentView();

    return()=>{viewRequest.current++;};

  }, [loadCurrentView]);
  // E5: the library refreshes itself when the window regains focus (no Refresh button), at most every 5 s.
  useEffect(() => {
    let last = 0;
    const onFocus = () => { if (Date.now() - last < 5000 || document.hidden) return; last = Date.now(); loadCurrentView(); };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => { window.removeEventListener('focus', onFocus); document.removeEventListener('visibilitychange', onFocus); };
  }, [loadCurrentView]);



  const filteredImages = useMemo(() => {

    let result = [...localImages];

    const q = searchQuery.trim().toLowerCase();

    if (q) {

      result = result.filter((img) =>

        (img.userPrompt || img.user_prompt || "").toLowerCase().includes(q) ||

        (img.prompt || img.planned_prompt || "").toLowerCase().includes(q) ||

        (img.path || img.image_path || "").toLowerCase().includes(q) ||

        [img.displayName,img.model,img.finalDimensions,img.seed,img.operation,JSON.stringify(img.generationSettings||{})].join(" ").toLowerCase().includes(q)

      );

    }



    if(kindFilter!=="all") result=result.filter(img=>kindFilter==="edited"?!!img.parentId||!!img.operation&&!/generate/i.test(img.operation):!img.parentId&&(!img.operation||/generate/i.test(img.operation)));

    if(sortBy==="name") result.sort((a,b)=>(a.displayName||a.path?.split(/[\\/]/).pop()||"").localeCompare(b.displayName||b.path?.split(/[\\/]/).pop()||""));

    else if(sortBy==="size") result.sort((a,b)=>(b.fileSize||0)-(a.fileSize||0));

    else if (sortBy === "newest") {

      result.sort((a, b) => (b.created || 0) - (a.created || 0));

    } else if (sortBy === "oldest") {

      result.sort((a, b) => (a.created || 0) - (b.created || 0));

    } else if (sortBy === "resolution") {

      const getPixels = (s) => {

        const m = String(s || "").match(/(\d+)\s*[×x]\s*(\d+)/);

        return m ? Number(m[1]) * Number(m[2]) : 0;

      };

      result.sort((a, b) => getPixels(b.finalDimensions || b.dimensions) - getPixels(a.finalDimensions || a.dimensions));

    }

    return kindFilter==="all"?groupVersionFamilies(result):result;

  }, [localImages, searchQuery, sortBy,kindFilter]);
  const virtualGrid=useVirtualGrid(filteredImages.length,gridScroll);




  const handleDeleted = (id) => {

    setLocalImages((prev) => prev.filter((img) => img.id !== id));

  };

  const toggleSelection=id=>setSelectedIds(ids=>ids.includes(id)?ids.filter(i=>i!==id):ids.length<500?[...ids,id]:ids);

  const manageSelected=async(action,ids=selectedIds)=>{

    if(!ids.length||bulkJob)return;

    if(action==='hide'&&!(await confirmDialog(`Move ${ids.length} selected image${ids.length===1?'':'s'} to Library Trash? Files, conversations and version metadata remain recoverable.`,{title:'Move to Trash?',confirmLabel:'Move to Trash',danger:true})))return;

    setBulkMessage("");setBulkJob("starting");

    try {

      const {value}=await workspaceCall(bridge,'libraryManage',{ids,action},setBulkJob);

      const completed=new Set(value.completedIds||[]);

      setLocalImages(items=>items.filter(item=>!completed.has(item.id)));

      setSelectedIds(ids=>ids.filter(id=>!completed.has(id)));

      const errors=(value.results||[]).filter(result=>result.status!=='completed');

      // A purged entry whose file a conversation still shows leaves Trash; the file stays for that conversation.
      const inUse=action==='purge'?(value.results||[]).filter(result=>result.status==='completed'&&result.fileKept&&!/missing/i.test(result.fileKept)).length:0;
      const summary=action==='purge'?`${value.completed} deleted for good${inUse?` · ${inUse} file${inUse===1?'':'s'} kept because a chat still shows ${inUse===1?'it':'them'}`:''}`:`${value.completed}/${value.expected} completed`;
      setBulkMessage(`${summary}${value.cancelled?' · Cancelled before remaining items':''}${errors.length?' · '+errors[0].error:''}.`);

      await loadCurrentView();onRefresh?.();

    } catch(error){setBulkMessage(error.message);}

    finally{setBulkJob("");}

  };

  const exportImages=async(ids=selectedIds)=>{

    if(!ids.length||bulkJob)return;

    const path=await call(bridge,'pickLibraryExportFile');if(!path)return;

    setBulkJob('starting');

    try{const {value}=await workspaceCall(bridge,'libraryExport',{ids,path},setBulkJob);setBulkMessage(`${value.count} images exported with original metadata to ${value.path}`);}

    catch(error){setBulkMessage(error.message);}finally{setBulkJob('');}

  };

  const imageAction=async(action,image)=>{

    if(action==='Delete'||action==='Restore'||action==='Delete permanently'){await manageSelected(action==='Delete'?'hide':action==='Restore'?'restore':'purge',[image.id]);return;}

    if(action==='Open'){bridge?.openFile?.(image.path);return;}

    if(action==='Download'){bridge?.saveImage?.(image.path);return;}

    if(action==='Rename'){

      const name=await promptDialog('The original filename and references are preserved.',image.displayName||image.path.split(/[\\/]/).pop(),{title:'Rename image'});

      if(name==null)return;setBulkJob('starting');

      try{await workspaceCall(bridge,'libraryRename',{id:image.id,name},setBulkJob);setBulkMessage('Image renamed. Original file unchanged.');await loadCurrentView();onRefresh?.();}

      catch(error){setBulkMessage(error.message);}finally{setBulkJob('');}return;

    }

    if(action==='Compare versions'){

      const result=parse(await call(bridge,'getLibraryVersions',image.id),{});

      if(!result.ok){setBulkMessage(result.error||'Versions unavailable.');return;}

      const family=result.images||[],parent=family.find(i=>i.id===image.parentId),child=family.find(i=>i.parentId===image.id);

      setComparison({images:family,before:parent?.id||image.id,after:parent?image.id:child?.id||image.id});return;

    }

    setSelectedImage(image);

    if(action==='Edit')requestAnimationFrame(()=>setTimeout(()=>document.querySelector('.local-image-tools')?.scrollIntoView({block:'center',behavior:'smooth'}),60));

  };

  const openMenu=(event,image)=>{event.preventDefault();event.stopPropagation();const rect=event.currentTarget.getBoundingClientRect();setMenu({image,x:event.type==='contextmenu'?event.clientX:rect.right-210,y:event.type==='contextmenu'?event.clientY:rect.bottom,trigger:event.currentTarget,busy:!!bulkJob});};

  const reviewOperation=async(operation,decision)=>{

    const question=decision==='leave'?'Close this review with outcome UNKNOWN while leaving every file and Library reference unchanged? The original journal evidence will be retained.':decision==='keep'

      ? 'Have you reviewed the current file? Its bytes will be checked against the original fingerprint when one was recorded. Older operations have no original fingerprint: accepting that file is your decision, not proof that recycling succeeded.'

      : 'Hide this Library reference and close this review with the recycle outcome UNKNOWN? No file will be moved, deleted or restored.';

    if(bulkJob||!(await confirmDialog(question,{title:'Close this review?',confirmLabel:decision==='keep'?'Keep file':decision==='leave'?'Leave unchanged':'Hide reference'})))return;

    setBulkJob('starting');setBulkMessage('');

    try{

      const {value}=await workspaceCall(bridge,'libraryReview',{id:operation.id,decision,confirmed:true},setBulkJob);

      setBulkMessage(decision==='leave'?'Review closed with outcome unknown. Files and Library references are unchanged.':decision==='hide'?'Reference hidden. Recycle outcome remains unknown; no files changed.':`Reference restored. ${value.identity}. No filesystem operation performed.`);

      await loadCurrentView();onRefresh?.();

    }catch(error){setBulkMessage(error.message);}

    finally{setBulkJob('');}

  };



  return (

    <div className="library-view">

      <div className="library-workbench"><aside className="library-header">

        <div className="library-title-area">

          <h1 className="library-title sr-only">Images</h1>

          <span className="library-count-badge">

            {localImages.length} {visibility!=='active'?'in Trash':localImages.length === 1 ? "image" : "images"}

          </span>

        </div>



        <div className="library-controls">

          <SelectField aria-label="Library visibility" className="library-sort-select" value={visibility} disabled={!!bulkJob} onChange={event=>{setVisibility(event.target.value);setSelectedIds([]);setSelectionMode(false);setSelectedImage(null);setBulkMessage('');}}><option value="active">In library</option><option value="hidden">Trash</option></SelectField>

          {visibility==='hidden'&&localImages.length>0&&<button type="button" className="details-btn library-empty-trash" disabled={!!bulkJob} onClick={()=>manageSelected('purge',localImages.slice(0,500).map(image=>image.id))}>Empty Trash</button>}
          <WorkspaceMenu label="Image management" items={[
            {id:"image-recovery",label:`Recovery (${recovery.pendingCount||0})`,run:()=>setShowRecovery(v=>!v)},
            {id:"image-select",label:selectionMode?"Done selecting":"Select images",disabled:!!bulkJob,run:()=>{setSelectionMode(v=>!v);setSelectedIds([]);setBulkMessage("")}}
          ]}/>

          <div className="library-search-wrap">

            <Search size={14} />

            <input

              type="text"

              className="library-search-input"

              placeholder="Search images…" aria-label="Search prompts, file names and details" title="Searches prompts, file names and details"

              value={searchQuery}

              onChange={(e) => setSearchQuery(e.target.value)}

            />

          </div>



          <SelectField value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="library-sort-select">

            <option value="newest">Newest first</option>

            <option value="oldest">Oldest first</option>

            <option value="resolution">Highest resolution</option><option value="name">Name</option><option value="size">Largest file</option>

          </SelectField>



          <SelectField aria-label="Image type" className="library-sort-select" value={kindFilter} onChange={e=>setKindFilter(e.target.value)}><option value="all">All types</option><option value="generated">Generated</option><option value="edited">Edited</option></SelectField>

          {(loading||viewLoading)&&<LoaderCircle size={14} className="spin library-autorefresh" aria-label="Updating the library"/>}
          <MenuButton primary className="library-new" label="New" icon={<Plus size={15} aria-hidden="true"/>} items={[
            {id:"new-image",label:"Create an image",Icon:ImagePlus,run:()=>onNewImage?.()},
            {id:"edit-photo",label:"Edit a photo",Icon:Upload,run:()=>onEditPhoto?.("")}
          ]}/>

        </div>

      </aside><section className="library-results">      {selectionMode&&<div className="library-bulk-toolbar" aria-label="Selected Library images">

        <strong aria-live="polite">{selectedIds.length} selected</strong>

        <button className="details-btn" disabled={!!bulkJob||!filteredImages.length} onClick={()=>setSelectedIds(filteredImages.slice(0,500).map(image=>image.id))}>Select visible ({Math.min(500,filteredImages.length)})</button>

        <button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>setSelectedIds([])}>Clear selection</button>

        {visibility==='hidden'?<button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>manageSelected('restore')}>Restore selected</button>:<button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>manageSelected('hide')}>Move to Trash</button>}

        {visibility==='hidden'&&<button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>manageSelected('purge')}>Permanently delete…</button>}

        <button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>exportImages()}>Export selected ZIP…</button>

        {bulkJob&&<button className="details-btn" onClick={()=>bridge?.cancelWorkspace?.(bulkJob)}>Cancel remaining</button>}

        <small>Shared chat files and unselected versions are protected. Removing references keeps files on disk.</small>

      </div>}

      {bulkMessage&&<p className="library-bulk-message" role="status">{bulkMessage}</p>}

      {visibility==='hidden'&&<p className="library-bulk-message">Images in Trash can be restored. Empty Trash or Permanently delete removes them for good; a file that a chat still shows stays for that chat.</p>}

      {showRecovery&&<section className="library-recovery" aria-label="Library recovery operations">

        <h2>Interrupted operations</h2><p>File absence alone does not prove recycling succeeded. Recovery choices below change Library metadata only. Journal evidence is retained.</p>

        <button className="details-btn" onClick={async()=>{const result=parse(await call(bridge,'openRecycleBin'),{});if(!result.ok)setBulkMessage(result.error||'Open Windows Recycle Bin manually.');}}>Open Windows Recycle Bin</button>

        {!recovery.operations?.length&&<p>No interrupted operations are recorded.</p>}

        {recovery.truncated&&<p>Showing the first 100 operations. Resolve pending reviews and refresh to see more.</p>}

        {(recovery.operations||[]).map(operation=>{

          const pending=operation.state==='needs_review';

          return <article className="library-recovery-item" key={operation.id}>

            <strong>{operation.title}</strong><p>{operation.state} · {operation.action} · Outcome: {operation.outcome}</p>

            <p className="library-recovery-path">{operation.path}</p><p>{operation.fileExists?'A file is present; presence does not establish original identity.':'Original path is missing; recycle success is not inferred.'}</p>

            {operation.error&&<p>{operation.error}</p>}{operation.identityError&&<p role="alert">{operation.identityError}</p>}

            {pending&&<><p>{operation.hasOriginalIdentity?'Original-byte fingerprint available for verification.':'Older operation: original identity was not recorded; manually verify any restored file.'}</p>

              <button className="details-btn" disabled={!!bulkJob||!operation.fileExists||!operation.ownerMatches||!!operation.identityError} onClick={()=>reviewOperation(operation,'keep')}>Keep reviewed file & show reference</button>

              <button className="details-btn" disabled={!!bulkJob||!operation.ownerMatches} onClick={()=>reviewOperation(operation,'hide')}>Hide reference · leave outcome unknown</button>

              <button className="details-btn" disabled={!!bulkJob} onClick={()=>reviewOperation(operation,'leave')}>Close review · keep references unchanged</button>

              {operation.fileExists&&<button className="details-btn" onClick={()=>bridge?.revealFile?.(operation.path)}>Inspect current file</button>}

              {!operation.ownerMatches&&<p role="alert">Library ownership changed. Preserve this journal record for investigation; no recovery action will be applied to a different image.</p>}

            </>}

          </article>;

        })}

      </section>}



      <div className="library-range-summary sr-only" role="status">{filteredImages.length.toLocaleString()} images shown</div>
      <div className="library-grid-scroll" ref={gridScroll} onScroll={event=>{libraryViewState.scrollTop=event.currentTarget.scrollTop;}} tabIndex={0} aria-label="Image gallery" onKeyDown={event=>{if(event.target!==event.currentTarget)return;if(event.key==='Home'){event.preventDefault();event.currentTarget.scrollTop=0;}if(event.key==='End'){event.preventDefault();event.currentTarget.scrollTop=event.currentTarget.scrollHeight;}}}>

        {filteredImages.length === 0 && (loading || viewLoading) && !searchQuery ? (
          <div className="library-skeleton" aria-busy="true" aria-label="Loading images">{Array.from({length:12},(_,i)=><span key={i} className="skeleton-tile"/>)}</div>
        ) : filteredImages.length === 0 ? (
          <div className="library-empty">

            <FileImage size={42} style={{ opacity: 0.4 }} />

            <p>{searchQuery ? "No images match your search query." : visibility==='hidden'?'Trash is empty.':'Images you create appear here.'}</p>{!searchQuery && visibility!=='hidden' && onPrefillPrompt && <button type="button" className="empty-cta" onClick={()=>onPrefillPrompt("")}>Create an image</button>}

          </div>

        ) : (

          <div className="library-grid virtual-grid" style={{height:virtualGrid.height}} role="list" aria-label="Library images">

            {filteredImages.slice(virtualGrid.start,virtualGrid.end).map((img,visibleIndex) => {
 const gridIndex=virtualGrid.start+visibleIndex;

              const imagePath = img.path || img.image_path || "";

              const thumbSrc = fileUrl(img.thumbnailUnavailable?'':(img.thumbnail || img.thumbnail_path || imagePath));

              const promptDisplay = img.displayName || img.userPrompt || img.user_prompt || img.prompt || img.planned_prompt || imagePath.split(/[\\/]/).pop();

              const dims = img.finalDimensions || img.dimensions || "";

              const nativeDims = img.nativeDimensions || img.native_dimensions || "";

              const isUpscaled = img.upscaled || (nativeDims && dims && nativeDims !== dims);



              return (

                <div

                  key={img.id || imagePath}

                  style={{left:`calc(${gridIndex%virtualGrid.columns} * (100% + 16px) / ${virtualGrid.columns})`,top:Math.floor(gridIndex/virtualGrid.columns)*virtualGrid.rowHeight,width:`calc((100% - ${(virtualGrid.columns-1)*16}px) / ${virtualGrid.columns})`}} className="library-card" data-alias-count={img.aliasCount||1} data-version-count={img.versionCount||1} role="listitem" aria-setsize={filteredImages.length} aria-posinset={gridIndex+1} tabIndex={0} aria-label={promptDisplay} onContextMenu={event=>openMenu(event,img)} onKeyDown={event=>{if(event.target!==event.currentTarget)return;if(event.key==='Enter'||event.key===' '){event.preventDefault();selectionMode?toggleSelection(img.id):setSelectedImage(img);}if(event.key==='ContextMenu'||event.key==='F10'&&event.shiftKey)openMenu(event,img);}}

                  onClick={() => selectionMode&&!bulkJob?toggleSelection(img.id):!selectionMode&&setSelectedImage(img)}

                >

                  {img.versionCount>1&&<span className="library-version-count">{img.versionCount} versions</span>}
                  <div className="library-thumb-wrap">

                    <button type="button" className="library-menu-trigger" title="Image actions" aria-label={`Actions for ${promptDisplay}`} aria-haspopup="menu" disabled={!!bulkJob} onClick={event=>openMenu(event,img)}><MoreHorizontal size={18}/></button>

                    {selectionMode&&<label className="library-selection" onClick={event=>event.stopPropagation()}><input type="checkbox" aria-label={`Select ${promptDisplay}`} checked={selectedIds.includes(img.id)} disabled={!!bulkJob} onChange={()=>toggleSelection(img.id)}/></label>}

                    {!thumbSrc?<FileImage size={42} aria-label={img.fileExists===false?"Original file missing":"Thumbnail unavailable; open full resolution"}/>:<img

                      src={thumbSrc}

                      alt={promptDisplay}

                      loading="lazy"
                      decoding="async"

                      className="library-thumb"

                    />}

                    <div className="library-thumb-overlay">

                      <button

                        type="button"

                        className="library-overlay-action"

                        title="View details & metadata"

                        onClick={(e) => {

                          e.stopPropagation();

                          setSelectedImage(img);

                        }}

                      >

                        <Eye size={16} />

                      </button>

                      <button

                        type="button"

                        className="library-overlay-action"

                        title="Inspect full resolution"

                        onClick={(e) => {

                          e.stopPropagation();

                          onOpenLightbox?.(imagePath, dims);

                        }}

                      >

                        <Maximize2 size={16} />

                      </button>

                    </div>

                  </div>



                  <div className="library-card-info">

                    <p className="library-card-prompt" title={promptDisplay}>
                      {libraryTitle(img)}
                    </p>
                    <div className="library-card-meta">
                      {img.hidden&&<span>{img.fileExists===false?'File missing':'In trash'}</span>}
                      <span>{libraryMetaLine({...img, upscaled: isUpscaled})}</span>
                    </div>

                  </div>

                </div>

              );

            })}

          </div>

        )}

      </div>



      </section></div>
      {menu&&<LibraryImageMenu menu={menu} onClose={()=>setMenu(null)} onAction={imageAction}/>}

      {comparison&&<Dialog.Root open onOpenChange={onDismiss(()=>setComparison(null))}><Dialog.Portal><Dialog.Backdrop className="library-compare-backdrop"/><Dialog.Popup className="library-compare-dialog"><Dialog.Title>Compare image versions</Dialog.Title><Dialog.Description>Original and edited files are shown independently. Missing files remain identified.</Dialog.Description><div className="image-compare">{['before','after'].map(side=>{const image=comparison.images.find(i=>i.id===comparison[side]);return <figure key={side}><label>{side==='before'?'Before':'After'}<SelectField aria-label={`${side} version`} value={comparison[side]} onChange={e=>setComparison(old=>({...old,[side]:e.target.value}))}>{comparison.images.map(i=><option key={i.id} value={i.id}>{i.displayName||i.path.split(/[\\/]/).pop()} {i.hidden?'(Trash)':''}</option>)}</SelectField></label>{image?.fileExists===false?<p>Original file missing</p>:<img src={fileUrl(image?.path)} alt={`${side} version`}/>}<figcaption>{image?.operation||'Original'} · {image?.finalDimensions}</figcaption></figure>;})}</div><Dialog.Close className="details-btn">Close comparison</Dialog.Close></Dialog.Popup></Dialog.Portal></Dialog.Root>}

      {selectedImage && (

        <ImageDetailsViewer

          image={selectedImage}

          onClose={() => setSelectedImage(null)}

          bridge={bridge}

          onSelectChat={onSelectChat}

          onPrefillPrompt={onPrefillPrompt}

          onOpenLightbox={onOpenLightbox}

          onDeleted={handleDeleted}

          onVariationStarted={onVariationStarted}

        />

      )}

    </div>

  );

}






function markdownAstText(node) {

  if (typeof node?.value === "string") return node.value;

  return Array.isArray(node?.children) ? node.children.map(markdownAstText).join("") : "";

}



function reactText(children) {

  if (typeof children === "string" || typeof children === "number") return String(children);

  if (Array.isArray(children)) return children.map(reactText).join("");

  if (React.isValidElement(children)) return reactText(children.props.children);

  return "";

}



function unwrapOuterPromptEnvelope(text) {

  if (!text || typeof text !== "string") return text;

  const trimmed = text.trim();

  const fenceMatch = trimmed.match(/^(`{3,}|~{3,})([a-zA-Z0-9_-]*)\s*\n([\s\S]*?)\n\1$/);

  if (fenceMatch) {

    const lang = (fenceMatch[2] || "").toLowerCase();

    const body = fenceMatch[3];

    const hasInnerFences = /(`{3,}|~{3,})/.test(body);

    const hasNumberedTasks = /(?:^|\n)\s*(?:Task|Question|Part)?\s*\d+[.)]/i.test(body);

    const isDocLang = !lang || ["markdown", "md", "text", "txt"].includes(lang);

    if (hasInnerFences || hasNumberedTasks || isDocLang) {

      return body.trim();

    }

  }

  return text;

}



function renderInlineFormatting(text) {

  if (!text || typeof text !== "string") return text;

  const parts = [];

  const inlineRegex = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;

  let lastIndex = 0;

  let match;

  let key = 0;



  while ((match = inlineRegex.exec(text)) !== null) {

    if (match.index > lastIndex) {

      parts.push(text.substring(lastIndex, match.index));

    }

    const token = match[0];

    if (token.startsWith("`") && token.endsWith("`")) {

      parts.push(<code key={key++} className="user-inline-code">{token.slice(1, -1)}</code>);

    } else if (token.startsWith("**") && token.endsWith("**")) {

      parts.push(<strong key={key++}>{token.slice(2, -2)}</strong>);

    } else if (token.startsWith("*") && token.endsWith("*")) {

      parts.push(<em key={key++}>{token.slice(1, -1)}</em>);

    }

    lastIndex = match.index + token.length;

  }

  if (lastIndex < text.length) {

    parts.push(text.substring(lastIndex));

  }

  return parts.length > 0 ? parts : text;

}



function parseUserMessageSegments(rawContent) {

  if (!rawContent || typeof rawContent !== "string") return [];

  const text = unwrapOuterPromptEnvelope(rawContent);

  const lines = text.split("\n");

  const segments = [];

  let currentText = [];

  let inFence = false;

  let fenceMarker = "";

  let fenceLang = "";

  let fenceCode = [];



  for (let i = 0; i < lines.length; i++) {

    const line = lines[i];

    const fenceStartMatch = !inFence && line.match(/^[ \t]*(`{3,}|~{3,})([a-zA-Z0-9_-]*)\s*$/);

    if (fenceStartMatch) {

      inFence = true;

      fenceMarker = fenceStartMatch[1];

      fenceLang = fenceStartMatch[2];

      fenceCode = [];

      if (currentText.length > 0) {

        segments.push({ type: "text", content: currentText.join("\n") });

        currentText = [];

      }

      continue;

    }



    if (inFence) {

      const fenceEndMatch = line.match(/^[ \t]*(`{3,}|~{3,})\s*$/);

      if (fenceEndMatch && fenceEndMatch[1][0] === fenceMarker[0] && fenceEndMatch[1].length >= fenceMarker.length) {

        inFence = false;

        segments.push({

          type: "code",

          language: fenceLang,

          content: fenceCode.join("\n")

        });

        fenceMarker = "";

        fenceLang = "";

        fenceCode = [];

        continue;

      }

      fenceCode.push(line);

      continue;

    }



    currentText.push(line);

  }



  if (inFence) {

    segments.push({

      type: "code",

      language: fenceLang,

      content: fenceCode.join("\n")

    });

  } else if (currentText.length > 0) {

    segments.push({ type: "text", content: currentText.join("\n") });

  }



  return segments;

}



function UserMessageRenderer({ content, bridge }) {

  const segments = useMemo(() => parseUserMessageSegments(content), [content]);



  return (

    <div className="user-message-body">

      {segments.map((seg, idx) => {

        if (seg.type === "code") {

          return (

            <CodeBlock key={idx} bridge={bridge}>

              <code className={seg.language ? `language-${seg.language}` : ""}>{seg.content}</code>

            </CodeBlock>

          );

        }

        return (

          <div key={idx} className="user-text-segment">

            {renderInlineFormatting(seg.content)}

          </div>

        );

      })}

    </div>

  );

}



// KaTeX ships with the app (src/vendor/katex, MIT) and loads on first use, so math renders offline.
let katexModule = null;
const loadKatex = () => katexModule || (katexModule = Promise.all([import("./vendor/katex/katex.mjs"), import("./vendor/katex/katex.min.css")]).then(([m]) => m.default || m));
function MathView({ tex, display = false }) {
  const [html, setHtml] = useState("");
  useEffect(() => {
    let alive = true;
    loadKatex().then(katex => { if (alive) setHtml(katex.renderToString(String(tex), { displayMode: display, throwOnError: false, strict: "ignore", trust: false, output: "htmlAndMathml" })); }).catch(() => { if (alive) setHtml(""); });
    return () => { alive = false; };
  }, [tex, display]);
  const Tag = display ? "div" : "span";
  if (!html) return <Tag className={display ? "math-display math-pending" : "math-inline math-pending"}>{readableMath(display ? `$$${tex}$$` : `\\(${tex}\\)`).replace(/\*\*/g, "").trim()}</Tag>;
  return <Tag className={display ? "math-display" : "math-inline"} dangerouslySetInnerHTML={{ __html: html }} />;
}

// Save text through the app (a Save dialog) or, in a plain browser, as a download.
async function saveText(bridge, name, text) {
  if (bridge?.saveTextFile) { const r = parse(await call(bridge, "saveTextFile", name, text), {}); if (r.ok) showToast("Saved " + String(r.path || name).split(/[\\/]/).pop()); else if (!r.cancelled) showToast(r.error || "The file could not be saved."); return; }
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const a = document.createElement("a"); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Rows of cell text from a rendered Markdown table (hast), header first.
function hastTableRows(node) {
  const rows = [];
  const walk = (n) => { if (n?.tagName === "tr") rows.push((n.children || []).filter(c => c.tagName === "th" || c.tagName === "td").map(c => markdownAstText(c).trim())); else (n?.children || []).forEach(walk); };
  walk(node);
  return rows;
}

function TableBlock({ node, bridge, ...props }) {
  const [copied, setCopied] = useState("");
  const rows = () => hastTableRows(node);
  const copyAs = async (kind) => {
    const text = kind === "csv" ? tableToCsv(rows()) : tableToMarkdown(rows());
    if (await copyLocalText(bridge, text)) { setCopied(kind); window.setTimeout(() => setCopied(""), 1400); }
    else showToast("The clipboard is unavailable.");
  };
  return <div className="table-block">
    <div className="table-toolbar" role="toolbar" aria-label="Table actions">
      <button type="button" onClick={() => copyAs("md")} title="Copy as Markdown">{copied === "md" ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}<span>{copied === "md" ? "Copied" : "Markdown"}</span></button>
      <button type="button" onClick={() => copyAs("csv")} title="Copy as CSV">{copied === "csv" ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}<span>{copied === "csv" ? "Copied" : "CSV"}</span></button>
      <button type="button" onClick={() => saveText(bridge, "table.csv", tableToCsv(rows()))} title="Download CSV" aria-label="Download CSV"><Download size={13} aria-hidden="true" /></button>
    </div>
    <div className="table-scroll" tabIndex={0} aria-label="Scrollable table"><table {...props} /></div>
  </div>;
}

// Length of the Markdown still being streamed (0 once the answer is complete).
const StreamingTailContext = React.createContext(0);

function CodeBlock({ node, children, bridge, ...props }) {

  const streamingTail = React.useContext(StreamingTailContext);

  const [copied, setCopied] = useState(false);

  const codePreference=React.useContext(PresentationContext).ui_code_wrap;
  const [wrapped, setWrapped] = useState(!!codePreference);
  useEffect(()=>setWrapped(!!codePreference),[codePreference]);

  const [copyError, setCopyError] = useState(false);

  const [checkingCode, setCheckingCode] = useState(false);

  const [codeCheck,setCodeCheck]=useState(null);

  // Use the Markdown AST's text nodes, not React element stringification.

  // Highlight.js wraps tokens in nested spans; coercing those elements loses

  // indentation and can put UI labels into the clipboard. The toolbar remains

  // a sibling of <pre>, so it is never part of the code or message content.

  const source = markdownAstText(node) || reactText(children);

  const copy = async () => {

    setCopyError(false);

    try {

      if (await copyLocalText(bridge, source)) {

        setCopied(true);

        window.setTimeout(() => setCopied(false), 1400);

      } else setCopyError(true);

    } catch { setCopyError(true); }

  };



  let lang = "";

  if (React.isValidElement(children) && children.props?.className) {

    const m = String(children.props.className).match(/language-([a-zA-Z0-9_-]+)/);

    if (m) lang = m[1];

  } else if (props.className) {

    const m = String(props.className).match(/language-([a-zA-Z0-9_-]+)/);

    if (m) lang = m[1];

  } else if (node?.children?.[0]?.properties?.className) {

    const classes = node.children[0].properties.className;

    const classStr = Array.isArray(classes) ? classes.join(" ") : String(classes);

    const m = classStr.match(/language-([a-zA-Z0-9_-]+)/);

    if (m) lang = m[1];

  }



  // A block is complete once streaming has moved past it; only complete blocks are highlighted (once, cached).
  const complete = !streamingTail || (node?.position?.end?.offset ?? 0) < streamingTail - 4;
  const highlightable = complete && !!shikiLanguage(lang);
  const [tokens, setTokens] = useState(() => (highlightable ? cachedTokens(lang, source.replace(/\n$/, "")) : null));
  useEffect(() => {
    if (!highlightable) { setTokens(null); return undefined; }
    let alive = true;
    const code = source.replace(/\n$/, "");
    const hit = cachedTokens(lang, code);
    if (hit) { setTokens(hit); return undefined; }
    highlightTokens(lang, code).then((t) => { if (alive) setTokens(t); }).catch(() => { if (alive) setTokens(null); });
    return () => { alive = false; };
  }, [highlightable, lang, source]);

  if (lang.toLowerCase() === "math") return <MathView tex={source.replace(/\n$/, "")} display />;
  // A diagram still being written shows a placeholder; finished ones are drawn offline (diagram.js).
  if (lang.toLowerCase() === "mermaid") return <DiagramBlock source={source.replace(/\n$/, "")} streaming={!!streamingTail && (node?.position?.end?.offset ?? 0) >= streamingTail - 4} onCopy={(text) => copyLocalText(bridge, text)} onSave={(name, text) => saveText(bridge, name, text)} />;
  const langLabel = lang ? lang.toUpperCase() : "CODE";
  const lineCount = source.replace(/\n$/, "").split("\n").length;
  const numbered = lineCount > 15 && !wrapped;
  props.tabIndex = 0;

  props["aria-label"] = `${langLabel} code${wrapped ? ", wrapped lines" : ", scroll horizontally for long lines"}`;



  return (

    <div className={`code-block ${wrapped ? "code-wrapped" : ""} ${numbered ? "code-numbered" : ""}`}>

      <div className="code-block-header">

        <span className="code-lang-tag">{langLabel}</span>

        <div className="code-toolbar-actions">
        {source.trim() && <button type="button" className="code-copy-btn" onClick={() => openArtifact({ lang, source })} aria-label={canPreview(lang, source) ? "Preview code" : "Open code in side pane"} title={canPreview(lang, source) ? "Preview beside the chat (sandboxed)" : "Open in side pane"}>{canPreview(lang, source) ? <Eye size={14} aria-hidden="true"/> : <ExternalLink size={14} aria-hidden="true"/>}</button>}

        <button type="button" className="code-copy-btn" aria-pressed={wrapped} onClick={() => setWrapped(value => !value)} aria-label="Wrap long lines" title={wrapped ? "Unwrap lines" : "Wrap long lines"}><WrapText size={14} aria-hidden="true"/></button>

        {['python','py'].includes(lang.toLowerCase()) && <button type="button" className="code-copy-btn" disabled={checkingCode} onClick={async()=>{setCheckingCode(true);try{const r=await workspaceCall(bridge,'codeCheck',{code:source});setCodeCheck(r.value)}catch(e){setCodeCheck({error:e.message})}finally{setCheckingCode(false)}}} aria-label="Check syntax" title={checkingCode ? "Checking…" : "Check syntax (does not run the code)"}>{checkingCode ? <LoaderCircle size={14} className="spin" aria-hidden="true"/> : <ShieldCheck size={14} aria-hidden="true"/>}</button>}

        <button

          type="button"

          className="code-copy-btn"

          onClick={copy}

          aria-label={copied ? "Code copied" : "Copy code"}

          title={copied ? "Code copied" : "Copy code"}

        >

          {copied ? <Check size={13} className="text-success copy-morph" aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}

          <span>{copied ? "Copied" : "Copy"}</span>

        </button>

        {source.trim() && <button type="button" className="code-copy-btn" onClick={() => saveText(bridge, codeFileName(lang), source)} aria-label="Download code" title={"Download " + codeFileName(lang)}><Download size={14} aria-hidden="true"/></button>}

        </div>

      </div>

      {copyError && <div role="alert" className="code-check-result">The clipboard is unavailable. Select the code and copy it manually.</div>}

      {codeCheck&&<div className="code-check-result" role="status">{codeCheck.valid?'Syntax passed · not executed':codeCheck.error}{codeCheck.warnings?.map(w=><p key={w}>{w}</p>)}</div>}

      {(() => {
        // Shiki tokens carry both theme colours as CSS variables; untouched text keeps the plain block until then.
        const body = tokens ? <code className={`language-${lang} shiki-code`}>{tokens.map((line, i) => <React.Fragment key={i}>{i > 0 && "\n"}{line.map((t, j) => <span key={j} style={t.style}>{t.content}</span>)}</React.Fragment>)}</code> : children;
        return numbered ? <div className="code-body"><div className="code-gutter" aria-hidden="true">{Array.from({ length: lineCount }, (_, i) => i + 1).join("\n")}</div><pre {...props}>{body}</pre></div> : <pre {...props}>{body}</pre>;
      })()}

    </div>

  );

}



// One short word for what the app is doing before the first token arrives.
const replyPhase = (status) => /load|starting|engine/i.test(status || "") ? "Loading model" : /search|web/i.test(status || "") ? "Searching" : /reading|retriev|document|file/i.test(status || "") ? "Reading" : /image/i.test(status || "") ? "Preparing image" : /stop/i.test(status || "") ? "Stopping" : "Thinking";

function ActivityIndicator() {

  return <span className="activity-spinner" aria-hidden="true" />;

}



// "Thought for N s": the local model reasoned before its first visible word. The runtime keeps no reasoning text
// (only its length and timing), so the summary says what is known instead of inventing a transcript.
// Response details rows everyone sees (PARITY A1 stage timings); identity hashes and PIDs stay developer-only.
const DETAIL_STAGE_ROWS = new Set(["Route", "Effort", "Total time", "Model load", "Retrieval", "Prompt tokens", "Cached prompt tokens", "Prompt prefill", "First answer visible", "Decode speed"]);
// A1/A2: why this answer took the path it did ("Direct chat · knowledge, writing or explanation") and the effort chosen
// ("Auto → Low"); a capped thought says so.
const ROUTE_NAMES = { chat: "Direct chat", tools: "Tools", agent: "Agent", image: "Image" };
export function detailRouteRows(metrics) {
  const route = metrics?.route_decision;
  const effort = metrics?.effort_label ? `${metrics.effort_label}${metrics.reasoning_capped ? " · thinking capped, answer reserved" : ""}` : null;
  return [["Route", route?.route ? `${ROUTE_NAMES[route.route] || route.route} · ${route.reason || ""}`.replace(/ · $/, "") : null], ["Effort", effort]];
}
function ThoughtFor({ metrics }) {
  const mode = React.useContext(PresentationContext).ui_reasoning_summary || "collapsed";
  const seconds = thoughtSeconds(metrics);
  const [open, setOpen] = useState(mode === "expanded");
  if (mode === "hidden" || !seconds) return null;
  const effort = metrics?.reasoning_effort, tokens = Number(metrics?.reasoning_tokens) || 0;
  // E2: a quiet label that opens with a smooth height animation into an inset panel.
  return <div className={"thought-for" + (open ? " is-open" : "")}>
    <button type="button" className="thought-for-toggle" aria-expanded={open} onClick={() => setOpen(v => !v)}>Thought for {seconds} s<ChevronRight size={13} aria-hidden="true" /></button>
    <div className="thought-for-body" aria-hidden={!open}><div><p>The model reasoned on this computer before answering{effort ? ` (${effort} effort${tokens ? `, ${tokens.toLocaleString()} reasoning tokens` : ""})` : ""}. Its private reasoning is not stored.</p></div></div>
  </div>;
}

function AssistantActivity({ status, activity, elapsedSeconds }) {

  const count = activity?.expectedIds?.length || 0;

  const completed = activity?.completedIds?.length || 0;

  const active = activity?.activeId;

  const processing = active != null && !activity?.completedIds?.includes(active) ? 1 : 0;

  const remaining = Math.max(0, count - completed - processing);

  // PARITY A1: real model-load progress from the runtime ("Loading Qwen3.5 9B… 62%") is shown as is.
  const loadProgress = /^Loading .+?\d{1,2}%$/.test(status || "") ? status : null;
  // Prompt prefill ("Reading 845 local prompt tokens…") is thinking, not a file search (PARITY A1 recording).
  // "Generating answer from research" matched "search" and showed "Reading context" while the answer streamed.
  const phase = activity?.phase === "Generating answer" || /generating|writing (?:the )?answer/i.test(status || "") ? "Responding" : /load|starting|engine/i.test(status || "") ? "Loading model" : /^(?!Reading [\d,]+ local prompt tokens).*\b(?:reading|retriev|search)/i.test(status || "") ? "Searching your files" : /stop/i.test(status || "") ? "Stopping" : activity?.phase === "Generating answer" ? "Responding" : "Thinking";

  return <div className="assistant-activity" role="status">

    <div className="activity-heading"><ActivityIndicator /><span className="shimmer-text">{loadProgress || `${phase}…`}</span><time>{formatDuration(elapsedSeconds)}</time></div>

    <details className="activity-details"><summary>Activity details</summary><p>{status}</p>

      {activity?.multiTask && count > 1 && <div className="activity-counts"><span>{completed} completed</span><span>{processing} processing{active != null ? ` · Task ${active}` : ""}</span><span>{remaining} remaining</span></div>}

    </details>

  </div>;

}



const markdownPlugins = [remarkGfm];

// Defence in depth: react-markdown never renders raw HTML, and the HTML tree is still sanitised (GitHub's schema,
// plus the app's own offlinegpt:// links to past chats). Code highlighting happens per block in CodeBlock (Shiki).

const AssistantMarkdown = React.memo(function AssistantMarkdown({ content, bridge, streaming = false }) {

  const markdown = protectDunders(content);
  // While streaming, a code block that reaches the end of the text may be unfinished (a half-written diagram).
  const streamingTail = streaming ? markdown.length : 0;
  const components = useMemo(() => ({

    pre: (props) => <CodeBlock {...props} bridge={bridge} />,

    a: ({node,href,children,...props}) => href?.startsWith('offlinegpt://chat/') ? <button className="citation-link" onClick={()=>{try{const u=new URL(href);bridge?.navigateMemorySource?.(u.pathname.replace(/^\//,''),Number(u.searchParams.get('message')))}catch{}}}>{children}</button> : /^\[\d{1,2}\]$/.test(String(Array.isArray(children)?children.join(''):children)) ? <a href={href} {...props} className={'citation-chip'+(String(props.title||'').match(/^(?:Support not verified|Partly supported|Search summary only)/)?' unverified':'')} aria-label={`Source ${String(Array.isArray(children)?children.join(''):children).replace(/\D/g,'')}${props.title?': '+props.title:''}`}>{String(Array.isArray(children)?children.join(''):children).replace(/[\[\]]/g,'')}</a> : <a href={href} {...props}>{children}</a>,

    table: ({ node, ...props }) => <TableBlock node={node} bridge={bridge} {...props} />,

    code: ({ node, children, ...props }) => { const text = Array.isArray(children) ? children.join("") : children; return typeof text === "string" && text.startsWith(MATH_MARK) ? <MathView tex={text.slice(MATH_MARK.length)} /> : <code {...props}>{children}</code>; },

  }), [bridge]);

  return <StreamingTailContext.Provider value={streamingTail}><ReactMarkdown urlTransform={safeUrl} remarkPlugins={markdownPlugins} rehypePlugins={rehypePlugins} components={components}>{markdown}</ReactMarkdown></StreamingTailContext.Provider>;

});



// The answer went to the web (queries or fetched pages), not only to saved Knowledge.
const searchedWeb = (packet) => Boolean(packet && (packet.counts?.queries || packet.counts?.fetched));

// ‹ n / m › for an edited message: each version keeps its own answers and everything after it.
function BranchNav({ branch, onSwitch }) {
  const { forkIndex, slot, count } = branch;
  return <div className="response-versions branch-versions" aria-label="Message versions">
    <button type="button" aria-label="Previous version" disabled={!onSwitch || slot <= 0} onClick={() => onSwitch?.(forkIndex, slot - 1)}><ChevronRight size={13} style={{ transform: "rotate(180deg)" }} /></button>
    <span>{slot + 1} / {count}</span>
    <button type="button" aria-label="Next version" disabled={!onSwitch || slot >= count - 1} onClick={() => onSwitch?.(forkIndex, slot + 1)}><ChevronRight size={13} /></button>
  </div>;
}

// Regenerate menu: Try again / Use a different model › / Shorter / Longer. Each makes a new version of the latest
// reply (‹ n / m › on the answer); a different model also becomes this chat's model, as the model menu would.
function RegenerateMenu({ bridge, onRegenerate, onRedo = null, usedWeb = false }) {
  const [models, setModels] = useState(null);
  const [webAllowed, setWebAllowed] = useState(false);
  const loadPolicy = async () => {
    if (!onRedo || usedWeb || !bridge?.getIntelligenceState) return;
    const state = parse(await call(bridge, "getIntelligenceState"), {});
    setWebAllowed((state?.value?.settings?.intelligence_mode || "offline") !== "offline");
  };
  const loadModels = async () => {
    if (!bridge?.listLocalModels) { setModels([]); return; }
    const res = parse(await call(bridge, "listLocalModels"), {});
    setModels(Array.isArray(res.models) ? res.models.filter(m => m.selectable !== false && (m.fileState || "present") === "present") : []);
  };
  return <ActionMenu.Root onOpenChange={open => { if (open) { loadModels(); loadPolicy(); } }}>
    <ActionMenu.Trigger className="regenerate-trigger" title="Regenerate" aria-label="Regenerate response"><RotateCcw size={14} /></ActionMenu.Trigger>
    <ActionMenu.Portal><ActionMenu.Positioner side="bottom" align="start" sideOffset={6} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup regenerate-menu" aria-label="Regenerate">
      <ActionMenu.Item onClick={() => onRegenerate("retry")}><RotateCcw size={15} />Try again</ActionMenu.Item>
      <ActionMenu.SubmenuRoot>
        <ActionMenu.SubmenuTrigger className="submenu-trigger"><Cpu size={15} />Use a different model<ChevronRight size={14} className="submenu-chevron" aria-hidden="true" /></ActionMenu.SubmenuTrigger>
        <ActionMenu.Portal><ActionMenu.Positioner side="right" align="start" sideOffset={4} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup" aria-label="Models">
          {models === null && <div className="menu-note">Reading local models…</div>}
          {models?.length === 0 && <div className="menu-note">No other local models are ready.</div>}
          {models?.map(m => <ActionMenu.Item key={m.id || m.path} onClick={() => onRegenerate("model", m.path || m.id, m.name)}><span className="menu-model-name">{formatModelName(m.name).name || m.name}</span>{m.quantizationLabel && !String(formatModelName(m.name).name || m.name).includes(m.quantizationLabel) && <small>{m.quantizationLabel}</small>}</ActionMenu.Item>)}
        </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
      </ActionMenu.SubmenuRoot>
      <ActionMenu.Separator className="menu-separator" />
      <ActionMenu.Item onClick={() => onRegenerate("shorter")}><Minimize2 size={15} />Shorter</ActionMenu.Item>
      <ActionMenu.Item onClick={() => onRegenerate("longer")}><Maximize2 size={15} />Longer</ActionMenu.Item>
      {onRedo && (usedWeb || webAllowed) && <ActionMenu.Separator className="menu-separator" />}
      {onRedo && usedWeb && <ActionMenu.Item onClick={() => onRedo(false)}><WifiOff size={15} />Try again without web search</ActionMenu.Item>}
      {onRedo && !usedWeb && webAllowed && <ActionMenu.Item onClick={() => onRedo(true)}><Globe size={15} />Try again with web search</ActionMenu.Item>}
    </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
  </ActionMenu.Root>;
}

// Live Voice (owner 2026-11-29: "word by word like a real conversation"): the reply's words appear as the voice
// says them. The engine reports the spoken position every 250 ms; between reports it advances at speaking pace.
// Speech reports the streaming id; a finished reply is re-keyed to chat:row but keeps it as requestId.
let lastSpeechPlayback = {};
// A voice reply stays hidden until its own voice starts (live test 2026-11-29: "Good morning." showed whole,
// then jumped back to "Good" when speech began). Keyed by both ids so the re-keyed finished row still knows.
// Infinity = speaking; a number = when it was last streaming (shown anyway 6 s later if no voice comes).
const voicePending = new Map();
const VOICE_REVEAL_FALLBACK_MS = 6000;
function speechOwnedBy(playback, message) {
  const id = playback?.messageId; if (id == null || id === "") return false;
  return [message?.id, message?.requestId].some(value => value != null && String(value) === String(id));
}
function useSpokenPosition(playback, active) {
  const [, setTick] = useState(0);
  const anchor = useRef({ pos: 0, at: 0, max: 0, id: "" });
  const a = anchor.current, id = String(playback?.messageId ?? "");
  if (a.id !== id) { a.id = id; a.max = 0; a.pos = 0; a.at = performance.now(); }
  if ((playback?.position || 0) !== a.pos) { a.pos = playback?.position || 0; a.at = performance.now(); }
  useEffect(() => { if (!active) return undefined; const timer = setInterval(() => setTick(t => t + 1), 70); return () => clearInterval(timer); }, [active]);
  if (!active) return 0;
  const ahead = playback?.state === "speaking" ? Math.min(14, Math.max(0, (performance.now() - a.at) / 1000 * 15 * (playback?.rate || 1))) : 0;
  a.max = Math.max(a.max, Math.min(playback?.length || 0, a.pos + ahead));
  return a.max;
}

const Message = React.memo(function Message({ message: sourceMessage, bridge, voiceMode = false, onOpenLightbox, elapsedSeconds, renderClock, canRegenerate, onPrefillPrompt, onRedo = null, onEdit = null, onSwitchBranch = null, editRequest = 0, onRegenerate = null }) {

  const [responseVersion, setResponseVersion] = useState(-1);

  const versions=sourceMessage.responseVersions || [];

  const versionIndex=responseVersion<0 ? versions.length-1 : Math.min(responseVersion,versions.length-1);

  const message=responseVersion>=0 && versions[versionIndex] ? {...sourceMessage,...versions[versionIndex],id:sourceMessage.id} : sourceMessage;

  const [copied, setCopied] = useState(false);

  const [bookmarked,setBookmarked]=useState(!!sourceMessage.bookmarked);

  const [bookmarkError,setBookmarkError]=useState("");

  useEffect(()=>setBookmarked(!!sourceMessage.bookmarked),[sourceMessage.bookmarked]);

  const [showRaw, setShowRaw] = useState(false);

  const [editing, setEditing] = useState(false);
  const [editText, setEditText] = useState("");
  useEffect(() => { if (!onEdit) setEditing(false); }, [onEdit]);
  useEffect(() => { if (editRequest && onEdit) { setEditText(String(message.content || "")); setEditing(true); } }, [editRequest]);
  const submitEdit = () => { const value = editText.trim(); if (!value || value === String(message.content || "").trim()) { setEditing(false); return; } setEditing(false); onEdit?.(value, sourceMessage); };

  const [userCopied, setUserCopied] = useState(false);
  const [userExpanded, setUserExpanded] = useState(false);
  // Good / bad marks stay on this computer (no telemetry); they show which answers were useful.
  const feedbackId = String(sourceMessage?.sourceMessageId ?? sourceMessage?.id ?? "");
  const savedFeedback = useFeedback(feedbackId);
  const [unsavedFeedback, setUnsavedFeedback] = useState("");
  const feedback = feedbackId ? savedFeedback : unsavedFeedback;
  const rate = (value) => { const next = feedback === value ? "" : value; if (feedbackId) writeFeedback(feedbackId, next); else setUnsavedFeedback(next); if (next) showToast(next === "up" ? "Thanks — marked as a good response." : "Marked as a bad response. Try Regenerate or Search web."); };

  const [exportingPdf, setExportingPdf] = useState(false);

  const [showDetails, setShowDetails] = useState(false);

  const [speechPlayback, setSpeechPlayback] = useState(() => speechOwnedBy(lastSpeechPlayback, sourceMessage) ? lastSpeechPlayback : {});

  const [speechError, setSpeechError] = useState("");

  const speechActiveRef=useRef(false);

  useEffect(() => {

    if (!bridge?.event) return;

    const receive=raw=>{if(typeof raw==="string"&&!raw.includes("speechPlayback"))return;const event=parse(raw,{});if(event.type!=="speechPlayback")return;

      lastSpeechPlayback=event.playback || {};
      const own=speechOwnedBy(event.playback, sourceMessage);

      if(own || speechActiveRef.current){setSpeechPlayback(event.playback || {});if(own && event.playback?.error)setSpeechError(event.playback.error);}

      speechActiveRef.current=own;};

    bridge.event.connect(receive);

    return ()=>bridge.event.disconnect(receive);

  },[bridge,sourceMessage.id]);

  const readAloud = async () => {

    const state=parse(await call(bridge,"getSpeechStatus"),{});setSpeechPlayback(state);

    const result=parse(await call(bridge,"speakResponse",String(message.id),isImage ? `${message.imageAction==="edit_image" ? "Edited image" : message.imageAction==="enhance_image" ? "Enhanced image" : "Generated image"}. ${message.dimensions || ""}. ${message.notice || ""}` : stripUiControlArtifacts(message.content)),{});

    setSpeechError(result.ok ? "" : result.error || "Offline speech is unavailable.");

  };

  const detailedPresentation=React.useContext(PresentationContext).ui_message_details==="detailed";
  const [performanceMode, setPerformanceMode] = useState(() => {try{return localStorage.getItem("offline-gpt-performance")==="true";}catch{return false;}});

  const [localAttachment, setLocalAttachment] = useState("");

  const user = message.role === "user";

  const assistant = message.role === "assistant";

  const responseText = assistant ? stripUiControlArtifacts(message.content) : message.content;
  const spokenActive = voiceMode && assistant && speechOwnedBy(speechPlayback, sourceMessage) && ["loading", "synthesizing", "speaking", "paused"].includes(speechPlayback.state);
  const spokenPosition = useSpokenPosition(speechPlayback, spokenActive);
  // Before the voice starts, a streaming Live Voice reply stays hidden instead of racing ahead of the speech.
  const voiceIds = assistant ? [sourceMessage?.id, sourceMessage?.requestId].filter(v => v != null && v !== "").map(String) : [];
  if (voiceMode && message.streaming) voiceIds.forEach(id => { if (voicePending.get(id) !== Infinity) voicePending.set(id, performance.now()); });
  if (spokenActive) voiceIds.forEach(id => voicePending.set(id, Infinity));
  const pendingSince = voiceIds.reduce((most, id) => Math.max(most, voicePending.get(id) ?? -Infinity), -Infinity);
  if (!spokenActive && (pendingSince === Infinity || !voiceMode)) voiceIds.forEach(id => voicePending.delete(id));
  const awaitingVoice = voiceMode && !spokenActive && Number.isFinite(pendingSince) && performance.now() - pendingSince < VOICE_REVEAL_FALLBACK_MS;
  const [, revealTick] = useState(0);
  useEffect(() => { if (!awaitingVoice) return undefined; const timer = setTimeout(() => revealTick(t => t + 1), VOICE_REVEAL_FALLBACK_MS); return () => clearTimeout(timer); }, [awaitingVoice]);
  // While speech is still loading it reports length 0: show nothing yet (it showed the whole reply, then snapped
  // back to the first word). A voice that never reports positions (Windows voice) shows the text while speaking.
  const shownText = spokenActive ? (speechPlayback.length > 0 ? spokenPrefix(responseText, spokenPosition, speechPlayback.length) : (["speaking", "paused"].includes(speechPlayback.state) ? responseText : "")) :(awaitingVoice || (voiceMode && assistant && message.streaming) ? "" : responseText);

  const isImage = message.type === "image" || !!message.images?.length || (assistant && message.attachment && /\.(png|jpe?g|webp|bmp)$/i.test(message.attachment));

  const isImageGenerating = assistant && !!message.status && (message.taskType === "image" || message.activeKind === "image" || message.activeKind === "image_prompt" || /Generating image|Improving the image prompt|Preparing the local image engine|Upscaling/i.test(message.status || ""));

  const effectiveAttachment = localAttachment || (assistant && message.outputMode === "CHAT" ? "" : message.attachment);

  const attachedFiles = user ? (message.attachments || (effectiveAttachment ? [effectiveAttachment] : [])) : (effectiveAttachment ? [effectiveAttachment] : []);

  const documentAttachment = assistant && effectiveAttachment && /\.(pdf|docx|pptx|txt|md|rtf)$/i.test(effectiveAttachment) ? effectiveAttachment : "";

  const isFailure = assistant && (message.error || /^(?:Error:|Image engine error:|Vision error:|Document error:|(?:GPT-OSS|Local model) prompt planning error:|Routing error:)/i.test(message.content || ""));

  useLayoutEffect(() => {

    if (!assistant || !responseText || !renderClock?.started || !bridge?.recordRendering) return;

    const first = !renderClock.firstAnswerReported && !renderClock.firstAnswerPending;

    const final = !message.streaming && !message.status && !renderClock.finalAnswerReported && !renderClock.finalAnswerPending;

    if (!first && !final) return;

    if (first) renderClock.firstAnswerPending = true;

    if (final) renderClock.finalAnswerPending = true;

    const commit = performance.now();

    let secondFrame;

    const frame = requestAnimationFrame(() => {

      secondFrame = requestAnimationFrame(() => {

        if (first) { renderClock.firstAnswerReported = true; renderClock.firstAnswerPending = false; }

        if (final) { renderClock.finalAnswerReported = true; renderClock.finalAnswerPending = false; }

        bridge.recordRendering(JSON.stringify({requestId: message.requestId || message.id,

          ...(first ? {firstAnswerVisibleMs: performance.now() - renderClock.started, firstBridgeToPaintMs: renderClock.firstContentReceived ? performance.now()-renderClock.firstContentReceived : null} : {}),

          ...(final ? {finalAnswerVisibleMs: performance.now() - renderClock.started} : {}),

          renderCommitMs: performance.now() - commit}));

      });

    });

    // Do not cancel a first-paint measurement on the next token commit.

    // This finite callback owns the immutable operation clock and request ID.

  }, [responseText, message.streaming, message.status, assistant, bridge, renderClock, message.id]);



  useLayoutEffect(() => {

    if (!assistant || !message.status || !renderClock?.started || renderClock.progressReported || renderClock.progressPending) return;

    renderClock.progressPending = true;

    let secondFrame;

    const frame = requestAnimationFrame(() => { secondFrame = requestAnimationFrame(() => {

      renderClock.progressReported = true; renderClock.progressPending = false;

      bridge?.recordRendering?.(JSON.stringify({requestId:message.requestId || message.id, firstProgressVisibleMs:performance.now()-renderClock.started}));

    }); });

  }, [assistant, message.status, bridge, renderClock, message.id]);



  const handleCopy = async () => {

    if (!responseText) return;

    try {

      if (!await copyLocalText(bridge, answerWithSources(responseText, message))) { showToast("The response could not be copied."); return; }

      setCopied(true);

      window.setTimeout(() => setCopied(false), 1500);

    } catch {}

  };



  const handlePlainCopy = async () => {
    if (!await copyLocalText(bridge, markdownToPlainText(responseText))) showToast("The response could not be copied.");
    else showToast("Copied as plain text.");
  };

  const handleUserCopy = async () => {

    if (!message.content) return;

    try {

      if (await copyLocalText(bridge, message.content)) {

        setUserCopied(true);

        window.setTimeout(() => setUserCopied(false), 1500);

      } else showToast("The message could not be copied.");

    } catch {}

  };



  const handleExportPdf = async () => {

    if (!responseText || exportingPdf) return;

    setExportingPdf(true);

    try {

      const raw = await call(bridge, "exportResponsePdf", answerWithSources(responseText, message));

      const res = parse(raw, {});

      if (res?.ok && res.path) {

        setLocalAttachment(res.path);
        showToast("Saved as PDF. The file is attached below the answer.");

      } else showToast(res?.error || "The PDF could not be created.");

    } catch { showToast("The PDF could not be created."); }

    finally {

      setExportingPdf(false);

    }

  };



  const tokenCount = Number(message.tokenCount || message.tokens) || (responseText ? Math.round(responseText.length / 4) : 0);

  const speedText = message.speed ? (typeof message.speed === "number" ? `${message.speed.toFixed(1)} tok/s` : String(message.speed).includes("tok/s") ? message.speed : `${message.speed} tok/s`) : null;



  return <article data-source-message={message.sourceMessageId} className={"message-row " + (message.enterAnimate ? "message-enter " : "") + (user ? "user-message" : "assistant-message")}>

    <div className="message-content">
      {assistant&&(message.intelligence||message.metrics?.intelligence)&&<ResearchPanel packet={message.intelligence||message.metrics?.intelligence} bridge={bridge} onPrefill={onPrefillPrompt}/>}

      {user && editing && <div className="message-edit">
        <textarea aria-label="Edit message" autoFocus value={editText} rows={Math.min(10, Math.max(2, editText.split("\n").length))} onChange={(e) => setEditText(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); setEditing(false); } else if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submitEdit(); } }} />
        <div className="message-edit-actions"><span>Sends as a new version. The earlier conversation stays one click away (‹ ›).</span><button type="button" className="secondary-button" onClick={() => setEditing(false)}>Cancel</button><button type="button" className="primary-button" disabled={!editText.trim()} onClick={submitEdit}>Send</button></div>
      </div>}
      {user && !editing && (() => {
        // A very long message you sent folds to a few lines; the full text is one click away.
        const text = String(message.content || ""), long = text.length > 1400 || text.split("\n").length > 18;
        return <div className={"message-bubble user-bubble" + (long && !userExpanded ? " is-clamped" : "")}>
          {message.content && (long ? <div className="user-bubble-text"><UserMessageRenderer content={message.content} bridge={bridge} /></div> : <UserMessageRenderer content={message.content} bridge={bridge} />)}
          {attachedFiles.map((path) => <MessageAttachment key={path.path || path} value={path} bridge={bridge} />)}
          {long && <button type="button" className="user-bubble-toggle" aria-expanded={userExpanded} onClick={() => setUserExpanded((v) => !v)}>{userExpanded ? "Show less" : "Show more"}</button>}
        </div>;
      })()}

      {user && message.content && !editing && <div className="message-actions user-message-actions">

        <button onClick={handleUserCopy} title={userCopied ? "Copied!" : "Copy message"}>

          {userCopied ? <Check size={14} /> : <Copy size={14} />}

        </button>

        {onEdit && <button type="button" onClick={() => { setEditText(String(message.content || "")); setEditing(true); }} title="Edit message" aria-label="Edit message"><Pencil size={14} /></button>}

        {message.branch?.count > 1 && <BranchNav branch={message.branch} onSwitch={onSwitchBranch} />}

      </div>}

      {assistant && isImageGenerating && <ImageGenerationProgress status={message.status} prompt={message.prompt} userPrompt={message.userPrompt} promptPrepared={message.promptPrepared} imageAction={message.imageAction} dimensions={message.targetDimensions || message.dimensions} progress={message.imageProgress} bridge={bridge} elapsedSeconds={elapsedSeconds} />}

      {assistant && message.status && !isImageGenerating && !(message.streaming && responseText && !message.activity?.multiTask) && <AssistantActivity status={message.status} activity={message.activity} elapsedSeconds={elapsedSeconds} />}

      {assistant && !message.streaming && !message.status && responseText && <ThoughtFor metrics={message.metrics} />}

      {assistant && isFailure && <ErrorCard text={message.content} onRetry={canRegenerate ? () => {setResponseVersion(-1);bridge?.retryLastMessage?.();} : null} extra={errorRecovery(message.content) && <button type="button" className="error-card-button" onClick={() => window.dispatchEvent(new CustomEvent("studio:open-settings", { detail: errorRecovery(message.content).section }))}>{errorRecovery(message.content).label}</button>} />}

      {/* Codex-style: what the Agent read, edited and ran comes before its answer. */}
      {assistant && message.metrics?.agent_traces?.length > 0 && (
        <AgentExecutionTraceView traces={message.metrics.agent_traces} />
      )}

      {assistant && !isFailure && responseText && (!isImage || documentAttachment) && (showRaw

        ? <pre className="raw-response-text">{stripUiControlArtifacts(message.raw_content || responseText)}</pre>

        : <div className={`markdown assistant-markdown ${message.streaming ? "streaming-active" : ""}`}><AssistantMarkdown streaming={message.streaming || spokenActive} content={linkCitations(markMath(message.streaming || spokenActive?stabilizeStreamingMarkdown(shownText):shownText),(message.intelligence||message.metrics?.intelligence)?.sources,usedMemorySources(message),message.streaming||spokenActive?null:message.intelligence||message.metrics?.intelligence)} bridge={bridge} /></div>)}

      {assistant && !message.streaming && !message.status && message.metrics?.response_truncated_by_length && <p className="response-footnote" role="status">Stopped at the length limit. <button type="button" className="text-action" onClick={() => onPrefillPrompt?.("Continue from where you stopped.")}>Continue</button></p>}
      {assistant && !message.streaming && !message.status && message.metrics?.stopped_by_user && <div className="stopped-badge" role="status"><span className="stopped-dot" aria-hidden="true"/>{message.metrics?.recovered_after_exit ? "The app closed before this answer was finished" : "Response stopped"}<button type="button" className="text-action" onClick={() => onPrefillPrompt?.("Continue from where you stopped.")}>Continue generation</button><button type="button" className="text-action" onClick={() => window.dispatchEvent(new CustomEvent("studio:branch-from", { detail: { messageId: sourceMessage.sourceMessageId } }))}>Branch from here</button></div>}
      {assistant && !message.streaming && !message.status && message.metrics?.validation_status==="partial" && !message.metrics?.response_truncated_by_length && !message.metrics?.memory_plain_answer && <p className="response-footnote" role="status" title="Open the ⋯ menu for response details">Some requested details may not be fully met.</p>}
      {assistant && isImage && <ImageResultCard message={message} bridge={bridge} onOpenLightbox={onOpenLightbox} canRegenerate={canRegenerate} onPrefillPrompt={onPrefillPrompt} />}

      {documentAttachment && <div className="document-result"><FileText size={18} /><div><strong>{documentAttachment.split(/[\\/]/).pop()}</strong><small>Saved locally · original attachments stay unchanged</small></div><button className="text-action" onClick={() => bridge?.openFile?.(documentAttachment)}>Open <ArrowUpRight size={14} /></button></div>}

      {assistant && !isImage && responseText && !message.streaming && <div className="message-actions">

        <button onClick={handleCopy} title={copied ? "Copied!" : "Copy response"}>

          {copied ? <Check size={14} /> : <Copy size={14} />}

        </button>

        <button type="button" className={"feedback-button"+(feedback==="up"?" is-on":"")} title={feedback==="up"?"Marked as a good response":"Good response"} aria-label="Good response" aria-pressed={feedback==="up"} onClick={()=>rate("up")}><ThumbsUp size={14}/></button>
        <button type="button" className={"feedback-button"+(feedback==="down"?" is-on":"")} title={feedback==="down"?"Marked as a bad response":"Bad response"} aria-label="Bad response" aria-pressed={feedback==="down"} onClick={()=>rate("down")}><ThumbsDown size={14}/></button>

        <button type="button" title="Read aloud · offline" aria-label="Read aloud offline" onClick={readAloud}><Volume2 size={15}/></button>

        {canRegenerate && (onRegenerate
          ? <RegenerateMenu bridge={bridge} onRedo={onRedo} usedWeb={searchedWeb(message.intelligence || message.metrics?.intelligence)} onRegenerate={(kind, model, name) => { setResponseVersion(-1); onRegenerate(kind, model, name); }} />
          : <button type="button" title="Regenerate latest response" aria-label="Regenerate latest response" onClick={() => {setResponseVersion(-1);bridge?.retryLastMessage?.();}}><RotateCcw size={14}/></button>)}
        {!canRegenerate && onRedo && (searchedWeb(message.intelligence || message.metrics?.intelligence)
          ? <button type="button" className="redo-route" title="Answer again from what the model knows, without the web" aria-label="Redo without web" onClick={() => onRedo(false)}><WifiOff size={14}/></button>
          : null)}

        <ActionMenu.Root>
          <ActionMenu.Trigger className="message-more-trigger" title="More" aria-label="More actions"><MoreHorizontal size={15}/></ActionMenu.Trigger>
          <ActionMenu.Portal><ActionMenu.Positioner side="bottom" align="start" sideOffset={6} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup" aria-label="More actions">
            {sourceMessage.sourceMessageId!=null&&<ActionMenu.Item onClick={async()=>{const result=parse(await call(bridge,'bookmarkMessage',String(sourceMessage.sourceMessageId),!bookmarked),{});if(result.ok){setBookmarked(result.bookmarked);setBookmarkError('');}else setBookmarkError(result.error||'Bookmark could not be saved.');}}>{bookmarked?<BookmarkCheck size={15}/>:<Bookmark size={15}/>}{bookmarked?"Remove bookmark":"Bookmark"}</ActionMenu.Item>}
            {sourceMessage.sourceMessageId!=null&&<ActionMenu.Item onClick={()=>window.dispatchEvent(new CustomEvent("studio:branch-from",{detail:{messageId:sourceMessage.sourceMessageId}}))}><Layers size={15}/>Branch from here</ActionMenu.Item>}
            <ActionMenu.Item onClick={handlePlainCopy}><WrapText size={15}/>Copy as plain text</ActionMenu.Item>
            <ActionMenu.Item disabled={exportingPdf} onClick={handleExportPdf}><Download size={15}/>{exportingPdf?"Saving PDF…":"Save as PDF"}</ActionMenu.Item>
            <ActionMenu.Item onClick={() => setShowDetails(true)}><Info size={15}/>Response details</ActionMenu.Item>
          </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
        </ActionMenu.Root>

        {bookmarkError&&<span role="alert">{bookmarkError}</span>}

        {versions.length > 1 && <div className="response-versions" aria-label="Response versions"><button aria-label="Previous response version" disabled={versionIndex<=0} onClick={()=>setResponseVersion(versionIndex-1)}><ChevronRight size={13} style={{transform:"rotate(180deg)"}}/></button><span>{versionIndex+1} / {versions.length}</span><button aria-label="Next response version" disabled={versionIndex>=versions.length-1} onClick={()=>setResponseVersion(versionIndex+1)}><ChevronRight size={13}/></button></div>}

        <div className="message-meta-info">

          {(performanceMode || detailedPresentation) && tokenCount > 0 && <span className="meta-chip">~{tokenCount} visible tokens</span>}

          {(performanceMode || detailedPresentation) && speedText && <span className="meta-chip">{speedText} decode</span>}

          {(performanceMode || detailedPresentation) && message.duration != null && Number.isFinite(Number(message.duration)) && Number(message.duration) >= 2 ? <span className="message-duration" title="Time to finish this answer">{formatDuration(Number(message.duration))}</span> : null}

        </div>

      </div>}

      {assistant && shouldShowSources(message) && <SourceChip count={usedMemorySources(message).length}><small>{message.metrics.memory_coverage?.coverageComplete?'From your past chats':'From your past chats (some may not be shown)'}</small>{usedMemorySources(message).slice(0,30).map((source,index)=><button key={`${source.id}-${source.chatId}`} title="Open this message" onClick={()=>bridge?.navigateMemorySource?.(source.chatId,source.messageId)}><span className="source-index">{index+1}</span>{memorySourceLabel(source)}</button>)}</SourceChip>}

      {assistant && speechError && <p className="speech-error" role="alert">{speechError}</p>}

      {assistant && !voiceMode && !isFailure && String(speechPlayback.messageId) === String(message.id) && ["loading","speaking","paused","error"].includes(speechPlayback.state) && <section className="speech-player" aria-label="Offline voice playback">

        <div className="speech-player-status">

          <Volume2 size={14}/>

          <span role="status" aria-live="polite">{speechPlayback.state==="loading" ? "Preparing voice…" : speechPlayback.state==="error" ? "Playback error" : speechPlayback.state==="paused" ? "Paused" : "Reading aloud"}</span>

        </div>

        <div className="speech-player-controls">

          {speechPlayback.pauseAvailable && <IconButton title={speechPlayback.state === "paused" ? "Resume speech" : "Pause speech"} onClick={() => bridge?.controlSpeech?.(speechPlayback.state === "paused" ? "resume" : "pause")} >{speechPlayback.state === "paused" ? <Play size={14}/> : <Pause size={14}/>}</IconButton>}

          <IconButton title="Replay speech" onClick={()=>bridge?.controlSpeech?.("replay")}><RotateCcw size={14}/></IconButton>

          <IconButton title="Stop speech" onClick={() => bridge?.controlSpeech?.("stop")}><Square size={13}/></IconButton>

          {speechPlayback.progressAvailable && <progress aria-label="Spoken text progress" value={speechPlayback.position || 0} max={speechPlayback.length || 1}/>}

        </div>

        <div className="speech-player-settings">

          <SelectField aria-label="Offline voice" value={speechPlayback.voice || ""} onChange={e=>bridge?.speechSettings?.(JSON.stringify({voice:e.target.value}))}>{(speechPlayback.voiceOptions || []).map(v=><option key={v.id} value={v.id}>{v.label}</option>)}</SelectField>

          <label>Speed <SelectField aria-label="Speaking speed" value={String(speechPlayback.speed || 1)} onChange={e=>bridge?.speechSettings?.(JSON.stringify({speed:Number(e.target.value)}))}>{[.75,1,1.25,1.5,1.75,2].map(v=><option key={v} value={String(v)}>{v}×</option>)}</SelectField></label>

        </div>

      </section>}

      {assistant && !isImage && <ResponseDrawer open={showDetails} onClose={()=>setShowDetails(false)}>

        <div className="details-actions"><button type="button" onClick={() => setShowRaw(!showRaw)}>{showRaw ? "Formatted output" : "Raw output"}</button><button type="button" onClick={handleExportPdf} disabled={exportingPdf}>{exportingPdf ? "Exporting…" : "Export PDF"}</button>

        <label><input type="checkbox" checked={performanceMode} onChange={e => {setPerformanceMode(e.target.checked);try{localStorage.setItem("offline-gpt-performance",String(e.target.checked));}catch{}}}/> Performance mode</label></div>

        <dl>{[["Output source",message.metrics?.model_identity?.outputSource || (message.metrics?.model_calls===0?"Application / deterministic tools":"Not recorded")],["Executing model",message.metrics?.model_identity?.modelName],["Selected model",message.metrics?.model_identity?.selectedModel],["Architecture",message.metrics?.model_identity?.architecture],["Native session",message.metrics?.model_identity?.sessionId],["Native readiness",message.metrics?.model_identity?.nativeReady===true?"Verified ready":null],["Model identity scope",message.metrics?.model_identity?.identityScope],["Model header SHA-256",message.metrics?.model_identity?.headerMetadataSha256],["Completion reason",message.metrics?.model_identity?.completionReason],["PDF parse",message.metrics?.pdf_parse_ms != null ? `${message.metrics.pdf_parse_ms} ms` : null],["PDF index",message.metrics?.pdf_index_ms != null ? `${message.metrics.pdf_index_ms} ms` : null],["Retrieval",message.metrics?.retrieval_ms != null ? `${message.metrics.retrieval_ms} ms` : null],["Retrieval decision",message.metrics?.retrieval_decision ? `${message.metrics.retrieval_decision.retrieve ? "Searched" : "Skipped"} · ${message.metrics.retrieval_decision.reason}` : null],["Total time",message.duration != null ? `${Number(message.duration).toFixed(2)} s` : null],["Model PID",message.metrics?.backend_pid],["Resident model reused",message.metrics?.model_reused == null ? null : message.metrics.model_reused ? "Yes" : "No"],["Reload reason",message.metrics?.reload_reason],["Bridge to paint",message.metrics?.frontend?.firstBridgeToPaintMs == null ? null : `${Number(message.metrics.frontend.firstBridgeToPaintMs).toFixed(1)} ms`],["Model load",message.metrics?.model_load_ms != null ? `${message.metrics.model_load_ms} ms` : message.model_load_ms != null ? `${message.model_load_ms} ms` : null],["Prompt tokens",message.metrics?.prompt_tokens ?? message.prompt_tokens],["Prompt prefill",message.metrics?.prefill_ms != null ? `${message.metrics.prefill_ms} ms` : null],["Decode speed",speedText ? `${speedText} (includes reasoning)` : null],["Decoded tokens",message.metrics?.runtime_generated_tokens],["Decode time",message.metrics?.decode_ms != null ? `${message.metrics.decode_ms} ms` : null],["Cached prompt tokens",message.metrics?.cached_tokens],["First answer visible",message.metrics?.frontend?.firstAnswerVisibleMs != null ? `${Number(message.metrics.frontend.firstAnswerVisibleMs).toFixed(1)} ms` : null],["Render commit",message.metrics?.frontend?.renderCommitMs != null ? `${Number(message.metrics.frontend.renderCommitMs).toFixed(1)} ms` : null],["Tool calls",message.metrics?.tool_calls],["Model calls",message.metrics?.model_calls ?? message.model_calls],["Retries",message.metrics?.retries ?? message.retries]].concat(detailRouteRows(message.metrics)).filter(([,v])=>v!=null).map(([k,v])=><div key={k} className={DETAIL_STAGE_ROWS.has(k)?"detail-stage":undefined}><dt>{k}</dt><DiagnosticValue value={v}/></div>)}</dl>

      </ResponseDrawer>}




    </div>

  </article>;

});



function formatDuration(seconds) {

  const safe = Math.max(0, Math.floor(Number(seconds) || 0));

  const hours = Math.floor(safe / 3600);

  const minutes = Math.floor((safe % 3600) / 60);

  const remainder = safe % 60;

  if (hours) return `${hours}h ${String(minutes).padStart(2, "0")}m`;

  if (minutes) return `${minutes}m ${String(remainder).padStart(2, "0")}s`;

  return `${remainder}s`;

}



function stripUiControlArtifacts(value) {

  const lines = String(value || "").match(/[^\n]*\n|[^\n]+$/g) || [];

  let fenceChar = "";

  let fenceSize = 0;

  let hasVisibleContent = false;

  return lines.filter((line) => {

    const body = line.replace(/[\r\n]+$/, "");

    const artifact = body.trim().toLowerCase();

    if (!fenceChar && (artifact === "svgcopy" || (hasVisibleContent && ["svg", "copy"].includes(artifact)))) return false;

    const fence = body.match(/^[ \t]*(`{3,}|~{3,})/);

    if (fence) {

      const marker = fence[1];

      if (!fenceChar) { fenceChar = marker[0]; fenceSize = marker.length; }

      else if (marker[0] === fenceChar && marker.length >= fenceSize) { fenceChar = ""; fenceSize = 0; }

    }

    if (body.trim()) hasVisibleContent = true;

    return true;

  }).join("");

}



function applyCompletedDuration(items, duration) {

  if (duration == null || !Number.isFinite(Number(duration))) return items;

  let index = -1;

  for (let i = items.length - 1; i >= 0; i -= 1) {

    if (items[i].role === "assistant") { index = i; break; }

  }

  if (index < 0) return items;

  const next = [...items];

  if (next[index].duration != null) return items;

  next[index] = { ...next[index], duration: Number(duration) };

  return next;

}



function convertHtmlToMarkdown(html, fallbackText = "") {

  if (!html || typeof html !== "string") return fallbackText;

  try {

    const parser = new DOMParser();

    const doc = parser.parseFromString(html, "text/html");

    if (!doc?.body) return fallbackText;



    const renderNode = (node, listContext = null) => {

      if (!node) return "";

      if (node.nodeType === Node.TEXT_NODE) return node.nodeValue || "";

      if (node.nodeType !== Node.ELEMENT_NODE) return "";



      const tag = node.tagName.toLowerCase();



      // Handle Code Blocks (<pre>)

      if (tag === "pre") {

        const codeElem = node.querySelector("code");

        const rawCodeText = (codeElem || node).textContent || "";

        const normalized = rawCodeText.replace(/\r\n/g, "\n").replace(/\r/g, "\n").replace(/\n+$/, "");

        const langMatch = (codeElem?.className || "").match(/language-([a-zA-Z0-9_-]+)/);

        const lang = (langMatch ? langMatch[1] : "").toLowerCase();



        // If this <pre> is actually an outer container holding markdown or multi-task text

        const hasInnerFences = /(`{3,}|~{3,})/.test(normalized);

        const hasNumberedTasks = /(?:^|\n)\s*(?:Task|Question|Part)?\s*\d+[.)]/i.test(normalized);

        const isDocLang = !lang || ["markdown", "md", "text", "txt"].includes(lang);



        if ((hasInnerFences || hasNumberedTasks) && isDocLang) {

          return `\n${normalized}\n\n`;

        }



        return `\n\`\`\`${lang}\n${normalized}\n\`\`\`\n\n`;

      }



      // Handle Inline Code (<code> outside <pre>)

      if (tag === "code") {

        const text = node.textContent || "";

        return `\`${text}\``;

      }



      // Handle Lists (<ol>, <ul>)

      if (tag === "ol" || tag === "ul") {

        const isOrdered = tag === "ol";

        const startAttr = parseInt(node.getAttribute("start"), 10);

        let counter = !isNaN(startAttr) ? startAttr : 1;

        const depth = listContext ? listContext.depth + 1 : 0;

        const indent = "   ".repeat(depth);



        let listText = "";

        const children = Array.from(node.childNodes);

        for (const child of children) {

          if (child.nodeType === Node.ELEMENT_NODE && child.tagName.toLowerCase() === "li") {

            const childContent = renderNode(child, { isOrdered, counter, depth, indent });

            listText += childContent;

            counter += 1;

          } else {

            listText += renderNode(child, listContext);

          }

        }

        return listText ? `\n${listText.trimEnd()}\n\n` : "";

      }



      // Handle List Items (<li>)

      if (tag === "li") {

        const depth = listContext ? listContext.depth : 0;

        const indent = "   ".repeat(depth);

        let prefix = "- ";

        if (listContext?.isOrdered) {

          prefix = `${listContext.counter}. `;

        }



        let itemContent = "";

        for (const child of Array.from(node.childNodes)) {

          itemContent += renderNode(child, listContext);

        }

        itemContent = itemContent.trim();



        if (/^\d+[\.\)]\s+/.test(itemContent) || /^[A-Za-z][\.\)]\s+/.test(itemContent)) {

          prefix = "";

        }



        return `${indent}${prefix}${itemContent}\n`;

      }



      // Handle Headings (<h1> - <h6>)

      if (/^h[1-6]$/.test(tag)) {

        const level = parseInt(tag[1], 10);

        const prefix = "#".repeat(level) + " ";

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return `\n${prefix}${content.trim()}\n\n`;

      }



      // Handle Paragraphs (<p>) and <div>

      if (tag === "p" || tag === "div") {

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return content.trim() ? `${content.trim()}\n\n` : "\n";

      }



      if (tag === "br") return "\n";



      if (tag === "blockquote") {

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return content.trim().split("\n").map((line) => `> ${line}`).join("\n") + "\n\n";

      }



      if (tag === "strong" || tag === "b") {

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return `**${content.trim()}**`;

      }

      if (tag === "em" || tag === "i") {

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return `*${content.trim()}*`;

      }



      let content = "";

      for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

      return content;

    };



    let result = renderNode(doc.body).trim();

    result = result.replace(/\n{3,}/g, "\n\n");

    return result || fallbackText;

  } catch (e) {

    return fallbackText;

  }

}



function composerKeyAction(event) {

  if (event.isComposing || event.nativeEvent?.isComposing || event.keyCode === 229) return "native";

  if (event.key === "Enter" && !event.shiftKey) return "send";

  if (event.key === "]" && (event.ctrlKey || event.metaKey) && !event.altKey) return "indent";

  return "native";

}




// Width of the composer text in its own font (null where canvas is unavailable, as in tests).
let composerCanvas=null;
function composerTextWidth(text,style){
  try{
    composerCanvas=composerCanvas||document.createElement('canvas');
    const ctx=composerCanvas.getContext('2d');if(!ctx)return null;
    ctx.font=style.font||`${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    return ctx.measureText(String(text||'')).width;
  }catch{return null;}
}

function Composer({ autoRead = false, onAutoReadChange, bridge, chatId, busy, busyElsewhere = false, onSend, attachment, setAttachment, voiceState, voicePartial, voiceEvent, voiceError, clearVoiceError, onVoiceInserted, onVoiceToggle, dragActive = false, className = "", initialText = "", onPrefillConsumed, agentMode = false, agentInfo, onAgentModeChange, voiceMode = false, liveVoiceState = "idle", onLiveVoiceToggle, liveSession = {state:"idle"}, onLiveControl, toolbarExtras = null, onEditLast = null, reasoningModel = true, autoSendPrefill = false, showImageStrip = false, imageLevel = "standard" }) {
  // Attachments still being read or saved (pasted pictures, long pasted text): shown with progress, never sent.
  const [uploads, setUploads] = useState([]);
  const cancelledUploads = useRef(new Set());
  // Live Voice start tone once the microphone listens; end tone and a short shrink-away when it ends.
  const voiceClosing = useVoiceSessionCues(voiceMode, liveSession?.state);
  const startUpload = (entry) => { const id = "up-" + Math.random().toString(36).slice(2); setUploads(items => [...items, { ...entry, id, path: id, pending: true }]); return id; };
  const updateUpload = (id, patch) => setUploads(items => items.map(item => item.id === id ? { ...item, ...patch } : item));
  const finishUpload = (id, file) => {
    setUploads(items => { const gone = items.find(item => item.id === id); if (gone?.preview) URL.revokeObjectURL(gone.preview); return items.filter(item => item.id !== id); });
    if (cancelledUploads.current.has(id)) { cancelledUploads.current.delete(id); return; }
    if (file?.path) setAttachment(files => files.some(old => old.path === file.path) ? files : [...files, file]);
  };

  const submitting = useRef(false);

  const [text, setText] = useState("");

  const [attachMenuOpen, setAttachMenuOpen] = useState(false);
  const attachPresence = usePresence(attachMenuOpen);

  const attachMenuRef = useRef(null);

  useDismissiblePanel(attachMenuOpen, setAttachMenuOpen, attachMenuRef);

  const draft=useRef({text:"",attachments:attachment});draft.current={text,attachments:attachment};

  const [draftReady,setDraftReady]=useState(false);const draftDirty=useRef(false);

  useEffect(()=>{

    if(!bridge)return;

    let live=true;

    call(bridge,'getPromptDraft',chatId||'').then(raw=>{if(!live)return;const value=parse(raw,{});if(!draftDirty.current&&!initialText){setText(value.text||'');if(!draft.current.attachments?.length)setAttachment(value.attachments||[]);}setDraftReady(true);});

    return()=>{live=false;if(draftDirty.current)bridge?.savePromptDraft?.(chatId||'',JSON.stringify(draft.current));};

  },[bridge,chatId]);

  useEffect(()=>{

    if(!bridge)return;

    const flush=async()=>{try{const value=parse(await call(bridge,'savePromptDraft',chatId||'',JSON.stringify(draft.current)),{});bridge.draftFlushFinished?.(!!value.ok);}catch{bridge.draftFlushFinished?.(false);}};

    window.offlineFlushDraft=flush;

    return()=>{if(window.offlineFlushDraft===flush)delete window.offlineFlushDraft;};

  },[bridge,chatId]);

  useEffect(()=>{if(!draftReady)return;draftDirty.current=true;const timer=setTimeout(()=>bridge?.savePromptDraft?.(chatId||'',JSON.stringify(draft.current)),250);return()=>clearTimeout(timer);},[text,attachment,draftReady,bridge,chatId]);

  // Live Voice dispatches through the backend. Its state changes must never
  // erase a separately typed draft or turn its transcript into a second prompt.

  const [transcriptOptions, setTranscriptOptions] = useState([]);

  const input = useRef(null);
  const [expanded,setExpanded]=useState(false);
  const measureInput=useCallback(()=>{
    const field=input.current;if(!field)return;
    const style=getComputedStyle(field),line=parseFloat(style.lineHeight)||24;
    const padding=parseFloat(style.paddingTop)+parseFloat(style.paddingBottom);
    const cap=Math.max(line*2,Math.min(line*7,innerHeight*.28));
    // One line (tools, text, send) until the text needs more room: a line break, or text wider than the
    // single-line field. Measured against the single-line width in both layouts, so it never flips back and forth.
    const shell=field.parentElement,stacked=shell?.classList.contains('is-expanded');
    const side=stacked?(shell.querySelector('.composer-tools')?.offsetWidth||0)+(shell.querySelector('.composer-actions')?.offsetWidth||0)+8:0;
    const room=field.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)-side;
    const width=composerTextWidth(field.value,style);
    // POLISH 2 motion: measure with transitions off, then animate from the old height to the new one (120 ms).
    const previous=field.style.height;field.style.transition='none';
    field.style.height='0px';
    const multiline=field.value.includes("\n")||(width===null?field.scrollHeight>line*1.7+padding:width>room-2);
    const height=field.value?Math.min(field.scrollHeight,cap):Math.max(parseFloat(style.minHeight)||40,line+padding);
    if(previous&&previous!==height+'px'){field.style.height=previous;void field.offsetHeight;}
    field.style.transition='';
    field.style.height=height+'px';field.style.overflowY=field.scrollHeight>cap?'auto':'hidden';
    setExpanded(multiline);
  },[]);
  useLayoutEffect(()=>{
    const field=input.current;if(!field)return;
    let width=0;const observer=new ResizeObserver(entries=>{const next=entries[0].contentRect.width;if(next!==width){width=next;measureInput();}});
    observer.observe(field.parentElement);window.addEventListener('resize',measureInput);
    return()=>{observer.disconnect();window.removeEventListener('resize',measureInput);};
  },[measureInput]);

  useLayoutEffect(()=>measureInput(),[text,expanded,measureInput]);

  useEffect(() => {

    if (!attachMenuOpen) return;

    const frame = requestAnimationFrame(() => attachMenuRef.current?.querySelector('.plus-menu-search input, [role="menuitem"]')?.focus());

    return () => cancelAnimationFrame(frame);

  }, [attachMenuOpen]);

  useLayoutEffect(() => {

    if (!attachMenuOpen) return;

    const placeMenu = () => {

      const panel = attachMenuRef.current?.querySelector('[role="menu"]');

      const trigger = attachMenuRef.current?.querySelector('[aria-haspopup]');

      if (!panel || !trigger) return;

      // Measure from the composer box, not the + button, so the menu never touches the composer edge.
      const t = trigger.getBoundingClientRect(), box = trigger.closest(".composer-shell")?.getBoundingClientRect() || t, gap = 8;
      const r = {left: t.left, top: box.top, bottom: box.bottom};

      // Keep the whole menu inside the window and below the app header: open on the side where it fits,
      // otherwise on the roomier side with a scrolling body (full radius and padding are kept).
      const header = document.querySelector(".topbar, .app-topbar, header.topbar")?.getBoundingClientRect().bottom || 0;
      const ceiling = Math.max(gap, header + gap);
      panel.style.maxHeight = "none";
      const natural = panel.scrollHeight;
      const above = r.top - gap - ceiling, below = innerHeight - r.bottom - gap * 2;

      const topSide = above >= natural || (below < natural && above >= below);

      const room = Math.max(120, topSide ? above : below);
      panel.style.maxHeight = `${room}px`;

      panel.style.left = `${Math.max(gap, Math.min(r.left, innerWidth - panel.offsetWidth - gap))}px`;

      panel.style.top = `${topSide ? Math.max(ceiling, r.top - Math.min(natural, room) - gap) : r.bottom + gap}px`;

    };

    placeMenu();

    window.addEventListener("resize", placeMenu);

    window.addEventListener("scroll", placeMenu, true);

    return () => { window.removeEventListener("resize", placeMenu); window.removeEventListener("scroll", placeMenu, true); };

  }, [attachMenuOpen]);

  const voiceRange = useRef(null);

  const seenVoiceEvent = useRef(0);

  const voiceActive = ["loading", "listening", "transcribing"].includes(voiceState);

  useEffect(() => {

    if (!initialText) return;

    if (autoSendPrefill) { onPrefillConsumed?.(); onSend?.(initialText, []); return; }

    setText(initialText);

    onPrefillConsumed?.();

    requestAnimationFrame(() => { if (input.current) { input.current.style.height = "auto"; input.current.style.height = `${Math.min(input.current.scrollHeight, 200)}px`; input.current.focus(); const end = input.current.value.length; input.current.setSelectionRange?.(end, end); } });

  }, [initialText, onPrefillConsumed]);

  // Tools picked from the + menu or the home quick actions sit as a chip at the start of the message box.
  const [tool, setTool] = useState(null);
  // A template picked from the strip under the box while "Create image" is on; removing the chip clears it.
  const [imageStyle, setImageStyle] = useState(null);
  const [stripHidden, setStripHidden] = useState(false);
  useEffect(() => { if (tool !== "image") { setImageStyle(null); setStripHidden(false); } }, [tool]);
  // Thinking effort is saved per chat (Ctrl+Shift+M); a chat without its own level uses the Settings default.
  const [effort, setEffort] = useState({ level: "auto", own: "", default: "auto" });
  useEffect(() => {
    let alive = true;
    if (!bridge?.getChatEffort) return undefined;
    call(bridge, "getChatEffort", chatId || "").then(raw => { const r = parse(raw, {}); if (alive && r?.ok) setEffort({ level: r.level, own: r.own || "", default: r.default || "auto" }); }).catch(() => {});
    return () => { alive = false; };
  }, [bridge, chatId]);
  const chooseEffort = async (level) => {
    const previous = effort;
    setEffort(e => ({ ...e, level: level === "auto" ? e.default : level, own: level === "auto" ? "" : level }));
    const result = parse(await call(bridge, "setChatEffort", chatId || "", level), {});
    if (!result?.ok) { setEffort(previous); showToast?.(result?.error || "The effort level could not be saved."); }
  };
  useEffect(() => {
    const onTool = (event) => {
      const { tool: next = null, text: prefill = "" } = event.detail || {};
      if (next === "file") { chooseFile("all"); return; }
      if (next && !COMPOSER_TOOLS[next]) return;
      setTool(next);
      if (next === "image") setStripHidden(false);
      if (prefill) setText(value => value || prefill);
      requestAnimationFrame(() => { const field = input.current; if (field) { field.focus(); const end = field.value.length; field.setSelectionRange?.(end, end); } });
    };
    const onEffortKey = () => document.querySelector(".effort-chip")?.click();
    window.addEventListener("studio:composer-tool", onTool);
    const onQuote = (event) => {
      const words = event.detail?.text;
      if (!words) return;
      setText((value) => quoteForComposer(words, value));
      requestAnimationFrame(() => { const field = input.current; if (field) { field.focus(); const end = field.value.length; field.setSelectionRange?.(end, end); } });
    };
    window.addEventListener("studio:composer-quote", onQuote);
    window.addEventListener("studio:effort-menu", onEffortKey);
    return () => { window.removeEventListener("studio:composer-tool", onTool); window.removeEventListener("studio:composer-quote", onQuote); window.removeEventListener("studio:effort-menu", onEffortKey); };
  }, []);

  useEffect(() => {

    if (voiceMode || typeof voicePartial !== "string") return;

    setText((value) => {

      const range = voiceRange.current;

      if (range?.partial) {

        const next = value.slice(0, range.start) + voicePartial + value.slice(range.end);

        voiceRange.current = { start: range.start, end: range.start + voicePartial.length, partial: true };

        return next;

      }

      if (!voicePartial) return value;

      const spacer = value && !value.endsWith(" ") ? " " : "";

      const start = value.length + spacer.length;

      const next = `${value}${spacer}${voicePartial}`;

      voiceRange.current = { start, end: next.length, partial: true };

      return next;

    });

    requestAnimationFrame(() => { if (input.current) { input.current.style.height = "auto"; input.current.style.height = `${Math.min(input.current.scrollHeight, 200)}px`; } });

  }, [voicePartial, voiceMode]);

  useEffect(() => {

    if (!voiceEvent || voiceEvent.id === seenVoiceEvent.current) return;

    seenVoiceEvent.current = voiceEvent.id;

    if (voiceMode || voiceEvent.liveSessionId) { onVoiceInserted?.(voiceEvent.id); return; }

    setText((value) => {

      const range = voiceRange.current;

      if (range) {

        const next = value.slice(0, range.start) + voiceEvent.text + value.slice(range.end);

        voiceRange.current = { start: range.start, end: range.start + voiceEvent.text.length, partial: false };

        return next;

      }

      const spacer = value && !value.endsWith(" ") ? " " : "";

      const next = `${value}${spacer}${voiceEvent.text}`;

      voiceRange.current = { start: value.length + spacer.length, end: next.length, partial: false };

      return next;

    });

    setTranscriptOptions((voiceEvent.alternatives || []).filter((option) => option && option !== voiceEvent.text).slice(0, 4));

    requestAnimationFrame(() => { if (input.current) { input.current.style.height = "auto"; input.current.style.height = `${Math.min(input.current.scrollHeight, 200)}px`; input.current.focus(); } });

    const timing=voiceEvent;

    requestAnimationFrame(()=>requestAnimationFrame(()=>bridge?.recordVoiceTiming?.(JSON.stringify({turnId:timing.turnId,stages:{BACKEND_TO_FRONTEND_MS:timing.receivedEpochMs-timing.emittedEpochMs,TEXT_VISIBLE_MS:Date.now()-timing.emittedEpochMs,TOTAL_POST_SPEECH_LATENCY_MS:Date.now()-timing.releasedEpochMs}}))));

    onVoiceInserted?.(voiceEvent.id);

  }, [voiceEvent, onVoiceInserted, voiceMode]);

  const chooseTranscript = (option) => {

    const range = voiceRange.current;

    if (!range) return;

    setText((value) => {

      const next = value.slice(0, range.start) + option + value.slice(range.end);

      voiceRange.current = { start: range.start, end: range.start + option.length };

      return next;

    });

    setTranscriptOptions([]);

    requestAnimationFrame(() => { if (input.current) { input.current.style.height = "auto"; input.current.style.height = `${Math.min(input.current.scrollHeight, 200)}px`; } });

  };

  // Enter while an answer is being written queues the message (text only); it is sent when the answer finishes.
  const [queued, setQueued] = useState(null);
  const queuedRef = useRef(null); queuedRef.current = queued;
  useEffect(() => () => {
    if (!queuedRef.current) return;
    // Leaving this chat before the answer ended: keep the waiting message as this chat's draft instead of losing it.
    const rest = String(draft.current.text || "").trim();
    draft.current = { ...draft.current, text: queuedRef.current.value + (rest ? "\n\n" + rest : "") }; draftDirty.current = false;
    bridge?.savePromptDraft?.(chatId || '', JSON.stringify(draft.current));
    showToast("Your waiting message was kept as a draft in that chat.");
  }, [chatId]);
  useEffect(() => {
    if (busy || !queued) return;
    const item = queued; setQueued(null);
    Promise.resolve(onSend(item.value, [], null)).then(ok => { if (ok === false) setText(current => current || item.value); }).catch(() => setText(current => current || item.value));
  }, [busy, queued]);
  const queueMessage = () => {
    const value = text.trim();
    if (!canQueueMessage({ busy, busyElsewhere, value, attachments: attachment.length, uploads: uploads.length, tool, queued })) return;
    setQueued({ value });
    draft.current = { text: "", attachments: [] }; draftDirty.current = false;
    bridge?.savePromptDraft?.(chatId || '', JSON.stringify(draft.current));
    setText("");
  };

  const send = async () => {

    if (busyElsewhere) return;
    if (busy) { bridge?.stop?.(); return; }

    if (submitting.current) return;
    if (uploads.length) { showToast("Wait for the attachment to finish."); return; }
    // Image requests keep the user's words; the chips and template travel as a structured brief (B2).
    const imageTurn = tool === "image" && !attachment.length;
    // A style template with one attached photo restyles that photo (FLUX edit, no vision model).
    const photoStyle = tool === "image" && !!imageStyle && attachment.length === 1 && /\.(png|jpe?g|webp|bmp)$/i.test(attachment[0]?.path || "");
    const typed = text.trim() || (imageTurn || photoStyle ? "" : attachmentOnlyPrompt(attachment));
    const value = imageTurn ? text.trim() : photoStyle ? (text.trim() || `Restyle this photo as ${imageStyle.title}`) : applyComposerTool(tool, typed);
    const studio = imageTurn ? { brief: imageBriefOptions({ style: imageStyle, level: imageLevel }) } : photoStyle ? { brief: imageBriefOptions({ style: imageStyle }), photo: true } : null;

    if (!value) return;

    submitting.current = true;

    try { if (await onSend(value, attachment, studio) === false) return; }

    finally { submitting.current = false; }

    setTool(null);

    draft.current={text:"",attachments:[]};draftDirty.current=false;

    bridge?.savePromptDraft?.(chatId||'',JSON.stringify(draft.current));

    setText("");

    setAttachment([]);

    voiceRange.current = null;

    setTranscriptOptions([]);

    if (input.current) input.current.style.height = "auto";

  };

  const chooseFile = async (kind = "all") => {

    setAttachMenuOpen(false);

    const raw = await call(bridge, "pickAttachment", kind);

    const selected = typeof raw === "string" ? parse(raw, []) : raw;

    if (Array.isArray(selected)) setAttachment((files) => [...files, ...selected.filter((file) => file?.path && !files.some((old) => old.path === file.path))]);

    else if (selected?.path) setAttachment((files) => [...files, selected]);

  };

  const resize = (event) => { event.target.style.height = "auto"; event.target.style.height = String(Math.min(event.target.scrollHeight, 200)) + "px"; };



  const pasteAlive = useRef(true);
  useEffect(() => { pasteAlive.current = true; return () => { pasteAlive.current = false; }; }, []);
  const handlePaste = (e) => {

    const clipboardData = e.clipboardData || window.clipboardData;

    if (!clipboardData) return;

    // A pasted picture (screenshot, copied image) is attached like a picked file.
    const pictures = [...(clipboardData.items || [])].filter(item => item.kind === "file" && /^image\/(png|jpeg|webp|bmp)$/.test(item.type)).map(item => item.getAsFile()).filter(Boolean);
    if (pictures.length && !clipboardData.getData("text/plain")) {
      e.preventDefault();
      for (const picture of pictures.slice(0, 4)) {
        const id = startUpload({ name: picture.name || "Pasted picture", kind: "PNG", size: picture.size, preview: URL.createObjectURL(picture), progress: 0 });
        const reader = new FileReader();
        reader.onprogress = (ev) => { if (ev.lengthComputable) updateUpload(id, { progress: .8 * ev.loaded / ev.total }); };
        reader.onerror = () => { finishUpload(id, null); showToast("The pasted picture could not be read."); };
        reader.onload = async () => {
          if (!pasteAlive.current) return;
          updateUpload(id, { progress: .9 });
          const result = parse(await call(bridge, "attachPastedImage", String(reader.result || "")), {});
          if (!pasteAlive.current) return;
          finishUpload(id, result?.ok ? result.file : null);
          if (!result?.ok) showToast(result?.error || "The pasted picture could not be attached.");
        };
        reader.readAsDataURL(picture);
      }
      return;
    }

    // A long paste (over 2,000 characters) becomes a "Pasted text" attachment, like a dropped .txt file.
    const longText = clipboardData.getData("text/plain");
    if (isLongPaste(longText) && bridge?.attachPastedText) {
      e.preventDefault();
      const id = startUpload({ name: "Pasted text", kind: "Pasted text", size: new Blob([longText]).size, lines: longText.split("\n").length });
      call(bridge, "attachPastedText", longText).then(raw => {
        const result = parse(raw, {});
        finishUpload(id, result?.ok ? result.file : null);
        if (!result?.ok) { showToast(result?.error || "The pasted text could not be attached."); }
      });
      return;
    }

    const html = clipboardData.getData("text/html");

    const plainText = clipboardData.getData("text/plain");



    let processedText = null;

    if (html && /<(?:ol|ul|li|pre|code|table|h[1-6]|p|blockquote)\b/i.test(html)) {

      try {

        processedText = convertHtmlToMarkdown(html, plainText);

      } catch (err) {

        processedText = plainText;

      }

    }



    let textToInsert = (processedText != null && processedText.trim()) ? processedText : plainText;

    if (textToInsert != null) {

      textToInsert = unwrapOuterPromptEnvelope(textToInsert);
      // Ordinary paste keeps Chromium's native undo/redo and IME editing.
      if (processedText == null && textToInsert === plainText) return;
      e.preventDefault();
      // Rich-text normalization can still participate in the native undo stack.
      if (document.execCommand('insertText', false, textToInsert)) return;

      const textarea = input.current;

      if (textarea) {

        const start = textarea.selectionStart ?? 0;

        const end = textarea.selectionEnd ?? 0;

        const currentVal = textarea.value;

        const nextVal = currentVal.substring(0, start) + textToInsert + currentVal.substring(end);

        setText(nextVal);

        requestAnimationFrame(() => {

          if (textarea) {

            const newPos = start + textToInsert.length;

            textarea.selectionStart = newPos;

            textarea.selectionEnd = newPos;

            resize({ target: textarea });

          }

        });

      } else {

        setText((prev) => prev + textToInsert);

      }

    }

  };



  if (voiceMode || voiceClosing) return <div className={`composer-wrap is-voice${voiceClosing ? " is-ending" : ""} ${className}`}>
    <VoiceOrb state={liveSession?.state} muted={!!liveSession?.muted} closing={voiceClosing}/>
    <VoiceBar session={voiceClosing ? {state:"ended"} : liveSession} transcript={voiceClosing ? "" : (voicePartial || voiceEvent?.text || "")} partial={!voiceClosing && !!voicePartial} onControl={onLiveControl}/>
  </div>;

  return <div className={`composer-wrap ${className}`}>

    <div className={`composer-shell ${expanded?"is-expanded":"is-compact"}${attachment.length?" has-attachments":""}`}>

      {(attachment.length > 0 || uploads.length > 0) && <div className="attachment-strip">{attachment.map((file) => <FilePill key={file.path} file={file} onRemove={() => setAttachment((files) => files.filter((old) => old.path !== file.path))} />)}{uploads.map((file) => <FilePill key={file.id} file={file} onRemove={() => { if (file.preview) URL.revokeObjectURL(file.preview); cancelledUploads.current.add(file.id); setUploads(items => items.filter(item => item.id !== file.id)); }} />)}</div>}

      {queued && <div className="queued-message" role="status"><span className="queued-message-text">Sends when this answer finishes: {queued.value}</span><button type="button" className="secondary-button" onClick={() => { setText(queued.value); setQueued(null); }}>Edit</button></div>}
      <textarea ref={input} value={text} onChange={(e) => { clearVoiceError?.(); if (!voiceActive) voiceRange.current = null; setTranscriptOptions([]); draftDirty.current=true;setText(e.target.value); }} onPaste={handlePaste} onKeyDown={(e) => { if (e.key === "Escape" && tool === "image" && showImageStrip && !stripHidden) { e.preventDefault(); setStripHidden(true); return; } if (e.key === "Backspace" && tool && !text && !e.ctrlKey) { e.preventDefault(); setTool(null); return; } if (e.key === "ArrowUp" && !text && !attachment.length && !uploads.length && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey && !e.nativeEvent.isComposing && onEditLast?.()) { e.preventDefault(); return; } const action = composerKeyAction(e); if (action === "send") { e.preventDefault(); if (!busy) send(); else queueMessage(); } else if (action === "indent") { e.preventDefault(); const textarea = input.current; if (textarea) { const start = textarea.selectionStart ?? 0; const end = textarea.selectionEnd ?? 0; const nextVal = text.substring(0, start) + "    " + text.substring(end); setText(nextVal); requestAnimationFrame(() => { textarea.selectionStart = textarea.selectionEnd = start + 4; }); } } }} placeholder={(tool === "image" && imageStyle ? (attachment.length ? "Add a note for the restyle (optional)…" : "Subject…") : "") || COMPOSER_TOOLS[tool]?.placeholder || (attachment.length ? "Tell Offline Studio what to do with this file…" : "Ask anything")} rows={1} aria-label="Message input" aria-describedby="composer-shortcuts" />

      <div className="composer-toolbar">

        <div className="composer-tools">

          <div className="attach-menu-wrap" ref={attachMenuRef}>

            <IconButton title="Add files and tools" aria-haspopup="menu" aria-controls="composer-attachment-menu" aria-expanded={attachMenuOpen} onClick={() => setAttachMenuOpen((open) => !open)}><Plus size={19} /></IconButton>

            {attachPresence.mounted && <>{attachMenuOpen && <button className="menu-dismiss" aria-label="Close attachment menu" onClick={() => setAttachMenuOpen(false)} />}<div id="composer-attachment-menu" className={"attach-menu plus-menu-panel" + (attachPresence.closing ? " is-closing" : "")} role="menu" aria-label="Add files and tools" {...attachPresence.props}>
              <PlusMenuList onClose={() => { setAttachMenuOpen(false); input.current?.focus(); }} items={[
                {id:"files",label:"Add photos & files",description:"Pictures, PDFs and documents",Icon:PLUS_ICONS.Paperclip,run:()=>chooseFile("all")},
                {id:"recording",label:"Transcribe a recording",description:"Meetings, lectures, voice notes, videos",Icon:PLUS_ICONS.AudioLines,run:()=>chooseFile("audio")},
                {id:"image",label:"Create image",description:"Make a picture on this PC",Icon:PLUS_ICONS.ImagePlus,run:()=>{setAttachMenuOpen(false);setTool("image");input.current?.focus();}},
                {id:"web",label:"Web search",description:"Look it up and cite sources",Icon:PLUS_ICONS.Globe,run:()=>{setAttachMenuOpen(false);setTool("web");input.current?.focus();}},
                {id:"project",label:"Work in a project",description:"Open your projects",Icon:PLUS_ICONS.FolderOpen,run:()=>{setAttachMenuOpen(false);window.dispatchEvent(new CustomEvent("studio:navigate",{detail:"projects"}));}},
                {id:"studio",label:"Image studio",description:"Sizes, detail and seeds",Icon:PLUS_ICONS.WandSparkles,run:()=>{setAttachMenuOpen(false);window.dispatchEvent(new CustomEvent("studio:navigate",{detail:"studio"}));}},
                {id:"knowledge",label:"Ask your files",description:"Search indexed documents",Icon:PLUS_ICONS.BookOpen,run:()=>{setAttachMenuOpen(false);window.dispatchEvent(new CustomEvent("studio:navigate",{detail:"knowledge"}));}},
                ...(onAutoReadChange?[{id:"read",label:"Read answers aloud",description:"Spoken offline when an answer finishes",Icon:PLUS_ICONS.Volume2,checked:autoRead,run:()=>{setAttachMenuOpen(false);onAutoReadChange(!autoRead);}}]:[])
              ]}/>
            </div></>}

          </div>

          {tool && <ToolChip tool={tool} onRemove={() => { setTool(null); input.current?.focus(); }} />}
          {tool === "image" && <StyleChip style={imageStyle} onRemove={() => { setImageStyle(null); input.current?.focus(); }} />}

          {onAgentModeChange && <div className="composer-mode-control" role="group" aria-label="Conversation mode"><button type="button" className="agent-mode-toggle" aria-pressed={agentInfo?.available === true && agentMode} disabled={voiceMode || busy || agentInfo?.available !== true} title={voiceMode ? "End Live Voice before using Agent Mode" : agentInfo?.reason || (agentInfo ? (agentMode ? "Agent on — click to return to chat" : "Local Agent workspace tools") : "Checking local Agent dependencies…")} onClick={() => onAgentModeChange(!agentMode)}><ShieldCheck size={14}/>Agent</button></div>}

          {toolbarExtras}

        </div>

        <div className="composer-actions">
          {!voiceMode && reasoningModel && <EffortMenu value={effort.level} own={effort.own} defaultLevel={effort.default} onChange={chooseEffort} disabled={busy} />}
          {!voiceMode && onAutoReadChange && autoRead && <button type="button" className="auto-read-toggle is-on" aria-pressed={true} onClick={() => onAutoReadChange(false)} title="Answers are read aloud — click to stop" aria-label="Read answers aloud automatically"><Volume2 size={17}/></button>}
          {!voiceMode && <IconButton title={voiceState === "transcribing" ? "Transcribing locally…" : voiceState === "loading" ? "Starting the microphone…" : voiceActive ? "Stop and transcribe" : "Dictate locally with Whisper"} className={voiceState === "listening" ? "voice-active" : "voice-button"} disabled={voiceMode || (busy && !voiceActive) || voiceState === "transcribing"} onClick={() => { clearVoiceError?.(); onVoiceToggle?.(); }}>{voiceState === "listening" ? <MicOff size={18} /> : <Mic size={18} />}</IconButton>}


          {!voiceMode && <button type="button" className="voice-entry" onClick={onLiveVoiceToggle} disabled={busy || voiceActive} title="Start continuous Live Voice" aria-label="Start live voice"><AudioLines size={19} strokeWidth={2.5}/><span className="sr-only">Voice</span></button>}

        <button className={"send-button " + (busy && !busyElsewhere ? "stop-button" : "")} onClick={send} aria-label={busyElsewhere ? "Answering in another chat" : busy ? "Stop generation" : "Send message"} disabled={busyElsewhere || (!busy && !text.trim() && !attachment.length)} title={busyElsewhere ? "Answering in another chat. Send when it finishes." : busy ? "Stop current task" : "Send"}>

          <span key={busy && !busyElsewhere ? "stop" : "send"} className="send-icon-morph" aria-hidden="true">{busy && !busyElsewhere ? <Square size={15} fill="currentColor" /> : <ArrowUp size={18} />}</span>

        </button>

        </div>

      </div>

    </div>

    {!voiceMode && voiceActive && <div className="voice-hint" aria-live="polite">{voiceState === "listening" ? <VoiceInputMeter active/> : <span className="listening-mark" />} {voiceState === "loading" ? "Starting the microphone…" : voiceState === "transcribing" ? "Transcribing locally…" : "Listening locally · select the microphone to finish"} <button type="button" onClick={()=>bridge?.cancelVoiceInput?.()}>Cancel</button></div>}

    {!voiceMode && voiceState === "completed" && <div className="voice-hint" aria-live="polite">Transcription added to the message field.</div>}

    {transcriptOptions.length > 0 && <div className="voice-alternatives"><span>Other recognized phrases</span>{transcriptOptions.map((option) => <button key={option} type="button" onClick={() => chooseTranscript(option)}>{option}</button>)}</div>}

    {voiceError && !voiceMode && <div className="voice-error">{voiceError}</div>}

    {tool === "image" && showImageStrip && !stripHidden && !voiceMode && <ImageTemplateStrip selected={imageStyle} onClose={() => { setStripHidden(true); input.current?.focus(); }} onPick={t => { setImageStyle(s => (s?.id === t.id ? null : t)); input.current?.focus(); }} />}

    <div className="sr-only" id="composer-shortcuts">Press Enter to send, Shift + Enter for a new line.</div>

  </div>;

}



const PROMPT_MODE_OPTIONS = [

  ["creative", "Creative (recommended)"],

  ["smart_enhance", "Enhance details"],

  ["original", "Use my words as written"]

];

const QUALITY_PRESET_OPTIONS = [

  ["balanced", "Balanced (default)"],

  ["quality", "Best quality · slower"],

  ["fast", "Fast · quick drafts"]

];

const IMAGE_FORMAT_OPTIONS = [

  ["png", "PNG · lossless"],

  ["jpeg", "JPEG · smaller file"]

];

const CHAT_BACKEND_OPTIONS = [

  ["bundled", "Offline Studio · built-in local engine"]

];

const HARDWARE_PROFILE_OPTIONS = [

  ["eco", "Eco · lightest on memory"],

  ["balanced", "Balanced (recommended)"],

  ["performance", "Performance · longest conversations"],

  ["custom", "Custom · you choose each setting"]

];

// PARITY A1: Settings > Unload after idle (seconds; 0 = never). Balanced mode only.
const IDLE_UNLOAD_OPTIONS = [[0, "Never"], [90, "90 seconds"], [600, "10 minutes"], [1800, "30 minutes"], [3600, "1 hour"]];
// A value saved before the preset list (or typed in settings.json) stays selectable instead of showing blank.
export function idleUnloadOptions(current) {
  const n = Number(current);
  if (current === "" || current == null || !Number.isFinite(n) || IDLE_UNLOAD_OPTIONS.some(([v]) => v === n)) return IDLE_UNLOAD_OPTIONS;
  return [...IDLE_UNLOAD_OPTIONS, [n, `${n} seconds`]].sort((x, y) => x[0] - y[0]);
}
const LIFECYCLE_OPTIONS = [

  ["balanced", "Balanced · recommended"],

  ["fast", "Fast · keeps the model ready"],

  ["low_ram", "Low memory · frees memory after each answer"]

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

const VAD_OPTIONS = [

  ["low", "Low · detect quieter speech"],

  ["medium", "Balanced"],

  ["high", "High · reduce background noise"]

];

const TRANSCRIPTION_MODE_OPTIONS = [

  ["streaming", "Full transcript"],

  ["final", "Final sentence only"]

];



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



const SettingsDialog = memo(function SettingsDialog({ bridge, open, setOpen, theme, setTheme, busy, modelHealth, setModelHealth, initialSection = "Chat", onOpenChat }) {

  const [settingsSearch,setSettingsSearch]=useState("");
  const [settings, setSettings] = useState({});
  const settingsSavedSnapshot=useRef(null);
  const settingsDirty=settingsSavedSnapshot.current!==null&&JSON.stringify(settings)!==settingsSavedSnapshot.current;

  const [voiceDevices, setVoiceDevices] = useState([]);

  const [speech, setSpeech] = useState({});

  const [speechError, setSpeechError] = useState("");

  const [saved, setSaved] = useState(false);

  const [loadingSettings, setLoadingSettings] = useState(false);

  const [settingsAvailable, setSettingsAvailable] = useState(false);
  const [slowLoad, setSlowLoad] = useState(false);

  const [savingSettings, setSavingSettings] = useState(false);

  const [settingsError, setSettingsError] = useState("");

  const [settingsNotice, setSettingsNotice] = useState("");

  const [discardPrompt, setDiscardPrompt] = useState(false);

  const [settingsReload, setSettingsReload] = useState(0);

  const [activeSection, setActiveSection] = useState("Chat");
  useEffect(() => { if (open) diagNav("settings/" + activeSection); }, [activeSection, open]);

  const [memories, setMemories] = useState([]);

  const [newMemory, setNewMemory] = useState("");

  const [loadingMemories, setLoadingMemories] = useState(false);

  const themeAtOpen = useRef(theme);

  const settingsPage = useRef(null);
  const settingsPopup = useRef(null);

  useEffect(() => { if (open) {themeAtOpen.current = theme;setSettingsSearch("");} }, [open]);

  useEffect(() => { if (settingsPage.current) settingsPage.current.scrollTop = 0; }, [activeSection]);

  useEffect(() => { if (!open) return;

    let active = true;

    setActiveSection(SETTINGS_MERGED[initialSection] || (SETTINGS_SECTIONS.some(([id]) => id === initialSection) ? initialSection : "Chat"));

    // E6: values read on idle (below) stay on screen while they refresh, so opening does not reflow mid-animation.
    setLoadingSettings(true); if (!settingsSavedSnapshot.current) setSettingsAvailable(false); setSettingsError(""); setSettingsNotice(""); setSaved(false);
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

  };

  useEffect(() => {

    if (open && activeSection === "Memory") {

      loadMemories();

    }

  }, [open, activeSection]);

  const addMemoryItem = async (e) => {

    e.preventDefault();

    if (!newMemory.trim()) return;

    await call(bridge, "addMemory", newMemory.trim(), "instruction");

    setNewMemory("");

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

    setSaved(false); setSettingsNotice("");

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

    setSavingSettings(true); setSaved(false); setSettingsError(""); setSettingsNotice("");

    try {

      // Internet & privacy saves itself through the intelligence settings; never resend a stale copy here.
      const { intelligence_mode: _mode, research_permission: _permission, ...rest } = settings;
      const requested = { ...rest, theme };

      const persisted = await saveSettingsConfirmed(bridge, requested);

      const adjusted = Object.keys(requested).some(key => JSON.stringify(requested[key]) !== JSON.stringify(persisted[key]));

      settingsSavedSnapshot.current=JSON.stringify(persisted);setSettings(current=>JSON.stringify(current)===sentJson?persisted:current);autoFailed.current=null;

      if (["dark", "light"].includes(persisted.theme)) { setTheme(persisted.theme); writeTheme(persisted.theme); themeAtOpen.current = persisted.theme; }

      setSaved(true);

      setSettingsNotice(adjusted ? "Saved on this PC. Runtime-adjusted values are shown below." : "All changes saved on this PC.");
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

        <div className="dialog-top"><button type="button" disabled={savingSettings} className="settings-back" aria-label="Close settings" title="Close settings (Esc)" onClick={() => requestSettingsClose(false)}><ArrowLeft size={16} aria-hidden="true" /><span>Back to app</span></button><div><Dialog.Title className="dialog-title">Settings</Dialog.Title><Dialog.Description className="visually-hidden">Manage models, voice, appearance and local data.</Dialog.Description></div></div>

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

              {field("Performance profile", "model_lifecycle_mode", { options: LIFECYCLE_OPTIONS, hint: "Balanced frees memory when you stop chatting. Fast keeps the model ready. Low memory frees it after every answer." })}


              {settings.model_lifecycle_mode !== "low_ram" && field("Load model at startup", "model_warm_start", { toggle: ["on", "off", "on"], hint: "Loads the chat model in the background so the first answer starts without a wait. When off, it loads with your first message." })}
              {(settings.model_lifecycle_mode || "balanced") === "balanced" && field("Unload after idle", "model_keepalive_seconds", { options: idleUnloadOptions(settings.model_keepalive_seconds), hint: "How long the chat model stays loaded after your last answer. Never keeps it ready but holds its memory." })}

              {field("Default thinking effort", "reasoning_mode", {options:[["auto","Auto · chosen per question"],["off","Off · answer straight away"],["low","Low"],["medium","Medium"],["high","High · thinks longer"]],hint:"New chats start here. Change one chat with the effort menu (Ctrl Shift M). Some models only think longer on High."})}

              <SettingsDisclosure title="Model files (advanced)" hint="Engine, file paths, context size and processor placement.">

              {field("Chat engine", "chat_backend", { options: CHAT_BACKEND_OPTIONS, hint: "Runs the chosen model with the engine built into Offline Studio." })}

              {field("Model file", "gpt_oss_gguf", { browseKind: "file", hint: "The model file on this computer." })}

              {field("Hardware profile", "hardware_profile", { options: HARDWARE_PROFILE_OPTIONS, hint: "How much memory and processor the assistant may use." })}

              {field("Context window", "chat_context", { type: "number", max: 4096, hint: "How much of the conversation the model reads at once. Up to 4096 tokens." })}

              {field("Chat compute placement", "chat_gpu", {options:[["auto","Automatic GPU placement"],["cpu","Processor only"]],hint:"Processor only is slower but works without a graphics card."})}
              {field("Chat engine", "chat_engine", {options:[["auto","Automatic"],["bundled","Built-in (NVIDIA or processor)"],["vulkan","Vulkan (AMD or Intel graphics)"]],hint:"Automatic uses Vulkan only on AMD or Intel graphics, after its download in Model Manager."})}

              {field("System prompt file", "chat_system_prompt_path", { browseKind: "file", hint: "A Markdown file that sets how the assistant behaves." })}

              </SettingsDisclosure>


            </section>}


            {activeSection === "Model Manager" && <ModelManager bridge={bridge} busy={busy} onHealth={setModelHealth} onSelection={value=>setSettings(old=>({...old,chat_backend:value.chat_backend,gpt_oss_gguf:value.gpt_oss_gguf,chat_model:value.chat_model}))} />}

            {activeSection === "Voice Input" && <section className="settings-section"><div className="section-kicker"><Mic size={15} /> Local Whisper speech to text</div>

              {field("Whisper model file", "voice_model_path", { browseKind: "file", hint: "Leave empty to use the built-in speech model. It stays loaded after the first use." })}

              {field("Language", "voice_language", { options: LANGUAGE_OPTIONS, hint: "Choose a speech language or enable automatic detection for multilingual recordings." })}

              {field("Microphone", "voice_device", { options: [["", "Default system microphone"], ...voiceDevices.map((device) => [device.id, device.name])], hint: voiceDevices.length ? "Microphones are captured by the local app and never uploaded." : "The default input is used if Windows does not expose named devices yet." })}

              {field("Wake word", "wake_word", { toggle: ["on", "off"], value: settings.wake_word === "on" ? "on" : "off", onChange: (name, next) => { update(name, next); bridge?.setWakeWord?.(next === "on", () => {}); }, hint: "Say “Hey Studio” to talk to the Assistant, and “stop” to end. Listening stays on this computer." })}

              {field("Names and words", "voice_vocabulary", { placeholder: "e.g. Karan Aujla, Antigravity", hint: "Optional. Open apps and common names are recognized automatically; add any other names here, separated by commas." })}

              {field("Speech detection sensitivity", "voice_vad_sensitivity", { options: VAD_OPTIONS, hint: "How loud speech must be to count. Choose High in a noisy room." })}

              {field("Pause before reply", "voice_end_silence", { options: END_SILENCE_OPTIONS, hint: "How long you can pause before your turn is sent. In a voice conversation you can also hold the space bar while you talk and let go to send." })}

              {field("Transcription mode", "voice_transcription_mode", { options: TRANSCRIPTION_MODE_OPTIONS, hint: "Your voice is turned into text on this computer before anything is sent to the chat." })}

            </section>}

            {activeSection === "Read Aloud" && <section className="settings-section">

              <div className="section-kicker"><Volume2 size={15}/> Offline read aloud</div>

              

              <label className="setting-field"><span className="field-label">Voice engine</span><ThemedSelect label="Voice engine" value={speech.provider || "kokoro"} onChange={provider=>setSpeechPreference({provider})} options={[["kokoro", `Kokoro · natural local voice${!speech.kokoroInstalled ? " · assets missing" : ""}`, !speech.kokoroInstalled], ["sapi", "Windows · installed system voices"]]} /></label>

              <label className="setting-field"><span className="field-label">Reading speed</span><ThemedSelect label="Reading speed" value={String(speech.speed || 1)} onChange={speed=>setSpeechPreference({speed:Number(speed)})} options={[.75,1,1.25,1.5,1.75,2].map(v=>[String(v),`${v}×`])} /></label>

              <div className="voice-list-head"><span className="field-label">Voice</span><small>Used for read aloud and voice conversations. Preview plays a short sample.</small></div>
              <div className="voice-list" role="list" aria-label="Installed voices">{(speech.voiceOptions || []).map(voice=><div className={(speech.defaultVoice || speech.voice)===voice.id ? "voice-option is-selected" : "voice-option"} key={voice.id} role="listitem"><label><input type="radio" name="default-speech-voice" checked={(speech.defaultVoice || speech.voice)===voice.id} onChange={()=>setSpeechPreference({voice:voice.id})}/><span>{voice.label}</span></label>{speech.provider==="kokoro" && <button type="button" title={`Preview ${voice.label}`} onClick={async()=>{const result=parse(await call(bridge,"previewVoice",voice.id),{});setSpeechError(result.ok ? "" : result.error);}}><Play size={13}/> Preview</button>}</div>)}</div>

              {["loading","speaking","paused"].includes(speech.state) && <div className="voice-preview-controls"><span>{speech.state==="loading" ? "Preparing voice…" : "Voice preview / playback"}</span><button type="button" title={speech.state==="paused" ? "Resume speech" : "Pause speech"} onClick={()=>bridge?.controlSpeech?.(speech.state==="paused" ? "resume" : "pause")}>{speech.state==="paused" ? <Play size={14}/> : <Pause size={14}/>}</button><button type="button" title="Stop speech" onClick={()=>bridge?.controlSpeech?.("stop")}><Square size={14}/></button></div>}

              {speechError && <p role="alert" className="speech-error">{speechError}</p>}

              <p className="voice-description">The first playback takes a moment while the voice loads.</p>

            </section>}

            {activeSection === "Memory" && <section className="settings-section memory-section"><MemoryControls bridge={bridge}/><div className="section-kicker"><Layers size={15} /> Local memory & personalization</div>

              <div className="model-placement-note"><strong>Personal instructions</strong><small>Offline Studio references saved instructions and personal preferences locally across all conversations on this PC.</small></div>

              <form className="memory-form" onSubmit={addMemoryItem}>

                <input className="memory-input" aria-label="New memory" value={newMemory} onChange={(e) => setNewMemory(e.target.value)} placeholder="E.g., 'Prefer concise responses' or 'Always format code in Python'…" />

                <button type="submit" className="primary-button" disabled={!newMemory.trim()}>Add memory</button>

              </form>

              <div className="memory-list">

                {memories.length > 0 ? memories.map((m) => <div key={m.id} className="memory-item">

                  <div className="memory-text">{m.text}</div>

                  <span className="memory-badge">{m.category || "instruction"}</span>

                  <button type="button" className="history-action-btn delete" onClick={() => deleteMemoryItem(m.id)} title="Delete memory"><Trash2 size={14} /></button>

                </div>) : <div className="memory-empty">{loadingMemories ? "Loading memories…" : "No memories stored yet. Add custom instructions above."}</div>}

              </div>

              {memories.length > 0 && <div className="memory-danger-row"><button type="button" className="clear-memories-btn" onClick={clearAllMemoryItems}>Clear all memories</button></div>}

            </section>}

            {activeSection === "Model Manager" && <section className="settings-section" id="settings-model-files"><SettingsDisclosure title="Model files (advanced)" hint="Vision, projector, image model, VAE and engine paths.">



              {field("Vision model file", "vision_model", { browseKind: "file", hint: "Reads images and scanned PDF pages." })}

              {field("Vision projector", "vision_projector", { browseKind: "file", hint: "The matching projector file for the vision model." })}

              {field("Vision context window", "vision_context", { type: "number", hint: "4096 suits an 8 GB graphics card. The model unloads after image reading." })}

              {field("Image model", "flux_model", { browseKind: "file", hint: "The model that draws new images." })}

              {field("Image text encoder", "flux_encoder", { browseKind: "file", hint: "Turns your prompt into something the image model understands." })}

              {field("Image VAE", "flux_vae", { browseKind: "file", hint: "Turns the drawing into the final pixels." })}

              {field("Image engine (sd-cli)", "sd_cli", { browseKind: "file", hint: "The bundled image engine." })}

            </SettingsDisclosure></section>}

            {activeSection === "Model Manager" && <section className="settings-section settings-diagnostics"><SettingsDisclosure title="Diagnostics" hint="Test & benchmark, test local vision + OCR, and free up memory."><ModelStatusSection modelHealth={modelHealth} busy={busy} bridge={bridge} /></SettingsDisclosure></section>}
            {activeSection === "Compute & RAM" && <section className="settings-section"><div className="section-kicker"><Activity size={15} /> Image compute</div>

              {field("Compute backend", "flux_backend", { options: BACKEND_OPTIONS, hint: "Automatic selects an available accelerator. NVIDIA CUDA uses your NVIDIA graphics card." })}

              {field("Image memory profile", "flux_memory", { options: MEMORY_PROFILE_OPTIONS, hint: "Memory safe uses the GPU for computation while keeping model weights on disk; recommended for 8 GB VRAM." })}

              {field("Processor threads", "flux_threads", { type: "number", placeholder: "Automatic", hint: "Leave empty or 0 to let the app choose." })}

            </section>}

            {activeSection === "Internet" && <section className="settings-section"><div className="section-kicker"><Globe size={15} /> Internet & privacy</div><InternetSettings bridge={bridge}/></section>}
            {activeSection === "Email" && <section className="settings-section"><div className="section-kicker"><Mail size={15} /> Email account</div><EmailAccountSettings bridge={bridge}/></section>}
            {activeSection === "Image Generation" && <section className="settings-section"><div className="section-kicker"><FileImage size={15} /> Image generation & intelligence</div>

              {field("Prompt style", "image_prompt_mode", { options: PROMPT_MODE_OPTIONS, hint: "How much the assistant adds to your prompt before drawing." })}

              {field("Detail level", "flux_detail_level", { options: DETAIL_LEVELS.map(([id, name, tip]) => [id, name + " · " + tip]), hint: "Size and detail for new images. A size written in the prompt (4k, 1080p) still wins, and \"highly / extremely detailed\" in a prompt raises it." })}

              {field("Quality", "flux_quality_preset", { options: QUALITY_PRESET_OPTIONS, hint: "Higher quality takes longer." })}

              <div className="field-grid">{field("Image format", "image_output_format", { options: IMAGE_FORMAT_OPTIONS })}{field("JPEG quality", "image_jpeg_quality", { type: "number", disabled: !String(settings.image_output_format || "png").toLowerCase().startsWith("jp"), placeholder: "Default: 96", hint: String(settings.image_output_format || "png").toLowerCase().startsWith("jp") ? "90–100 looks best." : "Used only when the format is JPEG." })}</div>

              <div className="field-grid">{field("Default width", "flux_width", { type: "number", placeholder: "Default: 1024" })}{field("Default height", "flux_height", { type: "number", placeholder: "Default: 1024" })}</div>

              {field("Image save folder", "image_output_directory", { browseKind: "directory", placeholder: "Default: the app's images folder" })}

            </section>}

            {activeSection === "Enhancement" && <section className="settings-section"><div className="section-kicker"><ImagePlus size={15} /> Image enhancement</div>

              {field("Upscaler model", "flux_upscaler", { browseKind: "file", hint: "Optional local model used for requested 4K output and image enhancement." })}

              {field("Enhancement passes", "upscale_repeats", { type: "number", placeholder: "Default: 1", hint: "One pass is enough for 4K. You can run up to 4." })}

            </section>}

            {activeSection === "Backup & Diagnostics" && <RecoverySettings bridge={bridge} settings={settings} update={update} busy={busy}/>}
            {activeSection === "Data" && <DataControls bridge={bridge} busy={busy} onOpenChat={onOpenChat}/>}

            {activeSection === "Desktop" && <DesktopPreferences bridge={bridge} />}
            {activeSection === "Diagnostics" && <DiagnosticsPreferences bridge={bridge} />}
            {activeSection === "Appearance" && <><AppearancePreferences bridge={bridge} themeControl={<ThemeSegment bare tiles onTheme={r=>{setTheme(r);writeTheme(r);themeAtOpen.current=r;preferenceRequest(bridge,"saveAppearancePreferences",JSON.stringify({theme:r})).catch(()=>{});}}/>} onSaved={p=>{setSettings(v=>({...v,...p}));if(settingsSavedSnapshot.current!==null){try{settingsSavedSnapshot.current=JSON.stringify({...JSON.parse(settingsSavedSnapshot.current),...p});}catch{}}if(["dark","light"].includes(p.theme)&&readUI("themeMode",null)!=="auto"){writeUI("themeMode",p.theme);window.dispatchEvent(new Event("offline-studio-display"));}setTheme(p.theme);writeTheme(p.theme);themeAtOpen.current=p.theme;}}/></>}

            </fieldset>

          </div>

        </div>

        <div className="dialog-footer"><span className={`local-footnote autosave-state${settingsError ? " is-error" : ""}`} role="status">{savingSettings || settingsDirty ? <><LoaderCircle size={14} className="spin" />Saving…</> : settingsError ? "Not saved: fix the value above" : <><ShieldCheck size={14} />Saved automatically</>}</span><div className="footer-actions"><button type="button" disabled={savingSettings} className="secondary-button" onClick={() => requestSettingsClose(false)}>Done</button></div></div>

        {discardPrompt && <div className="settings-discard-prompt" role="alertdialog" aria-modal="true" aria-labelledby="discard-settings-title"><div className="settings-discard-card"><strong id="discard-settings-title">Discard unsaved changes?</strong><p>Your saved preferences will remain unchanged.</p><div><button type="button" className="secondary-button" onClick={() => setDiscardPrompt(false)}>Keep editing</button><button type="button" className="primary-button" onClick={() => { setDiscardPrompt(false); setOpen(false); }}>Discard changes</button></div></div></div>}

      </Dialog.Popup>

    </Dialog.Portal>

  </Dialog.Root>;

});



function releaseVoiceCapture(captureRef, expectedSession = null) {

  const active = captureRef.current;

  const session = expectedSession && active !== expectedSession ? expectedSession : active;

  if (!expectedSession || active === expectedSession) captureRef.current = null;

  if (!session) return;

  try { if (session.node) { session.node.port.onmessage = null; session.node.disconnect(); } } catch {}

  try { session.source?.disconnect(); } catch {}

  try { session.silent?.disconnect(); } catch {}

  // Live Voice keeps one warm microphone stream for the whole session (no per-turn restart).
  try { if (!session.sharedStream) session.stream?.getTracks?.().forEach((track) => track.stop()); } catch {}

  try { if (session.context && session.context.state !== "closed") session.context.close(); } catch {}

  try { if (session.workletUrl) URL.revokeObjectURL(session.workletUrl); } catch {}

}



function App() {

  const bridge = useDesktopBridge();

  useEffect(() => { document.title = PRODUCT_NAME; }, []);
  const presentation=usePresentation(bridge);
  const [inspectorOpen,setInspectorOpen]=useState(false);
  const [commandOpen,setCommandOpen]=useState(false);

  const [agentMode, setAgentMode] = useState(false);
  // Agent turned on by the smart router (not the Agent desk) lasts for that one job only.
  const autoAgentRef = useRef(false);
  const [mcpManagerOpen, setMcpManagerOpen] = useState(false);

  const [agentInfo, setAgentInfo] = useState(null);

  const [agentError, setAgentError] = useState("");

  const agentRequest = async (method, ...args) => parse(await call(bridge, method, ...args), null);

  useEffect(() => { if (bridge?.getAgentStatus) agentRequest("getAgentStatus").then(setAgentInfo); }, [bridge]);

  useEffect(() => { if (agentInfo && agentInfo.available !== true) setAgentMode(false); }, [agentInfo]);

  const [chats, setChats] = useState([]);
  // PARITY D2/D3: skeleton until the first list arrives; rows new since then slide in; a deleted row collapses first.
  const [chatsLoaded, setChatsLoaded] = useState(false);
  const [removingChatId, setRemovingChatId] = useState("");
  const seenChatIds = useRef(null);

  const [chatId, setChatId] = useState("");
  const navigationEpoch=useRef(0);
  const chatNavigationPending=useRef(false);
  const nativeBusy=useRef(false);

  const [editingChatId, setEditingChatId] = useState(null);

  const [editingTitle, setEditingTitle] = useState("");

  const pendingChatRename = useRef(null);
  const [branchHint, setBranchHint] = useState(null);
  const [titleEditing, setTitleEditing] = useState(false);
  const pendingTitleRename = useRef(false);

  const [selectingChats, setSelectingChats] = useState(false);

  const [selectedChatIds, setSelectedChatIds] = useState([]);

  const [trashMode, setTrashMode] = useState(false);

  const [trashedChats, setTrashedChats] = useState([]);

  const [messages, setMessages] = useState([]);
  // Long chats mount only their most recent messages; "Show earlier messages" adds more (each one is a full
  // markdown render, so a 600-message chat no longer parses all of them on open).
  const [renderCount, setRenderCount] = useState(CHAT_RENDER_WINDOW);

  const [query, setQuery] = useState("");
  const [filterOpen, setFilterOpen] = useState(false); // E4: the sidebar filter opens from the search icon, Ctrl F or Edit > Find
  const openFind = () => { setSidebarOpen(true); setFilterOpen(true); window.setTimeout(() => document.getElementById("history-filter")?.focus(), 60); };

  const [searchIds,setSearchIds]=useState(null);

  const [savedResponses,setSavedResponses]=useState(null);

  // Read when a reply ends, so the Settings ▸ Desktop switch applies at once.
  const notifyRef={get current(){return readNotifyDone();}};

  useEffect(()=>{let active=true;const timer=setTimeout(async()=>{if(!query.trim()){setSearchIds(null);return;}const ids=parse(await call(bridge,'searchConversations',query),[]);if(active)setSearchIds(ids);},180);return()=>{active=false;clearTimeout(timer);};},[bridge,query]);

  const [busy, setBusy] = useState(false);
  // Navigation while answering: the chat the running task belongs to (null when idle).
  const [busyChatId, setBusyChatId] = useState(null);

  const [status, setStatus] = useState("Local models idle");
  const [research, setResearch] = useState(null);  // live web-search steps before the answer starts
  const [assistantCards, setAssistantCards] = useState([]);
  const [assistantRuns, setAssistantRuns] = useState(readAssistantHistory);
  // Finished Assistant conversations survive a restart; live runs are never stored.
  useEffect(() => { writeAssistantHistory(assistantRuns); }, [assistantRuns]);
  const [assistantSettings, setAssistantSettings] = useState({autoLowRisk: true});

  const [modelHealth, setModelHealth] = useState({});
  const [ramReminderDismissed, setRamReminderDismissed] = useState(false);
  // Free RAM dips for a moment while the app itself loads a model (measured 0.1 GB on zx, 2.3 GB at the lowest
  // one-minute sample of the same run). Warn only when a fresh reading 15 s later is still low: the status kept
  // from the load is not re-read on its own (zy showed 0.3 GB while Windows had 3.6 GB free).
  const isLowRam = bytes => Number(bytes) > 0 && Number(bytes) < 512 * 1024 * 1024;
  const lowRam = isLowRam(modelHealth.freeRamBytes);
  const [lowRamLasting, setLowRamLasting] = useState(false);
  useEffect(() => {
    if (!lowRam) { setLowRamLasting(false); return; }
    let alive = true;
    const timer = setTimeout(async () => {
      const raw = await call(bridge, "getModelStatus").catch(() => null);
      const fresh = typeof raw === "string" ? parse(raw, {}) : raw;
      if (!alive || !fresh || typeof fresh !== "object") return;
      setModelHealth(fresh);
      setLowRamLasting(isLowRam(fresh.freeRamBytes));
    }, 15000);
    return () => { alive = false; clearTimeout(timer); };
  }, [lowRam, bridge]);

  const [attachment, setAttachment] = useState([]);

  const [settingsOpen, setSettingsOpen] = useState(false);

  const [settingsSection, setSettingsSection] = useState("Chat");

  const [theme, setTheme] = useState(readTheme);
  const [userName, setUserName] = useState("");

  const [sidebarOpen, setSidebarOpen] = useUIState("sidebarOpen",innerWidth>=1100);
  const [aboutOpen,setAboutOpen]=useState(false);
  const [helpTopic,setHelpTopic]=useState("");
  // First-run welcome: opens once by itself on a fresh install (no conversations yet); Help > Welcome tour reopens it.
  const [welcomeOpen,setWelcomeOpen]=useState(false);const welcomeShown=useRef(false);
  useEffect(()=>{if(!welcomeShown.current&&shouldWelcome(presentation,chats,chatsLoaded)){welcomeShown.current=true;setWelcomeOpen(true);}},[presentation,chats,chatsLoaded]);
  const [statusBarHidden,setStatusBarHidden]=useState(()=>presentation.ui_status_bar==="hidden");
  useEffect(()=>{setStatusBarHidden(presentation.ui_status_bar==="hidden");},[presentation.ui_status_bar]);
  const [temporary,setTemporary]=useState(false);
  const temporaryRef=useRef(false), tempChatRef=useRef("");
  const [sidebarProjects,setSidebarProjects]=useState([]);
  const [requestedProject,setRequestedProject]=useState("");
  const [documentsView,setDocumentsView]=useState("documents");
  const [shortcutsOpen,setShortcutsOpen]=useState(false);
  useEffect(()=>{if(presentation.ui_sidebar==="collapsed")setSidebarOpen(false);},[presentation.ui_sidebar]);
  // A narrow window closes the sidebar; widening it again brings it back if the narrow width closed it (2026-11-30
  // sweep: after a half-screen snap the saved state kept it collapsed at full width). A user's own collapse stays; the flag is kept across restarts.
  const sidebarOpenRef=useRef(sidebarOpen);sidebarOpenRef.current=sidebarOpen;
  useEffect(()=>{const narrow=matchMedia("(max-width: 1099px)");const changed=()=>{const closedByWidth=readUI("sidebarClosedByWidth",false);if(narrow.matches){if(sidebarOpenRef.current&&!closedByWidth)writeUI("sidebarClosedByWidth",true);setSidebarOpen(false);}else if(closedByWidth){writeUI("sidebarClosedByWidth",false);setSidebarOpen(true);}};narrow.addEventListener("change",changed);changed();return()=>narrow.removeEventListener("change",changed);},[]);
  useEffect(()=>{if(agentMode&&presentation.ui_inspector==="contextual")setInspectorOpen(true)},[agentMode,presentation.ui_inspector]);
  useEffect(()=>{setTheme(presentation.theme);writeTheme(presentation.theme)},[presentation.theme]);

  const [activeView, setActiveView] = useUIState("route","chat");

  const activeViewRef=useRef("chat");activeViewRef.current=activeView;
  useEffect(()=>{if(!settingsOpen)diagNav("view:"+activeView);},[activeView,settingsOpen]);
  useEffect(()=>{if(activeView==="studio"||activeView==="images")loadLibrary(false);},[activeView,bridge]);
  useEffect(()=>{if(activeView!=="assistant")return;call(bridge,"assistantSettings").then(raw=>{const s=parse(raw,{});if(s&&typeof s==="object")setAssistantSettings({autoLowRisk:s.autoLowRisk!==false,speakReplies:s.speakReplies!==false});});},[activeView]);

  const [composerPrefill, setComposerPrefill] = useState("");
  // The Images page sends its request straight away; other prefills only fill the message box.
  const [composerAutoSend, setComposerAutoSend] = useState(false);

  const [libraryImages, setLibraryImages] = useState([]);

  const [libraryLoading, setLibraryLoading] = useState(false);

  const libraryLoadedRef = useRef(false);
  // Visits reuse the list; generation, library events and Refresh reload it (each call site passes nothing = force).
  const loadLibrary = useCallback(async (force = true) => {
    // No bridge yet: do not mark the list loaded, or later visits would keep the empty first result.
    if (!bridge) return;
    if (!force && libraryLoadedRef.current) return;
    libraryLoadedRef.current = true;

    setLibraryLoading(true);

    try {

      let raw; try { raw = await call(bridge, "getLibraryImages"); } catch (error) { libraryLoadedRef.current = false; throw error; }

      const list = parse(raw, null);
      if (!Array.isArray(list)) libraryLoadedRef.current = false;
      setLibraryImages(Array.isArray(list) ? list : []);

    } finally {

      setLibraryLoading(false);

    }

  }, [bridge]);

  const [voiceState, setVoiceState] = useState("idle");

  const [localReminders,setLocalReminders]=useState([]);

  const [requestedRecolor,setRequestedRecolor]=useState(null);

  const [voiceMode,setVoiceMode]=useState(false);
  const [autoRead,setAutoReadState]=useState(()=>readUI("autoRead",false)===true);
  const setAutoRead=useCallback(on=>{setAutoReadState(on);writeUI("autoRead",!!on);if(!on)call(bridge,"controlSpeech","stop").catch(()=>{});},[bridge]);
  const autoReadPrev=useRef({busy:false,id:""});

  const [liveVoiceState,setLiveVoiceState]=useState("idle");
  const [liveSession,setLiveSession]=useState({state:"idle",active:false});
  const liveSessionRef=useRef({state:"idle",active:false});
  const warmMicRef=useRef(null), bargeInRef=useRef(null), bargeTimingRef=useRef(null), spokeThisTurnRef=useRef(false), speechOutputRef=useRef(null), pushToTalkRef=useRef(false);

  const [globalSpeech,setGlobalSpeech]=useState({});

  const [autoEnd,setAutoEnd]=useState(true);

  const voiceOptions=useRef({enabled:false,autoEnd:true,pending:false,spoken:new Set()});

  const voiceModeTransition = useRef(false);
  // "Hey Studio": a background listener while Live Voice is off; see wakeWord.js.
  const [wakeEnabled,setWakeEnabled]=useState(false);
  const [wakeRestart,setWakeRestart]=useState(0);
  // Live Screen: the Assistant may look at the screen when asked (memory only; off at every launch).
  const [liveScreenOn,setLiveScreenOn]=useState(false);
  const toggleLiveScreen=async()=>{ const r=parse(await call(bridge,"setLiveScreen",!liveScreenOn),{}); if (r && typeof r.enabled==="boolean") setLiveScreenOn(r.enabled); };
  const wakeRef=useRef({listener:null,starting:false,inFlight:null,pending:[],carry:null,seq:0,inSession:false,followTimer:null,flightTimer:null});
  const wakeResultRef=useRef(null);

  voiceOptions.current.enabled=voiceMode; voiceOptions.current.autoEnd=autoEnd;

  const [voicePartial, setVoicePartial] = useState(null);

  const [voiceEvent, setVoiceEvent] = useState(null);

  const [voiceError, setVoiceError] = useState("");

  const [dragActive, setDragActive] = useState(false);
  const [editRequest, setEditRequest] = useState({ id: null, nonce: 0 });

  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  // F5: a reply with no output after 30 s says so and offers Stop rather than a silent spinner.
  const slowReply = useSlow(busy && !messages.some((m) => m.status || (m.streaming && String(m.content || "").trim())), 30000);

  const [lightboxData, setLightboxData] = useState(null);

  const handleOpenLightbox = useCallback((path, dimensions, prompt = "") => setLightboxData({ path, dimensions, prompt }), []);

  const [showScrollBottom, setShowScrollBottom] = useState(false);

  const scrollViewport = useRef(null);

  const keepAtBottom = useRef(true);  const pendingScrollRestore = useRef(null);  const lastScrollTop = useRef(0);

  const scrollToBottom = () => {

    keepAtBottom.current = true;

    setShowScrollBottom(false);

    const viewport = scrollViewport.current;

    if (viewport) {

      const reduceMotion = document.documentElement.dataset.motion === "reduced" ||
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      viewport.scrollTo({ top: viewport.scrollHeight, behavior: reduceMotion ? "instant" : "smooth" });

    }

  };

  const taskStartedAt = useRef(0);

  const completedDuration = useRef(null);

  const renderClock = useRef({ started: 0 });

  const currentChatRef = useRef(chatId);
  const chatRunsRef = useRef({});

  useEffect(() => { currentChatRef.current = chatId; }, [chatId]);

  const voiceSequence = useRef(0);

  const voiceResetTimer = useRef(null);

  const voiceCaptureRef = useRef(null);

  const voiceStartToken = useRef(0);
  // Owner video 2026-11-29: on a fresh chat the backend still names the previous chat, so its dictation
  // events were dropped and the microphone never opened ("Loading…", then no text). This page's own
  // dictation owns its events until they finish.
  const dictationRef = useRef(false);

  const ttsIsSpeakingRef = useRef(false);

  const vadResumeTimer = useRef(null);



  const stopVoiceCapture = (tellBackend = false) => {

    const session = voiceCaptureRef.current;

    if (session?.starting) voiceStartToken.current += 1;

    if (tellBackend && session?.submitted && !session.starting) {

      session.stopping = true;

      session.releasedEpochMs=Date.now();session.timings.MIC_RELEASED_MS=performance.now()-session.activated; console.debug(`[Mic Capture] Stopped. Frames: ${session.framesCaptured || 0}, duration: ${((performance.now() - session.activated)/1000).toFixed(2)}s, peak RMS: ${(session.peakRms || 0).toFixed(6)}`);

      bridge?.recordVoiceTiming?.(JSON.stringify({stages:session.timings,releasedEpochMs:session.releasedEpochMs}));

      try { session.source?.disconnect(); } catch {}

      try { if (!session.sharedStream) session.stream?.getTracks?.().forEach((track) => track.stop()); } catch {}

      // Flush the partial packet explicitly. Acknowledgment is ordered after

      // its PCM message, so release does not discard the final syllable.

      session.finalize=()=>{

        if (voiceCaptureRef.current !== session) return;

        window.clearTimeout(session.flushTimeout);

        session.timings.AUDIO_FINALIZED_MS=performance.now()-session.activated;

        bridge?.recordVoiceTiming?.(JSON.stringify({stages:session.timings,releasedEpochMs:session.releasedEpochMs}));

        if (session.live) bridge?.stopLiveVoiceInput?.(session.live.sessionId,session.turnId);
        else bridge?.stopVoiceInput?.();

        releaseVoiceCapture(voiceCaptureRef, session);

      };

      session.node?.port.postMessage({type:"flush"});

      session.flushTimeout=window.setTimeout(session.finalize,250);

      return;

    }

    releaseVoiceCapture(voiceCaptureRef, session || null);

    if (tellBackend && session?.submitted) bridge?.stopVoiceInput?.();

  };



  const activateVoiceCapture = async () => {

    const session = voiceCaptureRef.current;

    if (!session || !session.submitted || session.started) return;

    session.started = true;

    try {

      session.source.connect(session.node); session.node.connect(session.silent); session.silent.connect(session.context.destination);

      await voiceDeadline(session.context.resume(),5000,"The audio device did not resume. Check the microphone, then retry.");

      session.timings.MIC_CAPTURE_STARTED_MS=performance.now()-session.activated;
      if (!session.live && voiceCaptureRef.current === session && !session.stopping) setVoiceState(state => state === "loading" ? "listening" : state);
      if (session.live) {
        const taken = takeBargeInCarry(session.context.sampleRate); session.carry = taken.chunks;
        // Qt playback cannot be paused to confirm a barge-in, so its carry may be only the answer's echo.
        session.carryUnconfirmed = taken.chunks.length > 0 && !taken.confirmed;
        if (taken.chunks.length) session.timings.BARGE_IN_CARRY_CHUNKS = taken.chunks.length;
      }

      bridge?.recordVoiceTiming?.(JSON.stringify({stages:session.timings}));

    } catch (error) {

      if (voiceCaptureRef.current !== session) return;

      releaseVoiceCapture(voiceCaptureRef, session);

      setVoiceState("error");

      setVoiceError(error?.message || "Could not start the microphone audio stream.");

      if (session.live) bridge?.liveVoiceControl?.(session.live.sessionId,"error:"+(error?.message||"Could not start microphone audio."),()=>{});
      else bridge?.stopVoiceInput?.();

    }

  };



  const startVoiceCapture = async (live = null) => {
    if (voiceCaptureRef.current) return;
    if (voiceOptions.current.enabled && !live) return;

    const token = ++voiceStartToken.current;

    setVoiceError(""); setVoicePartial(""); setVoiceState("loading");

    const session = { live, endpoint:new SpeechEndpoint(), token, activated:performance.now(),timings:{MIC_BUTTON_ACTIVATED_MS:0},starting: true, submitted: false, stream: null, context: null, node: null, source: null, silent: null, workletUrl: null };

    voiceCaptureRef.current = session;

    try {

      if (!navigator.mediaDevices?.getUserMedia) throw new Error("This app cannot access browser microphone capture. Check Windows microphone privacy settings and restart Offline Studio.");

      const warm = live ? warmMicRef.current : null;
      const warmLive = warm?.stream?.getAudioTracks?.().some(track => track.readyState === "live");
      const cfg = warmLive ? warm.cfg : (parse(await call(bridge, "getSettings"), {}) || {});
      session.endpoint.configure(endpointOptions(cfg)); if (live && pushToTalkRef.current) session.endpoint.hold(true);

      if (token !== voiceStartToken.current) return;

      if (warmLive) { session.stream = warm.stream; session.sharedStream = true; session.timings.MIC_REUSED = 1; }
      else {
        const audio = { channelCount: { ideal: 1 }, sampleRate: { ideal: 16000 }, echoCancellation: true, noiseSuppression: true, autoGainControl: false };

        if (cfg.voice_device) audio.deviceId = { exact: cfg.voice_device };

        session.stream = await voiceDeadline(navigator.mediaDevices.getUserMedia({ audio, video: false }),20000,"Microphone permission timed out. Allow access or choose another input, then retry.",stream=>stream.getTracks().forEach(track=>track.stop()));
        if (live) { stopWarmMic(); warmMicRef.current = { stream: session.stream, cfg }; session.sharedStream = true; }
      }

      if (token !== voiceStartToken.current) { releaseVoiceCapture(voiceCaptureRef, session); return; }
      for (const track of session.stream.getTracks()) track.addEventListener("ended",()=>{
        if (voiceCaptureRef.current !== session || session.stopping || token !== voiceStartToken.current) return;
        const message="The microphone disconnected. Reconnect it, then retry Live Voice.";
        voiceStartToken.current++;releaseVoiceCapture(voiceCaptureRef);setVoiceState("error");setVoiceError(message);
        if (session.live) bridge?.liveVoiceControl?.(session.live.sessionId,"error:"+message,()=>{});
        else bridge?.cancelVoiceInput?.();
      },{once:true});

      const AudioContextClass = window.AudioContext || window.webkitAudioContext;

      if (!AudioContextClass) throw new Error("This WebView does not support local audio capture.");

      try { session.context = new AudioContextClass({ sampleRate: 16000, latencyHint: "interactive" }); }

      catch { session.context = new AudioContextClass({ latencyHint: "interactive" }); }

      if (!session.context.audioWorklet) throw new Error("The local audio worklet is unavailable in this WebView. Update the bundled WebView2 runtime.");

      const workletSource = `class OfflinePcmCapture extends AudioWorkletProcessor {

        constructor() { super(); this.target = Math.max(800, Math.round(sampleRate * 0.1)); this.samples = new Float32Array(this.target); this.offset = 0; this.port.onmessage=e=>{if(e.data.type==="flush"){this.flush();this.port.postMessage({type:"flushed"})}}; }

        flush(){if(!this.offset)return;const pcm=new Int16Array(this.offset);for(let j=0;j<this.offset;j++){const v=this.samples[j];pcm[j]=v<0?Math.round(v*32768):Math.round(v*32767)}this.offset=0;this.port.postMessage({pcm:pcm.buffer},[pcm.buffer]);}

        process(inputs) {

          const channels = inputs[0]; if (!channels || !channels.length || !channels[0].length) return true;

          const frames = channels[0].length;

          for (let i = 0; i < frames; i++) {

            let sample = 0; for (let c = 0; c < channels.length; c++) sample += channels[c][i] || 0;

            this.samples[this.offset++] = Math.max(-1, Math.min(1, sample / channels.length));

            if (this.offset === this.target) {

              const pcm = new Int16Array(this.target);

              for (let j = 0; j < this.target; j++) { const value = this.samples[j]; pcm[j] = value < 0 ? Math.round(value * 32768) : Math.round(value * 32767); }

              this.offset = 0; this.port.postMessage({ pcm: pcm.buffer }, [pcm.buffer]);

            }

          }

          return true;

        }

      }

      registerProcessor("offline-pcm-capture", OfflinePcmCapture);`;

      session.workletUrl = URL.createObjectURL(new Blob([workletSource], { type: "text/javascript" }));

      await voiceDeadline(session.context.audioWorklet.addModule(session.workletUrl),10000,"The microphone audio processor did not start. Retry voice input.");

      if (token !== voiceStartToken.current) { releaseVoiceCapture(voiceCaptureRef, session); return; }

      session.source = session.context.createMediaStreamSource(session.stream);

      session.node = new AudioWorkletNode(session.context, "offline-pcm-capture", { numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1, channelCountMode: "max", channelInterpretation: "speakers" });

      session.silent = session.context.createGain(); session.silent.gain.value = 0;

      session.node.port.onmessage = (event) => {

        if (voiceCaptureRef.current !== session || !session.submitted || token !== voiceStartToken.current) return;

        if(event.data.type==="flushed"){session.finalize?.();return;}

        if (!event.data?.pcm) return;
        if (session.live && !session.captureConfirmed) {
          session.captureConfirmed=true;
          bridge?.confirmLiveVoiceCapture?.(session.live.sessionId,session.turnId,()=>{});
        }
        // Words spoken over the answer (recorded by the barge-in monitor) go first.
        if (session.carry?.length) {
          const carried = session.carry; session.carry = null; const now = performance.now();
          for (const pcm of carried) session.endpoint.push(pcm, session.context.sampleRate, now);
          session.preRoll = carried.map(pcm => pcm.buffer);
          if (session.endpoint.speech) session.sentSpeech = true;
        }
        let endpoint = null;
        if (!session.stopping) {
          endpoint = session.endpoint.push(new Int16Array(event.data.pcm), session.context.sampleRate, performance.now());
          session.peakRms = Math.max(session.peakRms || 0, endpoint.rms);
          window.dispatchEvent(new CustomEvent('offline-voice-level',{detail:endpoint.rms}));
          if (endpoint.speech && endpoint.voiced) session.timings.USER_SPEECH_END_MS = performance.now()-session.activated;
          // Voiced time heard by this microphone itself (not the barge-in carry): the backend drops filler
          // transcripts ("Thank you.") that come with almost none of it.
          if (endpoint.voiced) session.timings.LIVE_VOICED_MS = (session.timings.LIVE_VOICED_MS || 0) + 1000 * event.data.pcm.byteLength / 2 / session.context.sampleRate;
          if (endpoint.speech && session.live && !session.reportedSpeech) {
            session.reportedSpeech=true;bridge?.markLiveVoiceSpeech?.(session.live.sessionId,session.turnId);
          }
        }

        if (!session.stopping && endpoint?.discard && session.live) {
          bridge?.liveVoiceControl?.(session.live.sessionId,"silence",()=>{});
          voiceStartToken.current++;releaseVoiceCapture(voiceCaptureRef);return;
        }
        // Keep a short pre-roll, not minutes of initial silence. Flush onset
        // samples before current PCM, retaining the beginning of the first word.
        session.preRoll ||= [];
        session.preRoll.push(event.data.pcm);
        if (!session.sentSpeech && !endpoint?.speech && !session.stopping) {
          if (session.preRoll.length > 4) session.preRoll.shift();
          return;
        }
        session.sentSpeech = true;
        for (const buffer of session.preRoll) {
          const bytes = new Uint8Array(buffer); let binary = "";
          for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
          if (session.live) bridge?.pushLiveVoiceAudio?.(session.live.sessionId,session.turnId,btoa(binary),session.context.sampleRate);
          else bridge?.pushVoiceAudio?.(btoa(binary),session.context.sampleRate);
        }
        session.preRoll = [];
        // Short-noise rejection happens before buffering below.
        if (!session.stopping && endpoint?.finish && (session.live || voiceOptions.current.autoEnd)) {
          if (session.live && session.carryUnconfirmed && (session.timings.LIVE_VOICED_MS || 0) < 250) {
            // The "speech" was only the carried read-aloud audio: listen again instead of sending it.
            bridge?.liveVoiceControl?.(session.live.sessionId,"silence",()=>{});
            voiceStartToken.current++;releaseVoiceCapture(voiceCaptureRef);return;
          }
          session.timings.END_OF_SPEECH_DETECTED_MS=performance.now()-session.activated;
          stopVoiceCapture(true); setVoiceState("transcribing");
        }

      };

      if (!bridge?.startVoiceInput || !bridge?.pushVoiceAudio) throw new Error("The local microphone bridge is unavailable. Restart Offline Studio and try again.");

      if (live) {
        let ack=parse(await call(bridge,"startLiveVoiceInput",live.sessionId,live.generation),{});
        // The previous sentence may still be transcribing (p95 1.8 s, longer on a busy PC). Giving up after
        // 0.6 s left the session on "Waiting for the previous microphone turn" for good (owner, 2026-11-29).
        const waitUntil=performance.now()+LIVE_START_WAIT_MS;
        while(ack.retryable && performance.now()<waitUntil && token===voiceStartToken.current){
          await new Promise(resolve=>window.setTimeout(resolve,150));
          if(token===voiceStartToken.current)ack=parse(await call(bridge,"startLiveVoiceInput",live.sessionId,live.generation),{});
        }
        if (ack.retryable && !ack.ok && token===voiceStartToken.current) {
          // Still held: clear the stuck turn and listen again instead of showing an error.
          releaseVoiceCapture(voiceCaptureRef,session);
          bridge?.liveVoiceControl?.(live.sessionId,"retry",()=>{});
          return;
        }
        if (token !== voiceStartToken.current) { releaseVoiceCapture(voiceCaptureRef,session); return; }
        const current = liveSessionRef.current;
        if (!current.active || current.sessionId !== live.sessionId || current.generation !== live.generation) {
          releaseVoiceCapture(voiceCaptureRef,session);
          return;
        }
        if (!ack.ok) throw new Error(ack.error || "Live Voice could not acquire the microphone.");
        session.turnId=ack.turnId;
        session.submitted=true;session.starting=false;
        activateVoiceCapture();
      } else {
        dictationRef.current = true;
        bridge.startVoiceInput();session.submitted=true;session.starting=false;
        // Start capturing now; waiting for the backend's echo lost the first words (and all of them when it was dropped).
        activateVoiceCapture();
      }

    } catch (error) {

      const messages = {

        NotAllowedError: "Microphone access was denied. Allow Offline Studio to use the microphone in Windows privacy settings, then try again.",

        NotFoundError: "No microphone was found. Connect a microphone or select another input in Voice Input settings.",

        NotReadableError: "The microphone is unavailable or already in use by another application.",

        OverconstrainedError: "The selected microphone is unavailable. Choose Default system microphone in Voice Input settings.",

        SecurityError: "Windows blocked local microphone access. Check Windows microphone privacy settings and restart Offline Studio."

      };

      if (token !== voiceStartToken.current) { releaseVoiceCapture(voiceCaptureRef, session); return; }

      const message = messages[error?.name] || error?.message || "Could not start local microphone capture.";

      releaseVoiceCapture(voiceCaptureRef, session); setVoiceState("error"); setVoiceError(message);
      if (live) bridge?.liveVoiceControl?.(live.sessionId,"error:"+message,()=>{});

    }

  };



  const toggleVoiceCapture = () => {
    if (voiceOptions.current.enabled) return;

    const session = voiceCaptureRef.current;

    if (session?.stopping) return;

    if (session) {
      const duration = performance.now() - session.activated;
      if (duration < 150) {
        console.debug("Ignoring accidental toggle under 150ms:", duration);
        return;
      }
      stopVoiceCapture(true);
      if (session.starting) setVoiceState("idle");
      else setVoiceState("transcribing");
      return;
    }

    if (["loading", "listening", "transcribing"].includes(voiceState)) return;

    startVoiceCapture();

  };



  const stopWarmMic = () => {
    const warm = warmMicRef.current; warmMicRef.current = null;
    if (warm && voiceCaptureRef.current?.stream !== warm.stream) { try { warm.stream.getTracks().forEach(track => track.stop()); } catch {} }
    else if (warm && voiceCaptureRef.current) voiceCaptureRef.current.sharedStream = false;
  };
  const stopBargeIn = () => { const holder = bargeInRef.current; bargeInRef.current = null; if (holder) { holder.cancelled = true; window.clearTimeout(holder.carryTimer); holder.stop?.(); } };
  // After a barge-in the monitor keeps recording (PcmCarry) until the next turn's capture
  // starts, then hands over the user's first words instead of losing them.
  const takeBargeInCarry = (sampleRate) => {
    // Words said with or right after "Hey Studio" start the first wake turn.
    const wake = wakeRef.current.carry;
    if (wake) { wakeRef.current.carry = null; return { chunks: chunkPcm(resampleInt16(wake.pcm, wake.rate, sampleRate), sampleRate), confirmed: true }; }
    const holder = bargeInRef.current;
    if (!holder?.fired) return { chunks: [], confirmed: false };
    const chunks = holder.carry.take(sampleRate); stopBargeIn();
    if (window.__offlineBargeIn) window.__offlineBargeIn.carryMs = Math.round(chunks.reduce((n, c) => n + c.length, 0) * 1000 / sampleRate);
    return { chunks, confirmed: holder.confirmed };
  };
  const startBargeIn = () => {
    const holder = { stop: null, cancelled: false, fired: false, carry: new PcmCarry(), carryTimer: null }; bargeInRef.current = holder;
    const warm = warmMicRef.current;
    const stream = warm?.stream?.getAudioTracks?.().some(track => track.readyState === "live") ? warm.stream : null;
    // Page playback pauses while the monitor checks that a person is talking; only then does the answer stop.
    const onHold = () => bargeInRef.current === holder && speechOutputRef.current?.hold?.() === true;
    const onRelease = (resume) => speechOutputRef.current?.release?.(resume);
    startBargeInMonitor({ stream, carry: holder.carry, deviceId: warm?.cfg?.voice_device || "", reference: () => speechOutputRef.current?.level?.() ?? null, onHold, onRelease, onBargeIn: (info) => {
      if (bargeInRef.current !== holder) return;
      holder.fired = true; holder.confirmed = Number.isFinite(info.confirmedAfterMs);
      holder.carryTimer = window.setTimeout(() => { if (bargeInRef.current === holder) stopBargeIn(); }, 10000);
      bargeTimingRef.current = { detectedAt: info.detectedAt, stoppedAt: null };
      window.__offlineBargeIn = { detectedAt: info.detectedAt, threshold: info.threshold, echo: info.echo, confirmedAfterMs: info.confirmedAfterMs ?? null, stopMs: null };
      liveControl("interrupt");
    } }).then(stop => { if (holder.cancelled) stop(); else holder.stop = stop; })
      .catch(() => { if (bargeInRef.current === holder) bargeInRef.current = null; });
  };

  const applyLiveSession = (snapshot) => {
    if (!acceptsSession(snapshot,liveSessionRef.current)) return;
    const state = snapshot.state;
    if (state === "speaking") spokeThisTurnRef.current = true;
    else if (!snapshot.active || ["listening","speech_detected","transcribing","starting","idle","error","paused","interrupting"].includes(state)) spokeThisTurnRef.current = false;
    const shown = smoothLiveState(liveSessionRef.current.state, state, spokeThisTurnRef.current);
    liveSessionRef.current=snapshot;setLiveSession(shown === state ? snapshot : { ...snapshot, state: shown });
    { // Wake sessions end on "stop", or when nobody speaks within the follow-up window.
      const w = wakeRef.current;
      if (snapshot.active && snapshot.wake) w.inSession = true;
      if (w.inSession && !snapshot.active) { w.inSession = false; playChime("end"); }
      if (snapshot.active && snapshot.wake && state === "listening" && !snapshot.muted) {
        if (!w.followTimer) {
          const check = () => {
            const live = liveSessionRef.current;
            if (!live.active || !live.wake || live.state !== "listening") { w.followTimer = null; return; }
            if (voiceCaptureRef.current?.endpoint?.speech) { w.followTimer = window.setTimeout(check, 1500); return; }
            w.followTimer = null; liveControl("exit");
          };
          w.followTimer = window.setTimeout(check, WAKE_FOLLOW_UP_MS);
        }
      } else if (w.followTimer) { window.clearTimeout(w.followTimer); w.followTimer = null; }
      // A session the wake word opened never sits on an error: it ends, and "Hey Studio" listens again.
      if (snapshot.active && snapshot.wake && state === "error") {
        if (!w.errorTimer) w.errorTimer = window.setTimeout(() => {
          w.errorTimer = null;
          const live = liveSessionRef.current;
          if (live.active && live.wake && live.state === "error") liveControl("exit");
        }, WAKE_ERROR_END_MS);
      } else if (w.errorTimer) { window.clearTimeout(w.errorTimer); w.errorTimer = null; }
    }
    // Barge-in: listen (level only, no transcription) while the answer is being spoken.
    const timing = bargeTimingRef.current;
    if (timing && timing.stoppedAt === null && state !== "speaking") {
      timing.stoppedAt = performance.now();
      if (window.__offlineBargeIn) window.__offlineBargeIn.stopMs = Math.round(timing.stoppedAt - timing.detectedAt);
      bargeTimingRef.current = null;
    }
    const monitor = snapshot.active && !snapshot.muted && (state === "speaking" || (state === "thinking" && spokeThisTurnRef.current));
    const fired = !!bargeInRef.current?.fired;
    // A fired monitor keeps recording through interrupting/thinking until capture takes its audio;
    // only a new spoken answer replaces it.
    if (monitor && (!bargeInRef.current || (fired && state === "speaking"))) { if (fired) stopBargeIn(); startBargeIn(); }
    else if (!monitor && (!fired || !snapshot.active || snapshot.muted || ["paused","error","stopping"].includes(state))) stopBargeIn();
    if (!snapshot.active || snapshot.muted || state === "paused") stopWarmMic();
    voiceOptions.current.enabled=!!snapshot.active;setVoiceMode(!!snapshot.active);
    setLiveVoiceState(snapshot.state);
    if (!snapshot.active || snapshot.muted || ["thinking","speaking","error","interrupting","stopping","recovering"].includes(snapshot.state)) {
      voiceStartToken.current++;releaseVoiceCapture(voiceCaptureRef);setVoiceState("idle");
    }
    if (snapshot.captureRequested && snapshot.active && !snapshot.muted && !voiceCaptureRef.current) {
      startVoiceCapture(snapshot);
    }
  };

  const liveControl = (action) => {
    const snapshot=liveSessionRef.current;
    if (!snapshot.active) return;
    if (["mute","exit","interrupt","retry"].includes(action)) { voiceStartToken.current++;releaseVoiceCapture(voiceCaptureRef); }
    bridge?.liveVoiceControl?.(snapshot.sessionId,action,raw=>{
      const reply=parse(raw,{});if(reply.session)applyLiveSession(reply.session);
      if(!reply.ok)setVoiceError(reply.error || "Voice control failed. End voice and retry.");
    });
  };

  useEffect(() => {
    if (activeView !== "assistant" && liveSessionRef.current.surface === "assistant" && liveSessionRef.current.active) {
      liveControl("exit");
    }
  }, [activeView]);

  const toggleLiveVoiceMode = async () => {
    if (voiceModeTransition.current) return;
    voiceModeTransition.current = true;
    const next = !voiceOptions.current.enabled;
    setVoiceError("");
    if (!next) {
      voiceOptions.current.enabled = false;
      setVoiceMode(false);
      setVoicePartial(null);
      window.clearTimeout(vadResumeTimer.current);
      stopVoiceCapture(false); stopBargeIn(); stopWarmMic();
      setVoiceState("idle");
    }
    try {
      if(next)await materializeChat();
      const method = next && activeViewRef.current === "assistant" ? "setAssistantVoiceMode" : "setLiveVoiceMode";
      const result = parse(await settingsRequest(bridge, method, next), {});
      if (!result?.ok || result.active !== next) throw new Error(result?.error || "Live Voice could not confirm its state.");
      voiceOptions.current.enabled = next;
      setVoiceMode(next);
      if (next) setAgentMode(false);
      if (result.session) applyLiveSession(result.session);
    } catch (error) {
      voiceOptions.current.enabled = false;
      setVoiceMode(false);
      setVoicePartial(null);
      window.clearTimeout(vadResumeTimer.current);
      stopVoiceCapture(false); stopBargeIn(); stopWarmMic();
      setVoiceState("error");
      setLiveVoiceState("idle");
      setVoiceError(error?.message || "Live Voice could not start. Check local speech settings and retry.");
      // Also cancel a late backend activation after a bridge timeout.
      if (next) { try { bridge?.setLiveVoiceMode?.(false, () => {}); } catch {} }
    } finally {
      voiceModeTransition.current = false;
    }
  };

  // ---- "Hey Studio" ----
  const stopWakeListener = () => {
    const w = wakeRef.current; w.starting = false; w.pending = []; w.inFlight = null; window.clearTimeout(w.flightTimer);
    const listener = w.listener; w.listener = null; listener?.stop?.();
  };
  const sendWakeBurst = (burst) => {
    const w = wakeRef.current;
    if (!w.listener) return;
    if (w.inFlight) { w.pending = queueWakeBurst(w.pending, burst); return; }
    const id = `wake-${++w.seq}`; w.inFlight = { id, burst };
    // A lost answer must not stall listening.
    window.clearTimeout(w.flightTimer); w.flightTimer = window.setTimeout(() => { if (w.inFlight?.id === id) { w.inFlight = null; const next = w.pending.shift(); if (next) sendWakeBurst(next); } }, 20000);
    try {
      bridge?.checkWakeWord?.(id, pcmToBase64(burst.pcm), burst.rate, raw => {
        const reply = parse(raw, {});
        if (!reply.ok && w.inFlight?.id === id) { w.inFlight = null; window.clearTimeout(w.flightTimer); const next = w.pending.shift(); if (next) window.setTimeout(() => sendWakeBurst(next), 250); }
      });
    } catch { w.inFlight = null; }
  };
  const startWakeSession = async () => {
    const stuck = voiceOptions.current.enabled && liveSessionRef.current.state === "error";
    if (voiceModeTransition.current || (voiceOptions.current.enabled && !stuck)) { wakeRef.current.carry = null; return; }
    voiceModeTransition.current = true; setVoiceError("");
    try {
      if (stuck) {
        // "Hey Studio" while voice shows an error: end that session and start a fresh one.
        voiceStartToken.current++; releaseVoiceCapture(voiceCaptureRef);
        await settingsRequest(bridge, "setLiveVoiceMode", false);
        voiceOptions.current.enabled = false; setVoiceMode(false);
      }
      setActiveView("assistant"); activeViewRef.current = "assistant";
      await materializeChat();
      const result = parse(await settingsRequest(bridge, "startWakeVoice"), {});
      if (!result?.ok || !result.active) throw new Error(result?.error || "The assistant could not start listening.");
      voiceOptions.current.enabled = true; setVoiceMode(true); setAgentMode(false);
      if (result.session) applyLiveSession(result.session);
    } catch (error) {
      wakeRef.current.carry = null; voiceOptions.current.enabled = false; setVoiceMode(false);
      setVoiceError(error?.message || "The assistant could not start listening.");
    } finally {
      voiceModeTransition.current = false;
    }
  };
  wakeResultRef.current = (event) => {
    const w = wakeRef.current;
    if (!w.inFlight || event.id !== w.inFlight.id) return;
    const { burst } = w.inFlight; w.inFlight = null; window.clearTimeout(w.flightTimer);
    if (window.__offlineWake) Object.assign(window.__offlineWake, { lastCheckMs: event.ms, engine: event.engine, ready: event.ready, wakes: (window.__offlineWake.wakes || 0) + (event.wake ? 1 : 0) });
    if (!event.wake || !w.listener) { const next = w.pending.shift(); if (next && w.listener) sendWakeBurst(next); return; }
    // Heard: keep what followed the phrase, stop listening (the session opens its own microphone), chime.
    const tail = w.listener.take(); const rate = burst.rate;
    // Bursts queued while this one was checked came after the phrase: they are the start of the command.
    const queued = w.pending.filter(b => !b.truncated && b.rate === rate).map(b => b.pcm); w.pending = [];
    const parts = (event.command && !burst.truncated ? [burst.pcm] : []).concat(queued, tail.rate === rate ? tail.chunks : []);
    const total = parts.reduce((n, c) => n + c.length, 0);
    if (total) { const pcm = new Int16Array(total); let o = 0; for (const c of parts) { pcm.set(c, o); o += c.length; } w.carry = { pcm, rate }; } else w.carry = null;
    stopWakeListener(); playChime("wake");
    startWakeSession();
  };
  // Also while voice shows an error, so "Hey Studio" can recover it.
  const wakeShouldListen = wakeEnabled && (!voiceMode || liveSession.state === "error");
  useEffect(() => {
    if (!wakeShouldListen || !bridge?.checkWakeWord) { stopWakeListener(); wakeRef.current.failures = 0; return; }
    const w = wakeRef.current; if (w.listener || w.starting) return;
    w.starting = true; let cancelled = false, retryTimer = null, watchdog = null;
    // A failed start or a microphone that went away retries with backoff instead of leaving the wake word deaf.
    const retry = () => { if (cancelled) return; stopWakeListener(); window.clearTimeout(retryTimer); retryTimer = window.setTimeout(() => { if (!cancelled) setWakeRestart(n => n + 1); }, wakeRetryDelay((w.failures = (w.failures || 0) + 1) - 1)); };
    (async () => {
      try {
        const cfg = parse(await call(bridge, "getSettings"), {}) || {};
        const listener = await startWakeListener({ deviceId: cfg.voice_device || "", onBurst: sendWakeBurst, onError: retry });
        if (cancelled || !w.starting) { listener.stop(); return; }
        w.listener = listener;
        // Audio stopped arriving (track muted or ended, audio graph stalled): reopen the microphone. A heard phrase
        // stops the listener; if the call then failed to open, nothing else would start it again.
        watchdog = window.setInterval(() => {
          if (w.listener === listener) { if (listener.alive?.() === false) retry(); else w.failures = 0; }
          else if (!w.listener && !w.starting && !voiceModeTransition.current) setWakeRestart(n => n + 1);
        }, WAKE_WATCHDOG_MS);
      } catch { retry(); }
      finally { w.starting = false; }
    })();
    return () => { cancelled = true; window.clearTimeout(retryTimer); window.clearInterval(watchdog); stopWakeListener(); };
  }, [wakeShouldListen, bridge, wakeRestart]);
  useEffect(() => {
    if (!bridge?.setWakeWord) return;
    let active = true;
    call(bridge, "getSettings").then(raw => {
      const cfg = parse(raw, {}) || {};
      if (active && cfg.wake_word === "on") { setWakeEnabled(true); bridge.setWakeWord(true, () => {}); }
    }).catch(() => {});
    return () => { active = false; };
  }, [bridge]);



  useEffect(() => { document.documentElement.dataset.theme = theme;applyLocalDisplay();const media=matchMedia("(prefers-color-scheme: light)");media.addEventListener("change",applyLocalDisplay);return()=>media.removeEventListener("change",applyLocalDisplay); }, [theme]);

  useEffect(() => {

    if (!busy || !taskStartedAt.current) return undefined;

    const updateElapsed = () => setElapsedSeconds(Math.floor((performance.now() - renderClock.current.started) / 1000));

    updateElapsed();

    const timer = window.setInterval(updateElapsed, 1000);

    return () => window.clearInterval(timer);

  }, [busy]);

  useEffect(() => () => { voiceStartToken.current += 1; releaseVoiceCapture(voiceCaptureRef); stopBargeIn(); stopWarmMic(); }, []);

  const syncChats = async () => {

    // The list leaves its skeleton however the read ends: chats, an empty list, or a failed read.
    try {
      const raw = await call(bridge, "getChats");
      if (raw) setChats(parse(raw, []));
    } catch {} finally { setChatsLoaded(true); }
  };


  const refreshModelHealth = async () => {

    const raw = await call(bridge, "getModelStatus");

    const result = typeof raw === "string" ? parse(raw, {}) : raw;

    if (result && typeof result === "object") setModelHealth(result);

    return result || {};

  };

  useEffect(()=>{const timer=setInterval(()=>{if(document.visibilityState!=="hidden")refreshModelHealth()?.catch?.(()=>{});},60000);return()=>clearInterval(timer);},[bridge]);
  useEffect(()=>()=>{try{speechOutputRef.current?.close?.();}catch{}speechOutputRef.current=null;},[]);
  useEffect(()=>{voiceLevels.speech=()=>speechOutputRef.current?.level?.()??0;return()=>{voiceLevels.speech=()=>0;};},[]);
  // Push-to-talk in live voice: hold Space to talk (it interrupts a spoken answer); letting go sends the turn.
  useEffect(()=>{
    if(!voiceMode)return undefined;
    const busyTarget=t=>t instanceof Element&&!!t.closest('input,textarea,select,button,a,[contenteditable="true"],[role="dialog"],[role="menu"],[role="listbox"]');
    const releasePtt=()=>{if(!pushToTalkRef.current)return;pushToTalkRef.current=false;voiceCaptureRef.current?.endpoint?.hold?.(false);};
    const down=e=>{
      if(e.code!=="Space"||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||busyTarget(e.target))return;
      e.preventDefault();if(e.repeat||pushToTalkRef.current)return;
      pushToTalkRef.current=true;
      const snapshot=liveSessionRef.current;
      if(snapshot.active&&!snapshot.muted&&["speaking","thinking"].includes(snapshot.state))liveControl("interrupt");
      else voiceCaptureRef.current?.endpoint?.hold?.(true);
    };
    const up=e=>{if(e.code!=="Space"||!pushToTalkRef.current)return;e.preventDefault();releasePtt();};
    window.addEventListener("keydown",down);window.addEventListener("keyup",up);window.addEventListener("blur",releasePtt);
    return()=>{window.removeEventListener("keydown",down);window.removeEventListener("keyup",up);window.removeEventListener("blur",releasePtt);releasePtt();};
  },[voiceMode]);

  const loadChat = async (id) => {
    if (!id) return false;
    if (nativeBusy.current && tempChatRef.current && tempChatRef.current !== id) { showToast("Wait for this answer before leaving a temporary chat."); return false; }
    const navigation = ++navigationEpoch.current;
    chatNavigationPending.current = true;
    try {
      const result = parse(await call(bridge, "loadChat", id), null);
      if (navigation !== navigationEpoch.current) return false;
      if (!Array.isArray(result)) {
        showToast(result?.error || "Could not open this conversation.");
        return false;
      }
      voiceStartToken.current++;
      releaseVoiceCapture(voiceCaptureRef);
      voiceOptions.current.pending = false;
      setVoiceEvent(null);
      setVoiceState("idle");
      if (tempChatRef.current && tempChatRef.current !== id) {
        discardTemporary();
        temporaryRef.current = false;
        setTemporary(false);
      }
      completedDuration.current = null;
      const saved = chatScrollPositions.get(id);
      keepAtBottom.current = saved == null;
      pendingScrollRestore.current = saved ?? null;
      currentChatRef.current = id;
      setBranchHint(null);
      setAttachment([]);
      setChatId(id);
      setRenderCount(CHAT_RENDER_WINDOW);
      setMessages(result);
      setActiveView("chat");
      return true;
    } catch {
      if (navigation === navigationEpoch.current) showToast("Could not open this conversation.");
      return false;
    } finally {
      if (navigation === navigationEpoch.current) chatNavigationPending.current = false;
    }
  };

  const scrollToSourceMessage = useCallback((messageId, attempt = 0) => {
    const target = document.querySelector(`[data-source-message="${Number(messageId)}"]`);
    if (!target) {
      if (attempt === 0) setRenderCount(Infinity);  // the result may be older than the rendered window
      if (attempt < 30) requestAnimationFrame(() => scrollToSourceMessage(messageId, attempt + 1));
      return;
    }
    // Instant positioning lets the browser resolve offscreen message heights
    // before the next frame. Repeated smooth requests can cancel each other.
    keepAtBottom.current = false;
    target.scrollIntoView({ block: "center", behavior: "instant" });
    if (attempt < 4) requestAnimationFrame(() => scrollToSourceMessage(messageId, attempt + 1));
  }, []);

  useEffect(() => {

    if (!bridge) return;

    syncChats();

    refreshModelHealth();

    // The image list (hundreds of KB) loads when Library or Image Studio opens, not on every start.

    call(bridge, "getSettings").then((raw) => { const cfg = parse(raw, {}) || {}; setUserName(String(cfg.ui_user_name || "")); if (cfg.theme === "dark" || cfg.theme === "light") { setTheme(cfg.theme); writeTheme(cfg.theme); } });

    call(bridge, "currentChat").then((id) => { if (id) loadChat(id); });

    const onHistory = () => syncChats();
    const onBranchFrom = async (e) => { const cid = currentChatRef.current; if (!cid) return; const r = parse(await call(bridge, "branchChat", cid, String(e.detail?.messageId || "")), {}); if (r.ok) { await syncChats(); await loadChat(r.chatId); } else showToast(r.error || "Could not branch this conversation."); };
    window.addEventListener("studio:branch-from", onBranchFrom);

    const onStatus = (value) => setStatus(value);

    let pendingEvents = [];

    let streamTimer = 0;

    const flushStream = () => {

      window.cancelAnimationFrame(streamTimer); streamTimer = 0;

      // Filtered again at draw time: a chat switch inside the frame must not draw the other chat's reply here.
      const events = pendingEvents.filter(e => !e.chatId || !currentChatRef.current || e.chatId === currentChatRef.current); pendingEvents = [];

      if (!events.length) return;

      if (!renderClock.current.firstContentReceived && events.some(e=>e.type==="append" && e.text?.trim() || e.type==="messageUpdate" && e.message?.content?.trim())) renderClock.current.firstContentReceived=performance.now();

      setMessages((items) => {

        const next = [...items];

        for (const event of events) {

          const index = next.findLastIndex((m) => m.id === event.id);

          if (index < 0) { if (event.type === "chat") next.push({...event.message, enterAnimate: true}); continue; }

          const old = next[index];

          if (event.type === "append") next[index] = {...old, streaming: true, content: (old.content || "") + event.text};

          else if (event.type === "status") next[index] = {...old, status: event.status, activeKind: event.activeKind};

          else if (event.type === "activity") next[index] = {...old, activity: event.activity};

          else next[index] = {...old, ...event.message};

        }

        return next;

      });

    };

    const onEvent = (raw) => {

      const event = parse(raw, {});
      if (event.type === "speechAudio") {
        speechOutputRef.current ||= createSpeechOutput((seq, kind, value) => bridge?.speechAudioEvent?.(seq, kind, value));
        speechOutputRef.current.handle(event); return;
      }
      if (event.type === "assistantAction") { setAssistantCards(cards => mergeAssistantCard(cards, event.card)); return; }
      if (event.type === "assistantNotice") {
        setStatus(event.message || "");
        // The outbox sent a scheduled email: its toast turns into "Email sent" and then fades away.
        if (/^Scheduled email sent/i.test(event.message || "")) setAssistantCards(cards => cards.map(c => c.kind === "email" && c.status === "scheduled" && (c.sendAt || 0) <= Date.now() / 1000 + 60 ? {...c, status: "done", summary: event.message} : c));
        return;
      }
      if (event.type === "assistantRun") { setAssistantRuns(runs => mergeRun(runs, event.run)); noteChatRun(event.run); return; }
      if (event.type === "liveVoiceSession" && event.active && event.chatId !== currentChatRef.current) return;

      const ownDictation = dictationRef.current && !voiceOptions.current.enabled && event.type?.startsWith("voice");
      if (ownDictation && event.type === "voiceState" && ["completed", "error", "idle"].includes(event.value)) dictationRef.current = false;
      if (!ownDictation && event.type?.startsWith("voice") && Object.prototype.hasOwnProperty.call(event,"chatId") && event.chatId !== (currentChatRef.current || "")) return;

      if (event.type === "intelligenceProgress" && (!event.chatId || !currentChatRef.current || event.chatId === currentChatRef.current)) setResearch((r) => researchStep(r, event));

      if (["chat", "append", "status", "messageUpdate", "activity"].includes(event.type)) {

        if (event.chatId && currentChatRef.current && event.chatId !== currentChatRef.current) return;

        if (event.type === "activity") setStatus(event.activity?.phase || "Processing");

        if(!renderClock.current.firstContentReceived && (event.type==="append" && event.text?.trim() || event.type==="messageUpdate" && event.message?.content?.trim()))renderClock.current.firstContentReceived=performance.now();

        pendingEvents.push(event);

        if (!streamTimer) streamTimer = window.requestAnimationFrame(flushStream);

        return;

      }

      flushStream();

      if (event.type === "trayCommand") { appCommandsRef.current[event.command]?.(); return; }
      if (event.type === "summon") { setActiveView("chat"); requestAnimationFrame(() => document.querySelector('textarea[aria-label="Message input"]')?.focus()); return; }
      if (event.type === "updateCheck") {
        // Settings ▸ Desktop shows the answer; the automatic daily check speaks up only when there is something new.
        window.dispatchEvent(new CustomEvent("studio:update-check", { detail: event }));
        const found = event.result;
        if (!event.manual && found?.ok && found.newer && found.url) showToast(`Offline Studio ${found.latest} is available.`, { label: "Download", run: () => window.open(found.url, "_blank", "noopener") });
        return;
      }

      if (event.type === "navigateChat") {
        loadChat(event.targetChatId).then(opened => {
          if (opened) requestAnimationFrame(() => {
            if (currentChatRef.current === event.targetChatId) scrollToSourceMessage(event.messageId);
          });
        });
        return;
      }

      if(event.type==='localReminder'){setLocalReminders(v=>v.some(r=>r.id===event.reminder.id)?v:[...v,event.reminder]);return;}

      if(event.type==='reminderDismissed'){setLocalReminders(v=>v.filter(r=>r.id!==event.id));return;}

      if (event.type === "modelHealth") setModelHealth(event.status || {});
      if (event.type === "appearancePreferences" && event.preferences) setUserName(String(event.preferences.ui_user_name || ""));

      if (event.type === "busy") {

        if (event.chatId && !currentChatRef.current) { currentChatRef.current=event.chatId; setChatId(event.chatId); }

        const isBusy = !!event.value;
        nativeBusy.current = isBusy;
        const elsewhere = !!(event.chatId && currentChatRef.current && event.chatId !== currentChatRef.current);
        setBusyChatId(isBusy ? (event.chatId || null) : null);

        if (!isBusy && bridge?.getAgentStatus) agentRequest("getAgentStatus").then(setAgentInfo);

        if (isBusy && !taskStartedAt.current) { taskStartedAt.current = Date.now(); renderClock.current = {started: performance.now()}; completedDuration.current = null; setElapsedSeconds(0); setResearch(null); }
        if (!isBusy) setResearch(null);

        if (!isBusy && taskStartedAt.current) {

          const duration = Math.max(0, Math.round((performance.now() - renderClock.current.started) / 1000));

          taskStartedAt.current = 0;

          completedDuration.current = duration;

          if(notifyRef.current&&duration>=30)bridge?.notifyTaskComplete?.(`Local task finished after ${formatDuration(duration)}. Open Offline Studio to review its result.`);

          setElapsedSeconds(duration);

          if (elsewhere) { const owner = event.chatId; showToast(event.status && event.status !== "Ready" ? "A task in another chat ended" : "Reply finished in another chat", { label: "Open", run: () => loadChat(owner) }); }
          else setMessages((items) => applyCompletedDuration(items, duration).map((m) => m.status || m.streaming ? { ...m, status: "", streaming: false } : m));

        } else if (!isBusy) setMessages((items) => items.map((m) => m.status || m.streaming ? { ...m, status: "", streaming: false } : m));

        setBusy(isBusy);

        setStatus(event.status || (isBusy ? "Working…" : "Ready"));

      }

      if (event.type === "messages") {
        if (event.chatId && event.chatId !== currentChatRef.current) return;
        const duration = completedDuration.current;

        setMessages(applyCompletedDuration(event.messages || [], duration));

        if (duration != null) completedDuration.current = null;

      }

      if (event.type === "chatChanged") { navigationEpoch.current++; chatNavigationPending.current=false; bridge?.controlSpeech?.("stop"); currentChatRef.current=event.id; completedDuration.current = null; { const saved = chatScrollPositions.get(event.id); keepAtBottom.current = saved == null; pendingScrollRestore.current = saved ?? null; } setChatId(event.id); setRenderCount(CHAT_RENDER_WINDOW); setMessages(event.messages || []); setAttachment([]); }

      if ((event.type === "image" || event.type === "error") && event.chatId && currentChatRef.current && event.chatId !== currentChatRef.current) return;

      if (event.type === "image") {

        const duration = completedDuration.current;

        setMessages((items) => applyCompletedDuration([...items, { id: event.id, role: "assistant", type: "image", attachment: event.path, images: [event.path], dimensions: event.dimensions, content: event.content }], duration));

        if (duration != null) completedDuration.current = null;

        loadLibrary();

      }

      if (event.type === "notice" && event.text) showToast(event.text);

      if (event.type === "libraryUpdated") {

        loadLibrary();

      }

      if (event.type === "error") {

        const duration = completedDuration.current;

        setMessages((items) => applyCompletedDuration([...items, { id: event.id, role: "assistant", content: event.message, error: true }], duration));

        if (duration != null) completedDuration.current = null;

      }

      if (event.type === "voiceState") {

        const next = typeof event.value === "string" ? event.value : event.value ? "listening" : "idle";

        setVoiceState(next);
        // A new Live Voice turn starts empty; its words appear as partial transcripts arrive.
        if (next === "listening" && voiceOptions.current.enabled) setVoicePartial(null);

        if (next === "listening") activateVoiceCapture();

        if (["transcribing", "completed", "error", "idle"].includes(next)) releaseVoiceCapture(voiceCaptureRef);

        if (["loading", "listening", "transcribing"].includes(next)) {

          window.clearTimeout(voiceResetTimer.current);

          setVoiceError("");

        }

        if (next === "completed") {

          window.clearTimeout(voiceResetTimer.current);

          voiceResetTimer.current = window.setTimeout(() => setVoiceState((current) => current === "completed" ? "idle" : current), 2800);

        }

      }

      if (event.type === "speechPlayback") setGlobalSpeech(event.playback || {});
      if (event.type === "wakeResult") { wakeResultRef.current?.(event); return; }
      if (event.type === "wakeWord") { setWakeEnabled(!!event.enabled); return; }
      if (event.type === "liveScreen") { setLiveScreenOn(!!event.enabled); return; }
      if (event.type === "liveVoiceSession") { applyLiveSession(event); return; }
      if (event.type === "liveVoiceMode" && !event.active) {
        voiceOptions.current.enabled=false;setVoiceMode(false);
        voiceStartToken.current++;releaseVoiceCapture(voiceCaptureRef);
      }

      if (event.type === "voicePartial" && voiceOptions.current.enabled) setVoicePartial(event.text || "");

      if(event.type === "recolorRequested"){setRequestedRecolor(event.image);setActiveView("library");loadLibrary();}

      if (event.type === "voiceText") { if (voiceOptions.current.enabled) setVoicePartial(null); setVoiceEvent({ ...event,id: ++voiceSequence.current,receivedEpochMs:Date.now(),text: event.text || "", alternatives: event.alternatives || [] }); setVoiceError(""); }

      if (event.type === "voiceError") { window.clearTimeout(voiceResetTimer.current); setVoiceState("error"); setVoiceError(event.message || "Offline Whisper input failed."); }

    };

    const onDropped = (raw) => {

      if(activeViewRef.current==="documents")return;

      const files = parse(raw, []);

      if (!Array.isArray(files) || !files.length) return;

      setAttachment((current) => [...current, ...files.filter((file) => file?.path && !current.some((old) => old.path === file.path))]);

      setActiveView("chat");

    };

    const onDragState = (active) => setDragActive(!!active);
    // Qt reports file drags through fileDragState; these DOM events only matter in a plain browser.
    let dragDepth = 0;
    const hasFiles = (ev) => [...(ev.dataTransfer?.types || [])].includes("Files");
    const onDomEnter = (ev) => { if (!hasFiles(ev)) return; dragDepth += 1; setDragActive(true); };
    const onDomOver = (ev) => { if (hasFiles(ev)) ev.preventDefault(); };
    const onDomLeave = (ev) => { if (!hasFiles(ev)) return; dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) setDragActive(false); };
    const onDomDrop = (ev) => { if (!hasFiles(ev)) return; ev.preventDefault(); dragDepth = 0; setDragActive(false); };
    window.addEventListener("dragenter", onDomEnter); window.addEventListener("dragover", onDomOver); window.addEventListener("dragleave", onDomLeave); window.addEventListener("drop", onDomDrop);

    bridge.historyChanged?.connect(onHistory);

    bridge.filesDropped?.connect(onDropped);

    bridge.fileDragState?.connect(onDragState);

    bridge.event?.connect(onEvent);

    bridge.statusChanged?.connect(onStatus);

    return () => {

      window.cancelAnimationFrame(streamTimer);

      bridge.historyChanged?.disconnect(onHistory);
      window.removeEventListener("studio:branch-from", onBranchFrom);

      bridge.filesDropped?.disconnect(onDropped);

      bridge.fileDragState?.disconnect(onDragState);
      window.removeEventListener("dragenter", onDomEnter); window.removeEventListener("dragover", onDomOver); window.removeEventListener("dragleave", onDomLeave); window.removeEventListener("drop", onDomDrop);

      bridge.event?.disconnect(onEvent);

      bridge.statusChanged?.disconnect(onStatus);

    };

  }, [bridge, loadLibrary, scrollToSourceMessage]);

  useEffect(() => {

    const viewport = scrollViewport.current;

    const content = viewport?.querySelector(".conversation-inner");

    if (!viewport || !content) return;

    let frame = 0;

    const follow = () => {

      if (!keepAtBottom.current) return;

      cancelAnimationFrame(frame);

      frame = requestAnimationFrame(() => { viewport.scrollTop = viewport.scrollHeight; });

    };

    // Lazy images, expanded details and fonts can change height after commit.

    // Follow those changes only while the user is already following the end.

    const observer = new ResizeObserver(follow);

    observer.observe(content);

    // The viewport also shrinks when the Live Voice or research panel opens
    // below it; keep the newest message visible in that case too.

    observer.observe(viewport);

    follow();

    return () => { observer.disconnect(); cancelAnimationFrame(frame); };

  }, [activeView, messages.length > 0]);

  useEffect(() => {

    const viewport = scrollViewport.current;

    if (viewport && pendingScrollRestore.current != null && messages.length) { const top = pendingScrollRestore.current; pendingScrollRestore.current = null; requestAnimationFrame(() => { viewport.scrollTop = top; }); return; }
    if (viewport && keepAtBottom.current) requestAnimationFrame(() => { viewport.scrollTop = viewport.scrollHeight; });
    else if (viewport && messages.length && viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight > 200) setShowScrollBottom(true);
  }, [messages]);

  // POLISH 1.2: switching views (Chat, Images, Library, Projects, ...) cross-fades the new view in over 120 ms.
  const routeFadeReady = useRef(false);
  useEffect(() => {
    if (!routeFadeReady.current) { routeFadeReady.current = true; return; }
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const main = document.getElementById("main-content");
    [...(main?.children || [])].filter(el => !el.matches("header, .topbar, aside, [hidden]")).forEach(el => el.animate?.([{ opacity: 0 }, { opacity: 1 }], { duration: 120, easing: "ease-out" }));
  }, [activeView]);

  // PARITY D3: switching chats cross-fades the message list (120 ms) without remounting it.
  useEffect(() => {
    const inner = scrollViewport.current?.querySelector(".conversation-inner");
    if (!chatId || !inner?.animate || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    inner.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 120, easing: "ease-out" });
  }, [chatId]);



  useEffect(() => {

    if (!bridge?.getModelResidency) return;

    let alive = true;

    const poll = () =>

      call(bridge, "getModelResidency").then((raw) => {

        const state = parse(raw, {});

        if (!alive || !state || typeof state !== "object") return;

        setModelHealth((old) => {

          let changed = false;

          for (const [k, v] of Object.entries(state)) {

            if (old[k] !== v) {

              changed = true;

              break;

            }

          }

          return changed ? { ...old, ...state } : old;

        });

      });

    poll();

    const timer = window.setInterval(() => { if (!document.hidden) poll(); }, 2000);

    return () => {

      alive = false;

      window.clearInterval(timer);

    };

  }, [bridge]);



  // Blank "New chat" drafts stay in SQLite but are not listed: the grouped
  // placeholder row landed mid-history (inside "Previous 30 Days") and only
  // duplicated the New chat button. The current draft remains listed.
  const navigationChats = useMemo(() => trashMode ? trashedChats : collapseDraftChats(chats.filter(chat => !chat.archived), chatId).filter(chat => !chat.isDraftGroup), [chats, chatId, trashMode, trashedChats]);
  // Rows count as seen once shown (drafts stay hidden until their first message), so a chat that appears grows in.
  useEffect(() => {
    if (!chatsLoaded || trashMode) return;
    if (!seenChatIds.current) { seenChatIds.current = new Set(navigationChats.map(c => c.id)); return; }
    const timer = setTimeout(() => { for (const c of navigationChats) seenChatIds.current.add(c.id); }, 400);
    return () => clearTimeout(timer);
  }, [navigationChats, chatsLoaded, trashMode]);

  const visibleChats = useMemo(() => navigationChats.filter((c) => !query.trim() || (c.title || "New chat").toLowerCase().includes(query.toLowerCase()) || searchIds?.includes(c.id)), [navigationChats, query, searchIds]);

  const groupedChats = useMemo(() => groupChatsByDate(visibleChats), [visibleChats]);



  const renderChatRow = (chat) => {
    const isSelected = selectedChatIds.includes(chat.id);
    if (chat.isDraftGroup) {
      return <div key={chat.id} className="history-row history-draft-group" title="Existing blank drafts are kept in local storage and grouped here to reduce history noise">
        <button type="button" className="history-item" onClick={newChat} disabled={busy}>
          <span className="history-draft-group-title">New chat drafts</span>
          <small>{chat.draftCount} saved drafts · Start a fresh chat</small>
        </button>
      </div>;
    }
    return (
      <div
        key={chat.id}
        className={"history-row " + (busyChatId === chat.id ? "is-answering " : "") + (seenChatIds.current && !seenChatIds.current.has(chat.id) ? "is-new " : "") + (removingChatId === chat.id ? "is-removing " : "") + (chat.id === chatId && activeView === "chat" ? "active " : "") + (selectingChats ? "selection-active " : "") + (isSelected ? "row-selected" : "")}
        onClick={selectingChats ? () => setSelectedChatIds(ids => ids.includes(chat.id) ? ids.filter(id => id !== chat.id) : [...ids, chat.id]) : undefined}
      >
        {selectingChats ? (
          <div className="history-item-selectable">
            <span
              role="checkbox"
              aria-checked={isSelected}
              className={"chat-custom-checkbox " + (isSelected ? "checked" : "")}
              tabIndex={0}
              onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); setSelectedChatIds(ids => ids.includes(chat.id) ? ids.filter(id => id !== chat.id) : [...ids, chat.id]); } }}
            >
              {isSelected && <Check size={11} strokeWidth={3} />}
            </span>
            <span className="history-item-title truncate">{chat.title || "New chat"}</span>
          </div>
        ) : editingChatId === chat.id ? <ChatRenameInput initial={chat.title || ""} onSave={(name) => submitRename(chat.id, name)} onCancel={cancelRename} /> : <>

        <button type="button" disabled={busy && voiceMode} className="history-item" onClick={() => loadChat(chat.id)} onDoubleClick={(e) => startRename(e, chat)}
          onKeyDown={(e) => { if (e.key === "F2" && !busy) { e.preventDefault(); startRename(e, chat); } }}
          onContextMenu={(e) => { e.preventDefault(); if (!busy) e.currentTarget.parentElement?.querySelector(".history-menu-trigger")?.click(); }}>


          <span>{chat.title || "New chat"}</span>
          {busyChatId === chat.id && <span className="history-answering-dot" role="status" aria-label="Answering" title="Answering…" />}

        </button>

        {chat.pinned && <Pin size={12} className="history-pinned-mark" aria-label="Pinned conversation" />}

        <ActionMenu.Root onOpenChange={isOpen => { if (isOpen) pendingChatRename.current = null; }} onOpenChangeComplete={isOpen => { if (!isOpen && pendingChatRename.current?.id === chat.id) { const selected = pendingChatRename.current; setEditingChatId(selected.id); setEditingTitle(selected.title || ""); } }}>

          <ActionMenu.Trigger className="history-menu-trigger" disabled={busy} aria-label={`Actions for ${chat.title || "New chat"}`} title="Conversation actions"><MoreHorizontal size={16} /></ActionMenu.Trigger>

          <ActionMenu.Portal><ActionMenu.Positioner side="bottom" align="end" sideOffset={6} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup finalFocus={() => pendingChatRename.current?.id === chat.id ? false : true} className="action-menu-popup" aria-label="Conversation actions">

            <ActionMenu.Item onClick={async()=>{await call(bridge,"pinChat",chat.id,!chat.pinned);await syncChats()}}><Pin size={15}/>{chat.pinned ? "Unpin chat" : "Pin chat"}</ActionMenu.Item>

            <ActionMenu.Item onClick={()=>{pendingChatRename.current=chat;}}><Pencil size={15}/>Rename chat</ActionMenu.Item>

            <ActionMenu.Item onClick={async()=>{const r=parse(await call(bridge,"branchChat",chat.id,""),{});if(r.ok){await syncChats();await loadChat(r.chatId)}else showToast(r.error||"Could not branch this conversation.")}}><Layers size={15}/>Branch chat</ActionMenu.Item>

            <ActionMenu.Item onClick={()=>archiveChat(chat)}><Archive size={15}/>Archive chat</ActionMenu.Item>

            <ActionMenu.Item className="danger-action" onClick={event=>deleteChat(event,chat)}><Trash2 size={15}/>Move to Recently deleted</ActionMenu.Item>

          </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>

        </ActionMenu.Root>

      </>}

    </div>
    );
  };

  const deleteChat = async (event, chat) => {

    event.stopPropagation();

    if (busy || !(await confirmDialog(`“${chat.title || "New chat"}” will move to Recently deleted; attachments are preserved.`, { title: "Delete conversation?", confirmLabel: "Delete", danger: true }))) return;

    if (!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setRemovingChatId(chat.id); await new Promise(r => setTimeout(r, 160)); }
    const raw = await call(bridge, "deleteChat", chat.id);

    const result = typeof raw === "string" ? parse(raw, {}) : raw;

    if (!result?.ok) { setRemovingChatId(""); showToast(result?.error || "Could not delete this chat."); return; }
    await syncChats(); setRemovingChatId("");
    showToast("Moved to Recently deleted", { label: "Undo", run: async () => {
      const back = parse(await call(bridge, "manageChats", JSON.stringify([chat.id]), true), {});
      if (!back?.ok) showToast(back?.error || "Could not restore this chat."); await syncChats();
    } });

  };

  const cancelSelection = () => {setSelectingChats(false);setSelectedChatIds([]);setTrashMode(false);};

  const openBookmarks = async () => setSavedResponses(parse(await call(bridge, "getBookmarks"), []));
  const searchMessageText = useCallback(async (words) => parse(await call(bridge, "searchMessages", words), []), [bridge]);
  const openMessageHit = async (hit) => { setActiveView("chat"); await loadChat(hit.chatId); setTimeout(() => scrollToSourceMessage(hit.messageId), 150); };

  const openTrash = async () => {

    setTrashedChats(parse(await call(bridge, "getTrashedChats"), []));

    setTrashMode(true);setSelectingChats(true);setSelectedChatIds([]);setQuery("");

  };

  const manageSelected = async () => {

    const ids=[...selectedChatIds];

    if (!ids.length || busy) return;

    if (!trashMode && !(await confirmDialog(`Move ${ids.length} selected conversation${ids.length === 1 ? "" : "s"} to Recently deleted? Attachment files will be preserved.`, { title: "Delete conversations?", confirmLabel: "Delete", danger: true }))) return;

    const result=parse(await call(bridge,"manageChats",JSON.stringify(ids),trashMode),{});

    if (!result?.ok) {showToast(result?.error || "Conversation operation failed.");return;}

    showToast(`${result.count} conversations ${trashMode ? "restored" : "moved to Recently deleted"}.`);

    setSelectedChatIds([]);await syncChats();

    if (trashMode) setTrashedChats(parse(await call(bridge,"getTrashedChats"),[]));

  };

  // Archive keeps every message and only hides the chat from Recents; Settings › Data controls lists and restores it.
  const archiveChat = async (chat) => {
    const archived = !chat.archived;
    const r = parse(await call(bridge, "archiveChats", JSON.stringify([chat.id]), archived), {});
    await syncChats();
    if (!r.ok) { showToast(r.error || "Could not archive this chat."); return; }
    showToast(archived ? "Chat archived" : "Chat restored to Recents", archived ? { label: "Undo", run: async () => { await call(bridge, "archiveChats", JSON.stringify([chat.id]), false); await syncChats(); } } : null);
  };
  const loadChatRef = useRef(null); loadChatRef.current = loadChat;
  const openChatFromSettings = useCallback((id) => { setSettingsOpen(false); setActiveView("chat"); loadChatRef.current?.(id); }, [setActiveView]);
  const exportAllChats = async () => {
    const ids = navigationChats.map(c => c.id);
    if (!ids.length) return;
    const result=parse(await call(bridge,"exportChats",JSON.stringify(ids)),{});
    if (!result.cancelled) showToast(result.ok ? `${result.count} conversations exported locally.` : result.error || "Export failed.");
  };
  const exportSelected = async () => {

    const result=parse(await call(bridge,"exportChats",JSON.stringify(selectedChatIds)),{});

    if (!result.cancelled) showToast(result.ok ? `${result.count} conversations exported locally.` : result.error || "Export failed.");

  };

  const startRename = (event, chat) => {

    event.stopPropagation();

    pendingChatRename.current = null;

    setEditingChatId(chat.id);

    setEditingTitle(chat.title || "");

  };

  const submitRename = async (cid, name) => {
    if (editingChatId !== cid) return;
    pendingChatRename.current = null;
    const clean = String(name ?? editingTitle).trim();
    if (!clean) return; // empty names are rejected by ChatRenameInput
    setEditingChatId(null);
    await call(bridge, "renameChat", cid, clean);
    await syncChats();
  };

  const cancelRename = () => {

    pendingChatRename.current = null;

    setEditingChatId(null);

    setEditingTitle("");

  };

  const exportConversation = () => {

    if (!chatId || messages.length === 0) return;

    bridge?.exportChat?.(chatId);

  };

  // Shows a chat-typed PC command's outcome as the assistant's reply, and saves the exchange once it is final.
  const noteChatRun = (run) => {
    const entry = run?.id && chatRunsRef.current[run.id];
    if (!entry) return;
    entry.latest = run;
    const {content, final} = chatRunReply(run);
    setMessages((items) => items.map((m) => m.id === "run-" + run.id ? {...m, content, status: content ? "" : "Working on it…", streaming: !content} : m));
    if (!final || !entry.chat || entry.saved) return;
    entry.saved = true;
    Promise.resolve(call(bridge, "recordAssistantTurn", entry.chat, entry.text, content)).catch(() => showToast("This command ran, but it could not be saved in the chat."));
    delete chatRunsRef.current[run.id];
  };

  const materializeChat = async () => {
    if(currentChatRef.current)return currentChatRef.current;
    const raw=await call(bridge,"newChat");const id=typeof raw==="string"?parse(raw,raw):raw;
    if(!id)throw new Error("A conversation could not be created. Please retry.");
    // A temporary chat is marked before its first message, so nothing of it reaches history or memory.
    if(temporaryRef.current){const marked=parse(await call(bridge,"markTemporaryChat",id),{});if(marked?.ok)tempChatRef.current=id;}
    currentChatRef.current=id;setChatId(id);return id;
  };
  // Leaving a temporary chat deletes it for good (it is also purged at the next start-up).
  const discardTemporary = async () => {
    const id=tempChatRef.current;if(!id)return;
    tempChatRef.current="";
    try{await call(bridge,"discardTemporaryChat",id);}catch{/* purged at the next start-up */}
  };
  const toggleTemporary = async () => {
    if (busy) return;
    const next=!temporaryRef.current;
    const hadChat=!!tempChatRef.current;
    if(!next&&hadChat){await discardTemporary();setMessages([]);currentChatRef.current="";setChatId("");}
    else if(next&&currentChatRef.current){setMessages([]);currentChatRef.current="";setChatId("");setAttachment([]);}
    temporaryRef.current=next;setTemporary(next);setActiveView("chat");
    // Turning it on empties the screen, whose heading and footnote already say it is not saved: no second notice.
    if(!next)showToast(hadChat?"Temporary chat ended and deleted.":"Temporary chat off.");
    requestAnimationFrame(()=>document.querySelector("[aria-label=\"Message input\"]")?.focus());
  };

  const newChat = async () => {
    // 2026-11-30 sweep: this was a silent no-op while an answer was being written (the button looked broken).
    if (busy || nativeBusy.current) { showToast(tempChatRef.current ? "Wait for this answer before leaving a temporary chat." : "Wait for this answer, or press Stop, before starting a new chat."); return; }
    navigationEpoch.current++;
    chatNavigationPending.current = false;
    // A new chat ends an automatic Agent job (the Agent desk's manual mode is the user's choice and stays).
    if (!busy && autoAgentRef.current) { autoAgentRef.current = false; setAgentMode(false); }

    voiceStartToken.current++; releaseVoiceCapture(voiceCaptureRef); bridge?.cancelVoiceInput?.(); voiceOptions.current.pending=false; setVoiceEvent(null); setVoiceState("idle");

    if (busy) return;

    // POLISH 1.3: New chat while already on an empty, unsent chat does nothing except focus the input.
    if (activeView === "chat" && !messages.length && !tempChatRef.current) { requestAnimationFrame(()=>document.querySelector("[aria-label=\"Message input\"]")?.focus()); return; }

    if (tempChatRef.current) { discardTemporary(); temporaryRef.current = false; setTemporary(false); }

    completedDuration.current = null;

    keepAtBottom.current = true;

    setAttachment([]);

    setMessages([]);

    setActiveView("chat");

    currentChatRef.current="";setChatId("");
    requestAnimationFrame(()=>document.querySelector("[aria-label=\"Message input\"]")?.focus());

  };

  const openImagePrompt = useCallback((prompt, referencePath = null, studioOptions = null) => {
    studioOptionsRef.current = studioOptions && (studioOptions.seed != null || studioOptions.negative || studioOptions.brief) ? studioOptions : null;
    if (studioOptions?.autoSend) setComposerAutoSend(true);

    setComposerPrefill(prompt);

    if (referencePath) setAttachment([{path: referencePath, name: referencePath.split(/[\\/]/).pop(), kind: "image"}]);

    setActiveView("chat");

  }, []);

  const studioOptionsRef = useRef(null);
  // Image progress ("Generating image · step 7 of 28") lives on the chat message, not the global status.
  const studioStatus = useMemo(() => {
    if (!busy) return status;
    const live = [...messages].reverse().find(m => m.role === "assistant" && (m.taskType === "image" || m.activeKind === "image" || m.imageAction) && m.status);
    return live?.status || status;
  }, [busy, status, messages]);
  const sending = useRef(false);
  // Between Enter and the first word there are several awaits; a second message sent in that gap would stop the first.
  const send = async (text, file, studio = null, edited = false) => {
    if (sending.current) return false;
    sending.current = true;
    try { return await sendNow(text, file, studio, edited); }
    finally { sending.current = false; }
  };
  const sendNow = async (text, file, studio, edited) => {
    if (chatNavigationPending.current) {
      showToast("Wait for the conversation to open.");
      return false;
    }
    if (studio?.brief) studioOptionsRef.current = { ...(studioOptionsRef.current || {}), ...studio };
    const imageBrief = !!studioOptionsRef.current?.brief && (!(file || []).length || !!studioOptionsRef.current?.photo);
    let useAgent = agentMode && !imageBrief;
    // A short go-ahead ("yes", "go ahead", "do it") continues the Agent job that just answered; anything else is routed afresh.
    const continuesAgent = /^(?:yes|yeah|yep|ok(?:ay)?|sure|go\s+ahead|do\s+it|proceed|continue|carry\s+on|please\s+do|sounds\s+good|confirm(?:ed)?)\b[\s\w,.!]{0,40}$/i.test(String(text || "").trim());
    if (useAgent && autoAgentRef.current && agentInfo?.active !== true && !continuesAgent) { useAgent = false; autoAgentRef.current = false; setAgentMode(false); }
    // Local assistant actions (open/play an app, gaming mode, email) become a confirm card
    // instead of a chat turn; nothing runs until the user confirms on the card.
    if (!useAgent && !imageBrief && !edited && !(file || []).length && bridge?.assistantPlan) {
      let plan = {}; try { plan = parse(await call(bridge, "assistantPlan", text), {}); } catch { plan = {}; }
      if (plan?.ok && plan.card) { setAssistantCards(cards => mergeAssistantCard(cards, plan.card)); return true; }
      if (plan?.ok && plan.run) {
        // The command runs in the Tasks tray and is also answered here, in the conversation.
        chatRunsRef.current[plan.run.id] = {text, chat: ""};
        setAssistantRuns(runs => mergeRun(runs, plan.run));
        const stamp = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        try { chatRunsRef.current[plan.run.id].chat = await materializeChat(); } catch { delete chatRunsRef.current[plan.run.id]; return true; }
        setMessages((items) => [...items, { id: "local-" + Date.now(), role: "user", content: text, enterAnimate: true, time: stamp }, { id: "run-" + plan.run.id, role: "assistant", content: "", status: "Working on it…", streaming: true }]);
        noteChatRun(chatRunsRef.current[plan.run.id].latest || plan.run);
        return true;
      }
    }
    try {await materializeChat();} catch(error) {showToast(error.message);return false;}

    // One smart chat box: multi-step file / project / code jobs go to the local Agent automatically.
    if (!useAgent && !imageBrief && !voiceMode && agentInfo?.available === true && bridge?.routeMessage) {
      let route = {}; try { route = parse(await call(bridge, "routeMessage", text, !!(file || []).length), {}); } catch { route = {}; }
      if (route?.route === "agent") { useAgent = true; autoAgentRef.current = true; setAgentMode(true); }
    }

    if (useAgent) {

      if (agentInfo?.available !== true) { setAgentMode(false); setAgentError(agentInfo?.reason || "Local Agent dependencies are unavailable. Retry after repairing the application package."); return false; }

      const result = file.length ? await agentRequest("startAgentWithAttachments", text, JSON.stringify(file.map(item => item.path))) : await agentRequest("startAgent", text);

      // A job the router chose falls back to a normal answer instead of losing the message.
      if (!result?.ok && autoAgentRef.current) { autoAgentRef.current = false; setAgentMode(false); }
      else if (!result?.ok) { setAgentError(result?.error || "The local agent connection is unavailable."); return false; }
      else {

      if (result.chatId) { currentChatRef.current=result.chatId; setChatId(result.chatId); }

      setAgentError(""); setAgentInfo(info => ({...info, active: true})); return true;
      }

    }

    voiceOptions.current.pending=voiceOptions.current.enabled;

    keepAtBottom.current = true;

    taskStartedAt.current = Date.now();

    renderClock.current = {started: performance.now()};

    completedDuration.current = null;

    setElapsedSeconds(0);

    const id = "local-" + Date.now();

    setMessages((items) => [...items, { id, role: "user", content: text, enterAnimate: true, attachments: file.map((item) => item.path), attachment: file[0]?.path || "", fileKind: file[0]?.kind, time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) }]);

    setBusy(true);

    setStatus("Routing to a local model…");

    // Image Studio seed lock / negative prompt ride along with the next prompt it prefilled.
    const studioOptions = studioOptionsRef.current; studioOptionsRef.current = null;
    if (studioOptions && (!file.length || studioOptions.photo) && bridge?.sendStudioPrompt) bridge.sendStudioPrompt(text, JSON.stringify(file.length ? { ...studioOptions, attachments: file.map((item) => item.path) } : studioOptions), () => {});
    else bridge?.sendMessage?.(text, JSON.stringify(file.map((item) => item.path)), taskStartedAt.current);

  };

  const setThemeTo = async (next) => { if (next === theme) return; writeUI("themeMode",next);writeTheme(next);window.dispatchEvent(new Event("offline-studio-display"));try { await preferenceRequest(bridge,"saveAppearancePreferences",JSON.stringify({theme:next})); } catch(e) {showToast(e.message);} };
  const openAgentDesk = () => { if (agentInfo?.available !== true) return; autoAgentRef.current=false;setAgentMode(true);setActiveView("chat");setInspectorOpen(true); };
  const navigateTo = (view) => { setActiveView(view); if (view === "library") loadLibrary(false); };
  const navBind = useRef({});
  // Projects in the sidebar: names from the projects store, chats nested by the chat list's projectId.
  const loadSidebarProjects = useCallback(async () => {
    if (!bridge?.workspaceRequest) return;
    try { const {value} = await workspaceCall(bridge, "projectsList", {}); setSidebarProjects(Array.isArray(value?.projects) ? value.projects : Array.isArray(value) ? value : []); } catch { /* projects unavailable */ }
  }, [bridge]);
  // Loaded once; the Projects page announces saves, assignments and deletes with studio:projects-changed.
  // Reloading on every view change sent a workspace job that collided with the page's own (diagnostics round 3).
  useEffect(() => { loadSidebarProjects(); }, [loadSidebarProjects]);
  useEffect(() => { if (bridge) initFeedback(bridge); }, [bridge]);
  useEffect(() => { const reload = () => { loadSidebarProjects(); syncChats(); }; window.addEventListener("studio:projects-changed", reload); return () => window.removeEventListener("studio:projects-changed", reload); }, [loadSidebarProjects]);
  useEffect(() => {
    const onNavigate = (event) => { const view = String(event.detail || ""); if (["projects","studio","images","knowledge","library","assistant","documents"].includes(view)) navBind.current.navigateTo?.(view); };
    const onOpenSettings = (event) => navBind.current.openSettings?.(String(event.detail || "Chat"));
    window.addEventListener("studio:navigate", onNavigate);
    window.addEventListener("studio:open-settings", onOpenSettings);
    return () => { window.removeEventListener("studio:navigate", onNavigate); window.removeEventListener("studio:open-settings", onOpenSettings); };
  }, []);
  const handleTheme = async () => { writeUI("themeMode",theme === "dark" ? "light" : "dark");writeTheme(theme === "dark" ? "light" : "dark");window.dispatchEvent(new Event("offline-studio-display"));try { await preferenceRequest(bridge,"saveAppearancePreferences",JSON.stringify({theme:theme === "dark" ? "light" : "dark"})); } catch(e) {showToast(e.message);} };

  const openSettings = (section = "Chat") => { setSettingsSection(section); setSettingsOpen(true); };
  navBind.current = { navigateTo, openSettings };
  // Back / Forward (Alt+← / Alt+→): the places you visited in this session, as views and chats.
  const navHistory = useRef({ stack: [], index: -1, moving: false });
  useEffect(() => {
    const h = navHistory.current, here = { view: activeView, chat: chatId };
    if (h.moving) { h.moving = false; return; }
    const top = h.stack[h.index];
    if (top && top.view === here.view && top.chat === here.chat) return;
    h.stack = [...h.stack.slice(0, h.index + 1), here].slice(-50); h.index = h.stack.length - 1;
  }, [activeView, chatId]);
  const goHistory = (step) => {
    const h = navHistory.current, target = h.stack[h.index + step];
    if (!target || busy) return;
    h.index += step; h.moving = true;
    if (target.chat && target.chat !== chatId) loadChat(target.chat);
    setActiveView(target.view);
  };
  const stepChat = (step) => {
    const list = navigationChats.filter(chat => !chat.isDraftGroup);
    if (!list.length || busy) return;
    const at = list.findIndex(chat => chat.id === chatId);
    const next = list[at < 0 ? 0 : Math.min(list.length - 1, Math.max(0, at + step))];
    if (next && next.id !== chatId) { setActiveView("chat"); loadChat(next.id); }
  };
  const windowCommand = async (command) => {
    if (bridge?.windowCommand) { const r = parse(await call(bridge, "windowCommand", command), {}); if (!r.ok) showToast(r.error || "That window command is unavailable."); else if (r.zoom && command.startsWith("zoom")) showToast("Zoom " + Math.round(r.zoom * 100) + "%"); return; }
    if (command === "fullscreen") { if (document.fullscreenElement) document.exitFullscreen?.(); else document.documentElement.requestFullscreen?.(); return; }
    const current = Number(document.body.style.zoom || 1), steps = [0.5, 0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];
    const next = command === "zoomReset" ? 1 : command === "zoomIn" ? (steps.find(z => z > current + 1e-6) ?? 2) : ([...steps].reverse().find(z => z < current - 1e-6) ?? 0.5);
    document.body.style.zoom = String(next);
  };
  const lastEditable = useRef(null);
  useEffect(() => {
    const track = (e) => { const t = e.target; if (t?.closest?.(".app-menubar-wrap, .app-menu-popup")) return; if (t?.matches?.("input, textarea, [contenteditable=true]")) lastEditable.current = t; };
    document.addEventListener("focusin", track);
    return () => document.removeEventListener("focusin", track);
  }, []);
  const editCommand = (command) => {
    const target = lastEditable.current && document.contains(lastEditable.current) ? lastEditable.current : null;
    target?.focus();
    let ok = false;
    try { ok = document.execCommand(command); } catch { ok = false; }
    if (!ok && command === "paste") showToast("Press Ctrl+V to paste.");
  };
  const toggleStatusBar = () => { const next = !statusBarHidden; setStatusBarHidden(next); preferenceRequest(bridge, "saveAppearancePreferences", JSON.stringify({ ui_status_bar: next ? "hidden" : "shown" })).then(() => window.dispatchEvent(new Event("offline-studio-display"))).catch(e => { setStatusBarHidden(!next); showToast(e.message || "The status bar setting could not be saved."); }); };
  const startNewProject = () => { setActiveView("projects"); requestAnimationFrame(() => requestAnimationFrame(() => document.querySelector('[aria-label="New project name"], .project-new-button, [data-new-project]')?.focus())); };
  const appCommands = {
    newChat: () => { setActiveView("chat"); newChat(); }, voiceConversation: () => { setActiveView("chat"); if (!voiceMode) toggleLiveVoiceMode(); }, newTemporary: () => { setActiveView("chat"); toggleTemporary(); }, newProject: startNewProject, newImage: () => setActiveView("studio"),
    openFolder: () => { if (agentInfo?.available === true) { autoAgentRef.current = false; setAgentMode(true); setActiveView("chat"); setInspectorOpen(true); } else showToast("Open Folder uses the Agent desk, which is not available on this computer."); },
    importData: () => openSettings("Memory"), exportConversation: () => { if (chatId && messages.length) exportConversation(); else showToast("Open a conversation to export it."); },
    closeChat: () => { setActiveView("chat"); newChat(); }, quit: () => bridge?.closeApp?.(),
    undo: () => editCommand("undo"), redo: () => editCommand("redo"), cut: () => editCommand("cut"), copy: () => editCommand("copy"), paste: () => editCommand("paste"), delete: () => editCommand("delete"), selectAll: () => editCommand("selectAll"),
    find: openFind, settings: () => setSettingsOpen(true),
    toggleSidebar: () => setSidebarOpen(open => !open), toggleSidePanel, toggleStatusBar, commandPalette: () => setCommandOpen(true),
    back: () => goHistory(-1), forward: () => goHistory(1), previousChat: () => stepChat(-1), nextChat: () => stepChat(1),
    zoomIn: () => windowCommand("zoomIn"), zoomOut: () => windowCommand("zoomOut"), zoomReset: () => windowCommand("zoomReset"), fullScreen: () => windowCommand("fullscreen"),
    themeDark: () => setThemeTo("dark"), themeLight: () => setThemeTo("light"), toggleTheme: () => setThemeTo(theme === "dark" ? "light" : "dark"),
    helpDocs: () => setHelpTopic("docs"), shortcuts: () => setShortcutsOpen(true), welcome: () => setWelcomeOpen(true), helpNew: () => setHelpTopic("new"), helpTroubleshoot: () => setHelpTopic("troubleshoot"),
    systemStatus: () => openSettings("Model Status"), helpFeedback: () => setHelpTopic("feedback"), helpUpdates: () => setHelpTopic("updates"), about: () => setAboutOpen(true),
  };
  const appCommandsRef = useRef(appCommands); appCommandsRef.current = appCommands;

  useEffect(() => {

    const onShortcut = (event) => {

      // A modal or open menu owns keyboard interaction until it is dismissed.

      // A menu that is only animating out no longer counts.
      if (document.querySelector('[role="dialog"]:not(.is-closing), [role="menu"]:not(.is-closing)')) return;

      // Esc stops the answer being written (a menu, dialog or message edit takes Esc first).
      if (event.key === "Escape" && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey && busy && !(busyChatId && chatId && busyChatId !== chatId) && !voiceMode && !event.defaultPrevented && event.target?.getAttribute?.("aria-label") !== "Edit message") { event.preventDefault(); bridge?.stop?.(); setStatus("Stopping…"); return; }

      // Shift Esc: back to the message box from anywhere.
      if (event.key === "Escape" && event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) { event.preventDefault(); setActiveView("chat"); requestAnimationFrame(() => document.querySelector('textarea[aria-label="Message input"]')?.focus()); return; }

      const run = (name) => { event.preventDefault(); appCommandsRef.current[name]?.(); };
      if (event.key === "F11" && !event.ctrlKey && !event.altKey && !event.shiftKey) { run("fullScreen"); return; }
      const typing = event.target?.matches?.("input, textarea, [contenteditable=true]");
      if (event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey && !typing && (event.key === "ArrowLeft" || event.key === "ArrowRight")) { run(event.key === "ArrowLeft" ? "back" : "forward"); return; }

      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;

      const key = event.key.toLowerCase();
      if (event.shiftKey && (event.code === "BracketLeft" || event.code === "BracketRight")) { run(event.code === "BracketLeft" ? "previousChat" : "nextChat"); return; }
      if (event.shiftKey && key === "p") { run("newProject"); return; }
      if (event.shiftKey && key === "i") { run("newImage"); return; }
      if (event.shiftKey && key === "t") { run("toggleTheme"); return; }
      if (event.shiftKey && key === "l") { event.preventDefault(); setActiveView("chat"); requestAnimationFrame(() => document.querySelector(".model-chip")?.click()); return; }
      if (!event.shiftKey && (key === "=" || key === "+")) { run("zoomIn"); return; }
      if (!event.shiftKey && key === "-") { run("zoomOut"); return; }
      if (!event.shiftKey && key === "0") { run("zoomReset"); return; }
      if (!event.shiftKey && key === "w") { run("closeChat"); return; }
      if (!event.shiftKey && key === "q") { run("quit"); return; }

      if (key === "n" && event.shiftKey) { event.preventDefault(); toggleTemporary(); }

      else if (key === "n") { event.preventDefault(); newChat(); }

      else if ((key === "m" || key === "e") && event.shiftKey) { event.preventDefault(); window.dispatchEvent(new Event("studio:effort-menu")); }
      else if (key === "d" && event.shiftKey && !busy) { event.preventDefault(); toggleVoiceCapture(); }

      else if (key === "k") {event.preventDefault();setCommandOpen(true);}
      else if (key === "/") {event.preventDefault();setShortcutsOpen(true);}
      else if (key === "f") {event.preventDefault();openFind();}



      else if (key === "c" && event.shiftKey) { const last = [...messages].reverse().find((m) => m.role === "assistant" && !m.streaming && String(m.content || "").trim()); if (last) { event.preventDefault(); copyLocalText(bridge, answerWithSources(String(last.content), last)).then((ok) => showToast(ok ? "Copied the last response." : "Could not copy the last response.")); } }

      else if (key === "b" && event.shiftKey) { event.preventDefault(); toggleSidePanel(); }
      else if (key === "b") { event.preventDefault(); setSidebarOpen((open) => !open); }

      else if (key === ",") { event.preventDefault(); setSettingsOpen(true); }

      else if (key === "e") { if (chatId && messages.length > 0) { event.preventDefault(); exportConversation(); } }

    };

    window.addEventListener("keydown", onShortcut);

    return () => window.removeEventListener("keydown", onShortcut);

  }, [busy, busyChatId, bridge, chatId, messages, voiceMode]);



  // Auto-read: when an answer finishes (busy true → false) read it aloud once, offline. Live Voice speaks on its own.
  useEffect(()=>{
    const prev=autoReadPrev.current;autoReadPrev.current={busy,id:prev.id};
    if(!autoRead||voiceMode||busy||!prev.busy||!bridge)return;
    const last=[...messages].reverse().find(m=>m.role==="assistant");
    if(!last||String(last.id)===prev.id||last.error||last.type==="image"||last.images?.length)return;
    const text=stripUiControlArtifacts(last.content||"").trim();
    if(!text||/^(?:Error:|Image engine error:|Vision error:|Document error:|Routing error:)/i.test(text))return;
    autoReadPrev.current.id=String(last.id);
    call(bridge,"speakResponse",String(last.id),text).catch(()=>{});
  },[busy,autoRead,voiceMode,bridge,messages]);
  // The code preview and the workspace inspector share the right-hand column: one at a time.
  const closeInspectorForArtifact=useCallback(()=>setInspectorOpen(false),[]);
  useEffect(()=>{if(inspectorOpen)window.dispatchEvent(new Event("studio:artifact-close"));},[inspectorOpen]);
  const imageDetail = useImageDetail(bridge);
  // One tap on the latest answer: ask the same thing again with or without the web.
  const regenerateLatest = useCallback(async (kind, model, name) => {
    if (busy) return;
    if (kind === "model") {
      if (!chatId || !bridge?.setChatModel) return;
      const result = parse(await call(bridge, "setChatModel", chatId, model), {});
      if (!result.ok) { showToast(result.error || "The model could not be changed."); return; }
      showToast("Answering again with " + (formatModelName(name || "").name || "the selected model"));
      bridge?.retryLastMessage?.();
      return;
    }
    if (kind === "shorter" || kind === "longer") {
      const result = parse(await call(bridge, "retryLastMessageStyled", kind), {});
      if (!result.ok) showToast(result.error || "The answer could not be regenerated.");
      return;
    }
    bridge?.retryLastMessage?.();
  }, [bridge, busy, chatId]);
  const redoLatest = useCallback((withWeb) => {
    const question = [...messages].reverse().find(m => m.role === "user")?.content?.trim();
    if (!question) return;
    const clean = question.replace(/^(?:please\s+)?(?:search\s+(?:the\s+)?(?:web|internet|online)|google)(?:\s+(?:about|for|on))?\s*:?\s*/i, "").replace(/\s*\(answer from what you know, without the web\)$/i, "");
    send(withWeb ? "Search the web: " + clean : clean + " (answer from what you know, without the web)", []);
  }, [messages, send]);
  // Edit any message you sent: the conversation from that point is kept as an earlier version (‹ n / m ›) and the
  // new text is sent from there. Switching versions swaps everything below the edited message.
  const editMessageAt = useCallback(async (message, text) => {
    const sourceId = message.sourceMessageId ?? message.id;
    const result = parse(await call(bridge, "branchFromMessage", String(sourceId), text), {});
    if (!result.ok) { showToast(result.error || "This message could not be edited."); return; }
    const list = Array.isArray(result.messages) ? result.messages : [];
    setMessages(list);
    setBranchHint({ at: list.length, branch: { forkIndex: result.forkIndex, slot: (result.count || 2) - 1, count: result.count || 2 } });
    // The files of the edited message go with its new text; an edit is always a chat message, never a PC command.
    const paths = message.attachments?.length ? message.attachments : message.attachment ? [message.attachment] : [];
    const files = paths.map(item => typeof item === "string" ? { path: item, kind: paths.length === 1 ? message.fileKind : undefined } : item).filter(item => item?.path);
    if (await send(text, files, null, true) === false) { setComposerPrefill(text); setAttachment(files); showToast("The edited message was not sent. It is in the message box."); }
  }, [bridge, send]);
  const editMessageHandler = useRef(editMessageAt);
  useLayoutEffect(() => { editMessageHandler.current = editMessageAt; }, [editMessageAt]);
  const onEditMessage = useCallback((text, message) => editMessageHandler.current(message, text), []);
  const switchBranch = useCallback(async (forkIndex, slot) => {
    if (busy) return;
    const result = parse(await call(bridge, "switchBranch", forkIndex, slot), {});
    if (!result.ok) { showToast(result.error || "That version could not be opened."); return; }
    setBranchHint(null);
    setMessages(Array.isArray(result.messages) ? result.messages : []);
  }, [bridge, busy]);
  // Until the chat is reloaded, the message just sent from an edit shows its version number.
  const shownMessages = useMemo(() => {
    const at = branchHint?.at;
    if (at == null || messages[at]?.role !== "user" || messages[at].branch) return messages;
    return messages.map((m, i) => i === at ? { ...m, branch: branchHint.branch } : m);
  }, [messages, branchHint]);
  const uploadPhotoToChat = async (stylePrompt, style = null) => { const files = parse(await call(bridge, "pickAttachment", "image"), []); if (!Array.isArray(files) || !files.length) return; await newChat(); setAttachment(files.slice(0, 1)); if (style?.id) studioOptionsRef.current = { brief: imageBriefOptions({ style }), photo: true }; setComposerPrefill(stylePrompt ? "Restyle this photo as " + (style?.title || stylePrompt) : "Edit this photo: "); };
  useEffect(() => {
    if (activeView !== "images") return;
    if (typeof window !== "undefined" && typeof window.requestIdleCallback === "function") {
      const handle = window.requestIdleCallback(() => warmTemplateThumbs(36), { timeout: 3000 });
      return () => window.cancelIdleCallback(handle);
    }
    const t = setTimeout(() => warmTemplateThumbs(36), 1500);
    return () => clearTimeout(t);
  }, [activeView]);
  const sideItems = useMemo(() => sidePanelItems(shownMessages), [shownMessages]);
  const renderStart = chatRenderStart(shownMessages, renderCount);
  const showEarlierMessages = () => {
    const viewport = scrollViewport.current; const height = viewport?.scrollHeight || 0, top = viewport?.scrollTop || 0;
    keepAtBottom.current = false;
    setRenderCount(count => count + CHAT_RENDER_WINDOW);
    // Keep the message the person was reading in place while older ones appear above it.
    requestAnimationFrame(() => { if (viewport) viewport.scrollTop = viewport.scrollHeight - height + top; });
  };
  const composerProps = { autoRead, onAutoReadChange: setAutoRead, bridge, chatId, busy, busyElsewhere: !!(busy && busyChatId && chatId && busyChatId !== chatId), onSend: send, attachment, setAttachment, voiceState, voicePartial, voiceEvent, voiceError, voiceMode, liveVoiceState, liveSession, onLiveControl:liveControl, onLiveVoiceToggle:toggleLiveVoiceMode, clearVoiceError: () => setVoiceError(""), onVoiceInserted: () => setVoiceEvent(null), onVoiceToggle: toggleVoiceCapture, dragActive, reasoningModel: supportsThinking(modelHealth?.modelName || modelHealth?.modelPath || ""), onEditLast: () => { if (busy || voiceMode) return false; const index = lastEditableUserIndex(shownMessages); if (index < 0) return false; setEditRequest(r => ({ id: shownMessages[index].id, nonce: r.nonce + 1 })); return true; }, initialText: composerPrefill, autoSendPrefill: composerAutoSend, onPrefillConsumed: () => { setComposerPrefill(""); setComposerAutoSend(false); }, showImageStrip: !messages.length, imageLevel: imageDetail?.level || "standard", agentMode, agentInfo, onAgentModeChange: null, toolbarExtras: null };

  const renderProfile = expanded => <ProfileMenu theme={theme} onTheme={setThemeTo} onSettings={()=>openSettings("Chat")} onModels={()=>openSettings("Model Manager")} onShortcuts={()=>setShortcutsOpen(true)} onAbout={()=>setAboutOpen(true)} onMcp={()=>setMcpManagerOpen(true)} onRuntime={()=>openSettings("Model Status")} onAgentDesk={openAgentDesk} agentAvailable={agentInfo?.available===true} name={userName||""} expanded={expanded}/>;

  return <PresentationContext.Provider value={presentation}><MotionConfig reducedMotion={presentation.ui_motion==="reduced"?"always":"user"}><div className={"app-shell"+(sidebarOpen?" sidebar-open":"")+(statusBarHidden?" status-bar-hidden":"")}><AppMenuBar commands={appCommands} theme={theme}/>{dragActive && <div className="window-drop-overlay" role="status" aria-live="polite"><div><span className="window-drop-icon"><Plus size={22} aria-hidden="true" /></span><strong>Add anything</strong><span>Drop files here to add them to the conversation</span></div></div>}<a className="skip-link" href="#main-content" onClick={e=>{e.preventDefault();document.getElementById("main-content")?.focus();}}>Skip to content</a>
      <HoverTooltips/>
      {!sidebarOpen && <Rail activeView={activeView} inConversation={messages.length>0} onNavigate={navigateTo} onHome={newChat} sidebarOpen={false} onExpandSidebar={()=>setSidebarOpen(true)} profile={renderProfile(false)}/>}

      <aside id="workspace-sidebar" aria-label="Workspace navigation" className={"sidebar " + (!sidebarOpen ? "sidebar-collapsed" : "")}><PanelResizeHandle variable="--sidebar-width" storageKey="sidebarWidth" min={220} initial={260} max={360} side="right"/>

        <div className="brand-row"><span className="brand-name">Offline Studio</span><IconButton className="sidebar-close" title="Collapse sidebar" aria-expanded={sidebarOpen} aria-controls="workspace-sidebar" onClick={() => setSidebarOpen(false)}><PanelLeftClose size={18} /></IconButton></div>

        <button className="new-chat-button" onClick={newChat} title="New chat" aria-keyshortcuts="Control+N Meta+N"><SquarePen size={17} strokeWidth={1.75} /><span>New chat</span><span className="shortcut">Ctrl N</span></button>

        {(()=>{const searchRow=<button type="button" className="nav-item sidebar-search-toggle" aria-label="Search chats" aria-expanded={filterOpen||!!query} aria-controls="history-filter" onClick={()=>{if(!sidebarOpen)setSidebarOpen(true);else if(filterOpen&&!query){setFilterOpen(false);return;}setFilterOpen(true);setTimeout(()=>document.getElementById("history-filter")?.focus(),0);}}><Search size={17} strokeWidth={1.75} aria-hidden="true"/><span className="nav-label">Search chats</span></button>;return sidebarOpen?<Rail expanded activeView={activeView} onNavigate={navigateTo} sidebarOpen={true} lead={searchRow}/>:searchRow;})()}

        <ProjectsSection projects={sidebarProjects} chats={chats} activeChat={activeView === "chat" ? chatId : ""} activeProject={activeView === "projects" ? requestedProject : ""} onOpenProject={(id)=>{setRequestedProject(id);setActiveView("projects");}} onOpenChat={(id)=>{setActiveView("chat");loadChat(id);}} onAllProjects={()=>{setRequestedProject("");setActiveView("projects");}}/>
        <div className="history-head"><span>{trashMode?"Recently deleted":"Recents"}</span><WorkspaceMenu label="Conversation management" items={[
          {id:"select-chats",label:"Select conversations",Icon:Check,disabled:busy,run:()=>{setSelectingChats(true);setSelectedChatIds([])}},
          {id:"bookmarks",label:"Bookmarked responses",Icon:Bookmark,run:openBookmarks},
          {id:"export-all",label:"Export all conversations",Icon:Download,disabled:busy||trashMode||!navigationChats.length,run:exportAllChats},
          {id:"deleted-chats",label:"Recently deleted",Icon:Trash2,disabled:busy,run:openTrash}
        ]}/></div>
        {(filterOpen||!!query)&&<div className="history-search-wrap is-inline"><Search size={15} aria-hidden="true"/><input id="history-filter" aria-label="Filter chats" className="history-search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search chats"
          onKeyDown={e=>{if(e.key==="Escape"){e.preventDefault();e.stopPropagation();setQuery("");setFilterOpen(false);}}} onBlur={e=>{if(!e.currentTarget.value)setFilterOpen(false);}}/></div>}

        {selectingChats && <ChatBulkBar count={selectedChatIds.length} total={visibleChats.length} busy={busy} trashMode={trashMode} onSelectAll={() => setSelectedChatIds(visibleChats.map(c => c.id))} onClear={() => setSelectedChatIds([])} onDelete={manageSelected} onExport={exportSelected} onCancel={cancelSelection} />}

        <VirtualChatList groups={groupedChats} chats={visibleChats} filter={query.trim()} renderRow={renderChatRow} empty={!chatsLoaded?<div className="list-skeleton" aria-busy="true" aria-label="Loading chats">{Array.from({length:8},(_,i)=><span key={i} className="skeleton-row"/>)}</div>:trashMode?"No deleted conversations.":"Your conversations will appear here."}/>

        {sidebarOpen && <div className="sidebar-footer">{renderProfile(true)}</div>}

      </aside>

    {sidebarOpen && <button type="button" className="sidebar-scrim" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}

    <main id="main-content" tabIndex={-1} className={"main-panel"+(temporary?" is-temporary":"")}>

      <header className="topbar">
        <div className="topbar-left">
          {activeView!=="chat"?<span className="workspace-title">{VIEW_TITLES[activeView]}</span>:messages.length>0&&(()=>{
            // The conversation title is also its menu: pin, rename, branch, export, delete — without opening the sidebar.
            const current=chats.find(c=>c.id===chatId), title=current?.title||"Chat";
            if(!current) return <div className="context-title" title={title}><span>{title}</span></div>;
            if(titleEditing) return <div className="context-title is-editing"><ChatRenameInput initial={title} onSave={async(name)=>{setTitleEditing(false);await call(bridge,"renameChat",current.id,name);await syncChats()}} onCancel={()=>setTitleEditing(false)}/></div>;
            return <ActionMenu.Root onOpenChange={isOpen=>{if(isOpen)pendingTitleRename.current=false}} onOpenChangeComplete={isOpen=>{if(!isOpen&&pendingTitleRename.current){pendingTitleRename.current=false;setTitleEditing(true)}}}>
              <ActionMenu.Trigger className="context-title context-title-button" disabled={busy} title={title} aria-label={`${title} — conversation menu`}><span>{title}</span><ChevronDown size={13} aria-hidden="true"/></ActionMenu.Trigger>
              <ActionMenu.Portal><ActionMenu.Positioner side="bottom" align="start" sideOffset={6} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup finalFocus={()=>pendingTitleRename.current?false:true} className="action-menu-popup" aria-label="This conversation">
                <ActionMenu.Item onClick={async()=>{await call(bridge,"pinChat",current.id,!current.pinned);await syncChats()}}><Pin size={15}/>{current.pinned?"Unpin chat":"Pin chat"}</ActionMenu.Item>
                <ActionMenu.Item onClick={()=>{pendingTitleRename.current=true}}><Pencil size={15}/>Rename chat</ActionMenu.Item>
                <ActionMenu.Item onClick={async()=>{const r=parse(await call(bridge,"branchChat",current.id,""),{});if(r.ok){await syncChats();await loadChat(r.chatId)}else showToast(r.error||"Could not branch this conversation.")}}><Layers size={15}/>Branch chat</ActionMenu.Item>
                <ActionMenu.Item onClick={exportConversation}><Download size={15}/>Export conversation</ActionMenu.Item>
                <ActionMenu.Item onClick={()=>archiveChat(current)}><Archive size={15}/>{current.archived?"Unarchive chat":"Archive chat"}</ActionMenu.Item>
                <ActionMenu.Item className="danger-action" onClick={event=>deleteChat(event,current)}><Trash2 size={15}/>Move to Recently deleted</ActionMenu.Item>
              </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
            </ActionMenu.Root>;
          })()}
          {activeView==="chat"&&<ModelSelector modelHealth={modelHealth} currentChat={chatId} bridge={bridge} busy={busy||voiceMode} onRefresh={refreshModelHealth} onOpenChat={loadChat} onOpenSettings={()=>openSettings("Chat")}/>}
        </div>
        <div className="topbar-right">{activeView==="chat"&&<IconButton className={"temporary-toggle"+(temporary?" is-on":"")} title={temporary?"Temporary chat is on · Ctrl Shift N":"Temporary chat · Ctrl Shift N"} aria-pressed={temporary} onClick={toggleTemporary}><MessageCircleDashed size={18}/></IconButton>}<StatusChip modelHealth={modelHealth} busy={busy} status={status} elapsedSeconds={elapsedSeconds} messages={messages} voiceMode={voiceMode} attention={assistantRuns.some(r=>r.status==="awaiting")?"Needs your OK":""} onRuntime={()=>openSettings("Model Status")} onUnload={async()=>{const r=parse(await call(bridge,"unloadModels"),{});if(!r.ok)throw new Error(r.error||"Unload failed");refreshModelHealth?.();}} onUnloadModel={async kind=>{const r=parse(await call(bridge,"unloadModel",kind),{});if(!r.ok)throw new Error(r.error||"Unload failed");if(r.status)setModelHealth(r.status);refreshModelHealth?.();}}/><TaskTray cards={assistantCards} runs={assistantRuns.filter(r => r.source === "chat" || r.source === "voice").slice(0, 10)} renderRun={run => <RunCard run={run} onDecide={(runId, index, allow) => call(bridge, "assistantDecide", runId, index, !!allow)} onCancel={runId => call(bridge, "assistantStop", runId)} onOpenFile={async path => { const r = parse(await call(bridge, "assistantOpenFile", path), {}); showToast(r?.ok ? r.message : (r?.error || "Could not open that file.")); }}/>} onExecute={(id, overrides) => { setAssistantCards(cards => mergeAssistantCard(cards, {id, status: "running", error: ""})); call(bridge, "assistantExecute", id, JSON.stringify(overrides || {})); }} onCancel={async id => { const r = parse(await call(bridge, "assistantCancel", id), {}); setAssistantCards(cards => r?.card ? mergeAssistantCard(cards, r.card) : cards.filter(c => c.id !== id)); }} onDismiss={id => setAssistantCards(cards => cards.filter(c => c.id !== id))} onHideToast={id => setAssistantCards(cards => cards.map(c => c.id === id ? {...c, toastHidden: true} : c))} onSaveEmail={async data => parse(await call(bridge, "saveAssistantSettings", JSON.stringify(data)), {})} onStopRun={runId => call(bridge, "assistantStop", runId)} onDismissRun={runId => setAssistantRuns(runs => runs.filter(r => r.id !== runId))}/><IconButton title="Search · Ctrl K" aria-label="Search commands" onClick={()=>setCommandOpen(true)}><Search size={18}/></IconButton><IconButton title="Workspace context" aria-expanded={inspectorOpen} onClick={()=>setInspectorOpen(v=>!v)}><SlidersHorizontal size={18}/></IconButton><WorkspaceMenu label="Workspace actions" items={[
          {id:"export-chat",label:"Export conversation",Icon:Download,hint:"Ctrl E",disabled:!chatId||!messages.length,run:exportConversation},
          {id:"appearance",label:"Appearance",Icon:Sun,run:()=>openSettings("Appearance")},
          {id:"about",label:"About Offline Studio",Icon:Info,run:()=>setAboutOpen(true)},
          {id:"shortcuts",label:"Keyboard shortcuts",Icon:Keyboard,hint:"Ctrl /",run:()=>setShortcutsOpen(true)}
        ]}/></div>
      </header>
      {["library","documents"].includes(activeView)&&<header className="page-head library-head"><h1>Library</h1></header>}
      {["library","documents"].includes(activeView)&&<nav className="library-view-tabs" aria-label="Library views"><button aria-pressed={activeView==="library"} onClick={()=>{setActiveView("library");loadLibrary();}}>Images</button><button aria-pressed={activeView==="documents"&&documentsView!=="code"} onClick={()=>{setDocumentsView("documents");setActiveView("documents");}}>Documents</button><button aria-pressed={activeView==="documents"&&documentsView==="code"} onClick={()=>{setDocumentsView("code");setActiveView("documents");}}>Code tools</button></nav>}

      

      {mcpManagerOpen && (
        <Dialog.Root open onOpenChange={onDismiss(() => setMcpManagerOpen(false))}>
          <Dialog.Portal>
            <Dialog.Backdrop className="library-compare-backdrop" />
            <Dialog.Popup className="library-compare-dialog" style={{ maxWidth: "780px", width: "95vw" }}>
              <Dialog.Title className="sr-only">Local tools</Dialog.Title><Dialog.Description className="sr-only">Review registered MCP servers and session tool permissions.</Dialog.Description><MCPServersManagerPanel bridge={bridge} onClose={() => {setMcpManagerOpen(false);agentRequest("getAgentStatus").then(setAgentInfo);}} />
            </Dialog.Popup>
          </Dialog.Portal>
        </Dialog.Root>
      )}

       {savedResponses&&<Dialog.Root open onOpenChange={onDismiss(()=>setSavedResponses(null))}><Dialog.Portal><Dialog.Backdrop className="library-compare-backdrop"/><Dialog.Popup className="library-compare-dialog"><Dialog.Title>Bookmarked responses</Dialog.Title><Dialog.Description>Saved responses remain attached to their original conversations.</Dialog.Description>{!savedResponses.length&&<p>No bookmarked responses.</p>}{savedResponses.map(item=><button key={item.messageId} className="bookmark-result" onClick={async()=>{setSavedResponses(null);await loadChat(item.chatId);setTimeout(()=>scrollToSourceMessage(item.messageId),150);}}><strong>{item.title}</strong><span>{item.content}</span></button>)}<Dialog.Close className="details-btn">Close bookmarks</Dialog.Close></Dialog.Popup></Dialog.Portal></Dialog.Root>}

      {!ramReminderDismissed && lowRam && lowRamLasting && <aside className="local-reminder" role="status"><span>Low available RAM ({(modelHealth.freeRamBytes/(1024**3)).toFixed(1)} GB). Close unused apps before loading a larger model. <button type="button" onClick={()=>setRamReminderDismissed(true)}>Dismiss</button></span></aside>}

      {liveScreenOn && <aside className="live-screen-indicator" role="status" aria-live="polite">
        <span className="live-screen-dot" aria-hidden="true"/><span>Live Screen on</span>
        <button type="button" onClick={toggleLiveScreen}>Stop</button>
      </aside>}
      {localReminders.length>0 && <aside className="local-reminder" role="status">{localReminders.map(r=><span key={r.id}>{r.title} <button onClick={async()=>{await workspaceCall(bridge,'reminderDismiss',{id:r.id});setLocalReminders(v=>v.filter(x=>x.id!==r.id))}}>Dismiss</button></span>)}</aside>}

      <ViewBoundary key={activeView} onHome={()=>setActiveView("chat")}>{activeView === "assistant" ? <AssistantWorkspace runs={assistantRuns.filter(run => run.source === "assistant" || run.source === "assistant-voice")}
          onCommand={async text => { const r = parse(await call(bridge, "assistantCommand", text), {}); if (r?.run) setAssistantRuns(runs => mergeRun(runs, r.run)); else if (r?.error) showToast(r.error); }}
          onQuick={async (tool, args) => parse(await call(bridge, "assistantQuick", tool, JSON.stringify(args || {})), {})}
          onClearHistory={() => setAssistantRuns(runs => runs.filter(run => !["assistant", "assistant-voice"].includes(run.source) || ["planning", "running", "awaiting"].includes(run.status)))}
          isSpeaking={String(globalSpeech?.messageId || "").startsWith("assistant-typed-") && globalSpeech?.state === "speaking"}
          onDecide={(runId, index, allow) => call(bridge, "assistantDecide", runId, index, !!allow)}
          onCancel={runId => call(bridge, "assistantStop", runId)}
          onOpenFile={async path => { const r = parse(await call(bridge, "assistantOpenFile", path), {}); showToast(r?.ok ? r.message : (r?.error || "Could not open that file.")); }}
          settings={assistantSettings}
          onSettings={async patch => { setAssistantSettings(s => ({...s, ...patch})); await call(bridge, "saveAssistantSettings", JSON.stringify(patch)); }}
          voiceActive={voiceMode} liveSession={liveSession} voiceError={voiceError} onLiveControl={liveControl} voiceTranscript={voicePartial || voiceEvent?.text || ""} voiceTranscriptPartial={!!voicePartial} onToggleVoice={toggleLiveVoiceMode}
          liveScreenOn={liveScreenOn} onToggleLiveScreen={toggleLiveScreen}
          cards={assistantCards}
          cardHandlers={{
            onExecute: (id, overrides) => { setAssistantCards(cards => mergeAssistantCard(cards, {id, status: "running", error: ""})); call(bridge, "assistantExecute", id, JSON.stringify(overrides || {})); },
            onCancel: async id => { const r = parse(await call(bridge, "assistantCancel", id), {}); setAssistantCards(cards => r?.card ? mergeAssistantCard(cards, r.card) : cards.filter(c => c.id !== id)); },
            onDismiss: id => setAssistantCards(cards => cards.filter(c => c.id !== id)),
            onSaveEmail: async data => parse(await call(bridge, "saveAssistantSettings", JSON.stringify(data)), {}),
          }}/> : activeView === "knowledge" ? <KnowledgeWorkspace bridge={bridge} busy={busy||voiceMode} onPrompt={openImagePrompt} onAttach={(path,prompt)=>{setAttachment([path]);openImagePrompt(prompt);setActiveView("chat")}}/> : activeView === "library" ? (

        <ImageLibrary
          onNewImage={()=>setActiveView("images")} onEditPhoto={uploadPhotoToChat}
          requestedImage={requestedRecolor} onRequestedConsumed={()=>setRequestedRecolor(null)}

          images={libraryImages}

          onVariationStarted={()=>{keepAtBottom.current=true;setActiveView("chat");}}

          loading={libraryLoading}

          onRefresh={async () => {

            await call(bridge, "refreshLibrary", true);

            await loadLibrary();

          }}

          bridge={bridge}

          onSelectChat={(cid) => { if (cid) loadChat(cid); }}

          onPrefillPrompt={openImagePrompt}

          onOpenLightbox={handleOpenLightbox}

        />

      ) : activeView === "models" ? <section className="workspace-view models-workspace"><div className="workspace-heading"><h1>Models</h1><p>Choose the intelligence that runs on your computer.</p></div><ModelManager bridge={bridge} busy={busy||voiceMode} onHealth={setModelHealth} onSelection={refreshModelHealth}/></section> : activeView === "projects" ? <ProjectWorkspace bridge={bridge} chatId={chatId} onSelectChat={loadChat} requestedProject={requestedProject}/> : activeView === "documents" ? <DocumentWorkspace view={documentsView} bridge={bridge} onPrompt={openImagePrompt} onAttach={async()=>{const files=parse(await call(bridge,"pickAttachment","document"),[]);setAttachment(Array.isArray(files)?files:[]);setActiveView("chat")}}/> : activeView === "images" ? <ImagesPage images={libraryImages} busy={busy} detail={imageDetail} onPreview={handleOpenLightbox} onOpenStudio={()=>setActiveView("studio")} onLibrary={()=>{setActiveView("library");loadLibrary(false);}} onGenerate={async(prompt,options)=>{if(busy)return;await newChat();studioOptionsRef.current=options&&(options.seed!=null||options.negative||options.brief)?options:null;setComposerAutoSend(true);setComposerPrefill(prompt);}} onEdit={async(image,request)=>{if(busy)return;await newChat();try{await materializeChat();}catch(e){showToast(e.message);return;}const r=parse(request.kind==="region"?await call(bridge,"editImageRegion",image.id,request.prompt,request.mask,request.feather||0):await call(bridge,"imageVariation",image.id,request.prompt,"edit"),{});if(!r?.ok)showToast(r?.error||"The edit could not start.");else keepAtBottom.current=true;}} onUploadPhoto={uploadPhotoToChat}/> : activeView === "studio" ? <div className="studio-with-references"><ImageStudio detail={imageDetail} images={libraryImages} busy={busy} status={studioStatus} onPreview={handleOpenLightbox} onPrompt={openImagePrompt} onSettings={()=>openSettings("Image Generation")} onLibrary={()=>{setActiveView("library");loadLibrary();}}/><details className="studio-references"><summary>Web references <span>Find reference photos for a real subject and use one as an edit image</span></summary><KnowledgeWorkspace referencesOnly bridge={bridge} busy={busy||voiceMode} onPrompt={openImagePrompt} onAttach={(path,prompt)=>{setAttachment([path]);openImagePrompt(prompt);setActiveView("chat")}}/></details></div> : <section className={"chat-workspace "+(messages.length?"is-active":"is-empty")}>
        {messages.length>0&&<section className="conversation">

        <div className="conversation-scroll"><div ref={scrollViewport} onScroll={(event) => { const el = event.currentTarget; const dist = el.scrollHeight - el.scrollTop - el.clientHeight; keepAtBottom.current = followsEnd(keepAtBottom.current, dist, el.scrollTop, lastScrollTop.current); lastScrollTop.current = el.scrollTop; setShowScrollBottom(dist > 200); if (currentChatRef.current && pendingScrollRestore.current == null) { if (keepAtBottom.current) chatScrollPositions.delete(currentChatRef.current); else chatScrollPositions.set(currentChatRef.current, el.scrollTop); } }} className="conversation-viewport"><div className="conversation-inner">

          {renderStart > 0 && <div className="earlier-messages"><button type="button" className="secondary-button" onClick={showEarlierMessages}>Show earlier messages ({renderStart})</button></div>}
          {shownMessages.map((message, index) => index < renderStart ? null : <Message key={message.id} message={message} bridge={bridge} voiceMode={voiceMode} editRequest={editRequest.id === message.id ? editRequest.nonce : 0} onSwitchBranch={busy ? null : switchBranch} onEdit={!busy && !voiceMode && message.role === "user" && Number.isFinite(Number(message.sourceMessageId ?? message.id)) && index < messages.length-1 ? onEditMessage : null} onOpenLightbox={handleOpenLightbox} canRegenerate={!busy && message === messages[messages.length-1]} onRegenerate={!busy && !agentMode && message === messages.at(-1) && message.role === "assistant" && bridge?.retryLastMessageStyled ? regenerateLatest : null} onRedo={!busy && !agentMode && message.role === "assistant" && message === messages[messages.length-1] ? redoLatest : null} renderClock={message === messages[messages.length-1] ? renderClock.current : null} elapsedSeconds={message.status ? elapsedSeconds : 0} onPrefillPrompt={openImagePrompt} />)}

          {bridge?.approveAgent && <AgentLiveSteps bridge={bridge} chatId={chatId} request={agentRequest} />}

          {busy && !messages.some((m) => m.status || (m.streaming && String(m.content || "").trim())) && <div className="thinking" role="status"><i className="thinking-orb" aria-hidden="true" /><small className="shimmer-text">{slowReply ? `${researchLabel(research) || replyPhase(status)} · taking longer than usual…` : (researchLabel(research) || replyPhase(status)) + "…"}</small>{slowReply && <button type="button" className="text-action" onClick={() => bridge?.stop?.()}>Stop</button>}{elapsedSeconds >= 2 && <time>{formatDuration(elapsedSeconds)}</time>}</div>}
          {busy && research && (research.queries.length > 0 || research.sites.length > 0) && !messages.some((m) => m.status || (m.streaming && String(m.content || "").trim())) && <div className="research-live" aria-live="polite">
            {research.queries.length > 0 && <div className="research-live-query"><Search size={13} aria-hidden="true" /><span>{research.queries[research.queries.length - 1]}</span></div>}
            {research.sites.length > 0 && <ul className="research-live-sites" aria-label="Sources being read">{research.sites.map((site) => <li key={site}><Globe size={12} aria-hidden="true" />{site}</li>)}</ul>}
          </div>}

        </div></div></div>

        {showScrollBottom && <button type="button" className="scroll-to-bottom-btn jump-latest" onClick={scrollToBottom} aria-label="Jump to latest" title="Jump to latest"><ArrowDown size={15} /><span>Jump to latest</span></button>}
        <div className="sr-only" role="status" aria-live="polite">{activeView === "chat" && messages.length ? (busy ? "Writing an answer. Press Escape to stop." : "Answer ready.") : ""}</div>

      </section>}
        <div className="chat-composer-slot">
          {!messages.length && (
            <>
              <h1 className="chat-greeting">{temporary?"Temporary chat":homeGreeting(userName,new Date(),greetingTurnFor(chatId))}</h1>
              {temporary&&<p className="chat-editorial-subtitle">Not saved to history or memory. Deleted when you leave it.</p>}
            </>
          )}
          {!messages.length&&(modelHealth.modelSelectionState==="missing-model"||modelHealth.loadState==="missing-model")&&<p className="chat-model-hint">Choose a compatible local model to begin. <button onClick={()=>openSettings("Model Manager")}>Choose model</button></p>}
          <Composer key={chatId||"new"} {...composerProps}/>
        </div>
      </section>}</ViewBoundary>

    </main>
    <ViewBoundary><ArtifactPane chatId={chatId} onOpen={closeInspectorForArtifact} items={sideItems} onOpenSource={async item=>{const r=parse(await call(bridge,"openIntelligenceSource",item.packetId,item.sourceId),{});if(!r.ok)showToast(r.error||"That source could not be opened.");}} onOpenFile={item=>bridge?.openFile?.(item.path)}/></ViewBoundary>
    {inspectorOpen&&<button type="button" className="inspector-dismiss" aria-label="Close workspace context" onClick={()=>setInspectorOpen(false)}/>}
    <ContextInspector open={inspectorOpen} autonomy={agentInfo?.autonomy} onClose={()=>{setInspectorOpen(false);requestAnimationFrame(()=>document.querySelector('[title="Workspace context"]')?.focus())}} agentMode={agentMode} agentPanel={<AgentWorkspacePanel inlineApprovals={!!bridge?.approveAgent} bridge={bridge} chatId={chatId} info={agentInfo} onInfo={setAgentInfo} request={agentRequest} error={agentError} onAttach={file=>setAttachment(items=>[...items.filter(item=>item.path!==file.path),file].slice(-4))} onOpenMcpManager={() => setMcpManagerOpen(true)} onDisable={() => {setAgentMode(false);setInspectorOpen(false)}}/>} attachments={attachment} messages={messages} bridge={bridge} modelHealth={modelHealth} onModels={()=>openSettings("Model Manager")} onImages={()=>openSettings("Image Generation")} liveSession={liveSession} onVoice={toggleLiveVoiceMode} onLiveControl={liveControl} activeView={activeView}/>
    <ToastHost />
    <AskAboutSelection />
    <CommandPalette open={commandOpen} onOpenChange={setCommandOpen} searchMessages={searchMessageText} onOpenMessage={openMessageHit} actions={[
      {label:"New conversation",hint:"Ctrl N",run:newChat},
      {label:"Search conversations",run:()=>{setSidebarOpen(true);requestAnimationFrame(()=>document.querySelector(".history-search")?.focus())}},
      {label:"Projects",run:()=>setActiveView("projects")}, {label:"Knowledge & research",run:()=>setActiveView("knowledge")}, {label:"Documents",run:()=>setActiveView("documents")},
      {label:"Library",run:()=>{setActiveView("library");loadLibrary(false)}}, {label:"Images",run:()=>setActiveView("images")}, {label:"Image studio",run:()=>setActiveView("studio")},
      {label:"Models",keywords:"models GGUF import local",run:()=>setActiveView("models")},
      {label:"Appearance",keywords:"density font text size width accent theme",run:()=>openSettings("Appearance")},
      {label:"Data controls",keywords:"storage disk space archived chats archive export delete all empty trash cache",run:()=>openSettings("Data")},
      {label:"Archived chats",keywords:"archive restore",run:()=>openSettings("Data")},
      {label:"Settings",hint:"Ctrl ,",run:()=>openSettings("Chat")},
      {label:"Agent desk",run:()=>{if(agentInfo?.available===true){autoAgentRef.current=false;setAgentMode(true);setActiveView("chat");setInspectorOpen(true)}else showToast("The Agent desk is not available on this computer.")}},
      {label:"Workspace context",run:()=>setInspectorOpen(true)},
      {label:"Local tools & permissions",run:()=>setMcpManagerOpen(true)},
      {label:"Bookmarked responses",keywords:"saved bookmarks",run:openBookmarks},
      {label:"Keyboard shortcuts",hint:"Ctrl /",keywords:"keys hotkeys",run:()=>setShortcutsOpen(true)},
      {label:"Welcome tour",keywords:"first run setup getting started theme name",run:()=>setWelcomeOpen(true)},
      {label:"About Offline Studio",keywords:"version licences licenses credits",run:()=>setAboutOpen(true)},
       ...navigationChats.filter(chat=>!chat.isDraftGroup).map(chat=>({id:"chat-"+chat.id,label:"Open chat: "+(chat.title||"New chat"),keywords:"conversation history",run:()=>loadChat(chat.id)}))
    ]}/>
    <AboutDialog open={aboutOpen} onClose={()=>setAboutOpen(false)}/>
    <HelpDialog topic={helpTopic} onClose={()=>setHelpTopic("")} onAction={name=>appCommands[name]?.()}/>
    <ShortcutsDialog open={shortcutsOpen} onClose={()=>setShortcutsOpen(false)}/>
    <AppDialogHost/>
    <WelcomeDialog open={welcomeOpen} onClose={()=>setWelcomeOpen(false)} bridge={bridge} modelHealth={modelHealth} theme={theme} onTheme={setThemeTo} name={userName||""}/>
    <SettingsDialog bridge={bridge} open={settingsOpen} setOpen={setSettingsOpen} theme={theme} setTheme={setTheme} busy={busy} modelHealth={modelHealth} setModelHealth={setModelHealth} initialSection={settingsSection} onOpenChat={openChatFromSettings} />

    {lightboxData && (

      <ImageLightbox

        imagePath={lightboxData.path}
        dimensions={lightboxData.dimensions}
        prompt={lightboxData.prompt || ""}
        onPrompt={(text, path) => openImagePrompt(text, path)}

        onClose={() => setLightboxData(null)}

        onSave={(p) => bridge?.saveImage?.(p)}

        onCopy={(p) => call(bridge, "copyImage", p)}

        onReveal={(p) => bridge?.revealFile?.(p)}

      />

    )}

  </div></MotionConfig></PresentationContext.Provider>;

}



const root=createRoot(document.getElementById("root"));
if(import.meta.env.DEV && location.pathname==='/__ui-kit') {
  import('./UIKit.jsx').then(({default:UIKit})=>root.render(<UIKit/>));
} else root.render(<MotionConfig reducedMotion="user"><ViewBoundary><App /></ViewBoundary></MotionConfig>);

// Settings > Email account: the one place to connect, check and disconnect the sending account.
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
