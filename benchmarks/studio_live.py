"""How fast and how right Studio Live's spoken PC commands are, on the real voice path.

Spoken sentences are made with the bundled voice, then fed to the real bridge in real time as the page sends them
(100 ms pieces, the same end-of-turn rule), heard by the real Whisper server and handled by the real assistant. The
last step is a stand-in: no app is opened, no key is sent, nothing is played and no chat model is loaded.

    python benchmarks/studio_live.py run NAME [--source OTHER_SOURCE_FOLDER] [--only commands|talk|joined|cancel]
    python benchmarks/studio_live.py compare BEFORE AFTER

`command_ms` is from the last spoken sound to the moment the action starts; `cancel_ms` from asking to cancel to the
run being cancelled with nothing more allowed to start. Results land in benchmarks/results/studio-live-NAME.json.
"""
import argparse, base64, json, os, statistics, subprocess, sys, tempfile, threading, time, wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
RATE = 16000

# (spoken sentence, tool, words that must be in the arguments)
COMMANDS = [
    ("Open Spotify.", "open_app", "spotify"), ("Open Chrome.", "open_app", "chrome"), ("Launch Notepad.", "open_app", "notepad"),
    ("Open the calculator.", "open_app", "calculator"), ("Start Steam.", "open_app", "steam"), ("Open File Explorer.", "open_app", "explorer"),
    ("Open settings.", "open_settings", "settings"), ("Open Visual Studio Code.", "open_app", "visual studio code"), ("Please open Word.", "open_app", "word"),
    ("Can you open Discord?", "open_app", "discord"), ("Open Task Manager.", "open_app", "task manager"), ("Open paint.", "open_app", "paint"),
    ("Open YouTube.", "open_website|open_app", "youtube"), ("Open Gmail.", "open_website|open_app", "gmail"), ("Go to GitHub dot com.", "open_website|open_app", "github"),
    ("Open Wikipedia.", "open_website|open_app", "wikipedia"), ("Search YouTube for lofi music.", "search_web|youtube_search|open_website|play_music", "lofi"),
    ("Search Google for weather radar.", "open_website", "weather"), ("Google the best pizza dough recipe.", "search_web|open_website", "pizza"),
    ("Close Notepad.", "close_app", "notepad"), ("Close Chrome.", "close_app", "chrome"), ("Switch to Spotify.", "switch_window", "spotify"),
    ("Volume up.", "set_volume|volume|media", ""), ("Turn the volume down.", "set_volume|volume|media", ""), ("Set the volume to fifty percent.", "set_volume|volume", "50"),
    ("Set volume to twenty.", "set_volume|volume", "20"), ("Mute the sound.", "set_volume|volume|media|mute", ""), ("Unmute.", "set_volume|volume|media|mute", ""),
    ("Turn it up.", "set_volume|volume|media", ""), ("Make it louder.", "set_volume|volume|media", ""),
    ("Set the brightness to seventy percent.", "set_brightness|brightness", "70"), ("Increase the brightness.", "set_brightness|brightness", ""), ("Lower the brightness.", "set_brightness|brightness", ""),
    ("Pause the music.", "media_control|media", ""), ("Next song.", "media_control|media", ""), ("Previous track.", "media_control|media", ""),
    ("Skip this song.", "media_control|media", ""), ("Resume the music.", "media_control|media", ""), ("Play some jazz.", "play_music", "jazz"),
    ("Play Shape of You by Ed Sheeran.", "play_music", "shape of you"), ("Play Blinding Lights.", "play_music", "blinding"),
    ("Take a screenshot.", "take_screenshot|screenshot", ""), ("Show the desktop.", "show_desktop|window", ""), ("What windows are open?", "list_windows", ""),
    ("What's on my clipboard?", "read_clipboard", ""), ("Set a timer for five minutes.", "set_timer|timer", ""), ("Set a timer for thirty seconds.", "set_timer|timer", ""),
    ("Remind me in ten minutes to stretch.", "timer", "stretch"), ("What's my battery level?", "battery|system_info|battery_status|system_status", ""),
    ("How much battery do I have left?", "battery|system_info|battery_status|system_status", ""), ("Turn off Bluetooth.", "set_radio", "bluetooth"),
    ("Open night light settings.", "open_settings", "night"), ("Open Bluetooth settings.", "open_settings|open_app", "bluetooth"),
    ("Open display settings.", "open_settings|open_app", "display"), ("Open my downloads folder.", "open_folder|open_app|open_file", "downloads"),
    ("Open the documents folder.", "open_folder|open_app|open_file", "documents"), ("Open WhatsApp.", "open_app|open_website", "whatsapp"), ("Open Telegram.", "open_app|open_website", "telegram"),
    ("Open Excel.", "open_app", "excel"), ("Open PowerPoint.", "open_app", "powerpoint"),
]
# Ordinary talk: none of these may start an action on the PC.
TALK = [
    "What is the capital of Japan?", "Tell me a joke.", "Why is the sky blue?", "How do I open a bank account?", "Explain how volume is calculated for a sphere.",
    "Should I close my savings account?", "What does it mean to play devil's advocate?", "Who invented the telephone?", "I had a really long day today.",
    "What is a good name for a cat?", "How do noise cancelling headphones work?", "Is it better to run in the morning?", "Write a short poem about rain.",
    "What happens when you mute someone on Instagram?", "Give me three ideas for dinner.", "How does Spotify make money?", "What is the brightest star?",
    "Summarize the plot of Hamlet.", "Do cats dream?", "How old is the universe?",
]
# One sentence with a short thinking pause inside it. A whole, harmless first part may already start in the pause ("Open
# Chrome ... and search for flights"); it counts as right only when that part was asked for, nothing happens twice and the
# rest of the sentence is done too: (first part, pause in ms, second part, tool, words of the WHOLE request).
JOINED = [
    ("Open Chrome", 450, "and search for cheap flights to Goa.", "search_web|open_website|open_app", "flights"),
    ("Set the volume to", 450, "thirty percent.", "set_volume|volume", "30"),
    ("Play", 400, "Bohemian Rhapsody.", "play_music", "bohemian"),
    ("Open Spotify", 500, "and play some jazz.", "play_music", "jazz"),
    ("Set a timer", 450, "for ten minutes.", "set_timer|timer", "10|600"),
    ("Close", 450, "Notepad.", "close_app", "notepad"),
    ("Search YouTube for", 500, "guitar lessons.", "search_web|youtube_search|open_website|play_music", "guitar"),
    ("Open", 400, "the calculator.", "open_app", "calculator"),
    ("Volume up", 450, "to eighty percent.", "set_volume|volume", "80"),
    ("Open Notepad", 500, "then open Chrome.", "open_app", "chrome"),
]


