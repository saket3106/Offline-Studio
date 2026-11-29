import {VoiceBar,VoiceOrb} from "./VoiceSession.jsx";
import React, { useEffect, useRef, useState } from "react";
import { AssistantCards } from "./assistantCards.jsx";
import "./assistantWorkspace.css";
import {
  ShieldAlert, Play, SkipBack, SkipForward, Volume1, Volume2, VolumeX,
  SunDim, Sun, Camera, FolderDown, Settings, BatteryCharging, Mic,
  Square, AppWindow, ClipboardList, Clock, Trash2, ChevronDown, ArrowUp, ArrowDown, SlidersHorizontal, AudioLines, ScreenShare
} from "lucide-react";

// Assistant workspace ("Jarvis"): one command box that controls this PC through allowlisted
// tools. Everyday actions can run instantly; anything disruptive waits for Allow. Runs arrive
// as "assistantRun" events and are passed in as `runs`.

export const TOOL_LABELS = {
  weather_forecast: "Use online weather", set_radio: "Change wireless radio", open_app: "Open app", close_app: "Close app", media: "Media", pause_named_media: "Pause playback", volume: "Volume", brightness: "Brightness",
  open_folder: "Open folder", open_settings: "Settings", screenshot: "Screenshot", look_at_screen: "Look at screen", live_screen: "Live Screen", timer: "Timer", system_status: "System status",
  find_files: "Find files", open_file: "Open file", lock_pc: "Lock PC", sleep_pc: "Sleep", list_windows: "Open windows", switch_window: "Switch window",
  read_clipboard: "Read clipboard", copy_to_clipboard: "Copy to clipboard", power_mode: "Power mode", email: "Email",
  play_music: "Play music", get_time: "Time", get_date: "Date", open_recent_downloads: "Recent download",
  shutdown_pc: "Shut down PC", restart_pc: "Restart PC", abort_shutdown: "Cancel shutdown",
  show_desktop: "Show desktop", open_website: "Open website", show_player: "Show video",
};

export const QUICK = [
  { label: "Play / Pause", tool: "media", args: { action: "play_pause" }, Icon: Play },
  { label: "Previous", tool: "media", args: { action: "previous" }, Icon: SkipBack },
  { label: "Next", tool: "media", args: { action: "next" }, Icon: SkipForward },
  { label: "Volume down", tool: "volume", args: { change: "down" }, Icon: Volume1 },
  { label: "Volume up", tool: "volume", args: { change: "up" }, Icon: Volume2 },
  { label: "Mute", tool: "volume", args: { change: "mute" }, Icon: VolumeX },
  { label: "Dimmer", tool: "brightness", args: { change: "down" }, Icon: SunDim },
  { label: "Brighter", tool: "brightness", args: { change: "up" }, Icon: Sun },
  { label: "Screenshot", tool: "screenshot", args: {}, Icon: Camera },
  { label: "Time", tool: "get_time", args: {}, Icon: Clock },
  { label: "Downloads", tool: "open_folder", args: { name: "downloads" }, Icon: FolderDown },
  { label: "Settings", tool: "open_settings", args: { page: "settings" }, Icon: Settings },
  { label: "PC status", tool: "system_status", args: {}, Icon: BatteryCharging },
  { label: "Open windows", tool: "list_windows", args: {}, Icon: AppWindow },
  { label: "Clipboard", tool: "read_clipboard", args: {}, Icon: ClipboardList },
];

export const STATUS_TEXT = {
  pending: "Queued", awaiting: "Needs your OK", running: "Working…", done: "Done", error: "Failed", skipped: "Skipped"
};

export const RISK_TEXT = {
  confirm: "Changes something on this PC", high: "Hard to undo", low: "Everyday action"
};

