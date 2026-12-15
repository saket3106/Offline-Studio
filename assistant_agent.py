"""Assistant workspace runner ("Jarvis"): command → plan → steps → results.

Routes, fastest first:
  1. pc_control.quick_command — instant rules for common commands (volume, media, timers...)
  2. assistant_actions.detect — apps/games, music, power/gaming mode, email
  3. the loaded local model plans multi-step requests into allowlisted tool steps (JSON schema)
Each step runs under its risk tier: "low" runs immediately when auto-run is on; "confirm" waits
for the user's Allow. Emits {"type": "assistantRun", "run": {...}} events after every change.
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid

import assistant_actions as aa
import pc_control as pc
from live_controller import READ_ONLY, LiveController
from tool_registry import (AssistantActionAdapter, CapabilityDispatcher, CapabilityRegistry, ExecutionContext,
                           model_content)

ASSISTANT_TOOLS = {"power_mode": "confirm", "email": "confirm", "weather_forecast": "confirm"}


def localized_announcement(text: str, request: str) -> str:
    """'Playing Wiggle on YouTube.' in the language the request was spoken in."""
    from live_voice import spoken_language
    m = re.fullmatch(r"Playing (.+) on YouTube\.", text)
    language = spoken_language(request)
    if not m or language == "en":
        return text
    return (f"YouTube पर {m[1]} चला रहा हूँ।" if language == "hi" else f"YouTube वर {m[1]} लावतो आहे.")


class AssistantAgent:
    def __init__(self, host, control: pc.PCControl, emit, cfg_getter, engine_getter=None, planner=None):
        self.host, self.control, self.emit, self.cfg_getter = host, control, emit, cfg_getter
        self.engine_getter, self.planner = engine_getter, planner
        self.runs: dict[str, dict] = {}
        self.decisions: dict[tuple, threading.Event] = {}
        self._announce_gates: dict[str, threading.Event] = {}
        self._music_lock = threading.Lock()
        self.lock = threading.RLock()
        # Studio Live: one run acts on the PC at a time; pause, resume and cancel reach the run while it works.
        self.live = LiveController(emit)
        # Shared capability contract: every action runs through the same validated dispatcher as chat tools.
        self.capabilities = CapabilityRegistry.build(agent=False, specialists=False, assistant_control=control)
        adapter = AssistantActionAdapter(control, self._host_call)
        for spec in self.capabilities.specs("assistant"):
            self.capabilities.attach(spec.id, adapter)
        self.dispatcher = CapabilityDispatcher(self.capabilities)
        self.traces: list[dict] = []
        self._local = threading.local()
        if getattr(control, "name_repair", "unset") is None:
            control.name_repair = self.repair_name

    def repair_name(self, kind: str, heard: str, candidates: list[str]) -> str:
        """The local model's reading of a misheard name in a voice request; '' when unsure or unavailable.
        Owner voice test 2026-11-26: "AP Dhillon's Brown Munde" was transcribed "Ebit is learns Brown Moonday"."""
        engine = self.engine_getter() if self.engine_getter else None
        if engine is None or not self._engine_ready(engine):
            return ""
        if kind == "music":
            system = ("A music request was transcribed from speech, so an artist or song name may be misspelled or misheard "
                      "(it sounds similar but is written wrong). Known artists include: " + ", ".join(candidates[:60]) + ". "
                      "Return the request with the artist and song spelled as they really are, using what you know about real "
                      "artists and songs. Change only misheard names; keep every other word. If nothing is misheard, return it unchanged.")
            schema = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}
            key = "query"
        else:
            system = ("A spoken app name was transcribed from speech and may be misheard. Pick the one app from this list that it "
                      "sounds like: " + "; ".join(candidates[:40]) + ". Answer with the exact name from the list, or an empty "
                      "string if none of them sounds like it.")
            schema = {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}
            key = "name"
        try:
            result = engine.chat_completion([{"role": "system", "content": system}, {"role": "user", "content": heard}],
                                            max_tokens=400, temperature=0, allowed_tools=[], reasoning_effort="low",
                                            response_schema=schema, **aa.loaded_model_kw(engine))
            try:
                from model_runtime import engine_visible_text
                raw = engine_visible_text(engine, result)
            except Exception:
                raw = result if isinstance(result, str) else str(result)
            match = re.search(r"\{.*\}", re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S), re.S)
            return str(json.loads(match.group(0)).get(key) or "").strip() if match else ""
        except Exception:
            return ""

    @staticmethod
    def _engine_ready(engine) -> bool:
        """True only when a chat model is already loaded; repairing a name must never trigger a model load.

        `engine` is normally the engine manager (has .runtime); a bare object without one is treated as ready."""
        try:
            if not hasattr(engine, "runtime"):
                ready = getattr(engine, "ready", True)
                return bool(ready() if callable(ready) else ready)
            runtime = engine.runtime
            if runtime is not None and getattr(runtime, "ready", False) is True:
                return True
            lm = getattr(engine, "lm_runtime", None)  # LM Studio backend: ask it, never load it
            return bool(lm is not None and callable(getattr(lm, "model_is_loaded", None)) and lm.model_is_loaded())
        except Exception:
            return False

    # ------------------------------------------------------------------ helpers
    def risk(self, tool: str) -> str:
        if tool in ASSISTANT_TOOLS:
            return ASSISTANT_TOOLS[tool]
        t = self.control.tools.get(tool)
        return t.risk if t else "confirm"

    def auto_low(self) -> bool:
        try:
            return bool((self.cfg_getter() or {}).get("assistant_auto_low_risk", True))
        except Exception:
            return True

    # Free text the user typed or copied (clipboard text, email requests) is never written to the audit log.
    _PRIVATE_ARGS = {"text", "request", "body", "message", "content"}

    def _audit(self, tool, args, risk, status, message="", ms=None, source=""):
        """One JSON line per assistant PC action (run, skipped or failed) in assistant_audit.jsonl, for later review.

        Engineering brief 2026-11-14 §3: every tool call is logged with time, parameters and outcome."""
        path = getattr(self.host, "data_dir", None)
        if path is None:
            return
        safe = {k: (f"<{len(str(v))} chars>" if k in self._PRIVATE_ARGS else str(v)[:200]) for k, v in dict(args or {}).items()}
        if tool in ("switch_window",) and "name" in safe:
            safe["name"] = "<window title masked>"
        if "clipboard" in tool or set(safe) & self._PRIVATE_ARGS or "window" in tool:
            message = f"<{len(str(message or ''))} chars (masked)>"
        row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "tool": tool, "args": safe, "risk": risk,
               "status": status, "message": str(message or "")[:200], "ms": ms, "source": source}
        try:
            from pathlib import Path
            with self.lock, open(Path(path) / "assistant_audit.jsonl", "a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError:
            pass  # auditing never blocks the action

    def _publish(self, run):
        with self.lock:
            run["revision"] = run.get("revision", 0) + 1
            snapshot = json.loads(json.dumps(run))
        self.emit({"type": "assistantRun", "run": snapshot})
        self.live.update(run)

    def catalog(self) -> list[dict]:
        tools = [{"name": t.name, "risk": t.risk, "summary": t.summary, "params": t.params} for t in self.control.tools.values()]
        tools += [{"name": "power_mode", "risk": "confirm", "summary": "Switch power plan", "params": {"mode": "gaming | normal | saver"}},
                  {"name": "email", "risk": "confirm", "summary": "Write an email (opens a draft to review)", "params": {"request": "what to write and to whom"}}]
        return tools

    # ------------------------------------------------------------------ planning
    def plan(self, text: str, *, history=()) -> tuple[list[dict], str, str]:
        """Returns (steps, reply, route)."""
        cleaned = pc.clean_utterance(text)
        if re.fullmatch(r"(?:open|launch|start)\s+.+?\s+and\s+play", cleaned, re.I):
            return [], "What would you like to play?", "clarification"
        if re.fullmatch(r"(?:hey|hello|hi)(?:[,]? (?:assistant|jarvis|offline studio))?", cleaned, re.I):
            return [], "Hi. What can I help you with?", "conversation"
        if re.fullmatch(r"(?:what (?:can|could) you (?:do|help me with)|(?:tell|show) me what (?:tasks|things) you can (?:do|perform))", cleaned, re.I):
            return [], ("I can open apps and files, find windows, adjust audio, set reminders, "
                        "and answer questions. Tell me what you’d like to do."), "conversation"
        weather = re.fullmatch(r"(?:(?:what(?:'s| is) (?:the )?|tell me (?:the )?)?(?:(?:current|local) )?"
                               r"weather(?: (?:like|currently|now|today))?(?: (?:in|for|at) ([\w .,'’-]{1,80}))?)",
                               cleaned, re.I)
        if weather:
            if self.cfg_getter().get("intelligence_mode", "offline") == "offline":
                return [], "Current weather needs an online forecast. Offline mode is on.", "conversation"
            place = re.sub(r"\s+(?:right now|currently|today|now)$", "", weather[1] or "", flags=re.I)
            if not place:
                return [], "Which city would you like the weather for?", "clarification"
            return [{"tool": "weather_forecast", "args": {"place": place}}], "", "rules"
        # Direct quick command (e.g. "open youtube and play X", "pause that song"):
        direct = pc.quick_command(text)
        if direct:
            return direct, "", "rules"
        # Compound commands ("open spotify and set volume to 30, then lock my pc"): when every
        # part is understood by the rules, run them all; otherwise let the model plan the whole.
        parts = [p for p in re.split(r"\s*(?:,\s*(?:and\s+|then\s+)?|\band\s+then\b|\bthen\b|\band\b|;)\s*", text.strip()) if p]
        if len(parts) > 1:
            combined = []
            for part in parts:
                sub = self._rule_steps(part)
                if not sub:
                    combined = None; break
                combined += sub
            if combined:
                return combined[:6], "", "rules"
            # The split may have broken ONE request ("email a@x.com and b@y.com, then ..."): retry the whole string, but
            # only trust an email match. A launch match would swallow the rest ("open notepad and write my list").
            whole = self._rule_steps(text)
            if whole and all(s["tool"] == "email" for s in whole):
                return whole, "", "rules"
            return self._planned(text, history)
        steps = self._rule_steps(text)
        if steps:
            return steps, "", "rules"
        return self._planned(text, history)

    # Owner video 2026-11-29: "Speak out loud just now what I asked you" was planned as read_clipboard.
    _CLIPBOARD_WORDS = re.compile(r"clip\s*board|copied|\bcopy\b|\bpaste", re.I)
    REPEAT_REQUEST = re.compile(
        r"(?:(?:please|can you|could you|now)\s+)*(?:(?:say|speak|read|repeat|tell me)\s+(?:that|it|this|your (?:answer|reply)|what you (?:said|just said)|the answer)\s*(?:again|out\s*loud|aloud)?"
        r"|(?:speak|say|read)\s+(?:it\s+|that\s+)?(?:out\s*loud|aloud)\b.*|repeat(?: that| it)?(?: please)?|(?:say|speak) (?:that|it) again|"
        r"i (?:didn'?t|did not|couldn'?t|could not) hear (?:you|that|it|the answer))[.!?]*", re.I)

    def _planned(self, text, history=()):
        planned = self.planner(text) if self.planner else self._model_plan(text, history)
        steps = [s for s in (planned.get("steps") or []) if isinstance(s, dict) and (s.get("tool") in self.control.tools or s.get("tool") in ASSISTANT_TOOLS)][:6]
        reply = str(planned.get("reply") or "").strip()[:400]
        if not self._CLIPBOARD_WORDS.search(text):
            kept = [s for s in steps if "clipboard" not in str(s.get("tool"))]
            if len(kept) != len(steps):
                steps = kept
                if "clipboard" in reply.casefold():
                    reply = ""
        return steps, reply, "model"

    def last_reply(self, source: str) -> str:
        """The newest spoken reply on this surface, for "say that again" (any voice call, so a wake word in between keeps it)."""
        with self.lock:
            run = next((r for r in reversed(self.runs.values()) if r.get("source") == source and r.get("status") == "done"
                        and r.get("reply") and time.time() - r.get("startedAt", 0) < 900), None)
            return str(run["reply"]) if run else ""

    def _rule_steps(self, text: str) -> list[dict] | None:
        steps = pc.quick_command(text)
        if steps:
            return steps
        intent = aa.detect(text)
        if not intent:
            return None
        if intent["kind"] == "launch":
            # Only claim a launch when the app is actually installed; otherwise the model decides
            # (it may be conversation, e.g. "play me something on the radio about timers").
            if not intent.get("music") and not self.host.index.resolve(intent["query"], limit=1):
                return None
            steps = [{"tool": "power_mode", "args": {"mode": "gaming"}}] if intent.get("gaming") else []
            steps.append({"tool": "open_app", "args": {"name": "music" if intent.get("music") else intent["query"]}})
            return steps
        if intent["kind"] == "power":
            return [{"tool": "power_mode", "args": {"mode": intent["mode"]}}]
        if intent["kind"] == "email":
            return [{"tool": "email", "args": {"request": text}}]
        return None

    def _model_plan(self, text: str, history=()) -> dict:
        engine = self.engine_getter() if self.engine_getter else None
        if engine is None:
            return {"steps": [], "reply": "The local model isn't available right now."}
        lines = [f"- {t['name']}({', '.join(f'{k}: {v}' for k, v in t['params'].items())}) — {t['summary']}" for t in self.catalog()]
        system = ("You are the action planner of a local Windows desktop assistant. Turn the user's request into at most 6 tool steps "
                  "using ONLY these tools:\n" + "\n".join(lines) +
                  "\nArgument values are strings. Whenever a tool can answer or do it, use the tool (e.g. battery or charging questions → system_status). "
                  "A request that names a singer, band, artist, song, album or film song ('Karan Aujla', 'Arijit Singh latest', "
                  "'Wiggle by Jason Derulo') is a music request: use play_music with that name as the query. Singers, actors and "
                  "other public figures are fine to talk about; never refuse to name or discuss them. "
                  "If the request needs no PC action at all (general knowledge or chat), return no steps and answer in 'reply'. "
                  "'reply' is one or two short sentences for the user, spoken aloud, in the language of the request (Hindi or "
                  "Marathi written in Devanagari, otherwise English); never claim a step already succeeded. Reply with JSON only.")
        names = [t["name"] for t in self.catalog()]
        schema = {"type": "object", "properties": {
            "steps": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
                "tool": {"type": "string", "enum": names}, "args": {"type": "object", "additionalProperties": {"type": "string"}}},
                "required": ["tool", "args"]}},
            "reply": {"type": "string"}}, "required": ["steps", "reply"]}
        system += (" Prior turns are context only. Carry forward references when clear, but never repeat a prior action "
                   "unless the newest request explicitly asks for it. If a critical app, target or song is unclear, "
                   "ask one brief question in reply and leave steps empty.")
        result = engine.chat_completion([{"role": "system", "content": system}, *history, {"role": "user", "content": text}],
                                        max_tokens=300, temperature=0, allowed_tools=[], response_schema=schema,
                                        **aa.assistant_model_kw(engine))
        try:
            from model_runtime import engine_visible_text
            raw = engine_visible_text(engine, result)
        except Exception:
            raw = result if isinstance(result, str) else str(result)
        match = re.search(r"\{.*\}", re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S), re.S)
        try:
            return json.loads(match.group(0)) if match else {"steps": [], "reply": (raw or "").strip()[:400]}
        except ValueError:
            return {"steps": [], "reply": ""}

    # ------------------------------------------------------------------ running
    def start(self, text: str, source: str = "assistant", planned=None, *, voice_session="") -> dict:
        """planned: optional (steps, reply, route) already computed by the caller."""
        run = {"id": uuid.uuid4().hex, "request": text.strip(), "source": source, "status": "planning", "steps": [], "reply": "",
               "route": "", "startedAt": time.time(), "error": ""}
        if voice_session:
            run["voiceSession"] = voice_session
        with self.lock:
            self.runs[run["id"]] = run
            self._prune_runs_locked()
        task = self.live.track(run)
        self._publish(run)
        threading.Thread(target=self._run, args=(run, planned, task), name="assistant-run", daemon=True).start()
        return run

    MAX_FINISHED_RUNS = 200

    def _prune_runs_locked(self):
        """Keep the newest MAX_FINISHED_RUNS finished runs; active runs are never dropped. Caller holds self.lock."""
        finished = [rid for rid, r in self.runs.items() if r.get("status") in {"done", "error", "cancelled"}]
        for rid in finished[:max(0, len(finished) - self.MAX_FINISHED_RUNS)]:
            del self.runs[rid]

    def plan_in_background(self, text: str, on_done):
        """Plan without creating a run; on_done(steps, reply, route) is called from a worker thread."""
        def work():
            try:
                result = self.plan(text)
            except Exception:
                result = ([], "", "error")
            on_done(*result)
        threading.Thread(target=work, name="assistant-plan", daemon=True).start()

    def _run(self, run, planned=None, task=None):
        task = task or self.live.track(run)
        try:
            t0 = time.perf_counter()
            again = self.last_reply(run["source"]) if planned is None and self.REPEAT_REQUEST.fullmatch(run["request"].strip()) else ""
            if again:
                steps, reply, route = [], again, "repeat"
            elif planned is None:
                if run.get("voiceSession") or run["source"] == "assistant":
                    steps, reply, route = self.plan(run["request"], history=self.conversation_context(run))
                else:
                    steps, reply, route = self.plan(run["request"])
            else:
                steps, reply, route = planned
            with self.lock:
                if run["status"] == "cancelled":
                    return
                run["status"] = "running"
            new_steps = [{"tool": s["tool"], "args": dict(s.get("args") or {}), "risk": self.risk(s["tool"]), "status": "pending", "message": "", "request": s.get("request") or run["request"]} for s in steps]
            with self.lock:
                if run["status"] == "cancelled":
                    return
                run.update(route=route, planMs=round((time.perf_counter() - t0) * 1000), reply=reply, steps=new_steps)
            if not new_steps:
                with self.lock:
                    if run["status"] == "cancelled":
                        return
                    run["reply"] = run["reply"] or "I didn't find a PC action in that. Try “open Spotify”, “volume 30” or “find my resume”."
                    run["status"] = "done"
                self._publish(run)
                return
            self._publish(run)
            context = self._context(run["steps"], run.get("source", "assistant"), task)
            voice = run.get("source") in {"voice", "assistant-voice"} and bool(run.get("voiceSession"))
            for index, step in enumerate(new_steps):
                self._local.announce = (lambda text, r=run, s=step: self._announce(r, s, text)) if voice else None
                with self.lock:
                    cancelled = run["status"] == "cancelled"
                if cancelled:
                    break
                if any(s["status"] == "error" for s in new_steps[:index]):
                    # What comes after a failed step may depend on it ("open Notepad and type..."): stop and say so.
                    with self.lock:
                        step.update(status="skipped", message="Not started.", notStarted=True)
                    continue
                if not self.live.ready(task, acts=False):  # paused: wait here
                    break
                if step["risk"] != "low" or not self.auto_low():
                    event = threading.Event()
                    key = (run["id"], index)
                    with self.lock:
                        if run["status"] == "cancelled":
                            break
                        self.decisions[key] = event
                        step.update(status="awaiting", expiresAt=time.time() + 300)
                        run["status"] = "awaiting"
                    try:
                        self._publish(run)
                        with self.lock:
                            wait_for = max(0, step["expiresAt"] - time.time())
                        self.live.rest(task, lambda: event.wait(timeout=wait_for))
                    finally:
                        with self.lock:
                            self.decisions.pop(key, None)
                            if run["status"] != "cancelled":
                                run["status"] = "running"
                    with self.lock:
                        allowed = step.get("decision") == "allow"
                        if not allowed:
                            expired = not event.is_set()
                            step.update(status="skipped", message="Confirmation expired." if expired else "Skipped.")
                    if not allowed:
                        self._audit(step["tool"], step["args"], step["risk"], "skipped", step["message"], source=run.get("source", ""))
                        self._publish(run)
                        continue
                try:
                    if not self.live.ready(task, acts=step["tool"] not in READ_ONLY):
                        break
                except TimeoutError as busy:
                    with self.lock:
                        step.update(status="error", message=str(busy))
                    self._publish(run)
                    continue
                context.deadline = task.deadline
                with self.lock:
                    if run["status"] == "cancelled":
                        break
                    step["status"] = "running"
                self._publish(run)
                started = time.perf_counter()
                run.setdefault("actionMs", round((started - t0) * 1000, 1))
                run.setdefault("actedAt", time.monotonic())
                try:
                    result = self._dispatch(step, context, approved=step.get("decision") == "allow")
                    with self.lock:
                        step.update(status="done", message=result.get("message", "Done."), ms=round((time.perf_counter() - started) * 1000))
                        if "confirmed" in result: step["confirmed"] = bool(result["confirmed"])
                        if result.get("files"): step["files"] = result["files"]
                        if result.get("card"): step["card"] = result["card"]
                except Exception as exc:
                    with self.lock:
                        if task.cancel.is_set(): step.update(status="skipped", message="Cancelled while it was running.")
                        else: step.update(status="error", message=str(exc)[:300])
                self._audit(step["tool"], step["args"], step["risk"], step["status"], step["message"], step.get("ms"), run.get("source", ""))
                self._publish(run)
            with self.lock:
                if run["status"] != "cancelled":
                    failed = [s["message"] for s in run["steps"] if s["status"] == "error"]
                    choices = self._clarifying_choices(run["steps"])
                    if choices:
                        # Ambiguous name: ask instead of failing; the chips resend a precise command.
                        question = next(s["message"] for s in run["steps"] if s["status"] == "error")
                        run.update(status="done", reply=question.split(":")[0].strip() + "?", choices=choices)
                    elif failed:
                        before = [s["message"] for s in run["steps"] if s["status"] == "done" and s["message"]]
                        rest = any(s.get("notStarted") for s in run["steps"])
                        run.update(status="error", error=failed[0], reply=" ".join(
                            before[-2:] + [f"That didn't work: {failed[0]}"] + (["I didn't do the rest."] if rest else [])))
                    else:
                        done = [s["message"] for s in run["steps"] if s["status"] == "done" and s["message"]]
                        skipped = [s["message"] for s in run["steps"] if s["status"] == "skipped"]
                        run.update(status="done", reply=" ".join(done[-2:] + skipped[-1:]) or run["reply"] or "No action ran.")
        except Exception as exc:
            with self.lock:
                if run["status"] != "cancelled":
                    run.update(status="error", error=str(exc)[:300], reply="Sorry, that didn't work.")
        finally:
            self.live.release(task)
        with self.lock:
            run["totalMs"] = round((time.time() - run["startedAt"]) * 1000)
            self._prune_runs_locked()
        self._publish(run)

    _CHOICE_VERBS = {"open_app": "Open", "close_app": "Close", "switch_window": "Switch to"}

    @classmethod
    def _clarifying_choices(cls, steps) -> list[str]:
        """'Which app did you mean: A or B? …' from a resolver becomes tappable follow-up commands."""
        for step in steps:
            verb = cls._CHOICE_VERBS.get(step.get("tool"))
            match = re.match(r"Which (?:app|window|one) did you mean: (.+?)\?", step.get("message") or "") if step.get("status") == "error" else None
            if verb and match:
                names = [n.strip() for n in re.split(r",\s*(?:or\s+)?|\s+or\s+", match.group(1)) if n.strip()]
                if len(names) >= 2:
                    return [f"{verb} {name}" for name in names[:4]]
        return []

    def _context(self, steps, source, task=None):
        """Per-run execution context: the catalog is the planned steps; the user's own command authorizes them."""
        names = {s["tool"] for s in steps}
        ids = frozenset(spec.id for spec in self.capabilities.specs("assistant") if spec.name in names)
        return ExecutionContext("assistant", ids, turn_id=source, user_requested=ids, trace=self.traces,
                                cancel=task.cancel if task else None, deadline=task.deadline if task else None)

    def _dispatch(self, step, context, approved=False) -> dict:
        spec = self.capabilities.find("assistant", step["tool"])
        if approved and spec is not None:
            context.approve(spec.id, self.dispatcher_arguments(spec, step["args"]))
        self._local.request = step.get("request")
        if step["tool"] == "play_music" and hasattr(self.control, "announce"):
            # The tool runs on its own worker thread: the run's announcer is handed over for this one call
            # (play_music calls are serialized; they share the one player window anyway).
            with self._music_lock:
                self.control.announce = getattr(self._local, "announce", None)
                try:
                    result = self.dispatcher.execute(step["tool"], step["args"], context)
                finally:
                    self.control.announce = None
        else:
            result = self.dispatcher.execute(step["tool"], step["args"], context)
        del self.traces[:-200]
        if result["status"] not in ("success", "partial"):
            raise RuntimeError(model_content(result).removeprefix("Error: ").removeprefix("Error executing tool '%s': " % step["tool"]))
        data = dict(result["structured_data"])
        data.setdefault("message", result["content"] or "Done.")
        data["executionId"] = result["execution_id"]
        return data

    def dispatcher_arguments(self, spec, args):
        normalized, _ = self.capabilities.adapter(spec.id).validate(spec, dict(args or {}))
        return normalized if normalized is not None else dict(args or {})

    def _host_call(self, tool, args):
        return self._execute({"tool": tool, "args": args, "request": getattr(self._local, "request", None)})

    def _execute(self, step) -> dict:
        tool, args = step["tool"], step["args"]
        if tool == "weather_forecast":
            place = str(args.get("place", "")).strip()
            if not re.fullmatch(r"[\w .,'’-]{1,80}", place):
                raise ValueError("Give me a city name for the forecast.")
            if self.cfg_getter().get("intelligence_mode", "offline") == "offline":
                raise RuntimeError("Offline mode is on. No forecast was requested.")
            from research_network import NetworkGrant, SafeWebClient, SearchProviders
            client = SafeWebClient(NetworkGrant.issue(uuid.uuid4().hex, place),
                                   timeout=4, max_requests=6, deadline=time.monotonic() + 8)
            forecast = SearchProviders(client, {}).current_weather(place)
            lines = str(forecast.get("text") or "").splitlines()
            if len(lines) < 2:
                raise RuntimeError("The weather service returned an incomplete forecast.")
            headline, current = lines[0], lines[1]
            if not re.search(r"-?\d+(?:\.\d+)? °C", current):
                raise RuntimeError("The weather service did not report a temperature.")
            city = headline.removeprefix("Weather for ").split(" - forecast updated ", 1)[0]
            if aa._norm(city.split(",", 1)[0]) != aa._norm(place.split(",", 1)[0]):
                raise RuntimeError(f"I found {city}. Could you check the spelling of the city?")
            return {"message": f"{city}: {current.removeprefix('Now: ')}. Source: MET Norway."}
        if tool == "power_mode":
            preview = self.host.power.preview(str(args.get("mode", "gaming")))
            result = self.host.power.apply(preview)
            return {"message": f"{result['plan']} power plan on" + (" · Game Mode on." if result.get("gameMode") else ".")}
        if tool == "open_app" and str(args.get("name", "")).lower() == "music":
            match = next((m for q in aa.MUSIC_APPS for m in [self.host.index.resolve(q, limit=1)] if m and m[0]["score"] >= 1.0), [])
            if not match:
                raise RuntimeError("No music app found on this PC.")
            self.host.launcher(match[0]); return {"message": f"Opening {match[0]['name']}."}
        if tool == "email":
            card = self.host.plan(str(args.get("request") or step.get("request") or ""), "assistant")
            if not card or card.get("kind") != "email":
                card = self.host.plan("write an email " + str(args.get("request", "")), "assistant")
            if not card:
                raise RuntimeError("I couldn't start that email.")
            self.emit({"type": "assistantAction", "card": card})
            return {"message": "Draft opened for review — check it and press Send.", "card": card["id"]}
        return self.control.run(tool, args)

    def conversation_context(self, current):
        """Use only bounded prior dialogue from the same surface and voice call. What was done on the PC counts too
        ("open Spotify" ... "now close it"); what was read from the screen or the clipboard does not."""
        with self.lock:
            recent = [r for r in reversed(self.runs.values()) if r is not current
                      and r["startedAt"] <= current["startedAt"] and r["source"] == current["source"]
                      and r.get("voiceSession") == current.get("voiceSession") and r["status"] in {"done", "error"}
                      and r["reply"] and not any(s["tool"] in self._PRIVATE_TOOLS for s in r["steps"])][:4]
            return [message for r in reversed(recent) for message in
                    ({"role": "user", "content": r["request"][:240]}, {"role": "assistant", "content": r["reply"][:280]})]

    _PRIVATE_TOOLS = frozenset({"look_at_screen", "read_clipboard", "copy_to_clipboard", "list_windows", "switch_window",
                                "find_files", "open_file", "email"})

    def contextual_media(self, text, source, session=""):
        match = re.fullmatch(r"pause (?:the )?(.+?) (?:song|track|video)[.!]?", text.strip(), re.I)
        if not match:
            return None
        with self.lock:
            latest = next((step for run in reversed(self.runs.values()) if run["source"] == source
                           and run.get("voiceSession", "") == session and run["status"] == "done"
                           for step in reversed(run["steps"])
                           if step["tool"] == "play_music" and step["status"] == "done"), None)
        if latest is not None:
            title = aa._norm(latest["args"].get("query", ""))
            wanted = aa._norm(match[1])
            if title in {wanted, wanted + " song", wanted + " track", wanted + " video"}:
                return [{"tool": "pause_named_media", "args": {"title": match[1]}}]
        return None

    def contextual_radio(self, text, source, session=""):
        match = re.fullmatch(r"(?:no[, ]+)?(?:please )?(?:you )?(?:turn|switch) it (on|off)(?: for me)?[.!]?",
                             text.strip(), re.I)
        if not match:
            return None
        with self.lock:
            latest = next((run for run in reversed(self.runs.values())
                           if run["source"] == source and run.get("voiceSession", "") == session), None)
            if not latest or time.time() - latest["startedAt"] > 60 or latest["status"] not in {"done", "error"}:
                return None
            steps = latest["steps"]
            if len(steps) == 1 and steps[0]["tool"] == "set_radio" and steps[0]["status"] in {"done", "error"}:
                return [{"tool": "set_radio", "args": {"radio": steps[0]["args"]["radio"], "state": match[1].lower()}}]
        return None

    def _announce(self, run, step, text):
        """A voice run says what it is about to do before doing it ("Playing Wiggle by Jason Derulo on YouTube.").
        The voice surface speaks step["announce"] and calls announced(run_id) when it finished playing."""
        gate = threading.Event()
        text = localized_announcement(str(text), run.get("request", ""))
        with self.lock:
            if run["status"] == "cancelled":
                return
            step["announce"] = text
            self._announce_gates[run["id"]] = gate
        self._publish(run)
        gate.wait(timeout=min(9.0, 2.5 + 0.08 * len(str(text))))
        with self.lock:
            self._announce_gates.pop(run["id"], None)

    def announced(self, run_id):
        with self.lock:
            gate = self._announce_gates.get(run_id)
        if gate is not None:
            gate.set()

    def voice_waiting(self, session=None):
        """(run_id, step_index) for a confirmation in this voice session."""
        with self.lock:
            for run in reversed(list(self.runs.values())):
                if run.get("source") in {"voice", "assistant-voice"} and run.get("status") == "awaiting":
                    for i, step in enumerate(run["steps"]):
                        if (step["status"] == "awaiting" and (run["id"], i) in self.decisions
                                and not self.decisions[(run["id"], i)].is_set()
                                and time.time() < step["expiresAt"]
                                and (session is None or run.get("voiceSession") == session)):
                            return run["id"], i
        return None

    def decide(self, run_id: str, index: int, allow: bool) -> dict:
        with self.lock:
            run = self.runs.get(run_id)
            event = self.decisions.get((run_id, int(index)))
            if (not run or event is None or event.is_set() or run["status"] != "awaiting"
                    or time.time() >= run["steps"][int(index)]["expiresAt"]):
                return {"ok": False, "error": "That step is no longer waiting."}
            run["steps"][int(index)]["decision"] = "allow" if allow else "skip"
            event.set()
        return {"ok": True}

    def pause(self, run_id: str | None = None) -> dict:
        """Wait before the next step. The step that is running finishes."""
        return self._steer(run_id, self.live.pause, True, "There is no running task to pause.")

    def resume(self, run_id: str | None = None) -> dict:
        return self._steer(run_id, self.live.resume, False, "No task is paused.")

    def _steer(self, run_id, action, paused, missing):
        task = self.live.task(run_id) if run_id else self.live.current()
        if task is None or not action(task.id):
            return {"ok": False, "error": missing}
        with self.lock:
            task.run["paused"] = paused
        self._publish(task.run)
        return {"ok": True, "id": task.id}

    def cancel(self, run_id: str) -> dict:
        with self.lock:
            run = self.runs.get(run_id)
            if not run or run["status"] not in {"planning", "running", "awaiting"}:
                return {"ok": False, "error": "That task is no longer active."}
            # First: from here on no new action starts, and a tool that is still working is refused its effect
            # (PCControl._go). Its thread may take a moment to end; nobody waits for it.
            self.live.cancel(run_id)
            run.update(status="cancelled", paused=False, reply="Stopped. Actions already started may finish.")
            gate = self._announce_gates.get(run_id)
            if gate is not None:
                gate.set()
            for (rid, idx), event in list(self.decisions.items()):
                if rid == run_id:
                    run["steps"][idx]["decision"] = "skip"; event.set()
        self._publish(run)
        return {"ok": True}

    def cancel_voice_session(self, session, keep_running=False):
        """The call ended: nobody can answer its questions any more. With keep_running a task at work finishes."""
        ends = {"planning", "awaiting"} if keep_running else {"planning", "running", "awaiting"}
        with self.lock:
            runs = [run["id"] for run in self.runs.values()
                    if run.get("voiceSession") == session and (run["status"] in ends or run["status"] in {"running"} and run.get("paused"))]
        for run_id in runs:
            self.cancel(run_id)

    def quick(self, tool: str, args: dict | None = None) -> dict:
        """One-tap buttons on the Assistant page (low-risk tools only)."""
        if self.risk(tool) != "low":
            return {"ok": False, "error": "That action needs confirmation; ask for it in the command box."}
        try:
            step = {"tool": tool, "args": dict(args or {})}
            result = self._dispatch(step, self._context([step], "button"))
            self._audit(tool, args, "low", "done", result.get("message", ""), source="button")
            result.setdefault("ok", True)
            return result
        except Exception as exc:
            self._audit(tool, args, "low", "error", str(exc), source="button")
            return {"ok": False, "error": str(exc)[:300]}