class Endpoint:
    """voiceCapture.js SpeechEndpoint, default settings."""
    def __init__(self, end_ms=700):
        self.noise, self.onset, self.voiced, self.last, self.speech, self.peak, self.end_ms = .002, 0, 0, None, False, 0, end_ms

    def push(self, pcm, now):
        import numpy as np
        rms = float(np.sqrt(np.mean((pcm.astype("float64") / 32768) ** 2)))
        ms = 1000 * len(pcm) / RATE
        threshold = max(.012, min(.04, self.noise * 3))
        if rms > (max(threshold * .72, self.peak * .2) if self.speech else threshold):
            self.peak = max(rms, self.peak * .995); self.onset += ms
            if self.speech:
                self.voiced += ms; self.last = now
            elif self.onset >= 180:
                self.speech, self.voiced, self.last = True, self.onset, now
        else:
            if not self.speech:
                self.onset = 0
            self.noise = max(.001, min(.008, self.noise * .98 + rms * .02))
        return self.speech and self.voiced >= 300 and now - self.last >= self.end_ms


def spoken(texts, kokoro, cache, voice):
    """{text: 16 kHz int16 samples without silence around them}, made once by the bundled voice."""
    import hashlib
    import numpy as np
    cache.mkdir(parents=True, exist_ok=True)
    path = {t: cache / (hashlib.sha256((voice + t).encode()).hexdigest()[:20] + ".wav") for t in texts}
    missing = [t for t in texts if not path[t].is_file()]
    if missing:
        code = f"import sys;sys.path.insert(0,{str(HERE.parent)!r});import voice_runtime;voice_runtime.worker_main({str(kokoro)!r},{str(cache)!r})"
        worker = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            for i, text in enumerate(missing):
                worker.stdin.write(json.dumps({"id": str(i), "index": 0, "text": text, "voice": voice, "speed": 1.0, "path": str(path[text])}) + "\n")
            worker.stdin.flush()
            end = time.monotonic() + 30 + 3 * len(missing); left = {str(i) for i in range(len(missing))}
            for line in worker.stdout:
                left.discard(str(json.loads(line).get("id")))
                if not left or time.monotonic() > end:
                    break
        finally:
            worker.kill(); worker.wait(10)
    out = {}
    for text in texts:
        with wave.open(str(path[text])) as w:
            rate = w.getframerate(); raw = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float64")
        data = np.interp(np.arange(0, len(raw), rate / RATE), np.arange(len(raw)), raw)
        loud = np.flatnonzero(np.abs(data) > 500)
        out[text] = data[max(0, loud[0] - 1920):loud[-1] + 1280].astype("int16")  # a soft first or last sound stays
    return out