function toSentenceCase(str) {
  const s = String(str || "").trim();
  if (!s) return "";
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function argsText(args) {
  const values = Object.entries(args || {}).filter(([, v]) => v !== "" && v !== null && v !== undefined).map(([k, v]) => (k === "request" ? `“${v}”` : String(v)));
  return values.join(" · ");
}

export function RunCard({ run, onDecide, onCancel, onOpenFile, onChoiceSelect }) {
  const active = ["planning", "running", "awaiting"].includes(run.status);
  const doneCount = run.steps?.filter((s) => s.status === "done").length || 0;
  const totalCount = run.steps?.length || 0;
  const waiting = run.steps?.findIndex(step => step.status === "awaiting") ?? -1;
  const step = waiting >= 0 ? run.steps[waiting] : null;
  const showTrace = totalCount > 1 || run.steps?.some(item => item.files?.length ||
    (item.status !== "awaiting" && item.message && item.message !== run.reply));
  const responseStatus = run.status === "planning" ? "Thinking…" : STATUS_TEXT[run.status] || "";

  return (
    <article className={`assistant-bubble-group is-${run.status}`} aria-label={`Request: ${run.request}`}>
      {/* User command bubble */}
      <div className="assistant-bubble user-bubble">
        <span className="assistant-message-origin">You</span>
        <p className="assistant-bubble-text">{toSentenceCase(run.request)}</p>
      </div>

      {/* Assistant reply bubble */}
      <div className="assistant-bubble assistant-response-bubble">
        <div className="assistant-response-heading">
          <span className="assistant-message-origin">Assistant</span>
          {responseStatus && run.status !== "done" && (
            <span className={`assistant-run-state is-${run.status}`} role="status">{responseStatus}</span>
          )}
        </div>

        {/* Natural assistant reply */}
        {run.reply && <p className="assistant-bubble-text assistant-reply-copy">{run.reply}</p>}

        {/* Error message if step failed */}
        {run.error && !run.reply?.includes(run.error) && (
          <p className="assistant-error" role="alert">{run.error}</p>
        )}

        {/* Ambiguous command clarifying choices */}
        {run.choices?.length > 0 && (
          <div className="assistant-choice-chips" role="group" aria-label="Options">
            {run.choices.map((choice, i) => (
              <button
                key={i}
                type="button"
                className="assistant-chip is-choice"
                onClick={() => onChoiceSelect ? onChoiceSelect(typeof choice === "string" ? choice : choice.text || choice.label) : null}
              >
                {typeof choice === "string" ? choice : choice.label || choice.text}
              </button>
            ))}
          </div>
        )}

        {step && <div className="assistant-confirm" role="group" aria-label={`Confirm ${TOOL_LABELS[step.tool] || step.tool}`}>
          <p className="assistant-confirm-text">
            <ShieldAlert size={16} aria-hidden="true"/>
            <span><strong>{TOOL_LABELS[step.tool] || step.tool}</strong><br/>{argsText(step.args)}<small className="assistant-confirm-reason">{RISK_TEXT[step.risk]}</small></span>
          </p>
          <div className="assistant-step-actions">
            <button className="assistant-primary assistant-small" onClick={() => onDecide(run.id, waiting, true)}>Allow</button>
            <button className="assistant-secondary assistant-small" onClick={() => onDecide(run.id, waiting, false)}>Skip</button>
          </div>
        </div>}
        {showTrace && (
          <details className="assistant-steps-details">
            <summary className="assistant-steps-summary">
              <span>Steps ({doneCount}/{totalCount})</span>
              <ChevronDown size={14} className="assistant-chevron" aria-hidden="true"/>
            </summary>
            <ol className="assistant-steps">
              {run.steps.map((step, i) => (
                <li key={i} className={`assistant-step is-${step.status}`}>
                  <span className="assistant-step-dot" aria-hidden="true"/>
                  <div className="assistant-step-body">
                    {["done", "error"].includes(step.status) && step.message ? (
                      <span className={`assistant-step-result${step.status === "error" ? " is-error" : ""}`}>
                        {step.message}
                      </span>
                    ) : (
                      <>
                        <strong>
                          {TOOL_LABELS[step.tool] || step.tool}
                          {argsText(step.args) ? <span className="assistant-step-args"> · {argsText(step.args)}</span> : null}
                        </strong>
                        <span className="assistant-step-state">{STATUS_TEXT[step.status] || ""}</span>
                      </>
                    )}
                    {step.files?.length > 0 && (
                      <ul className="assistant-files">
                        {step.files.map((f) => (
                          <li key={f}>
                            <button className="assistant-link" title={f} onClick={() => onOpenFile(f)}>
                              {f.split(/[\\/]/).pop()}
                            </button>
                            <small>{f}</small>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>

                </li>
              ))}
            </ol>
          </details>
        )}

        {/* Active execution status & cancel button */}
        {active && !step && (
          <div className="assistant-bubble-footer">
            <span className="assistant-step-state">{run.status === "running" ? "Working on this…" : ""}</span>
            <button className="assistant-secondary assistant-small" onClick={() => onCancel(run.id)}>Stop</button>
          </div>
        )}
      </div>
    </article>
  );
}

export function AssistantWorkspace({
  runs = [], onCommand, onQuick, onDecide, onCancel, onOpenFile,
  settings, onSettings, voiceActive, liveSession, voiceError, voiceTranscript = "", voiceTranscriptPartial = false, onLiveControl, onToggleVoice, cards, cardHandlers,
  onClearHistory, isSpeaking, liveScreenOn = false, onToggleLiveScreen
}) {
  const [text, setText] = useState("");
  const [notice, setNotice] = useState("");
  const [showControls, setShowControls] = useState(false);
  const [showLatest, setShowLatest] = useState(false);
  const [clearedBefore, setClearedBefore] = useState(0);
  const [history, setHistory] = useState([]);
  const [historyIdx, setHistoryIdx] = useState(-1);

  const input = useRef(null);
  const scrollRegion = useRef(null);
  const followConversation = useRef(true);

  useEffect(() => { input.current?.focus(); }, []);

  // Filter out runs cleared by the user
  const visibleRuns = runs.filter((r) => ((r.startedAt || 0) * 1000) >= clearedBefore);
  const hasConversation = visibleRuns.length > 0;

  useEffect(() => {
    const region = scrollRegion.current;
    if (hasConversation && followConversation.current && region) {
      region.scrollTop = region.scrollHeight;
    }
  }, [visibleRuns.length, visibleRuns[0]?.status, visibleRuns[0]?.reply, visibleRuns[0]?.revision]);

  const submit = (value) => {
    const v = (value ?? text).trim();
    if (!v) return;
    setHistory((prev) => [v, ...prev.filter((h) => h !== v)].slice(0, 50));
    setHistoryIdx(-1);
    followConversation.current = true;
    setShowLatest(false);
    onCommand(v);
    setText("");
  };

  const quick = async (q) => {
    try {
      const result = await onQuick(q.tool, q.args);
      setNotice(result?.ok === true ? (result.message || `${q.label} done.`) : (result?.error || "The action could not run."));
    } catch {
      setNotice("The action could not run.");
    }
  };

  const handleKeyDown = (e) => {
    if (e.nativeEvent.isComposing || (voiceActive && e.key === "Escape")) return;
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    } else if (e.key === "ArrowUp") {
      if (history.length > 0 && historyIdx < history.length - 1) {
        e.preventDefault();
        const nextIdx = historyIdx + 1;
        setHistoryIdx(nextIdx);
        setText(history[nextIdx] || "");
      }
    } else if (e.key === "ArrowDown") {
      if (historyIdx > 0) {
        e.preventDefault();
        const nextIdx = historyIdx - 1;
        setHistoryIdx(nextIdx);
        setText(history[nextIdx] || "");
      } else if (historyIdx === 0) {
        e.preventDefault();
        setHistoryIdx(-1);
        setText("");
      }
    } else if (e.key === "Escape") {
      const activeRun = visibleRuns.find((r) => ["planning", "running", "awaiting"].includes(r.status));
      if (activeRun) {
        e.preventDefault();
        onCancel(activeRun.id);
      } else if (text) {
        e.preventDefault();
        setText("");
      }
    }
  };

  const clearConversation = () => {
    setClearedBefore(Date.now());
    onClearHistory?.();
  };

  const activeRun = visibleRuns.find((r) => ["planning", "running", "awaiting"].includes(r.status));
  const activity = activeRun?.status === "awaiting" ? "Needs your approval" :
    activeRun?.status === "running" ? "Working on your request" :
    activeRun?.status === "planning" ? "Thinking" : "Ready";
  const toolsButton = useRef(null);
  const callStarted = useRef(false);
  useEffect(() => {
    if (voiceActive) callStarted.current = true;
    else if (callStarted.current) input.current?.focus();
  }, [voiceActive]);
  const showControlsPanel = showControls && (
    <div className="assistant-controls-panel" id="assistant-controls" role="region" aria-label="Assistant controls">
      <div className="assistant-controls-section-heading">
        <h2>Preferences</h2>
        <p>Sound and action defaults</p>
      </div>
      <div className="assistant-control-preferences">
        <div className="assistant-toggle-label">
          <span>Speak typed replies</span>
          <button type="button" aria-label="Speak replies" aria-pressed={settings?.speakReplies !== false}
            className={`pref-switch${settings?.speakReplies !== false ? " is-on" : ""}`}
            onClick={() => onSettings?.({speakReplies: settings?.speakReplies === false})}><span/></button>
        </div>
        <div className="assistant-toggle-label">
          <span>Run everyday actions without asking</span>
          <button type="button" role="switch" aria-label="Run everyday actions without asking"
            aria-checked={settings?.autoLowRisk !== false}
            className={`pref-switch${settings?.autoLowRisk !== false ? " is-on" : ""}`}
            onClick={() => onSettings?.({autoLowRisk: settings?.autoLowRisk === false})}><span/></button>
        </div>
      </div>
      <div className="assistant-quick-heading">
        <h2>Quick actions</h2>
        <span>Run a common task</span>
      </div>
      <div className="assistant-quick" role="group" aria-label="Quick controls">
        {QUICK.map(q => <button key={q.label} type="button" className="assistant-tile" title={q.label} onClick={() => quick(q)}>
          <q.Icon size={15} aria-hidden="true"/>{q.label}
        </button>)}
      </div>
    </div>
  );

  // Chronological order for conversation layout (oldest at top, newest at bottom)
  const chronologicalRuns = [...visibleRuns].reverse();

  return (
    <section className={`assistant-workspace${hasConversation ? " has-conversation" : ""}`} aria-label="Assistant"
      onKeyDown={event => {
        if (event.key === "Escape" && showControls && !event.defaultPrevented) {
          event.preventDefault();
          setShowControls(false);
          toolsButton.current?.focus();
        }
      }}>

      <header className="assistant-hero">
        <div className="assistant-hero-left">
          <span className="assistant-header-mark" aria-hidden="true"><AudioLines size={19}/></span>
          <div>
            <h1>Assistant</h1>
            {!voiceActive && <span className={`assistant-header-status${!isSpeaking && activity === "Ready" ? " sr-only" : ""}`} role="status">{isSpeaking ? "Speaking" : activity}</span>}
          </div>
        </div>
        <div className="assistant-hero-actions">
          {onToggleLiveScreen && <button type="button" className={`assistant-header-button live-screen-toggle${liveScreenOn ? " is-on" : ""}`}
            aria-pressed={liveScreenOn} onClick={onToggleLiveScreen}
            title={liveScreenOn ? "Stop Live Screen: the Assistant can no longer see your screen" : "Live Screen: let the Assistant look at your screen when you ask. Nothing is saved."}>
            <ScreenShare size={15} aria-hidden="true"/><span>{liveScreenOn ? "Live Screen on" : "Live Screen"}</span>
          </button>}
          {hasConversation && <button type="button" className="assistant-header-button" onClick={clearConversation}
            title="Clear conversation" aria-label="Clear conversation"><Trash2 size={15} aria-hidden="true"/></button>}
          <button ref={toolsButton} type="button" className="assistant-header-button" aria-expanded={showControls}
            aria-controls="assistant-controls"
            onClick={() => setShowControls(value => !value)}>
            <SlidersHorizontal size={15} aria-hidden="true"/><span>Controls</span>
          </button>
        </div>
        {showControlsPanel}
      </header>
      <div className="assistant-scroll-region" ref={scrollRegion} onScroll={(event) => {
        const {scrollHeight, scrollTop, clientHeight} = event.currentTarget;
        followConversation.current = scrollHeight - scrollTop - clientHeight < 80;
        setShowLatest(!followConversation.current);
      }}>
      {notice && <p className="assistant-notice" role="status">{notice}</p>}
      {/* Action cards (email, WhatsApp, approval dialogs) */}
      <AssistantCards cards={cards} {...cardHandlers}/>

      {/* Main Conversation Feed (Oldest top, Newest bottom) */}
      {!hasConversation ? (

        <div className="assistant-welcome">
          <h2>What can I help you with?</h2>
        </div>
      ) : (
        <div className="assistant-feed" aria-label="Conversation" aria-live="polite">
          {chronologicalRuns.map((run) => (
            <RunCard
              key={run.id}
              run={run}
              onDecide={onDecide}
              onCancel={onCancel}
              onOpenFile={onOpenFile}
              onChoiceSelect={submit}
            />
          ))}
        </div>
      )}
      </div>

      {/* Pinned Bottom Composer */}
      <div className="assistant-composer-container">
        {showLatest && hasConversation && <button className="assistant-latest" type="button" onClick={() => {
          followConversation.current = true;
          if (scrollRegion.current) scrollRegion.current.scrollTop = scrollRegion.current.scrollHeight;
          setShowLatest(false);
        }}><ArrowDown size={14} aria-hidden="true"/> Latest reply</button>}
        {voiceError && !voiceActive && <p className="assistant-notice" role="alert">{voiceError}</p>}
        {voiceActive && liveSession ? <div className="assistant-voice"><VoiceOrb state={liveSession.state} muted={!!liveSession.muted}/><VoiceBar session={liveSession} transcript={voiceTranscript} partial={voiceTranscriptPartial} onControl={onLiveControl}/></div> :
        <form className="assistant-command" onSubmit={(e) => { e.preventDefault(); submit(); }}>
          <input
            ref={input}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={handleKeyDown}
            aria-label="Tell the assistant what to do"
            placeholder="Ask anything or say what you need"
          />
          <button
            type="button"
            className={`assistant-mic circular${voiceActive ? " is-on" : ""}`}
            aria-pressed={voiceActive}
            onClick={onToggleVoice}
            title={voiceActive ? "Stop live voice" : "Talk to the assistant (live voice)"}
          >
            {voiceActive ? <Square size={13} strokeWidth={2}/> : <Mic size={16} strokeWidth={1.75}/>}
          </button>
          <button type="submit" className="assistant-primary assistant-send" aria-label="Send" disabled={!text.trim()}>
            <ArrowUp size={17} aria-hidden="true"/>
          </button>
        </form>}
      </div>
    </section>
  );
}

export function mergeRun(runs, run) {
  if (!run?.id) return runs;
  const i = runs.findIndex((r) => r.id === run.id);
  if (i < 0) return [run, ...runs].slice(0, 30);
  if (run.revision != null && (runs[i].revision ?? -1) >= run.revision) return runs;
  const next = runs.slice();
  next[i] = run;
  return next;
}

