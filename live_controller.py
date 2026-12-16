"""Studio Live: which desktop task is running, and what the user may do with it while it runs.

Two channels that never depend on each other:
  speech - what Studio says and hears (live_voice.LiveVoiceSession)
  task   - what Studio does on the PC (assistant_agent.AssistantAgent runs)

This module owns the task side: one run acts on the PC at a time, a run can be paused, resumed and cancelled while it
works, and one "studioLive" event describes it to the page. It runs no model and no tool, and knows no Qt.
"""
from __future__ import annotations

import re
import threading
import time

ACTIVE = frozenset({"planning", "running", "awaiting"})
RUN_SECONDS = 180       # working time of one run; waiting for a yes or a pause does not count
TURN_WAIT_SECONDS = 60  # how long a run waits for the one before it

# Tools that only look: they never have to wait for another run and another run never waits for them.
READ_ONLY = frozenset({"look_at_screen", "system_status", "weather_forecast", "find_files", "read_clipboard",
                       "list_windows", "get_time", "get_date", "active_app", "read_screen_text"})

# ---------------------------------------------------------------- what a short sentence means while a task runs

_LEAD = r"(?:(?:ok|okay|alright|no|hey|please|just|now|hey studio|studio)\s+)*"
_TAIL = r"(?:\s+(?:please|now|for now|for a (?:moment|second|minute)|studio|thanks|thank you))*"
_IT = r"(?:it|that|this|everything|(?:the|this|that|my) (?:task|action|command|request|job))"
_STEERING = (
    ("quiet", r"stop (?:talking|speaking)|be quiet|quiet|silence|shut up|don'?t (?:talk|speak)|no need to (?:talk|speak)|"
              r"चुप|चुप रहो|चुप हो जाओ|बोलना बंद करो|गप्प बस|गप्प बसा|शांत रहा|chup|chup raho|chup ho jao"),
    ("cancel", rf"cancel(?: {_IT})?|abort(?: {_IT})?|stop (?:{_IT}|doing {_IT})|never ?mind(?: {_IT})?|forget (?:it|that|about it)|"
               r"don'?t do (?:it|that)|leave it|रद्द करो|रद्द कर दो|कैंसल करो|कैंसिल करो|रहने दो|रद्द करा|राहू दे|"
               r"cancel kar(?:o| do)|rehne do|rahne do"),
    ("pause", rf"pause(?: {_IT})?|wait(?: a (?:moment|second|minute|sec))?|hold on(?: a (?:moment|second|minute|sec))?|hang on|"
              r"one (?:moment|second|minute)|रुको|रुकिए|रुक जाओ|एक मिनट|थांबा|थांब|ruko|ruk jao|ek minute?"),
    ("resume", rf"resume(?: {_IT})?|continue(?: {_IT})?|go on|carry on|keep going|go ahead|proceed|"
               r"जारी रखो|आगे बढ़ो|चालू रखो|चालू ठेवा|पुढे जा|jaari rakho|aage badho"),
    ("stop", r"stop|बस|बस करो|बंद करो|बस करा|bas|bas karo"),
)
_STEERING_RE = tuple((name, re.compile(_LEAD + "(?:" + pattern + ")" + _TAIL, re.I)) for name, pattern in _STEERING)


def steering_command(text: str) -> str | None:
    """What a whole sentence asks of the running task: 'quiet', 'cancel', 'pause', 'resume', 'stop' or None.

    Only whole sentences count ("pause the music" and "cancel my 5 pm meeting" are requests, not steering), and the
    caller asks only while a task is running or paused."""
    value = re.sub(r"[\s,.!।]+", " ", str(text or "").replace("’", "'").casefold()).strip()
    if not value or len(value) > 60 or "?" in value:
        return None
    words = value.split()
    if len(words) > 1 and len(set(words)) == 1:  # "stop stop", "cancel, cancel"
        value = words[0]
    for name, pattern in _STEERING_RE:
        if pattern.fullmatch(value):
            return name
    return None


# ---------------------------------------------------------------- changing a request: "no, Firefox instead", "and also ..."