class Bench:
    def __init__(self, folder):
        from PySide6.QtCore import QObject, Signal
        from PySide6.QtWidgets import QApplication, QWidget
        self.qt = QApplication.instance() or QApplication([])
        import app, tool_registry
        self.app = app; self.actions = []; self.chats = []; self.said = []; self.planned = 0

        class Speech(QObject):
            changed = Signal(dict)
            state, message_id, token, streaming, warmup_id = "ready", "", "", False, ""
            def snapshot(s): return {"state": s.state, "messageId": s.message_id, "operationId": s.token, "error": ""}
            def emit(s): s.changed.emit(s.snapshot())
            def warmup(s): pass
            def stop(s): s.state = "ready"; s.emit()
            def shutdown(s): pass
        self.window = QWidget(); self.backend = app.App(); self.bridge = app.DesktopBridge(self.backend, self.window)
        self.backend.frontend_bridge = self.bridge
        self.speech = self.bridge.speech = Speech(self.window)
        app.App._media_watcher = lambda _self, start=True: None      # never touches the sound of other apps
        self.backend.preload_voice_chat = lambda *a, **k: None
        self.backend.send = lambda text_override=None: self.chats.append((time.perf_counter(), text_override))
        self.bridge.speakResponse = self._speak
        def execute(_adapter, spec, arguments, _context):
            self.actions.append((time.perf_counter(), spec.name, dict(arguments)))
            time.sleep(.03)
            return {"ok": True, "message": "Done."}
        tool_registry.AssistantActionAdapter.execute = execute
        self.agent = self.bridge._assistant_agent()
        def no_model(text, callback, *a, **k):
            self.planned += 1; callback([], "", "model")
        self.agent.plan_in_background = no_model

    def _speak(self, message_id, content):
        self.said.append((time.perf_counter(), str(content)))
        self.speech.message_id = str(message_id); self.speech.state = "speaking"; self.speech.emit()
        from PySide6.QtCore import QTimer
        QTimer.singleShot(250, self.speech.stop)
        return json.dumps({"ok": True})

    def pump(self, until, seconds):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            self.qt.processEvents()
            if until():
                return True
            time.sleep(.002)
        return False

    def open(self):
        reply = json.loads(self.bridge.setLiveVoiceMode(True)); assert reply["ok"], reply
        self.live = self.backend.live_voice_session
        assert self.pump(lambda: self.live.capture_requested, 90), "Live Voice did not get ready: " + self.live.state
        with self.app._WARM_WHISPER["lock"]:
            key = self.app._WARM_WHISPER.get("key") or ()
        return key[3] if len(key) > 3 else "none"

    def say(self, samples, gap_tail=1.4, settle=1.2, keep_runs=False):
        """Plays one utterance into the microphone bridge in real time. Returns what happened."""
        import numpy as np
        live = self.live
        if not self.pump(lambda: live.capture_requested, 12):
            self.bridge.liveVoiceControl(live.session_id, "retry")
            assert self.pump(lambda: live.capture_requested, 12), "microphone did not reopen: " + live.state + " " + live.error
        ack = json.loads(self.bridge.startLiveVoiceInput(live.session_id, live.generation)); assert ack.get("ok"), ack
        turn = ack["turnId"]; self.bridge.confirmLiveVoiceCapture(live.session_id, turn)
        lead = int(.3 * RATE); size = RATE // 10
        rng = np.random.default_rng(7)
        sound = np.concatenate([np.zeros(lead), samples.astype("float64"), np.zeros(int(gap_tail * RATE))])
        sound = np.clip(sound + rng.normal(0, 40, len(sound)), -32768, 32767).astype("int16")
        before = len(self.actions), len(self.chats), len(self.said), self.planned
        ear = Endpoint(); start = time.perf_counter(); last_word = start + (lead + len(samples)) / RATE; heard = False
        for i in range(0, len(sound) - size + 1, size):
            due = start + (i + size) / RATE
            self.pump(lambda: time.perf_counter() >= due, 5)
            if not live.matches(live.session_id, turn=turn) or live.state not in {"listening", "speech_detected"}:
                break
            piece = sound[i:i + size]
            self.bridge.pushLiveVoiceAudio(live.session_id, turn, base64.b64encode(piece.tobytes()).decode(), RATE)
            done = ear.push(piece, 1000 * (i + size) / RATE)
            if ear.speech and not heard:
                heard = True; self.bridge.markLiveVoiceSpeech(live.session_id, turn)
            if done:
                self.bridge.profileVoice(turn, json.dumps({"stages": {"LIVE_VOICED_MS": ear.voiced}})) if hasattr(self.bridge, "profileVoice") else None
                self.backend.voice_profiles[turn]["stages"]["LIVE_VOICED_MS"] = ear.voiced
                self.bridge.stopLiveVoiceInput(live.session_id, turn); break
        self.pump(lambda: len(self.actions) > before[0] or len(self.chats) > before[1] or len(self.said) > before[2], 6)
        self.pump(lambda: False, settle)
        if len(self.chats) > before[1]:
            live.retry()  # the stand-in chat never answers
        for run in [] if keep_runs else list(self.agent.runs.values()):
            if run.get("status") in {"awaiting", "running", "planning"}:
                self.agent.cancel(run["id"])
        record = self.backend.voice_profiles.get(turn) or {}
        return {"actions": [(round((t - last_word) * 1000), tool, args) for t, tool, args in self.actions[before[0]:]],
                "chat": [text for _, text in self.chats[before[1]:]], "said": [(round((t - last_word) * 1000), text) for t, text in self.said[before[2]:]],
                "model": self.planned - before[3], "asked": [s for s in (self.awaiting_steps())],
                "stt_ms": (record.get("stages") or {}).get("STT_INFERENCE_MS"), "early": bool(record.get("earlyStart"))}

    def awaiting_steps(self):
        run = list(self.agent.runs.values())[-1:] or [{}]
        return [(s.get("tool"), s.get("args")) for s in run[0].get("steps", [])]

    def close(self):
        self.bridge.setLiveVoiceMode(False); self.pump(lambda: self.backend.voice_worker is None, 5)
        try: self.app.stop_warm_whisper()
        except Exception: pass
        self.backend.frontend_bridge = None; self.backend.close(); self.backend.store.con.close(); self.window.close()


