"""Talking over Studio Live, in English, Hindi and Marathi, on the real voice path. (2026-12-19)

    python benchmarks/live_interruptions.py NAME

Sentences are made with the bundled voice and heard by the real Whisper through the real bridge (benchmarks/studio_live.py).
  answer  said right after the user cut a spoken answer off: only the voice stops, nothing is asked, done or said
  task    said while a three-step task runs (stand-in steps, nothing on the PC is touched): what becomes of the task
  timer   durations with halves and quarters
  end     ends the call
"""
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio_live as sl

# Each language is one stretch of the call, opened by an ordinary question, as a caller does. Marathi is read by the bundled
# Hindi voice (there is no Marathi one), so it sounds less natural than a real speaker.
OPENING = {"en": "How do plants make food?", "hi": "भारत की राजधानी क्या है?", "mr": "महाराष्ट्राची राजधानी कोणती आहे?"}
ANSWER = {"en": ["Stop.", "Stop talking.", "Be quiet.", "Wait a second.", "Never mind."], "hi": ["चुप रहो।", "बोलना बंद करो।", "बस करो।", "रुको।"], "mr": ["गप्प बसा.", "शांत रहा.", "थांबा."]}
# (sentence, what becomes of the task, does the sentence reach the chat)
TASK = {"en": [("Stop talking.", "done", False), ("Cancel it.", "cancelled", False), ("Never mind.", "cancelled", False), ("Wait a moment.", "paused", False), ("What is the capital of Japan?", "done", True)],
        "hi": [("बोलना बंद करो।", "done", False), ("रद्द करो।", "cancelled", False), ("रुको।", "paused", False), ("पौधे खाना कैसे बनाते हैं?", "done", True)],
        "mr": [("रद्द करा.", "cancelled", False), ("थांबा.", "paused", False), ("पुण्यात कोणती नदी आहे?", "done", True)]}
TIMER = {"en": [("Set a timer for two and a half minutes.", 2.5), ("Set a timer for an hour and a half.", 90), ("Set a timer for one hour and ten minutes.", 70)],
         "hi": [("ढाई मिनट का टाइमर लगाओ।", 2.5), ("डेढ़ घंटे का टाइमर लगाओ।", 90), ("साढ़े तीन मिनट का टाइमर लगाओ।", 3.5)], "mr": [("अडीच मिनिटांचा टायमर लाव.", 2.5), ("साडेतीन मिनिटांचा टायमर लाव.", 3.5)]}
END = {"en": ["End the voice chat."], "hi": ["बातचीत बंद करो।", "वॉइस चैट बंद करो।"], "mr": ["संभाषण बंद करा."]}


def main():
    source = Path(__file__).resolve().parents[1]; os.chdir(source)
    kokoro = Path(os.environ["OFFLINE_STUDIO_DEV_APP_DIR"]) / "kokoro"; cache = Path(tempfile.gettempdir()) / "offline-studio-voice-bench"
    texts = [t if isinstance(t, str) else t[0] for group in (ANSWER, TASK, TIMER, END) for rows in group.values() for t in rows] + list(OPENING.values())
    native = [t for t in texts if any("ऀ" <= c <= "ॿ" for c in t)]
    voice = {**sl.spoken([t for t in texts if t not in native], kokoro, cache, "af_heart"), **sl.spoken(native, kokoro, cache, "hf_alpha")}
    bench = sl.Bench(None); out = {}; heard = []
    import tool_registry
    original = bench.app.App.voice_transcription_done
    bench.app.App.voice_transcription_done = lambda self, text, metrics=None: (heard.append(text), original(self, text, metrics))[1]
    def note(part, text, ok, **more):
        out.setdefault(part, []).append({"text": text, "ok": bool(ok), "heard": heard[-1] if heard else "", **more})
        print("ok  " if ok else "FAIL", part, "|", text, "| heard:", heard[-1] if heard else "-", "" if ok else more, flush=True)
    try:
        print("whisper on", bench.open(), flush=True); live = bench.live; heard.clear()
        for lang in OPENING:
            bench.say(voice[OPENING[lang]]); print("--", lang, "| opening heard:", heard[-1], flush=True)
            for text in ANSWER[lang]:
                bench.pump(lambda: live.capture_requested, 12)
                live.publish("speaking"); bench.bridge.interruptVoice()  # what the page does when it hears the user over the answer
                got = bench.say(voice[text], settle=.8)
                note("answer", text, not (got["actions"] or got["chat"] or got["said"] or got["model"] or got["asked"] and got["actions"]), got={k: got[k] for k in ("actions", "chat", "said", "model")})
            keep = tool_registry.AssistantActionAdapter.execute
            for text, wanted, chats in TASK[lang]:
                started = []; stop = threading.Event()
                def slow(_a, spec, arguments, context):
                    started.append(spec.name); stop.wait(3.2)
                    return {"ok": True, "message": "Done."}
                tool_registry.AssistantActionAdapter.execute = slow
                bench.pump(lambda: live.capture_requested, 12)
                steps = [{"tool": "open_app", "args": {"name": n}} for n in ("notepad", "paint", "calculator")]
                run = bench.agent.start("open notepad, paint and calculator", "assistant", planned=(steps, "", "rules"))
                import live_tasks
                App = bench.app.App
                live_tasks.note_action(App, bench.backend, run)
                live_tasks.watch(App, bench.backend, bench.backend.current, live.session_id, bench.agent, run["id"])
                got = bench.say(voice[text], settle=.4, keep_runs=True)
                task = bench.agent.live.task(run["id"]); paused = bool(task and task.paused)
                if wanted == "paused" and paused:
                    n = len(started); bench.pump(lambda: False, 3.6); held = len(started) <= n + 1
                    bench.agent.resume(run["id"])
                else: held = True
                bench.pump(lambda: run["status"] not in {"running", "planning", "awaiting"}, 14); stop.set()
                bench.pump(lambda: False, 1.5)  # its result is spoken
                state = "paused" if paused and held else "cancelled" if run["status"] == "cancelled" else "done" if len(started) == 3 else run["status"]
                note("task", text, state == wanted and bool(got["chat"]) == chats, state=state, started=len(started), chat=got["chat"], said=got["said"])
            tool_registry.AssistantActionAdapter.execute = keep
            for text, minutes in TIMER[lang]:
                got = bench.say(voice[text]); steps = [a for _, t, a in got["actions"] if t == "timer"]
                note("timer", text, len(steps) == 1 and abs(float(steps[0]["minutes"]) - minutes) < .01, got=got["actions"], chat=got["chat"])
            for text in END[lang]:
                bench.say(voice[text], settle=.5); ended = not live.active
                note("end", text, ended)
                if ended: bench.open(); live = bench.live; bench.say(voice[OPENING[lang]])
    finally:
        print(json.dumps({k: f"{sum(r['ok'] for r in v)}/{len(v)}" for k, v in out.items()}), flush=True)
        (sl.RESULTS / f"live-interruptions-{sys.argv[1]}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        bench.close(); sys.stdout.flush(); os._exit(0)


if __name__ == "__main__": main()