_SO = r"(?:(?:ok|okay|oh|hey|please|studio|hey studio)[\s,]+)*"
_SORRY = r"(?:no|nope|nah|wait|sorry|oops|actually|hold on|not that(?: one)?|नहीं|नही|नाही|nahi|nahin)"
_ADD = tuple(re.compile(p, re.I) for p in (
    _SO + r"(?:and then|and also|also|then|after that|afterwards|and|once (?:that|it)(?:'s| is) done|when (?:that|it|you)(?:'s| is|'re| are) done|और|फिर|उसके बाद|आणि|मग|त्यानंतर)[\s,]+(?P<x>.+)",
    _SO + r"(?P<x>.+?)[\s,]+(?:too|as well|also|after that|afterwards)"))
_INSTEAD = tuple(re.compile(p, re.I) for p in (
    rf"{_SO}(?:{_SORRY}[\s,]+)*(?P<x>.+?)[\s,]+instead(?: of .+)?",
    rf"{_SO}(?:{_SORRY}[\s,]+)*i (?:meant|mean|said|wanted)(?: to say)?[\s,]+(?P<x>.+)",
    rf"{_SO}(?:{_SORRY}[\s,]+)*not (?:the )?[^,;]+(?:[,;] ?(?:but )?|\s+but\s+)(?P<x>.+)",
    rf"{_SO}(?:{_SORRY}[\s,]+)*(?:change|switch|make) (?:it|that|this)(?: to)? (?P<x>.+)",
    rf"{_SO}(?:{_SORRY}[\s,]+)*(?:उसकी जगह|इसकी जगह|उसके बजाय|इसके बजाय|त्याऐवजी|त्याच्या ऐवजी|uski jagah|iski jagah|uske bajay)[\s,]+(?P<x>.+)"))
_SOFT = re.compile(rf"{_SO}(?:{_SORRY}[\s,]+)+(?P<x>.+)", re.I)


def change_command(text: str):
    """(kind, what, clear) of a sentence that changes a request, else None.

    kind "add": something to do after it. kind "replace": something else in its place; clear is True when the sentence
    can mean nothing else ("... instead", "I meant ..."), False for a bare "no, ..."."""
    value = re.sub(r"\s+", " ", str(text or "").replace("’", "'")).strip().rstrip(".!।").strip()
    if not value or len(value) > 200 or value.endswith("?"):
        return None
    for pattern in _INSTEAD:
        match = pattern.fullmatch(value)
        if match:
            return "replace", re.sub(r"^(?:change|switch|make) (?:it|that|this)(?: to)? ", "", match["x"].strip(" ,"), flags=re.I), True
    match = _SOFT.fullmatch(value)
    if match:
        more = next((m for m in (p.fullmatch(match["x"]) for p in _ADD[:1]) if m), None)
        return ("add", more["x"].strip(" ,"), True) if more else ("replace", match["x"].strip(" ,"), False)
    for pattern in _ADD:
        match = pattern.fullmatch(value)
        if match:
            return "add", match["x"].strip(" ,"), True
    return None


_SAME_AGAIN = {"open_app": "open {x}", "close_app": "close {x}", "switch_window": "switch to {x}", "open_website": "open {x}", "open_folder": "open the {x} folder",
               "open_settings": "open {x} settings", "play_music": "play {x}", "volume": "set volume to {x}", "brightness": "set brightness to {x}", "scroll": "scroll {x}",
               "timer": "set a timer for {x}", "weather_forecast": "weather in {x}", "find_files": "find {x}", "click_control": "click {x}", "type_text": "type {x}",
               "press_keys": "press {x}", "set_radio": "turn {x}"}
_NO_OBJECT = re.compile(r"(?:thanks|thank|it|that|this|don'?t|do|not|never|wait|stop|keep|leave|i|you|we|he|she|they|what|why|how|when|where|who|is|are|was|can|could|should|"
                        r"ok|okay|problem|need|way|idea|worries|go|let|just|really|because|but|if|so)\b", re.I)


def same_command(step: dict | None, other: str) -> str | None:
    """The sentence for doing `step` with another object: open_app + "Firefox" -> "open Firefox"."""
    template = _SAME_AGAIN.get((step or {}).get("tool"))
    words = re.sub(r"^(?:(?:the|to|for|with|in|on|at)\s+)+", "", str(other or "").strip(), flags=re.I)
    if not template or not words or len(words.split()) > 7 or _NO_OBJECT.match(words):
        return None
    if step["tool"] in ("volume", "brightness") and not re.search(r"\d|\b(?:ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|full|max|maximum|half)\b", words, re.I):
        return None
    if step["tool"] == "open_folder":
        words = re.sub(r"\s+folder$", "", words, flags=re.I)
    return template.replace("{x}", words)