def matches(steps, tools, words):
    names = tools.split("|")
    for tool, args in steps:
        text = json.dumps(args, ensure_ascii=False).casefold()
        if tool in names and any(w in text for w in words.split("|")):
            return True
    return False


def cancel_runs(bench, count=100):
    """Cancel while the first of three actions is running: how long until it is cancelled, and what still started."""
    import tool_registry
    started = []; inside = threading.Event()
    def slow(_adapter, spec, arguments, context):
        started.append(spec.name); inside.set(); end = time.perf_counter() + .12
        while time.perf_counter() < end: time.sleep(.004)
        return {"ok": True, "message": "Done."}
    keep = tool_registry.AssistantActionAdapter.execute; tool_registry.AssistantActionAdapter.execute = slow
    times, after = [], 0
    try:
        for _ in range(count):
            inside.clear(); steps = [{"tool": "open_app", "args": {"name": n}} for n in ("notepad", "paint", "calculator")]
            run = bench.agent.start("open notepad, paint and calculator", "assistant", planned=(steps, "", "rules"))
            inside.wait(3); count_before = len(started); asked = time.perf_counter(); bench.agent.cancel(run["id"])
            while run["status"] in {"running", "planning", "awaiting"} and time.perf_counter() - asked < 5:
                bench.qt.processEvents(); time.sleep(.001)
            times.append((time.perf_counter() - asked) * 1000); time.sleep(.2); bench.qt.processEvents()
            after += len(started) - count_before
    finally:
        tool_registry.AssistantActionAdapter.execute = keep
    return {"ms": times, "actions_after": after}


