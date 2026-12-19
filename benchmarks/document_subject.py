"""Is a message about the chat's file or not? The loaded model's decision alone, without answers. (2026-12-19)

The handbooks and questions of document_languages.py (belongs to the file) and general messages in three languages
(does not). dev may be looked at, held only counts.   python benchmarks/document_subject.py [--split dev|held]"""
import sys
import threading
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from bench_conversation import ROOT, Runner
from document_languages import ASKED, FACTS

GENERAL = {
    "dev": ["How do plants make sugar from light?", "What is the tallest mountain in Africa?", "Give me five ideas for a birthday present.", "How many minutes are in a week?", "Who painted the Mona Lisa?",
            "Why does bread rise?", "Explain recursion in one paragraph.", "What should I do against a headache?", "दूध से दही कैसे बनता है?", "महात्मा गांधी का जन्म कब हुआ था?", "मुझे एक छोटी कविता सुनाओ।",
            "महाराष्ट्राची राजधानी कोणती?", "चहा कसा करायचा?", "aaj mood accha nahi hai, kuch mazedaar batao", "chai kaise banate hain?", "Is a tomato a fruit?"],
    "held": ["What causes an eclipse?", "Which planet has the most moons?", "Suggest a name for my bakery.", "How do I learn to swim as an adult?", "What does a doctor earn in Germany?", "How many books did Jane Austen write?",
             "Write a haiku about rain.", "What is the difference between a virus and a bacterium?", "सूरज पूर्व से क्यों निकलता है?", "भारत में कितने राज्य हैं?", "सुबह जल्दी उठने के लिए क्या करूँ?",
             "पुण्याजवळ कोणते किल्ले आहेत?", "वजन कमी कसे करावे?", "cricket mein kitne khiladi hote hain?", "dosa banane ka tareeka batao", "How does a lift work?"]}


def main():
    split = sys.argv[sys.argv.index("--split") + 1] if "--split" in sys.argv else "dev"
    from intelligence_host import judge_about_file
    run = Runner(ROOT / "Models/Chat/Qwen3.5-9B-Q4_K_M.gguf", 16384); score, times = {}, []
    try:
        run.backend.new_chat(); run.ask("Hello")
        for language in ("en",):
            name = "handbook.pdf"
            rows = [("user", "What is this file about?", name, {}), ("assistant", "It is the handbook of a community hall with its rules and figures.", "", {"document_total_ms": 1})]
            cases = [(asked, question, True) for at in (range(8) if split == "dev" else range(8, 16)) for asked, question in zip(ASKED, FACTS[at][1])] + [("general", question, False) for question in GENERAL[split]]
            for asked, question, want in cases:
                began = time.perf_counter(); got = judge_about_file(run.backend.engines, question, rows, threading.Event()); times.append((time.perf_counter() - began) * 1000)
                cell = score.setdefault(f"{language} file, {asked}", [0, 0]); cell[0] += got is want; cell[1] += 1
                if got is not want and split == "dev": print("MISS", language, asked, "|", question, "|", got)
    finally: run.close()
    for name, (good, count) in score.items(): print(f"SUM {name:24} {good}/{count}")
    print("SUM all", f"{sum(g for g, _ in score.values())}/{sum(c for _, c in score.values())}", "median ms", round(sorted(times)[len(times) // 2]))


if __name__ == "__main__": main()
