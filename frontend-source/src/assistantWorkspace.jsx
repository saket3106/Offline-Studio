import React from "react";
import "./assistantWorkspace.css";
import { ShieldAlert, ChevronDown } from "lucide-react";

// PC action run cards. The Assistant page merged into chat and Live Voice (2026-12-13); its runs now appear in the
// task tray as RunCards: everyday actions can run instantly, anything disruptive waits for Allow. Runs arrive as
// "assistantRun" events.

export const TOOL_LABELS = {
  weather_forecast: "Use online weather", set_radio: "Change wireless radio", open_app: "Open app", close_app: "Close app", media: "Media", pause_named_media: "Pause playback", volume: "Volume", brightness: "Brightness",
  open_folder: "Open folder", open_settings: "Settings", screenshot: "Screenshot", look_at_screen: "Look at screen", live_screen: "Live Screen", timer: "Timer", system_status: "System status",
  find_files: "Find files", open_file: "Open file", lock_pc: "Lock PC", sleep_pc: "Sleep", list_windows: "Open windows", switch_window: "Switch window",
  read_clipboard: "Read clipboard", copy_to_clipboard: "Copy to clipboard", power_mode: "Power mode", email: "Email",
  play_music: "Play music", get_time: "Time", get_date: "Date", open_recent_downloads: "Recent download",
  shutdown_pc: "Shut down PC", restart_pc: "Restart PC", abort_shutdown: "Cancel shutdown",
  show_desktop: "Show desktop", open_website: "Open website", show_player: "Show video",
  active_app: "App in front", read_screen_text: "Read the window", click_control: "Click", type_text: "Type", press_keys: "Press keys", scroll: "Scroll",
  use_app: "Use the app", click_confirmed: "Click", type_confirmed: "Type", press_confirmed: "Press keys",
};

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

const HIDDEN_ARGS = new Set(["window", "number", "target"]);  // window handles and list numbers mean nothing to a person

function argsText(args) {
  const values = Object.entries(args || {}).filter(([k, v]) => !HIDDEN_ARGS.has(k) && v !== "" && v !== null && v !== undefined).map(([k, v]) => (k === "request" ? `“${v}”` : String(v)));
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
            <span><strong>{TOOL_LABELS[step.tool] || step.tool}</strong><br/>{step.question || argsText(step.args)}<small className="assistant-confirm-reason">{RISK_TEXT[step.risk]}</small></span>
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

export function mergeRun(runs, run) {
  if (!run?.id) return runs;
  const i = runs.findIndex((r) => r.id === run.id);
  if (i < 0) return [run, ...runs].slice(0, 30);
  if (run.revision != null && (runs[i].revision ?? -1) >= run.revision) return runs;
  const next = runs.slice();
  next[i] = run;
  return next;
}