# ---------------------------------------------------------------- the line the voice bar shows

_DOING = {
    "open_app": "Opening {name}", "close_app": "Closing {name}", "switch_window": "Switching to {name}",
    "open_website": "Opening {url}", "open_folder": "Opening {name}", "open_settings": "Opening {page} settings",
    "open_file": "Opening the file", "open_recent_downloads": "Opening your last download", "play_music": "Playing {query}",
    "media": "Controlling playback", "pause_named_media": "Pausing {title}", "volume": "Changing the volume",
    "brightness": "Changing the brightness", "screenshot": "Taking a screenshot", "look_at_screen": "Looking at your screen",
    "timer": "Setting a timer", "find_files": "Finding your files", "set_radio": "Changing {radio}", "power_mode": "Changing power mode",
    "email": "Writing the email", "weather_forecast": "Checking the weather", "system_status": "Checking this PC",
    "read_clipboard": "Reading the clipboard", "copy_to_clipboard": "Copying", "list_windows": "Checking open windows",
    "lock_pc": "Locking the PC", "sleep_pc": "Going to sleep", "shutdown_pc": "Shutting down", "restart_pc": "Restarting",
    "show_desktop": "Showing the desktop", "show_player": "Showing the video", "live_screen": "Changing Live Screen",
    "active_app": "Checking the app in front", "read_screen_text": "Reading the window", "click_control": "Pressing {name}",
    "click_confirmed": "Pressing {name}", "type_text": "Typing", "type_confirmed": "Typing", "press_keys": "Pressing {keys}",
    "press_confirmed": "Pressing {keys}", "scroll": "Scrolling", "use_app": "Looking at the app", "search_in_app": "Searching for {query}",
    "open_result": "Opening the result",
}


def doing_text(tool: str, args: dict | None = None) -> str:
    """'Opening Spotify' for a step; a plain fallback when the step has no name to show."""
    template = _DOING.get(tool)
    if template is None:
        return "Working"
    field = re.search(r"\{(\w+)\}", template)
    if not field:
        return template
    value = re.sub(r"\s+", " ", str((args or {}).get(field[1]) or "")).strip()
    if not value:
        return template.split("{")[0].strip() if template.startswith(("Opening", "Closing", "Playing", "Pausing", "Pressing")) else "Working"
    value = re.sub(r"^(?:https?://)?(?:www\.)?", "", value).rstrip("/") if field[1] == "url" else value
    if value == value.lower() and field[1] in ("name", "query", "title", "radio"):
        value = " ".join(word[:1].upper() + word[1:] for word in value.split(" "))
    return template.replace(field[0], value if len(value) <= 40 else value[:37].rstrip() + "…")


class TaskRun:
    """The steering side of one assistant run. The run record itself stays the one the assistant already keeps."""

    def __init__(self, run: dict, clock=time.monotonic):
        self.run, self.clock = run, clock
        self.cancel = threading.Event()
        self.resumed = threading.Event()
        self.resumed.set()
        self.acting = False           # holds the one turn to act on the PC
        self.waiting_turn = False
        self.deadline: float | None = None

    @property
    def id(self) -> str:
        return self.run["id"]

    @property
    def paused(self) -> bool:
        return not self.resumed.is_set()

    @property
    def active(self) -> bool:
        return self.run.get("status") in ACTIVE and not self.cancel.is_set()


