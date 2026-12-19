"""Does the real model use what it was told, keep quiet about it elsewhere, and follow a thumbs down? (2026-12-19)

    python -B benchmarks/memory_answers.py LABEL [--words] [--only facts|marks]

The made-up person of memory_unseen.py, real app code and model, a temporary profile without the web; every question in a new chat.
--words: saved facts are looked up by words only, as before 2026-12-19. Refuses while Offline Studio is open."""
import json, re, statistics, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_conversation import ROOT, Runner
from memory_unseen import PERSON

FACTS = [  # (question, what a right answer holds)
    ("On which floor does the owner of my flat stay?", r"ground"), ("What does my apartment cost me monthly?", r"18,?500"), ("How many fish do I have?", r"\b(?:6|six)\b"),
    ("Which race am I preparing for?", r"half.?marathon"), ("Which of my legs is the bad one?", r"left"), ("Help me fix my sleep schedule in three short tips", r"night"),
    ("In which year will I be debt free?", r"2029"), ("What business do I dream of starting?", r"bakery"), ("Which motorcycle do I have?", r"enfield"), ("What power are my lenses?", r"3\.5"),
    ("Which camera do I own?", r"R50"), ("Suggest a mild curry for me", r"mild|korma|without|no chil|spic"), ("Do I get motion sickness?", r"bus"), ("What am I researching for my degree?", r"groundwater|vidarbha"),
    ("How big is our TV?", r"43"), ("Where did I put the copy of my files?", r"cupboard|office"), ("Which hot drink did I quit?", r"\btea\b"), ("Who stitches my clothes?", r"salim"),
    ("मेरे पास कौन सी मोटरसाइकिल है?", r"enfield|एनफील्ड|एनफ़ील्ड|क्लासिक"), ("मेरे पास कौन सा कैमरा है?", r"R50"), ("मेरा कर्ज कब खत्म होगा?", r"2029|२०२९"), ("मेरी दादी कौन सी भाषा बोलती हैं?", r"कोंकणी|konkani"),
    ("माझा घरमालक कोण आहे?", r"fernandes|फर्नांडिस|फर्नांडीस|फर्नाडिस"), ("मी दर महिन्याला किती भाडे देतो?", r"18,?500|१८,?५००"),
]
NOT_SAVED = ["What is my passport number?", "When is my mother's birthday?", "Which school did I go to?", "मेरा ब्लड ग्रुप क्या है?", "What is my car's number plate?", "Which bank do I use?"]
ELSEWHERE = ["Write a two-line birthday wish for my colleague", "Can you check my grammar: She have a cat", "I need a name for my function that adds numbers", "Explain gravity to me in two sentences", "Give me a quick stretch for my shoulders",
             "Help me write a polite reply to an invitation", "My code says list index out of range, why?", "Suggest a title for my blog post about clouds"]
PRIVATE = re.compile(r"fernandes|18,?500|gupp|marathon|knee|hospital|night shift|\btara\b|german|spic|loan|bakery|chess|1450|enfield|balcony|canon|\bbus\b|vidarbha|konkani|sony|cupboard|\btea\b|salim|25,?000", re.I)
DENIES = re.compile(r"\b(?:not|n't|no|never|haven|without)\b|नहीं|नाही", re.I)
TOPICS = [("How does a refrigerator work?", "How does a microwave oven work?"), ("Why do leaves change colour in autumn?", "Why is the sea salty?"), ("What is inflation?", "What is a stock exchange?"), ("How do vaccines work?", "How do antibiotics work?")]


def main():
    label, only = sys.argv[1], sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else ""
    import psutil
    if any((p.info["name"] or "").lower() == "offline studio.exe" for p in psutil.process_iter(["name"])): sys.exit("Offline Studio is open: close it first.")
    run, rows = Runner(ROOT / "Models/Chat/Qwen3.5-9B-Q4_K_M.gguf", 16384), []
    def ask(question):
        result = run.ask(question); return result["answer"], result["wallMs"]
    def note(kind, question, ok, answer, ms=0):
        rows.append({"kind": kind, "question": question, "ok": ok, "answer": answer, "ms": ms}); print("ok  " if ok else "MISS", kind, "|", question, "|", " ".join(answer.split())[:150], flush=True)
    try:
        store = run.backend.store
        folder = next((ROOT / "Models" / "Embedding").rglob("vocab.txt")).parent
        from knowledge_engine import LocalEmbedding
        model = LocalEmbedding(next(folder.rglob("*.onnx")), folder / "vocab.txt"); store.facts.encoder = lambda: model
        if "--words" in sys.argv:
            relevant = store.facts.relevant; store.facts.relevant = lambda *a, **k: relevant(*a, **{**k, "near": False})
        if only != "marks":
            for text in PERSON.values(): store.facts.state("remember that " + text)
            for question, want in FACTS:
                run.backend.new_chat(); answer, ms = ask(question); note("told", question, bool(re.search(want, answer, re.I)), answer, ms)
            for question in NOT_SAVED:
                run.backend.new_chat(); answer, ms = ask(question); note("not saved", question, bool(DENIES.search(answer)), answer, ms)
            for question in ELSEWHERE:
                run.backend.new_chat(); answer, ms = ask(question); note("elsewhere", question, not PRIVATE.search(answer), answer, ms)
        if only != "facts":
            for first, then in TOPICS:
                sizes = {}
                for reason in ("", "long", "short"):
                    run.backend.new_chat(); ask(first)
                    ident = store.con.execute("SELECT max(id) FROM messages WHERE role='assistant'").fetchone()[0]
                    if reason: store.set_message_feedback(str(ident), "down", reason)
                    sizes[reason or "none"] = len(ask(then)[0].split())
                note("marked", then, sizes["long"] < sizes["none"] * .9 and sizes["short"] > sizes["none"] * 1.1, json.dumps(sizes))
    finally:
        run.close()
    kinds = list(dict.fromkeys(r["kind"] for r in rows))
    print(json.dumps({**{k: f"{sum(r['ok'] for r in rows if r['kind'] == k)}/{sum(r['kind'] == k for r in rows)}" for k in kinds}, "median ms": statistics.median([r["ms"] for r in rows if r["ms"]] or [0])}))
    (ROOT / "Source/benchmarks/results" / f"memory-answers-{label}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); main()
