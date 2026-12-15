"""Studio Live on the voice side: the microphone stays open while a PC task runs.

live_controller decides what a task may do; this module is what Live Voice does around it:
  hand_over  - the task has started, so the turn ends and the microphone reopens
  watch      - says the task's question or result when nobody is talking
  steer      - "stop talking", "cancel", "pause", "continue" and "stop" while a task runs
  early_run  - a complete, harmless command starts while the end-of-sentence pause is still being waited out

All of it runs on the window's thread and only with the setting `studio_live` on; with "off" Live Voice works as before.
`App` is passed in because app.py is the program itself and cannot be imported from here.
"""
from __future__ import annotations

import json
import logging
import re
import time

from PySide6.QtCore import QTimer

from live_controller import steering_command

logger = logging.getLogger("offline_gpt")
GRACE_MS = 600          # most commands are done by then, and their answer is simply the reply of this turn
SPEAK_WAIT_S = 45       # a result waits this long for a gap in the conversation, then it is only shown
RUNNING = frozenset({"planning", "running"})


def enabled(cfg) -> bool:
    return str((cfg or {}).get("studio_live", "on")).strip().lower() != "off"


def agent_of(backend):
    return getattr(getattr(backend, "frontend_bridge", None), "assistant_agent", None)


def current_task(backend, session=None):
    """The task a spoken word or a button means, or None."""
    live = getattr(agent_of(backend), "live", None)
    if live is None or not hasattr(live, "current"):
        return None
    return (session and live.current(session)) or live.current()


