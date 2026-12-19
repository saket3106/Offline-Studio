"""How the app behaves with less graphics memory, or none (2026-12-19).

    python -B benchmarks/smaller_pcs.py LABEL [--only 8gb|6gb|4gb|cpu] [--model FILE]

Real app code and engine on a temporary profile, one process per case. 6gb and 4gb: the engine must leave 2 or 4 GB more
of the card free, so the same part of the model ends up in RAM as on a smaller card (a process that merely holds the memory
does not work: Windows moves it out of the way). cpu: the app finds no NVIDIA card and the engine may not use
one. This is a stand-in: an actual smaller card is also slower, and this PC's processor and RAM stay as they are.
Refuses while Offline Studio is open. Results: benchmarks/results/smaller-LABEL.json"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
HOLD = {"8gb": 0, "6gb": 2, "4gb": 4, "cpu": 0}
ASK = [("What is the capital of Australia? One word.", r"canberra"), ("Explain in about 120 words why the sky is blue.", r"scatter"), ("A shirt costs 400 rupees after 20% off. What was the price before?", r"\b500\b"),
       ("भारत की राजधानी क्या है? एक शब्द।", r"दिल्ली"), ("Write a Python function that returns the second largest number in a list.", r"def ")]


def one(case, model):
    from bench_conversation import ROOT, Runner
    import psutil, shutil
    if case == "cpu":
        os.environ["CUDA_VISIBLE_DEVICES"] = "-1"; which = shutil.which
        shutil.which = lambda name, *a, **k: None if "nvidia-smi" in str(name) else which(name, *a, **k)
        import model_library
        model_library._gpus = lambda: []
    run = Runner(ROOT / "Models/Chat" / model, 16384)
    if HOLD[case]:
        import integrated_runtime
        integrated_runtime._GPU_TOTAL[:] = [(8 - HOLD[case]) * 1024 ** 3]; target = integrated_runtime.chat_fit_target_mb
        integrated_runtime.chat_fit_target_mb = lambda *a, **k: target(*a, **k) + HOLD[case] * 1024
    low, stop = [psutil.virtual_memory().available], threading.Event(); begin = low[0]
    def watch():
        while not stop.wait(.1): low.append(psutil.virtual_memory().available)
    threading.Thread(target=watch, daemon=True).start()
    rows = []
    try:
        for question, want in ASK:
            run.backend.new_chat(); r = run.ask(question, limit=420); calls = r["calls"]
            tokens, ms = sum(c.get("decodeTokens") or 0 for c in calls), sum(c.get("decodeMs") or 0 for c in calls)
            rows.append({"question": question, "ok": bool(re.search(want, r["answer"], re.I)), "seconds": round(r["wallMs"] / 1000, 1), "firstMs": calls[0].get("firstTokenMs") if calls else None, "perSecond": round(1000 * tokens / ms, 1) if ms else None, "answer": r["answer"][:400]})
            print("   ", json.dumps(rows[-1], ensure_ascii=False)[:260], flush=True)
        # Stop in the middle of a long answer must come back at once on a slow PC too.
        from PySide6.QtCore import QTimer
        run.backend.new_chat(); pressed = []
        def press(): pressed.append(time.perf_counter()); run.backend.cancel_current()
        QTimer.singleShot(9000, press); run.ask("Explain in about 600 words how a lighthouse works.", limit=120); stopped = round((time.perf_counter() - pressed[0]) * 1000) if pressed else None
        offered = None
        if "fits now" in rows[0]["answer"]:  # press the button under the refusal
            run.backend.new_chat(); run.ask(ASK[0][0]); bridge = run.app.DesktopBridge(run.backend); said = json.loads(bridge.retryLastMessageLighter()); limit = time.perf_counter() + 300
            while time.perf_counter() < limit and (run.backend.busy or time.perf_counter() > limit - 1): run.qt.processEvents(); time.sleep(.01)
            offered = {**said, "answer": run.backend.store.messages(run.backend.current)[-1][1][:80], "seconds": round(time.perf_counter() - limit + 300, 1)}
        plan = dict(getattr(run.backend.engines, "last_chat_plan", {}) or {}); runtime = run.backend.engines.runtime
        out = {"case": case, "model": model, "right": f"{sum(r['ok'] for r in rows)}/{len(rows)}", "firstAnswerSeconds": rows[0]["seconds"], "perSecond": rows[1]["perSecond"], "stopMs": stopped, "button": offered, "freeRamBeforeGB": round(begin / 1024 ** 3, 2),
               "lowestFreeRamGB": round(min(low) / 1024 ** 3, 2), "plan": {k: (round(v / 1024 ** 3, 2) if isinstance(v, int) and v > 1e6 else v) for k, v in plan.items()}, "context": getattr(runtime, "context", None), "engine": Path(str(getattr(runtime, "executable", "") or "")).parent.name, "rows": rows}
    finally:
        stop.set(); run.close()
    print("RESULT " + json.dumps(out, ensure_ascii=False), flush=True)


def main():
    if sys.argv[1] == "--case": return one(sys.argv[2], sys.argv[3])
    import psutil
    if any((p.info["name"] or "").lower() == "offline studio.exe" for p in psutil.process_iter(["name"])): sys.exit("Offline Studio is open: close it first.")
    value = lambda flag: sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else ""
    results = []
    for case in [value("--only")] if value("--only") else list(HOLD):
        for model in [value("--model")] if value("--model") else ["Qwen3.5-9B-Q4_K_M.gguf", "Qwen3-4B-Q4_K_M.gguf"]:
            print(case, model, flush=True)
            said = subprocess.run([sys.executable, "-B", __file__, "--case", case, model], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=2400)
            line = next((l for l in said.stdout.splitlines() if l.startswith("RESULT ")), "")
            results.append(json.loads(line[7:]) if line else {"case": case, "model": model, "failed": (said.stderr or said.stdout)[-1500:]})
            print("  ", json.dumps({k: v for k, v in results[-1].items() if k != "rows"}, ensure_ascii=False)[:900], flush=True)
            for r in results[-1].get("rows", []): print("    ", "ok  " if r["ok"] else "MISS", r["seconds"], "s", r["perSecond"], "/s |", " ".join(r["answer"].split())[:110], flush=True)
    (HERE / "results" / f"smaller-{sys.argv[1]}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); main()
