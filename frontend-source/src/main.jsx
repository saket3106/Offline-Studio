import { createDesktopAdapter, CONTRACT_ERROR_EVENT, actionLabel } from "./dataAccess.js";
import { onDismiss } from "./dialogDismiss.js";
import {installDiagnostics,diagNav} from "./diagnostics.js";
import { createChatScroll, keepsViewAfterLoss, readPlace, restorePlace } from "./chatScroll.js";
import { historyTokens, chatRunReply, collapseDraftChats, samePlace, mergeModelHealth, isLowRam, formatModelName, answerWithSources, researchStep, researchLabel, lastEditableUserIndex, sidePanelItems, supportsThinking, CHAT_RENDER_WINDOW, chatRenderStart, followsEnd } from "./uiLogic.js";
import { useUIState, applyLocalDisplay, readUI, writeUI } from "./uiState.js";
import { PanelResizeHandle, AboutDialog, VirtualChatList } from "./upgrade.jsx";
import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { createRoot } from "react-dom/client";

import { Dialog } from "@base-ui/react/dialog";

import { Menu as ActionMenu } from "@base-ui/react/menu";

import { MotionConfig } from "motion/react";

import "react-markdown";
import { OPEN_LAYER } from "./presence.js";

import "remark-gfm";

import "./markdownSafety.js";
import "./highlight.js";

import { AlertCircle, ArrowDown, Check, ChevronDown, Download, Info, Layers, MoreHorizontal, PanelLeftClose, Pencil, Plus, Search, Sun, Trash2, Pin, Bookmark, Globe, Keyboard, SquarePen, Archive, RefreshCw } from "lucide-react";

import { AskAboutSelection } from "./askSelection.jsx";
// Stylesheets of the parts that load on first use (lazyParts.jsx), first in the cascade as before the split.
import "./intelligence.css";
import "./this-pc.css";
import "./pdf-editor.css";
import {OPTIMIZER_EVENT,THIS_PC_SECTION,selfCheckNotice} from "./thisPcCore.js";
import {PDF_EDITOR_EVENT} from "./pdfEditorCore.js";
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
import "./presentation.js";
import "./libraryView.js";
import { ImagesPage, imageBriefOptions, warmTemplateThumbs } from "./images.jsx";
import "./errorCard.jsx";
import { WorkspaceMenu, PresentationContext, usePresentation, preferenceRequest, readNotifyDone, ContextInspector, CommandPalette, ImageStudio, ToastHost, showToast, ShortcutsDialog, homeGreeting } from "./product.jsx";
import { DICTATION_IDLE_MS, SpeechEndpoint, acceptsSession, voiceDeadline, endpointOptions } from "./voiceCapture.js";
import { voiceLevels } from "./VoiceSession.jsx";
import { ArtifactPane, toggleSidePanel } from "./ArtifactPane.jsx";
import {startBargeInMonitor,smoothLiveState,PcmCarry,resampleInt16} from "./bargeIn.js";
import {startWakeListener,chunkPcm,pcmToBase64,playChime,queueWakeBurst,wakeRetryDelay,WAKE_WATCHDOG_MS,WAKE_FOLLOW_UP_MS,wakeFollowUp,WAKE_ERROR_END_MS,LIVE_START_WAIT_MS} from "./wakeWord.js";
import {createSpeechOutput} from "./speechOutput.js";
import { mergeAssistantCard, TaskTray } from "./assistantCards.jsx";
import {RunCard,mergeRun} from "./assistantWorkspace.jsx";
import {ChatBulkBar,ChatRenameInput} from "./sidebarControls.jsx";
import { Rail, ProfileMenu, StatusChip, ProjectsSection, HoverTooltips, initFeedback, MessageCircleDashed } from "./shell.jsx";
import {DownloadIndicator} from "./downloads.jsx";
import "lucide-react";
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
import "./models.css";
import {shouldWelcome} from "./welcomeCore.js";
import { AppDialogHost, confirmDialog } from "./appDialogs.jsx";

import "./controls.jsx";
import { useImageDetail } from "./research.jsx";
import "./settingsLogic.js";

import {workspaceCall,useSlow} from "./workspaceCore.jsx";
import {FolderOffer} from "./folderOffer.jsx";
// Loaded on first use; their stylesheets are imported above.
import { ModelManager, WelcomeDialog, KnowledgeWorkspace, DocumentWorkspace, ProjectWorkspace, AgentWorkspacePanel, MCPServersManagerPanel, AgentLiveSteps, preloadParts } from "./lazyParts.jsx";
import { IconButton, askInBackground, call, copyLocalText, formatDuration, parse, replyPhase, settingsRequest, stripUiControlArtifacts, writeTheme } from "./appCore.jsx";
import { ModelSelector } from "./modelSelector.jsx";
import { ImageLightbox } from "./imageViews.jsx";
import { ImageLibrary } from "./imageLibrary.jsx";
import { Message } from "./messageView.jsx";
import { Composer } from "./composer.jsx";
import { SettingsDialog } from "./settingsDialog.jsx";
// F0: a bridge contract break in the shipped app is logged by dataAccess.js and shown here, never silent.
if (typeof window !== "undefined") window.addEventListener(CONTRACT_ERROR_EVENT, (e) => showToast(`Couldn’t ${actionLabel(e?.detail?.action)}. Details are in the app log.`, typeof e?.detail?.retry === "function" ? { label: "Retry", run: e.detail.retry } : null));

// E1: the first home of a session shows the time-of-day greeting; each later new chat rotates to the next variant.
const greetingTurns = { chat: undefined, n: -1 };
function greetingTurnFor(chatId) { if (greetingTurns.chat !== chatId) { greetingTurns.chat = chatId; greetingTurns.n += 1; } return greetingTurns.n; }