class LiveController:
    """Keeps the active runs, lets one act at a time, and tells the page when what it shows has changed."""

    def __init__(self, emit=None, clock=time.monotonic):
        self.emit, self.clock = emit or (lambda event: None), clock
        self._cond = threading.Condition(threading.RLock())
        self._tasks: dict[str, TaskRun] = {}
        self._queue: list[TaskRun] = []
        self._actor: TaskRun | None = None
        self._shown: dict | None = None
        self._revision = 0

    # ---- registering
    def track(self, run: dict) -> TaskRun:
        with self._cond:
            task = self._tasks.get(run["id"])
            if task is None:
                task = self._tasks[run["id"]] = TaskRun(run, self.clock)
            return task

    def task(self, run_id: str) -> TaskRun | None:
        with self._cond:
            return self._tasks.get(run_id)

    def current(self, session: str | None = None) -> TaskRun | None:
        """The task a spoken "cancel" or the Cancel button means: the one acting, else the newest one still active."""
        with self._cond:
            active = [t for t in self._tasks.values() if t.active and (session is None or t.run.get("voiceSession") == session)]
            return next((t for t in active if t.acting), active[-1] if active else None)

    # ---- one run acts at a time
    def claim(self, task: TaskRun, wait: float = TURN_WAIT_SECONDS) -> bool:
        """Wait for the turn to act on the PC. False when the run was cancelled meanwhile; TimeoutError after `wait`."""
        with self._cond:
            if task.acting:
                return not task.cancel.is_set()
            self._queue.append(task)
            task.waiting_turn = True
            ends = self.clock() + wait
            try:
                while self._actor is not None or self._queue[0] is not task:
                    left = ends - self.clock()
                    if task.cancel.is_set():
                        return False
                    if left <= 0:
                        raise TimeoutError("The task before this one is still working. Cancel it first, then ask again.")
                    self._cond.wait(min(left, .5))
                if task.cancel.is_set():
                    return False
                self._actor, task.acting = task, True
                if task.deadline is None:
                    task.deadline = self.clock() + RUN_SECONDS
                return True
            finally:
                self._queue.remove(task)
                task.waiting_turn = False
                self._cond.notify_all()

    def release(self, task: TaskRun) -> None:
        with self._cond:
            if self._actor is task:
                self._actor = None
            task.acting = False
            self._cond.notify_all()

    def rest(self, task: TaskRun, wait) -> None:
        """Run wait() - a question to the user or a pause - without holding the turn and without using up working time."""
        self.release(task)
        started = self.clock()
        try:
            wait()
        finally:
            if task.deadline is not None:
                task.deadline += self.clock() - started

    def ready(self, task: TaskRun, acts: bool = True) -> bool:
        """Call before every step: waits while the task is paused, then for the turn to act. False = do not run it."""
        while task.paused and not task.cancel.is_set():
            self.rest(task, task.resumed.wait)
        if task.cancel.is_set():
            return False
        return self.claim(task) if acts else True

    # ---- steering
    def pause(self, run_id: str | None = None) -> bool:
        """Takes effect before the next step; a step that already started finishes."""
        with self._cond:
            task = self._pick(run_id)
            if task is None or task.paused or not task.active:
                return False
            task.resumed.clear()
        self._changed()
        return True

    def resume(self, run_id: str | None = None) -> bool:
        with self._cond:
            task = self._pick(run_id)
            if task is None or not task.paused or not task.active:
                return False
            task.resumed.set()
        self._changed()
        return True

    def cancel(self, run_id: str) -> bool:
        """Stop the run's threads. The assistant marks the record; after this returns no new action starts."""
        with self._cond:
            task = self._tasks.get(run_id)
            if task is None:
                return False
            task.cancel.set()
            task.resumed.set()  # let a paused run wake up and end
            self._cond.notify_all()
        return True

    def _pick(self, run_id):
        return self._tasks.get(run_id) if run_id else self.current()

    # ---- what the page shows
    def update(self, run: dict) -> None:
        """The assistant published a change of this run."""
        with self._cond:
            if run.get("status") not in ACTIVE:
                task = self._tasks.pop(run["id"], None)
                if task is not None:
                    self.release(task)
        self._changed()

    def view(self) -> dict | None:
        with self._cond:
            task = self.current()
            if task is None:
                return None
            run, steps = task.run, list(task.run.get("steps") or [])
            index = next((i for i, s in enumerate(steps) if s.get("status") in ("running", "awaiting")), None)
            if index is None:
                index = next((i for i, s in enumerate(steps) if s.get("status") == "pending"), None)
            step = steps[index] if index is not None else None
            return {"id": run["id"], "voice": bool(run.get("voiceSession")),
                    "state": "paused" if task.paused else run["status"],
                    "doing": doing_text(step["tool"], step.get("args")) if step else "Planning",
                    "step": index + 1 if step else 0, "steps": len(steps)}

    def _changed(self) -> None:
        with self._cond:
            view = self.view()
            if view == self._shown:
                return
            self._shown = view
            self._revision += 1
            event = {"type": "studioLive", "task": view, "revision": self._revision}
        self.emit(event)
