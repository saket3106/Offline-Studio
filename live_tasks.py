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

import live_screen

from PySide6.QtCore import QTimer

from live_controller import change_command, same_command, steering_command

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
    """A short sentence about the running task. True when it was handled here; a string is what to do instead of `text`
    ("no, Firefox instead" -> "open Firefox", and the old task has been stopped)."""
    agent = agent_of(backend)
    asked = getattr(live, "task_question", "")
    live.task_question = ""
    if agent is None:
        return False
    say = lambda words: App._speak_voice_assistant(backend, turn, chat, sid, words)
    word = steering_command(text)
    early = getattr(live, "early", None) or {}
    held = early.get("held", "")
    if held:
        live.early = None
        if word not in ("cancel", "stop", "pause"):
            agent.resume(held)  # "cancel my meeting": not about the task after all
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
        changed = change(App, backend, live, sid, text)
        if changed is True:
            say("Okay.")
        return changed or False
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
    paused = task.paused and held != task.id
    if word == "cancel" or word == "stop" and not (left or paused):
        cancel(App, backend, task.id)
        say("Cancelled.")
    elif word == "stop":
        agent.pause(task.id)
        live.task_question = task.id
        say("Paused. Should I cancel it?")
    elif word == "pause":
        if not left:
            agent.resume(task.id)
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


CHANGE_WINDOW_S = 30  # most commands are done in a moment: "no, Firefox instead" still means the last one


def change(App, backend, live, sid, text):
    """"No, Firefox instead", "and also open Spotify", "use the work folder": True when the running task took it over,
    a new sentence to carry out, or None when the sentence changes nothing."""
    import pc_control
    agent = agent_of(backend)
    early = (getattr(live, "early", None) or {}).get("run")  # this very sentence may already have started something
    runs = [r for r in reversed(list(agent.runs.values())) if r.get("voiceSession") == sid and r["id"] != early]
    active = next((r for r in runs if r.get("status") in RUNNING | {"awaiting"}), None)
    recent = runs[0] if runs and not active else None
    if recent is not None and not (recent.get("actedAt") and time.monotonic() - recent["actedAt"] < CHANGE_WINDOW_S
                                   and recent["actedAt"] > getattr(live, "chat_at", 0)):
        recent = None
    base = active or recent
    if base is None:
        return None
    found = change_command(text)
    from voice_commands_hi import command_text
    command = lambda words: bool(agent.desktop_steps(words) or pc_control.quick_command(command_text(words)))
    working = active is not None and any(s["tool"] == "use_app" and s["status"] in ("pending", "running") for s in active.get("steps", []))
    if working:
        # A goal in an app takes a correction along: the next look at the window already follows it.
        if found is None:
            short = len(text.split()) <= 12 and re.match(r"(?:use|pick|choose|select|take|the|in the|with the|put|call it|name it)\b", text.strip(), re.I)
            return True if short and agent.correct(active["id"], text)["ok"] else None
        kind, words, _clear = found
        other = command(words) and not agent.in_front_request(words)
        if not other:
            return True if agent.correct(active["id"], ("also: " if kind == "add" else "") + words)["ok"] else None
    if found is None:
        return None
    kind, words, clear = found
    steps = base.get("steps") or []
    step = next((s for s in steps if s.get("status") in ("running", "awaiting")), None) or next((s for s in steps if s.get("status") == "pending"), None) or (steps[-1] if steps else None)
    if kind == "add":
        # A task still running goes on; the new one waits for its turn (live_controller.claim).
        return words if command(words) or pc_control.action_candidate(words) else same_command(step, words) if _known(agent, words) else None
    new = words if command(words) else None
    if new is None:
        new = same_command(step, words) if clear or _known(agent, words) or step and step["tool"] in ("volume", "brightness") else None
    if new is None and clear and pc_control.action_candidate(words):
        new = words
    if new is None:
        return None
    if active is not None:
        cancel(App, backend, active["id"])
    return new


def _known(agent, words) -> bool:
    import pc_control
    name = re.sub(r"^the\s+", "", words.strip().casefold())
    return name in pc_control.KNOWN_SITES or agent._is_an_app(name)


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