const PRODUCT_NAME = "Offline Studio";
// PARITY D3: the place per chat for this session (absent = follow the newest message); it outlives a lost page.
const chatScrollPositions = createChatScroll(window.sessionStorage);

// The display mode (Settings › Appearance, profile menu) wins over the older single-key theme, so start-up never flips.
const readTheme = () => { try { const mode = JSON.parse(localStorage.getItem("offlinegpt-ui-themeMode") || "null"); if (mode === "dark" || mode === "light") return mode; return localStorage.getItem("offline-gpt-theme") || "dark"; } catch { return "dark"; } };

// Keep the helper executable in the deterministic Node contract tests too;
// the real desktop path always supplies the shared data-access implementation.
// Real app 13zj: Knowledge had an empty top bar while every other page named itself.
const VIEW_TITLES = {knowledge:"Knowledge",library:"Library",documents:"Documents",projects:"Projects",studio:"Image studio",models:"Models"};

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
  // The parts that load on first use, fetched while the app is idle once it is up.
  useEffect(() => (bridge ? preloadParts() : undefined), [bridge]);

  return bridge;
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
  // Off the window's thread: the status waits for the knowledge lock while a finished answer is indexed.
  const refreshAgentInfo = () => askInBackground(bridge, "getAgentStatus").then(raw => { const info = parse(raw, null); if (info && !info.error) setAgentInfo(info); }).catch(() => {});

  useEffect(() => { if (bridge?.getAgentStatus) refreshAgentInfo(); }, [bridge]);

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
  const answering = useRef(false); answering.current = busy;
  // Navigation while answering: the chat the running task belongs to (null when idle).
  const [busyChatId, setBusyChatId] = useState(null);

  const [status, setStatus] = useState("Local models idle");
  const [research, setResearch] = useState(null);  // live web-search steps before the answer starts
  const [assistantCards, setAssistantCards] = useState([]);
  const [assistantRuns, setAssistantRuns] = useState([]);

  const [modelHealth, setModelHealth] = useState({});
  const [ramReminderDismissed, setRamReminderDismissed] = useState(false);
  // Free RAM dips for a moment while the app itself loads a model (measured 0.1 GB on zx, 2.3 GB at the lowest
  // one-minute sample of the same run). Warn only when a fresh reading 15 s later is still low: the status kept
  // from the load is not re-read on its own (zy showed 0.3 GB while Windows had 3.6 GB free).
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
  // First-run welcome: opens once by itself on a fresh install (no conversations yet); Help > Welcome tour reopens it.
  const [modelsTab,setModelsTab]=useState(null);
  const [welcomeOpen,setWelcomeOpen]=useState(false);const welcomeShown=useRef(false);
  // The welcome (and its code) is mounted the first time it opens, and kept for its closing animation.
  const [welcomeMounted,setWelcomeMounted]=useState(false);useEffect(()=>{if(welcomeOpen)setWelcomeMounted(true)},[welcomeOpen]);
  useEffect(()=>{if(!welcomeShown.current&&shouldWelcome(presentation,chats,chatsLoaded)){welcomeShown.current=true;setWelcomeOpen(true);}},[presentation,chats,chatsLoaded]);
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
  const studioTaskRef=useRef({task:null,revision:0}), [studioTask,setStudioTask]=useState(null);  // the PC task that is running (live_controller.py)
  const liveSessionRef=useRef({state:"idle",active:false});
  const warmMicRef=useRef(null), bargeInRef=useRef(null), bargeTimingRef=useRef(null), spokeThisTurnRef=useRef(false), speechOutputRef=useRef(null), pushToTalkRef=useRef(false);


  const voiceOptions=useRef({enabled:false,pending:false,spoken:new Set()});

  const voiceModeTransition = useRef(false);
  // "Hey Studio": a background listener while Live Voice is off; see wakeWord.js.
  const [wakeEnabled,setWakeEnabled]=useState(false);
  const [wakeRestart,setWakeRestart]=useState(0);
  // Live Screen: the Assistant may look at the screen when asked (memory only; off at every launch).
  const [liveScreenOn,setLiveScreenOn]=useState(false);
  const toggleLiveScreen=async()=>{ const r=parse(await call(bridge,"setLiveScreen",!liveScreenOn),{}); if (r && typeof r.enabled==="boolean") setLiveScreenOn(r.enabled); };
  const wakeRef=useRef({listener:null,starting:false,inFlight:null,pending:[],carry:null,seq:0,inSession:false,followTimer:null,flightTimer:null});
  const wakeResultRef=useRef(null);

  voiceOptions.current.enabled=voiceMode;

  const [voicePartial, setVoicePartial] = useState(null);
  const [voicePart, setVoicePart] = useState(0);  // dictation: goes up when the words so far were corrected by hand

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

  const keepAtBottom = useRef(true);  const pendingScrollRestore = useRef(null);  const endScrollRestore = useRef(null);  const lastScrollTop = useRef(0);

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

    setVoiceError(""); setVoicePartial(""); setVoicePart(0); setVoiceState("loading");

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
        // Dictation goes on through pauses for thought until the person stops it; a forgotten microphone turns itself off.
        if (endpoint?.voiced || !session.heardAt) session.heardAt = performance.now();
        if (!session.stopping && (session.live ? endpoint?.finish : performance.now() - session.heardAt > DICTATION_IDLE_MS)) {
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
            const next = wakeFollowUp(liveSessionRef.current, !!voiceCaptureRef.current?.endpoint?.speech, studioTaskRef.current.task);
            w.followTimer = typeof next === "number" ? window.setTimeout(check, next) : null;
            if (next === "exit") liveControl("exit");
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

  const controlTask = (action) => bridge?.liveTaskControl?.(action, raw => {
    const reply = parse(raw, {}); if (!reply.ok) showToast(reply.error || "That task is no longer running.");
  });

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
      const method = "setLiveVoiceMode";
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
      setActiveView("chat"); activeViewRef.current = "chat";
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

    if (result && typeof result === "object") setModelHealth(old => mergeModelHealth(old, result));

    return result || {};

  };

  useEffect(()=>{const timer=setInterval(()=>{if(document.visibilityState!=="hidden")refreshModelHealth()?.catch?.(()=>{});},60000);return()=>clearInterval(timer);},[bridge]);
  useEffect(()=>()=>{try{speechOutputRef.current?.close?.();}catch{}speechOutputRef.current=null;},[]);
  useEffect(()=>{voiceLevels.speech=()=>speechOutputRef.current?.level?.()??0;return()=>{voiceLevels.speech=()=>0;};},[]);
  // Push-to-talk in live voice: hold Space to talk (it interrupts a spoken answer); letting go sends the turn.
  useEffect(()=>{
    if(!voiceMode)return undefined;
    const busyTarget=t=>t instanceof Element&&!!t.closest('input,textarea,select,button,a,[contenteditable="true"],[role="dialog"],[role="menu"],[role="listbox"]');
    const releasePtt=()=>{if(!pushToTalkRef.current)return;pushToTalkRef.current=false;voiceCaptureRef.current?.endpoint?.hold?.(false);liveControl("release");};
    const down=e=>{
      if(e.code!=="Space"||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||busyTarget(e.target))return;
      e.preventDefault();if(e.repeat||pushToTalkRef.current)return;
      pushToTalkRef.current=true;liveControl("hold");  // a pause with the key down is not the end of the sentence
      const snapshot=liveSessionRef.current;
      if(snapshot.active&&!snapshot.muted&&["speaking","thinking"].includes(snapshot.state))liveControl("interrupt");
      else voiceCaptureRef.current?.endpoint?.hold?.(true);
    };
    const up=e=>{if(e.code!=="Space"||!pushToTalkRef.current)return;e.preventDefault();releasePtt();};
    window.addEventListener("keydown",down);window.addEventListener("keyup",up);window.addEventListener("blur",releasePtt);
    return()=>{window.removeEventListener("keydown",down);window.removeEventListener("keyup",up);window.removeEventListener("blur",releasePtt);releasePtt();};
  },[voiceMode]);

  const loadChat = async (id, options) => {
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
      if (options?.keepView !== true) setActiveView("chat");
      return true;
    } catch {
      if (navigation === navigationEpoch.current) showToast("Could not open this conversation.");
      return false;
    } finally {
      if (navigation === navigationEpoch.current) chatNavigationPending.current = false;
    }
  };

  const scrollToSourceMessage = useCallback((messageId, attempt = 0) => {
    pendingScrollRestore.current = null; endScrollRestore.current?.();  // a jump to a message wins over the remembered place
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

    // A slow start must not replace a chat that was opened, started or written in while this was on its way.
    const startEpoch = navigationEpoch.current;
    const keepView = keepsViewAfterLoss(window.sessionStorage, activeView);
    call(bridge, "currentChat").then((id) => { if (id && navigationEpoch.current === startEpoch && !currentChatRef.current) loadChat(id, { keepView }); });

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
      if (event.type === "studioLive") { if (event.revision > studioTaskRef.current.revision) { studioTaskRef.current = event; setStudioTask(event.task); } return; }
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

      if (event.type === "suggestion") {
        // Only "Remember" / "Make default" acts. An ignored memory waits in Settings > Memory; an ignored style is not offered again.
        showToast(event.kind === "style" ? event.text : `Remember “${event.text}”?`, { stay: 9000, label: event.kind === "style" ? "Make default" : "Remember", run: () => event.kind === "style"
          ? call(bridge, "answerStyles", JSON.stringify({ op: "accept", id: event.id })) : call(bridge, "memoryAction", JSON.stringify({ op: "confirm", id: event.id })) });
        return;
      }
      if (event.type === "trayCommand") { appCommandsRef.current[event.command]?.(); return; }
      if (event.type === "summon") { setActiveView("chat"); requestAnimationFrame(() => document.querySelector('textarea[aria-label="Message input"]')?.focus()); return; }
      if (event.type === "updateCheck") {
        // Settings ▸ Desktop shows the answer; the automatic daily check speaks up only when there is something new.
        window.dispatchEvent(new CustomEvent("studio:update-check", { detail: event }));
        const found = event.result;
        if (!event.manual && found?.ok && found.newer && found.url) showToast(`Offline Studio ${found.latest} is available.`, { label: "Update", run: () => appCommandsRef.current.checkUpdates?.() });
        return;
      }
      if (event.type === "updateProgress") {
        // Settings ▸ Desktop ▸ Updates follows the download; after an update the app says once how it went.
        window.dispatchEvent(new CustomEvent("studio:update-progress", { detail: event.status }));
        const s = event.status || {};
        if (s.notice && s.state === "updated") showToast(`Offline Studio was updated to ${s.version}.`);
        if (s.notice && s.state === "failed") showToast(`The update could not be installed. ${s.error || ""}`.trim(), { label: "Details", run: () => appCommandsRef.current.checkUpdates?.() });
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

      if (event.type === "modelHealth") setModelHealth(old => mergeModelHealth(old, event.status || {}));
      if (event.type === "appearancePreferences" && event.preferences) setUserName(String(event.preferences.ui_user_name || ""));

      if (event.type === "busy") {

        if (event.chatId && !currentChatRef.current) { currentChatRef.current=event.chatId; setChatId(event.chatId); }

        const isBusy = !!event.value;
        nativeBusy.current = isBusy;
        const elsewhere = !!(event.chatId && currentChatRef.current && event.chatId !== currentChatRef.current);
        setBusyChatId(isBusy ? (event.chatId || null) : null);

        if (!isBusy && bridge?.getAgentStatus) refreshAgentInfo();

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

      if (event.type === "pdfEditor") window.dispatchEvent(new CustomEvent(PDF_EDITOR_EVENT, { detail: event }));

      if (event.type === "optimizer") {
        // Settings ▸ This PC listens for these; the launch review also says so once when something needs a look.
        window.dispatchEvent(new CustomEvent(OPTIMIZER_EVENT, { detail: event }));
        const notice = event.op === "review" && event.state === "done" ? selfCheckNotice(event.value) : "";
        if (notice) showToast(notice, { label: "Review", run: () => window.dispatchEvent(new CustomEvent("studio:open-settings", { detail: THIS_PC_SECTION })) });
      }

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

      if (event.type === "wakeResult") { wakeResultRef.current?.(event); return; }
      if (event.type === "wakeWord") { setWakeEnabled(!!event.enabled); return; }
      if (event.type === "liveScreen") { setLiveScreenOn(!!event.enabled); return; }
      if (event.type === "liveVoiceSession") { applyLiveSession(event); return; }
      if (event.type === "liveVoiceMode" && !event.active) {
        voiceOptions.current.enabled=false;setVoiceMode(false);
        voiceStartToken.current++;releaseVoiceCapture(voiceCaptureRef);
      }

      if (event.type === "voiceHold") { const open = voiceCaptureRef.current; if (open?.live && !open.stopping && open.turnId === event.turnId) open.endpoint.wait(event.ms); return; }
      // Live Voice shows it in its bar, dictation writes it into the message box while the person speaks.
      if (event.type === "voicePartial" && (voiceOptions.current.enabled || voiceCaptureRef.current && !voiceCaptureRef.current.stopping)) { setVoicePart(event.part || 0); setVoicePartial(event.text || ""); }

      if(event.type === "recolorRequested"){setRequestedRecolor(event.image);setActiveView("library");loadLibrary();}

      if (event.type === "voiceText") { setVoicePartial(null); setVoiceEvent({ ...event,id: ++voiceSequence.current,receivedEpochMs:Date.now(),text: event.text || "", alternatives: event.alternatives || [] }); setVoiceError(""); }

      if (event.type === "voiceError") { setVoicePartial(null); window.clearTimeout(voiceResetTimer.current); setVoiceState("error"); setVoiceError(event.message || "Offline Whisper input failed."); }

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

    const place = pendingScrollRestore.current;
    endScrollRestore.current?.(); endScrollRestore.current = null;  // another chat, or newer messages: start again
    if (viewport && place != null && messages.length) {
      pendingScrollRestore.current = place;
      endScrollRestore.current = restorePlace(viewport, place, {
        showAll: () => setRenderCount(Infinity),
        done: (found) => {
          if (pendingScrollRestore.current !== place) return;
          pendingScrollRestore.current = null; lastScrollTop.current = viewport.scrollTop;
          if (found) setShowScrollBottom(viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight > 200);
          else { chatScrollPositions.delete(currentChatRef.current); keepAtBottom.current = true; viewport.scrollTop = viewport.scrollHeight; }  // that message is gone: the newest one
        },
      });
      return;
    }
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
    // The app pushes every load and unload (modelHealth events); this is only the safety net. Every 2 s for 20 s after
    // a change or while an answer runs (a model loading), every 20 s once steady.
    let lastChange = Date.now(), tick = 0;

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

          if (changed) lastChange = Date.now();
          return changed ? { ...old, ...state } : old;

        });

      });

    poll();

    const timer = window.setInterval(() => {
      tick += 1;
      if (document.hidden) return;
      if (Date.now() - lastChange > 20000 && !answering.current && tick % 10) return;
      poll();
    }, 2000);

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
  // A request that needs a folder waits here with its words until the user chooses one, asks for a plain answer or closes the card.
  const [folderOffer, setFolderOffer] = useState(null), answerHere = useRef(false);
  useEffect(() => { setFolderOffer(null); }, [chatId]);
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
      let plan = {}; try { plan = parse(await askInBackground(bridge, "assistantPlan", text), {}); } catch { plan = {}; }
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
    const plainAnswer = answerHere.current; answerHere.current = false;
    try {await materializeChat();} catch(error) {showToast(error.message);return false;}

    // One smart chat box: multi-step file / project / code jobs go to the local Agent automatically.
    if (!useAgent && !plainAnswer && !imageBrief && !voiceMode && agentInfo?.available === true && bridge?.routeMessage) {
      let route = {}; try { route = parse(await askInBackground(bridge, "routeMessage", text, !!(file || []).length), {}); } catch { route = {}; }
      if (route?.route === "agent") { useAgent = true; autoAgentRef.current = true; setAgentMode(true); }
      else if (route?.offer) { setFolderOffer({ text, studio }); return true; }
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
    const onNavigate = (event) => { const view = String(event.detail || ""); if (["projects","studio","images","knowledge","library","documents"].includes(view)) navBind.current.navigateTo?.(view); };
    const onOpenSettings = (event) => navBind.current.openSettings?.(String(event.detail || "Chat"));
    window.addEventListener("studio:navigate", onNavigate);
    window.addEventListener("studio:open-settings", onOpenSettings);
    return () => { window.removeEventListener("studio:navigate", onNavigate); window.removeEventListener("studio:open-settings", onOpenSettings); };
  }, []);

  const openSettings = (section = "Chat") => { setSettingsSection(section); setSettingsOpen(true); };
  navBind.current = { navigateTo, openSettings };
  // Back / Forward (Alt+← / Alt+→): the places you visited in this session, as views and chats.
  const navHistory = useRef({ stack: [], index: -1, moving: false });
  useEffect(() => {
    const h = navHistory.current, here = { view: activeView, chat: chatId };
    if (h.moving || samePlace(h.stack[h.index], here)) return;
    h.stack = [...h.stack.slice(0, h.index + 1), here].slice(-50); h.index = h.stack.length - 1;
  }, [activeView, chatId]);
  const goHistory = async (step) => {
    const h = navHistory.current, target = h.stack[h.index + step];
    if (!target || h.moving) return;
    h.moving = true;
    try {
      if (target.view === "chat" && (target.chat || "") !== (chatId || "")) {
        // A chat that cannot open now says why and leaves Back / Forward where it was.
        if (target.chat ? !(await loadChat(target.chat)) : (await newChat(), !!currentChatRef.current)) return;
      }
      h.index += step;
      setActiveView(target.view);
    } finally { h.moving = false; }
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
  const startNewProject = () => { setActiveView("projects"); requestAnimationFrame(() => requestAnimationFrame(() => document.querySelector('[aria-label="New project name"], .project-new-button, [data-new-project]')?.focus())); };
  const appCommands = {
    newChat: () => { setActiveView("chat"); newChat(); }, voiceConversation: () => { setActiveView("chat"); if (!voiceMode) toggleLiveVoiceMode(); }, newTemporary: () => { setActiveView("chat"); toggleTemporary(); }, newProject: startNewProject, newImage: () => setActiveView("studio"),
    openFolder: () => { if (agentInfo?.available === true) { autoAgentRef.current = false; setAgentMode(true); setActiveView("chat"); setInspectorOpen(true); } else showToast("Open Folder uses the Agent desk, which is not available on this computer."); },
    importData: () => openSettings("Memory"), exportConversation: () => { if (chatId && messages.length) exportConversation(); else showToast("Open a conversation to export it."); },
    closeChat: () => { setActiveView("chat"); newChat(); }, quit: () => bridge?.closeApp?.(),
    find: openFind, settings: () => setSettingsOpen(true),
    toggleSidebar: () => setSidebarOpen(open => !open), toggleSidePanel, commandPalette: () => setCommandOpen(true),
    back: () => goHistory(-1), forward: () => goHistory(1), previousChat: () => stepChat(-1), nextChat: () => stepChat(1),
    zoomIn: () => windowCommand("zoomIn"), zoomOut: () => windowCommand("zoomOut"), zoomReset: () => windowCommand("zoomReset"), fullScreen: () => windowCommand("fullscreen"),
    themeDark: () => setThemeTo("dark"), themeLight: () => setThemeTo("light"), toggleTheme: () => setThemeTo(theme === "dark" ? "light" : "dark"),
    shortcuts: () => setShortcutsOpen(true), welcome: () => setWelcomeOpen(true), checkUpdates: () => openSettings("Desktop"), about: () => setAboutOpen(true),
  };
  const appCommandsRef = useRef(appCommands); appCommandsRef.current = appCommands;
  // Back / Forward listen in the capture phase: a dialog that is fading out still holds the focus and keeps arrow keys.
  useEffect(() => {
    const onHistoryKey = (event) => {
      if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
      if (document.querySelector(OPEN_LAYER)) return;
      if (event.target?.matches?.("input, textarea, [contenteditable=true]") && !event.target.closest(".is-closing, [data-closed]")) return;
      event.preventDefault();
      appCommandsRef.current[event.key === "ArrowLeft" ? "back" : "forward"]();
    };
    window.addEventListener("keydown", onHistoryKey, true);
    return () => window.removeEventListener("keydown", onHistoryKey, true);
  }, []);

  useEffect(() => {

    const onShortcut = (event) => {

      // A modal or open menu owns keyboard interaction until it is dismissed.

      // A menu that is only animating out no longer counts.
      if (document.querySelector(OPEN_LAYER)) return;

      // Esc stops the answer being written (a menu, dialog or message edit takes Esc first).
      if (event.key === "Escape" && !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey && busy && !(busyChatId && chatId && busyChatId !== chatId) && !voiceMode && !event.defaultPrevented && event.target?.getAttribute?.("aria-label") !== "Edit message") { event.preventDefault(); bridge?.stop?.(); setStatus("Stopping…"); return; }

      // Shift Esc: back to the message box from anywhere.
      if (event.key === "Escape" && event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey) { event.preventDefault(); setActiveView("chat"); requestAnimationFrame(() => document.querySelector('textarea[aria-label="Message input"]')?.focus()); return; }

      const run = (name) => { event.preventDefault(); appCommandsRef.current[name]?.(); };
      if (event.key === "F11" && !event.ctrlKey && !event.altKey && !event.shiftKey) { run("fullScreen"); return; }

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
    call(bridge,"speakResponse",String(last.id),text).then(raw=>parse(raw,{}),error=>({ok:false,error:error.message})).then(result=>{
      if(result?.ok===false)showToast(`This answer could not be read aloud. ${result.error || "Try Read aloud under the answer."}`);});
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
  const composerProps = { contextHistory: historyTokens(messages), contextWindow: Number(modelHealth?.effectiveContext || modelHealth?.context || 0), liveScreenOn, onLiveScreenToggle: toggleLiveScreen, autoRead, onAutoReadChange: setAutoRead, bridge, chatId, busy, busyElsewhere: !!(busy && busyChatId && chatId && busyChatId !== chatId), onSend: send, attachment, setAttachment, voiceState, voicePartial, voicePart, voiceEvent, voiceError, voiceMode, liveVoiceState, liveSession, onLiveControl:liveControl, studioTask, onTaskControl:controlTask, onLiveVoiceToggle:toggleLiveVoiceMode, clearVoiceError: () => setVoiceError(""), onVoiceInserted: () => setVoiceEvent(null), onVoiceToggle: toggleVoiceCapture, dragActive, reasoningModel: supportsThinking(modelHealth?.modelName || modelHealth?.modelPath || ""), onEditLast: () => { if (busy || voiceMode) return false; const index = lastEditableUserIndex(shownMessages); if (index < 0) return false; setEditRequest(r => ({ id: shownMessages[index].id, nonce: r.nonce + 1 })); return true; }, initialText: composerPrefill, autoSendPrefill: composerAutoSend, onPrefillConsumed: () => { setComposerPrefill(""); setComposerAutoSend(false); }, showImageStrip: !messages.length, imageLevel: imageDetail?.level || "standard", agentMode, agentInfo, onAgentModeChange: on => { autoAgentRef.current = false; setAgentMode(!!on); if (on && agentInfo?.available !== true) setAgentMode(false); }, toolbarExtras: null };

  const openDownloads=()=>{setModelsTab({tab:"downloads"});setActiveView("models");};
  const renderProfile = expanded => <><DownloadIndicator bridge={bridge} expanded={expanded} onOpen={openDownloads}/><ProfileMenu theme={theme} onTheme={setThemeTo} onSettings={()=>openSettings("Chat")} onModels={()=>openSettings("Model Manager")} onShortcuts={()=>setShortcutsOpen(true)} onAbout={()=>setAboutOpen(true)} onMcp={()=>setMcpManagerOpen(true)} onRuntime={()=>openSettings("Model Status")} onAgentDesk={openAgentDesk} agentAvailable={agentInfo?.available===true} name={userName||""} expanded={expanded}/></>;

  return <PresentationContext.Provider value={presentation}><MotionConfig reducedMotion={presentation.ui_motion==="reduced"?"always":"user"}><div className={"app-shell"+(sidebarOpen?" sidebar-open":"")}>{dragActive && <div className="window-drop-overlay" role="status" aria-live="polite"><div><span className="window-drop-icon"><Plus size={22} aria-hidden="true" /></span><strong>Add anything</strong><span>Drop files here to add them to the conversation</span></div></div>}<a className="skip-link" href="#main-content" onClick={e=>{e.preventDefault();document.getElementById("main-content")?.focus();}}>Skip to content</a>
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
        <div className="topbar-right">{activeView==="chat"&&<IconButton className={"temporary-toggle"+(temporary?" is-on":"")} title={temporary?"Temporary chat is on · Ctrl Shift N":"Temporary chat · Ctrl Shift N"} aria-pressed={temporary} onClick={toggleTemporary}><MessageCircleDashed size={18}/></IconButton>}<StatusChip modelHealth={modelHealth} busy={busy} status={status} elapsedSeconds={elapsedSeconds} messages={messages} voiceMode={voiceMode} attention={assistantRuns.some(r=>r.status==="awaiting")?"Needs your OK":""} onRuntime={()=>openSettings("Model Status")} onUnload={async()=>{const r=parse(await call(bridge,"unloadModels"),{});if(!r.ok)throw new Error(r.error||"Unload failed");refreshModelHealth?.();}} onUnloadModel={async kind=>{const r=parse(await call(bridge,"unloadModel",kind),{});if(!r.ok)throw new Error(r.error||"Unload failed");if(r.status)setModelHealth(r.status);refreshModelHealth?.();}}/><TaskTray cards={assistantCards} runs={assistantRuns.filter(r => r.source === "chat" || r.source === "voice").slice(0, 10)} renderRun={run => <RunCard run={run} onDecide={(runId, index, allow) => call(bridge, "assistantDecide", runId, index, !!allow)} onCancel={runId => call(bridge, "assistantStop", runId)} onOpenFile={async path => { const r = parse(await call(bridge, "assistantOpenFile", path), {}); showToast(r?.ok ? r.message : (r?.error || "Could not open that file.")); }}/>} onExecute={(id, overrides) => { setAssistantCards(cards => mergeAssistantCard(cards, {id, status: "running", error: ""})); call(bridge, "assistantExecute", id, JSON.stringify(overrides || {})); }} onCancel={async id => { const r = parse(await call(bridge, "assistantCancel", id), {}); setAssistantCards(cards => r?.card ? mergeAssistantCard(cards, r.card) : cards.filter(c => c.id !== id)); }} onDismiss={id => setAssistantCards(cards => cards.filter(c => c.id !== id))} onHideToast={id => setAssistantCards(cards => cards.map(c => c.id === id ? {...c, toastHidden: true} : c))} onSaveEmail={async data => parse(await call(bridge, "saveAssistantSettings", JSON.stringify(data)), {})} onStopRun={runId => call(bridge, "assistantStop", runId)} onDismissRun={runId => setAssistantRuns(runs => runs.filter(r => r.id !== runId))}/><IconButton title="Search · Ctrl K" aria-label="Search commands" onClick={()=>setCommandOpen(true)}><Search size={18}/></IconButton><WorkspaceMenu label="Workspace actions" items={[
          {id:"export-chat",label:"Export conversation",Icon:Download,hint:"Ctrl E",disabled:!chatId||!messages.length,run:exportConversation},
          {id:"appearance",label:"Appearance",Icon:Sun,run:()=>openSettings("Appearance")},
          {id:"shortcuts",label:"Keyboard shortcuts",Icon:Keyboard,hint:"Ctrl /",run:()=>setShortcutsOpen(true)},
          {id:"updates",label:"Check for updates",Icon:RefreshCw,run:()=>openSettings("Desktop")},
          {id:"about",label:"About Offline Studio",Icon:Info,run:()=>setAboutOpen(true)}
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

      <ViewBoundary key={activeView} onHome={()=>setActiveView("chat")}>{activeView === "knowledge" ? <KnowledgeWorkspace bridge={bridge} busy={busy||voiceMode} onPrompt={openImagePrompt}/> : activeView === "library" ? (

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

      ) : activeView === "models" ? <section className="workspace-view models-workspace"><div className="workspace-heading"><h1>Models</h1><p>Everything here runs on this computer.</p></div><ModelManager bridge={bridge} openTab={modelsTab} busy={busy||voiceMode} onHealth={setModelHealth} onSelection={refreshModelHealth}/></section> : activeView === "projects" ? <ProjectWorkspace bridge={bridge} chatId={chatId} onSelectChat={loadChat} requestedProject={requestedProject}/> : activeView === "documents" ? <DocumentWorkspace view={documentsView} bridge={bridge} onPrompt={openImagePrompt} onAttach={async()=>{const files=parse(await call(bridge,"pickAttachment","document"),[]);setAttachment(Array.isArray(files)?files:[]);setActiveView("chat")}}/> : activeView === "images" ? <ImagesPage images={libraryImages} busy={busy} detail={imageDetail} onPreview={handleOpenLightbox} onOpenStudio={()=>setActiveView("studio")} onLibrary={()=>{setActiveView("library");loadLibrary(false);}} onGenerate={async(prompt,options)=>{if(busy)return;await newChat();studioOptionsRef.current=options&&(options.seed!=null||options.negative||options.brief)?options:null;setComposerAutoSend(true);setComposerPrefill(prompt);}} onEdit={async(image,request)=>{if(busy)return;await newChat();try{await materializeChat();}catch(e){showToast(e.message);return;}const r=parse(request.kind==="region"?await call(bridge,"editImageRegion",image.id,request.prompt,request.mask,request.feather||0):await call(bridge,"imageVariation",image.id,request.prompt,"edit"),{});if(!r?.ok)showToast(r?.error||"The edit could not start.");else keepAtBottom.current=true;}} onUploadPhoto={uploadPhotoToChat}/> : activeView === "studio" ? <ImageStudio detail={imageDetail} images={libraryImages} busy={busy} status={studioStatus} onPreview={handleOpenLightbox} onPrompt={openImagePrompt} onSettings={()=>openSettings("Image Generation")} onLibrary={()=>{setActiveView("library");loadLibrary();}}/> : <section className={"chat-workspace "+(messages.length?"is-active":"is-empty")}>
        {messages.length>0&&<section className="conversation">

        <div className="conversation-scroll"><div ref={scrollViewport} onScroll={(event) => { if (pendingScrollRestore.current != null) return; const el = event.currentTarget; const dist = el.scrollHeight - el.scrollTop - el.clientHeight; keepAtBottom.current = followsEnd(keepAtBottom.current, dist, el.scrollTop, lastScrollTop.current); lastScrollTop.current = el.scrollTop; setShowScrollBottom(dist > 200); if (currentChatRef.current) { if (keepAtBottom.current) chatScrollPositions.delete(currentChatRef.current); else chatScrollPositions.keep(currentChatRef.current, () => readPlace(el), () => !keepAtBottom.current && pendingScrollRestore.current == null && currentChatRef.current); } }} className="conversation-viewport"><div className="conversation-inner">

          {renderStart > 0 && <div className="earlier-messages"><button type="button" className="secondary-button" onClick={showEarlierMessages}>Show earlier messages ({renderStart})</button></div>}
          {shownMessages.map((message, index) => index < renderStart ? null : <Message key={message.id} message={message} bridge={bridge} voiceMode={voiceMode} editRequest={editRequest.id === message.id ? editRequest.nonce : 0} onSwitchBranch={busy ? null : switchBranch} onEdit={!busy && !voiceMode && message.role === "user" && Number.isFinite(Number(message.sourceMessageId ?? message.id)) && index < messages.length-1 ? onEditMessage : null} onOpenLightbox={handleOpenLightbox} canRegenerate={!busy && message === messages[messages.length-1]} onRegenerate={!busy && !agentMode && message === messages.at(-1) && message.role === "assistant" && bridge?.retryLastMessageStyled ? regenerateLatest : null} onRedo={!busy && !agentMode && message.role === "assistant" && message === messages[messages.length-1] ? redoLatest : null} renderClock={message === messages[messages.length-1] ? renderClock.current : null} elapsedSeconds={message.status ? elapsedSeconds : 0} onPrefillPrompt={openImagePrompt} />)}

          {bridge?.approveAgent && <AgentLiveSteps bridge={bridge} chatId={chatId} request={agentRequest} />}

          {busy && !messages.some((m) => m.status || (m.streaming && String(m.content || "").trim())) && <div className="thinking" role="status"><i className="thinking-orb" aria-hidden="true" /><small className="shimmer-text">{slowReply ? `${researchLabel(research) || replyPhase(status)} · taking longer than usual…` : (researchLabel(research) || replyPhase(status)) + "…"}</small>{slowReply && <button type="button" className="text-action" onClick={() => bridge?.stop?.()}>Stop</button>}{elapsedSeconds >= 2 && <time>{formatDuration(elapsedSeconds)}</time>}</div>}
          {busy && research && (research.queries.length > 0 || research.sites.length > 0) && !messages.some((m) => m.status || (m.streaming && String(m.content || "").trim())) && <div className="research-live" aria-live="polite">
            {research.queries.length > 0 && <div className="research-live-query"><Search size={13} aria-hidden="true" /><span>{research.queries[research.queries.length - 1]}</span></div>}
            {research.sites.length > 0 && <ul className="research-live-sites" aria-label="Sources being read">{research.sites.map((site) => <li key={site}><Globe size={12} aria-hidden="true" />{site}</li>)}</ul>}
            {research.read > 0 && research.stage !== "writing" && bridge?.researchAnswerNow && <button type="button" className="research-now" disabled={research.hurried} onClick={() => { setResearch((r) => r && { ...r, hurried: true }); bridge.researchAnswerNow(() => {}); }}>{research.hurried ? "Finishing…" : "Answer now"}</button>}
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
          {folderOffer && <FolderOffer text={folderOffer.text} request={agentRequest}
            onStart={(workspace) => { const offer = folderOffer; setFolderOffer(null); setAgentInfo((info) => ({ ...info, workspace })); send(offer.text, [], offer.studio); }}
            onAnswer={() => { const offer = folderOffer; setFolderOffer(null); answerHere.current = true; send(offer.text, [], offer.studio); }}
            onClose={() => { const offer = folderOffer; setFolderOffer(null); setComposerPrefill(offer.text); }} />}
          <Composer key={chatId||"new"} {...composerProps}/>
        </div>
      </section>}</ViewBoundary>

    </main>
    <ViewBoundary><ArtifactPane chatId={chatId} bridge={bridge} onOpen={closeInspectorForArtifact} items={sideItems} onOpenSource={async item=>{const r=parse(await call(bridge,"openIntelligenceSource",item.packetId,item.sourceId),{});if(!r.ok)showToast(r.error||"That source could not be opened.");}} onOpenFile={item=>bridge?.openFile?.(item.path)}/></ViewBoundary>
    {inspectorOpen&&agentMode&&<button type="button" className="inspector-dismiss" aria-label="Close Agent desk" onClick={()=>setInspectorOpen(false)}/>}
    <ContextInspector open={inspectorOpen} autonomy={agentInfo?.autonomy} onClose={()=>setInspectorOpen(false)} agentMode={agentMode} agentPanel={<AgentWorkspacePanel inlineApprovals={!!bridge?.approveAgent} bridge={bridge} chatId={chatId} info={agentInfo} onInfo={setAgentInfo} request={agentRequest} error={agentError} onAttach={file=>setAttachment(items=>[...items.filter(item=>item.path!==file.path),file].slice(-4))} onOpenMcpManager={() => setMcpManagerOpen(true)} onDisable={() => {setAgentMode(false);setInspectorOpen(false)}}/>} messages={messages}/>
    <ToastHost />
    <AskAboutSelection />
    <CommandPalette open={commandOpen} onOpenChange={setCommandOpen} searchMessages={searchMessageText} onOpenMessage={openMessageHit} actions={[
      {label:"New chat",keywords:"conversation",hint:"Ctrl N",run:newChat},
      {label:"Search chats",keywords:"find conversations history",run:()=>{setSidebarOpen(true);requestAnimationFrame(()=>document.querySelector(".history-search")?.focus())}},
      {label:"Live Voice",keywords:"talk speak assistant conversation microphone",run:()=>{setActiveView("chat");if(!voiceMode)toggleLiveVoiceMode()}},
      {label:"Projects",run:()=>setActiveView("projects")}, {label:"Knowledge",keywords:"research files sources",run:()=>setActiveView("knowledge")}, {label:"Documents",run:()=>setActiveView("documents")},
      {label:"Library",run:()=>{setActiveView("library");loadLibrary(false)}}, {label:"Images",run:()=>setActiveView("images")}, {label:"Image studio",run:()=>setActiveView("studio")},
      {label:"Models",keywords:"models GGUF import local",run:()=>setActiveView("models")},
      {label:"Appearance",keywords:"density font text size width accent theme",run:()=>openSettings("Appearance")},
      {label:"Data controls",keywords:"storage disk space archived chats archive export delete all empty trash cache",run:()=>openSettings("Data")},
      {label:"Archived chats",keywords:"archive restore",run:()=>openSettings("Data")},
      {label:"Settings",hint:"Ctrl ,",run:()=>openSettings("Chat")},
      {label:"Agent desk",run:()=>{if(agentInfo?.available===true){autoAgentRef.current=false;setAgentMode(true);setActiveView("chat");setInspectorOpen(true)}else showToast("The Agent desk is not available on this computer.")}},
      {label:"Local tools & permissions",run:()=>setMcpManagerOpen(true)},
      {label:"Bookmarked responses",keywords:"saved bookmarks",run:openBookmarks},
      {label:"Keyboard shortcuts",hint:"Ctrl /",keywords:"keys hotkeys",run:()=>setShortcutsOpen(true)},
      {label:"Welcome tour",keywords:"first run setup getting started theme name",run:()=>setWelcomeOpen(true)},
      {label:"About Offline Studio",keywords:"version licences licenses credits",run:()=>setAboutOpen(true)},
       ...navigationChats.filter(chat=>!chat.isDraftGroup).map(chat=>({id:"chat-"+chat.id,label:"Open chat: "+(chat.title||"New chat"),keywords:"conversation history",run:()=>loadChat(chat.id)}))
    ]}/>
    <AboutDialog open={aboutOpen} onClose={()=>setAboutOpen(false)}/>
    <ShortcutsDialog open={shortcutsOpen} onClose={()=>setShortcutsOpen(false)}/>
    <AppDialogHost/>
    {welcomeMounted&&<WelcomeDialog open={welcomeOpen} onClose={()=>setWelcomeOpen(false)} bridge={bridge} theme={theme} onTheme={setThemeTo} name={userName||""}/>}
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
