import React, { useEffect, useRef, useState } from "react";
import { AssistantCards } from "./assistantCards.jsx";
import "./assistantWorkspace.css";
import {
  ShieldAlert, Play, SkipBack, SkipForward, Volume1, Volume2, VolumeX,
  SunDim, Sun, Camera, FolderDown, Settings, BatteryCharging, Mic,
  Square, AppWindow, ClipboardList, Clock, Trash2, ChevronDown, Sparkles
} from "lucide-react";

// Assistant workspace ("Jarvis"): one command box that controls this PC through allowlisted
// tools. Everyday actions can run instantly; anything disruptive waits for Allow. Runs arrive
// as "assistantRun" events and are passed in as `runs`.

export const TOOL_LABELS = {
  open_app: "Open app", close_app: "Close app", media: "Media", volume: "Volume", brightness: "Brightness",
  open_folder: "Open folder", open_settings: "Settings", screenshot: "Screenshot", timer: "Timer", system_status: "System status",
  find_files: "Find files", open_file: "Open file", lock_pc: "Lock PC", sleep_pc: "Sleep", list_windows: "Open windows", switch_window: "Switch window",
  read_clipboard: "Read clipboard", copy_to_clipboard: "Copy to clipboard", power_mode: "Power mode", email: "Email",
  play_music: "Play music", get_time: "Time", get_date: "Date", open_recent_downloads: "Recent download",
  shutdown_pc: "Shut down PC", restart_pc: "Restart PC", abort_shutdown: "Cancel shutdown",
  show_desktop: "Show desktop", open_website: "Open website",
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

export const SUGGESTIONS = [
  "Play bohemian rhapsody on YouTube",
  "Open Spotify and set the volume to 30",
  "What's the time",
  "Open my latest download",
  "Set a timer for 10 minutes",
  "Find my resume",
  "Turn on gaming mode",
  "Remind me at 5pm to call Sarah",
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

  return (
    <article className={`assistant-bubble-group is-${run.status}`} aria-label={`Command: ${run.request}`}>
      {/* User command bubble */}
      <div className="assistant-bubble user-bubble">
        <p className="assistant-bubble-text">{toSentenceCase(run.request)}</p>
      </div>

      {/* Assistant reply bubble */}
      <div className="assistant-bubble assistant-response-bubble">
        {run.status === "planning" && (
          <p className="assistant-bubble-text is-status" role="status">Thinking about the steps…</p>
        )}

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

        {/* Collapsible Steps disclosure */}
        {totalCount > 0 && (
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
                  {step.status === "awaiting" && (
                    <div className="assistant-confirm" role="group" aria-label={`Confirm ${TOOL_LABELS[step.tool] || step.tool}`}>
                      <p className="assistant-confirm-text">
                        <ShieldAlert size={15} aria-hidden="true"/>
                        <span>
                          <strong>Needs your OK.</strong> {RISK_TEXT[step.risk] || "This action waits for you"}: {TOOL_LABELS[step.tool] || step.tool}
                          {argsText(step.args) ? ` · ${argsText(step.args)}` : ""}. Nothing runs until you choose.
                        </span>
                      </p>
                      <div className="assistant-step-actions">
                        <button className="assistant-primary assistant-small" onClick={() => onDecide(run.id, i, true)}>Allow</button>
                        <button className="assistant-secondary assistant-small" onClick={() => onDecide(run.id, i, false)}>Skip</button>
                      </div>
                    </div>
                  )}
                </li>
              ))}
            </ol>
          </details>
        )}

        {/* Active execution status & cancel button */}
        {active && (
          <div className="assistant-bubble-footer">
            <span className="assistant-step-state">Running…</span>
            <button className="assistant-secondary assistant-small" onClick={() => onCancel(run.id)}>Stop</button>
          </div>
        )}
      </div>
    </article>
  );
}