# ---------------------------------------------------------------- a complete command starts before the pause has ended

# Harmless and the same when asked twice: nothing here is confirmed, closes, sends, sets a timer or picks a song.
EARLY_TOOLS = frozenset({"open_app", "open_website", "open_folder", "open_settings", "switch_window", "volume", "brightness",
                         "media", "show_desktop", "screenshot", "list_windows", "system_status", "get_time", "get_date"})
_ONE_WORD = frozenset({"pause", "skip", "mute", "unmute", "louder", "quieter", "brighter", "dimmer", "screenshot"})


def complete_command(text, app_index=None):
    """The one step of a sentence that is a whole, harmless command, else None. "Open Visual" is not one: more may follow."""
    import pc_control
    from voice_commands_hi import command_text
    spoken = str(text or "").strip()
    if "?" in spoken and not re.match(r"(?:can|could|would|will) you\b|what", spoken, re.I):
        return None
    spoken = command_text(spoken)
    if live_screen.page_key(live_screen.said(spoken)):
        return None  # "go back" is the page in a browser and the song elsewhere: the whole sentence decides
    steps = pc_control.quick_command(spoken)
    if not steps or len(steps) != 1 or steps[0]["tool"] not in EARLY_TOOLS:
        return None
    words = pc_control.clean_utterance(spoken).casefold().split()
    if len(words) == 1 and words[0] not in _ONE_WORD:
        return None  # "Play", "Open", "Back": the name is still coming
    if steps[0]["tool"] == "open_app" and not _whole_app_name(steps[0]["args"].get("name", ""), app_index):
        return None
    return steps


def _whole_app_name(name, app_index) -> bool:
    """An app (or known site) is called exactly this, and it is not the start of another name ("Visual Studio ... Code",
    "Google ... Maps"). A one-word app name counts as whole: people do not pause after "Steam" to add "Tools"."""
    import pc_control
    import assistant_actions as aa
    asked = aa._norm(name)
    full = aa._norm(aa.ALIASES.get(asked, asked))
    cached = list(getattr(app_index, "_apps", None) or [])  # never scans the disk here: this is the window's thread
    names = {aa._norm(app["name"]) for app in cached}
    sites = {re.sub(r"\s+", " ", site) for site in pc_control.KNOWN_SITES}
    known = full in names or any(f"{maker} {full}" in names for maker in ("microsoft", "google"))
    if known and (asked in aa.ALIASES or " " not in asked):
        return True
    if any(other.startswith(asked + " ") for other in (names | sites) - {full}):
        return False
    return known or asked in sites


def early_run(App, backend, spec, text) -> bool:
    """The early transcript is in and the user is still silent. Start the command now; the turn itself ends as always,
    and `take_early` joins the two. If more is said, the whole sentence replaces this one."""
    live = getattr(backend, "live_voice_session", None)
    turn, sid = spec["turn"], getattr(live, "session_id", "")
    if (live is None or not live.matches(sid, turn=turn) or live.state not in {"listening", "speech_detected"} or live.paused
            or getattr(live, "held", False) or live.pending_intent or live.task_question or getattr(live, "early", None)):
        return False
    from live_voice import session_command, strip_wake_phrase, voiced_after, wake_exit_command, wake_match
    with backend.voice_lock:
        pcm = bytes(backend.voice_audio)
    if not pcm or voiced_after(pcm, spec["rate"], spec["bytes"]):
        return False
    agent = backend.frontend_bridge._assistant_agent()
    word, task = steering_command(text), current_task(backend, sid)
    if word and task is not None and task.run.get("status") in RUNNING:
        # "Cancel", "stop", "pause": hold the task at once (that can be undone); the finished sentence decides.
        if word in ("cancel", "stop", "pause") and not task.paused and agent.pause(task.id)["ok"]:
            live.early = {"turn": turn, "held": task.id}
        return bool(live.early)
    watcher = App._media_watcher(backend, start=False)
    if watcher is not None and watcher.audible():
        heard, command = wake_match(text)
        if not heard and not getattr(live, "wake_followup_until", 0) > time.monotonic():
            return False  # a song or a video, not the user
        text = command if heard else text
    elif live.wake:
        text = strip_wake_phrase(text)
    if not text.strip() or session_command(text) or (live.wake and wake_exit_command(text)):
        return False
    host = backend.frontend_bridge._assistant_host()
    if agent.voice_waiting(sid) or host.pending_voice_card(sid):
        return False
    steps = complete_command(text, host.index)
    if not steps or not agent.auto_low() or any(agent.risk(step["tool"]) != "low" for step in steps):
        return False
    spoken_at = time.monotonic() - quiet_tail_s(pcm, spec["rate"])
    run = agent.start(text, "voice", planned=([dict(step) for step in steps], "", "rules"), voice_session=sid)
    run["lastWordAt"] = spoken_at
    live.early = {"turn": turn, "steps": steps, "run": run["id"]}
    record = backend.voice_profiles.get(turn)
    if record is not None:
        record["earlyStart"] = True
    return True