def spread(values):
    values = sorted(values)
    if not values: return None
    return {"n": len(values), "p50": round(statistics.median(values)), "p90": round(values[min(len(values) - 1, int(.9 * len(values)))]), "max": round(values[-1])}


def run(args):
    source = Path(args.source or HERE.parent).resolve(); sys.path.insert(0, str(source)); os.chdir(source)
    import numpy as np
    app_dir = Path(os.environ["OFFLINE_STUDIO_DEV_APP_DIR"])
    cache = Path(tempfile.gettempdir()) / "offline-studio-voice-bench"
    texts = [c[0] for c in COMMANDS] + TALK + [t for j in JOINED for t in (j[0], j[2])]
    voice = spoken(texts, app_dir / "kokoro", cache, args.voice)
    only = args.only
    bench = Bench(None); out = {"name": args.name, "source": str(source), "voice": args.voice, "when": time.strftime("%Y-%m-%d %H:%M")}
    try:
        if only != "cancel":
            out["whisper"] = bench.open(); print("whisper on", out["whisper"], flush=True)
            bench.say(voice["Open Spotify."]); bench.actions.clear()  # the first turn also warms caches
        rows = []
        for text, tools, words in COMMANDS if only in (None, "commands") else []:
            got = bench.say(voice[text]); steps = [(t, a) for _, t, a in got["actions"]] or got["asked"]
            ok = not got["chat"] and not got["model"] and matches(steps, tools, words)
            rows.append({"text": text, "ok": ok, "ms": got["actions"][0][0] if got["actions"] else None, **got})
            print(("ok  " if ok else "FAIL"), str(rows[-1]["ms"]).rjust(5), text, "" if ok else (got["actions"], got["asked"], got["chat"]), flush=True)
        out["commands"] = rows
        rows = []
        for text in TALK if only in (None, "talk") else []:
            got = bench.say(voice[text]); ok = not got["actions"]
            rows.append({"text": text, "ok": ok, **got}); print("ok  " if ok else "FAIL", text, "" if ok else got["actions"], flush=True)
        out["talk"] = rows
        rows = []
        for first, pause, second, tools, words in JOINED if only in (None, "joined") else []:
            samples = np.concatenate([voice[first], np.zeros(int(pause * RATE / 1000), dtype="int16"), voice[second]])
            got = bench.say(samples, settle=2.0); steps = [(t, a) for _, t, a in got["actions"]] or got["asked"]
            early = [a for a in got["actions"] if a[0] < 0]; ok = bool(got["model"]) or matches(steps, tools, words)
            wrong = [a for a in early if not all(str(v).casefold() in first.casefold() for v in a[2].values())]
            twice = len({json.dumps(a[1:]) for a in got["actions"]}) != len(got["actions"]); ok = ok and not wrong and not twice
            rows.append({"text": f"{first} … {second}", "ok": ok, "early": early, **{k: v for k, v in got.items() if k != "early"}})
            print("ok  " if ok else "FAIL", rows[-1]["text"], got["actions"], got["chat"], flush=True)
        out["joined"] = rows
        if only in (None, "cancel"):
            out["cancel"] = cancel_runs(bench)
    finally:
        if only != "cancel": bench.close()
    RESULTS.mkdir(exist_ok=True); (RESULTS / f"studio-live-{args.name}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    show(out); sys.stdout.flush(); os._exit(0)


def show(out):
    for part in ("commands", "talk", "joined"):
        rows = out.get(part) or []
        if rows: print(f"{part}: {sum(r['ok'] for r in rows)}/{len(rows)} right")
    ms = spread([r["ms"] for r in out.get("commands") or [] if r["ok"] and r["ms"] is not None])
    if ms: print("last word to action:", ms)
    if out.get("cancel"): print("cancel:", spread(out["cancel"]["ms"]), "actions started afterwards:", out["cancel"]["actions_after"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="do", required=True)
    one = sub.add_parser("run"); one.add_argument("name"); one.add_argument("--source"); one.add_argument("--voice", default="af_heart")
    one.add_argument("--only", choices=["commands", "talk", "joined", "cancel"])
    two = sub.add_parser("compare"); two.add_argument("before"); two.add_argument("after")
    args = parser.parse_args()
    if args.do == "run": return run(args)
    for name in (args.before, args.after):
        print("==", name); show(json.loads((RESULTS / f"studio-live-{name}.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