export function AssistantWorkspace({
  runs = [], onCommand, onQuick, onDecide, onCancel, onOpenFile,
  settings, onSettings, voiceActive, onToggleVoice, cards, cardHandlers,
  onClearHistory, isSpeaking
}) {
  const [text, setText] = useState("");
  const [notice, setNotice] = useState("");
  const [showMoreQuick, setShowMoreQuick] = useState(false);
  const [clearedBefore, setClearedBefore] = useState(0);
  const [history, setHistory] = useState([]);
  const [historyIdx, setHistoryIdx] = useState(-1);

  const input = useRef(null);
  const feedEndRef = useRef(null);

  useEffect(() => { input.current?.focus(); }, []);

  // Filter out runs cleared by the user
  const visibleRuns = runs.filter((r) => ((r.startedAt || 0) * 1000) >= clearedBefore);
  const hasConversation = visibleRuns.length > 0;

  // Auto-scroll to bottom of conversation feed on new message or status change
  useEffect(() => {
    if (hasConversation && typeof feedEndRef.current?.scrollIntoView === "function") {
      feedEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [visibleRuns.length, visibleRuns[0]?.status, visibleRuns[0]?.reply, visibleRuns[0]?.steps?.length]);

  const submit = (value) => {
    const v = (value ?? text).trim();
    if (!v) return;
    setHistory((prev) => [v, ...prev.filter((h) => h !== v)].slice(0, 50));
    setHistoryIdx(-1);
    onCommand(v);
    setText("");
  };

  const quick = async (q) => {
    const r = await onQuick(q.tool, q.args);
    setNotice(r?.ok === false ? (r.error || "That didn’t work.") : (r?.message || `${q.label} done.`));
  };

  const handleKeyDown = (e) => {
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

  // Derive Orb State: idle | listening | thinking | doing | speaking | done | error
  const activeRun = visibleRuns.find((r) => ["planning", "running", "awaiting"].includes(r.status));
  let orbState = "idle";
  if (isSpeaking) {
    orbState = "speaking";
  } else if (voiceActive) {
    orbState = "listening";
  } else if (activeRun) {
    orbState = activeRun.status === "planning" ? "thinking" : "doing";
  } else if (visibleRuns[0]?.status === "error") {
    orbState = "error";
  } else if (visibleRuns[0]?.status === "done" && (Date.now() - ((visibleRuns[0].startedAt || 0) * 1000) < 3000)) {
    orbState = "done";
  }

  const STATE_LABELS = {
    idle: "Ready",
    listening: "Listening…",
    thinking: "Thinking…",
    doing: "Working…",
    speaking: "Speaking…",
    done: "Done",
    error: "Needs attention",
  };

  const visibleQuick = showMoreQuick ? QUICK : QUICK.slice(0, 6);

  // Chronological order for conversation layout (oldest at top, newest at bottom)
  const chronologicalRuns = [...visibleRuns].reverse();

  return (
    <section className={`assistant-workspace${hasConversation ? " has-conversation" : ""}`} aria-label="Assistant">
      {/* Top Header Area */}
      <header className={`assistant-hero${hasConversation ? " is-compact" : ""}`}>
        <div className="assistant-hero-left">
          <div className={`assistant-orb state-${orbState}`} aria-label={`Assistant state: ${STATE_LABELS[orbState]}`}>
            <span className="assistant-orb-inner"/>
          </div>
          <div>
            <h1>Assistant</h1>
            <span className={`assistant-status-pill state-${orbState}`}>
              {STATE_LABELS[orbState]}
            </span>
          </div>
        </div>

        {/* Header Controls: Speak replies toggle & Clear conversation */}
        <div className="assistant-hero-actions">
          <label className="assistant-toggle-label">
            <span>Speak replies</span>
            <button
              type="button"
              aria-label="Speak replies"
              aria-pressed={settings?.speakReplies !== false}
              className={`pref-switch${settings?.speakReplies !== false ? " is-on" : ""}`}
              onClick={() => onSettings?.({ speakReplies: settings?.speakReplies === false })}
            >
              <span/>
            </button>
          </label>

          {hasConversation && (
            <button
              type="button"
              className="assistant-header-button"
              onClick={clearConversation}
              title="Clear conversation (keeps reminders)"
              aria-label="Clear conversation"
            >
              <Trash2 size={14} strokeWidth={1.75} aria-hidden="true"/>
              <span>Clear</span>
            </button>
          )}
        </div>
      </header>

      {/* Quick Actions (6 shown, collapsible rest) */}
      <div className="assistant-quick-section">
        <div className="assistant-quick" role="group" aria-label="Quick controls">
          {visibleQuick.map((q) => (
            <button key={q.label} className="assistant-tile" onClick={() => quick(q)} title={q.label}>
              <q.Icon size={14} strokeWidth={1.75} aria-hidden="true"/>
              {q.label}
            </button>
          ))}
          <button
            type="button"
            className="assistant-tile assistant-tile-more"
            onClick={() => setShowMoreQuick(!showMoreQuick)}
            aria-expanded={showMoreQuick}
          >
            {showMoreQuick ? "Less" : `More (${QUICK.length - 6})`}
          </button>
        </div>
      </div>

      {notice && <p className="assistant-notice" role="status">{notice}</p>}

      {/* Auto-low-risk setting row */}
      <div className="assistant-setting-row">
        <div>
          <strong id="assistant-auto-label">Run everyday actions without asking</strong>
          <span>Volume, media and opening apps or folders run right away. Anything disruptive still asks first.</span>
        </div>
        <button
          type="button"
          role="switch"
          aria-labelledby="assistant-auto-label"
          aria-checked={settings?.autoLowRisk !== false}
          className={`pref-switch${settings?.autoLowRisk !== false ? " is-on" : ""}`}
          onClick={() => onSettings({ autoLowRisk: settings?.autoLowRisk === false })}
        >
          <span/>
        </button>
      </div>

      {/* Action cards (email, WhatsApp, approval dialogs) */}
      <AssistantCards cards={cards} {...cardHandlers}/>

      {/* Main Conversation Feed (Oldest top, Newest bottom) */}
      {!hasConversation ? (
        <div className="assistant-suggestions">
          <p>Try</p>
          {SUGGESTIONS.map((s) => (
            <button key={s} className="assistant-chip" onClick={() => submit(s)}>
              {s}
            </button>
          ))}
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
          <div ref={feedEndRef} className="assistant-feed-anchor" aria-hidden="true"/>
        </div>
      )}

      {/* Pinned Bottom Composer */}
      <div className="assistant-composer-container">
        <form className="assistant-command" onSubmit={(e) => { e.preventDefault(); submit(); }}>
          <input
            ref={input}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={handleKeyDown}
            aria-label="Tell the assistant what to do"
            placeholder="Tell me what to do — “open Spotify and set volume to 30”"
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
          <button type="submit" className="assistant-primary" disabled={!text.trim()}>
            Run
          </button>
        </form>
      </div>
    </section>
  );
}

export function mergeRun(runs, run) {
  if (!run?.id) return runs;
  const i = runs.findIndex((r) => r.id === run.id);
  if (i < 0) return [run, ...runs].slice(0, 30);
  const next = runs.slice();
  next[i] = run;
  return next;
}