def quiet_tail_s(pcm, rate) -> float:
    """Seconds since the last spoken sound in this 16-bit audio (same rule as live_voice.voiced_after)."""
    import numpy as np
    x = np.frombuffer(bytes(pcm)[:len(pcm) // 2 * 2], dtype="<i2").astype(np.float32)
    frame = max(1, int(rate * .02)); n = len(x) // frame
    if n < 5:
        return 0.0
    rms = np.sqrt(np.mean(x[:n * frame].reshape(n, frame) ** 2, axis=1))
    spoken = np.flatnonzero(rms >= max(150.0, float(np.percentile(rms, 90)) / 3))
    return float((n - 1 - spoken[-1]) * .02) if len(spoken) else 0.0


# ---------------------------------------------------------------- the turn ends, the task goes on

def hand_over(App, backend, turn, chat, sid, agent, run_id) -> bool:
    """End the spoken turn of a task that has started. False when this turn cannot be ended now."""
    live = backend.live_voice_session
    if not live.release_turn(sid, turn):
        return False
    record = backend.voice_profiles.get(turn)
    if record is not None:
        record["liveSubmitted"] = True; record["handedOver"] = True
        backend._save_voice_profile(turn)
    watch(App, backend, chat, sid, agent, run_id)
    return True


def watch(App, backend, chat, sid, agent, run_id) -> None:
    live = getattr(backend, "live_voice_session", None)
    run = agent.runs.get(run_id) or {}
    status = run.get("status")
    if live is None or not live.matches(sid) or backend.current != chat:
        agent.announced(run_id)  # nobody is listening: a song must not wait for its announcement
        return
    if status in (None, "cancelled"):
        return
    again = lambda: watch(App, backend, chat, sid, agent, run_id)
    note_action(App, backend, run)
    announce = next((s for s in run.get("steps", []) if s.get("announce") and not s.get("announceSpoken")), None)
    if announce is not None:
        announce["announceSpoken"] = True
        watcher = App._media_watcher(backend, start=False)
        if watcher is not None:
            watcher.expect(15)
        speak(App, backend, chat, sid, announce["announce"], run_id, limit=3)
        App._release_announce(backend, sid, agent, run_id, time.monotonic(), False)
        QTimer.singleShot(60, again)
        return
    if status in RUNNING:
        QTimer.singleShot(60, again)
        return
    if status == "awaiting":
        step = next((s for s in run.get("steps", []) if s.get("status") == "awaiting"), {})
        if step.get("decision") or not step:
            QTimer.singleShot(60, again)
        elif not step.get("asked"):
            step["asked"] = True
            speak(App, backend, chat, sid, App._voice_step_question(step), run_id)
            QTimer.singleShot(60, again)
        else:
            QTimer.singleShot(120, again)
        return
    if run.get("spoken"):
        return
    run["spoken"] = True
    if getattr(live, "quiet_run", "") != run_id or status == "error":
        speak(App, backend, chat, sid, run.get("reply") or "This task has no confirmed result.", run_id)


def speak(App, backend, chat, sid, text, run_id="", limit=SPEAK_WAIT_S, since=None, tries=0) -> None:
    """Say something about a task as soon as nobody is talking. A cancelled task is never talked about."""
    live = getattr(backend, "live_voice_session", None)
    since = time.monotonic() if since is None else since
    if live is None or not live.matches(sid) or backend.current != chat:
        return
    agent = agent_of(backend)
    if run_id and agent is not None and (agent.runs.get(run_id) or {}).get("status") == "cancelled":
        return
    later = lambda n=tries: speak(App, backend, chat, sid, text, run_id, limit, since, n)
    if time.monotonic() - since > limit or tries > 20:
        logger.info("Studio Live: an update was shown but not spoken")
        return
    worker = getattr(backend, "voice_worker", None)
    if (backend.busy or live.paused or live.awaiting_model or (worker is not None and worker.isRunning())
            or live.state not in {"listening", "starting", "recovering"}):
        QTimer.singleShot(80, later)
        return
    App._drop_stale_recording(backend)
    live.begin_update("live-task-" + (run_id or "note"), run_id)
    reply = json.loads(backend.frontend_bridge.speakResponse(live.response_id, text))
    if not reply.get("ok"):
        live.retry()
        QTimer.singleShot(150, lambda: later(tries + 1))


def hush(backend, run_id) -> None:
    """The task was cancelled: stop talking about it, whatever cancelled it."""
    live = getattr(backend, "live_voice_session", None)
    if live is None or not live.active or not run_id or getattr(live, "speaking_run", "") != run_id:
        return
    live.speaking_run = ""
    bridge = getattr(backend, "frontend_bridge", None)
    if bridge is not None and live.state in {"speaking", "thinking"} and not backend.busy:
        bridge.interruptVoice()


# ---------------------------------------------------------------- steering by voice

def steer(App, backend, live, turn, chat, sid, text) -> bool:
    """A short sentence about the running task. True when it was handled here."""
    agent = agent_of(backend)
    asked = getattr(live, "task_question", "")
    live.task_question = ""
    if agent is None:
        return False
    say = lambda words: App._speak_voice_assistant(backend, turn, chat, sid, words)
    word = steering_command(text)
    if asked and word not in ("quiet", "pause"):
        from assistant_host import step_answer
        answer = "confirm" if word in ("cancel", "stop") else "cancel" if word == "resume" else step_answer(text)
        active = (agent.runs.get(asked) or {}).get("status") in RUNNING | {"awaiting"}
        if answer == "confirm":
            say("Cancelled." if active and cancel(App, backend, asked)["ok"] else "It was already done.")
            return True
        if answer == "cancel":
            if active:
                agent.resume(asked)
            say("Okay, carrying on." if active else "It was already done.")
            return True
    if word is None:
        return False
    task = current_task(backend, sid)
    if task is None:
        return False
    if word == "quiet":
        # Only the voice: the task goes on and its result is shown. A failure or a question is still said.
        live.quiet_run = task.id
        live.retry()
        return True
    if task.run.get("status") == "awaiting" and not task.paused:
        return False  # "cancel", "go ahead": the answer to its question, handled where that question is
    left = any(s.get("status") == "pending" for s in task.run.get("steps", [])) or task.waiting_turn
    if word == "cancel" or word == "stop" and not (left or task.paused):
        cancel(App, backend, task.id)
        say("Cancelled.")
    elif word == "stop":
        agent.pause(task.id)
        live.task_question = task.id
        say("Paused. Should I cancel it?")
    elif word == "pause":
        if not left:
            say("It's on the last step, so it will finish.")
        else:
            agent.pause(task.id)
            say("Paused. Say continue, or cancel.")
    elif word == "resume":
        if not task.paused:
            return False  # "continue" is about the music then
        agent.resume(task.id)
        say("Okay, carrying on.")
    return True


def cancel(App, backend, run_id) -> dict:
    started = time.perf_counter()
    result = agent_of(backend).cancel(run_id)
    App._live_metric("live.cancel_ms", (time.perf_counter() - started) * 1000, 300)
    return result


def control(App, backend, action) -> dict:
    """The Pause, Continue and Cancel buttons (voice bar and tray)."""
    agent, task = agent_of(backend), current_task(backend)
    if action not in ("pause", "resume", "cancel"):
        return {"ok": False, "error": "Unknown task control."}
    if agent is None or task is None:
        return {"ok": False, "error": "No task is running."}
    if action == "cancel":
        return cancel(App, backend, task.id)
    return agent.pause(task.id) if action == "pause" else agent.resume(task.id)


def note_action(App, backend, run) -> None:
    """live.command_ms: from the last spoken sound to the first action of the run."""
    spoken, acted = run.get("lastWordAt"), run.get("actedAt")
    if spoken and acted and not run.get("commandMs"):
        run["commandMs"] = max(1, round((acted - spoken) * 1000))
        App._live_metric("live.command_ms", run["commandMs"], 1000)