def take_early(backend, live, turn, steps):
    """The whole sentence is in. Returns (run id, steps): the early run when it did all that was asked, else "" and the
    steps still to do. `steps` None or empty: the sentence was no command, or the model still has to plan it."""
    early = getattr(live, "early", None)
    if not early or early["turn"] != turn or "run" not in early:
        return "", steps
    key = lambda some: [(s["tool"], s["args"]) for s in some or []]
    done, asked = key(early["steps"]), key(steps)
    run = agent_of(backend).runs.get(early["run"]) or {}
    if asked == done:
        live.early = None
        return early["run"], steps
    if not run.get("actedAt"):
        live.early = None
        agent_of(backend).cancel(early["run"])  # nothing has happened yet: only the whole sentence counts
        return "", steps
    live.early_done = (turn, done)
    if asked and asked[:len(done)] == done:
        live.early = None
        run["spoken"] = True  # "Open Chrome ... and go to YouTube": Chrome is open, the rest follows
        return "", steps[len(done):]
    # The rest of the sentence gets its own answer. A "Done." about the first part came after that answer and cut off
    # what the user said next (measured 2026-12-17); only a failure is still told.
    live.quiet_run = early["run"]
    return "", steps


def not_again(live, turn, steps):
    """Steps the model planned for a sentence whose first command already ran: that command is not done twice."""
    done_turn, done = getattr(live, "early_done", None) or ("", [])
    if done_turn != turn:
        return steps
    return [s for s in steps if (s.get("tool"), s.get("args")) not in done]


def settle(App, backend, live, turn, chat, sid) -> None:
    """Runs right after a finished sentence was handled: an early run that nothing has joined is told on its own."""
    early = getattr(live, "early", None)
    if not early or early["turn"] != turn:
        return
    live.early = None
    agent = agent_of(backend)
    if early.get("held"):
        agent.resume(early["held"])
        return
    run = agent.runs.get(early["run"]) or {}
    if not run.get("actedAt"):
        agent.cancel(early["run"])
    elif live.matches(sid):
        watch(App, backend, chat, sid, agent, early["run"])


# ---------------------------------------------------------------- sentences that are ready before they are needed

KEPT = ("Cancelled.", "Paused. Say continue, or cancel.", "Paused. Should I cancel it?", "Okay, carrying on.", "It was already done.",
        "Okay, cancelled.", "Done.", "Opened Google Chrome.", "Opened Spotify.", "Opened File Explorer.", "Opened Settings.", "Opened WhatsApp.",
        "Opened youtube.com.", "One moment.", "Volume set to about 50%.", "Volume set to about 30%.", "Volume up ~10%.", "Volume down ~10%.", "Mute toggled.")


def prepare(backend, bridge, live) -> None:
    """Once per call, when it first listens: the parts the first command would otherwise wait for."""
    if getattr(live, "prepared_for", "") == live.session_id:
        return
    live.prepared_for = live.session_id
    bridge._assistant_agent()
    keep = getattr(bridge.speech, "keep_phrases", None)
    if keep is not None:
        import pc_control
        recent = [f"Opened {name}." for name in list(pc_control.RECENT_APP_NAMES)[-8:]]
        QTimer.singleShot(2500, lambda: live.active and keep([*recent, *KEPT]))
