"""Does the text chosen from a long document contain what a question needs? (R10b, 2026-12-16)

Twelve made-up documents of 30 to 60 pages with look-alike sections, 100 questions with the sentences that answer them.
Counted without a model: every needed sentence has to be in the text the model would get. `--model N` also lets the local
model answer N of them. Documents and questions come from a fixed seed, so two runs compare.

    python benchmarks/document_evidence.py [--budget 9000] [--verbose] [--old]"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TOPICS = {
    "Travel policy": ["hotel stays", "rail tickets", "taxi fares", "flight upgrades", "meal allowances", "visa costs", "mileage claims", "currency exchange"],
    "Supplier contract": ["late delivery", "faulty goods", "early termination", "price changes", "insurance cover", "data protection", "subcontractors", "dispute settlement"],
    "Plant manual": ["cooling pump", "main boiler", "pressure valve", "conveyor belt", "control cabinet", "air filter", "emergency stop", "fuel tank"],
    "Clinic handbook": ["vaccine storage", "patient records", "waste disposal", "night shifts", "visitor access", "lab samples", "hand hygiene", "equipment loans"],
    "City budget": ["road repairs", "street lighting", "public libraries", "water supply", "school kitchens", "bus services", "parks and trees", "flood defences"],
    "Research report": ["soil moisture", "crop yield", "rainfall pattern", "pest damage", "seed treatment", "labour hours", "market prices", "storage losses"],
}
# The same things as a reader who does not know the document's words would call them (2026-12-19, written before any run).
REWORDED = {
    "hotel stays": "overnight accommodation", "rail tickets": "going by train", "taxi fares": "cab rides", "flight upgrades": "business class seats on a plane", "meal allowances": "money for food",
    "visa costs": "entry permits for other countries", "mileage claims": "driving my own car", "currency exchange": "changing money abroad", "late delivery": "shipments that arrive after the agreed date",
    "faulty goods": "defective products", "early termination": "ending the agreement before it runs out", "price changes": "raising what we charge", "insurance cover": "protection against damage claims",
    "data protection": "privacy of personal information", "subcontractors": "outside firms that do part of the work", "dispute settlement": "resolving a disagreement", "cooling pump": "the machine that moves the coolant",
    "main boiler": "the big water heater", "pressure valve": "the part that lets off steam", "conveyor belt": "the moving band that carries parts", "control cabinet": "the box with the electrical switches",
    "air filter": "what keeps dust out of the intake", "emergency stop": "shutting everything down in danger", "fuel tank": "where the diesel is kept", "vaccine storage": "keeping the shots cold",
    "patient records": "medical files", "waste disposal": "getting rid of rubbish", "night shifts": "working after midnight", "visitor access": "guests coming in", "lab samples": "blood and tissue specimens",
    "hand hygiene": "washing your fingers", "equipment loans": "borrowing devices", "road repairs": "fixing the streets", "street lighting": "lamps along the road", "public libraries": "places to borrow books",
    "water supply": "drinking water for homes", "school kitchens": "where pupils' lunches are cooked", "bus services": "public transport", "parks and trees": "green areas", "flood defences": "protection against high water",
    "soil moisture": "how wet the ground is", "crop yield": "how much was harvested", "rainfall pattern": "when and how much it rained", "pest damage": "losses caused by insects",
    "seed treatment": "coating the grains before sowing", "labour hours": "time people worked", "market prices": "what the harvest sold for", "storage losses": "grain that spoiled in the barn"}
OWNERS = ["Anita Rao", "Daniel Meyer", "Farah Khan", "George Lee", "Ines Costa", "Jon Berg", "Kavita Shah", "Luis Ortega", "Mina Park", "Omar Aziz", "Petra Novak", "Ravi Iyer"]
FILLER = ["The purpose of this section is to set out how {t} is handled across all sites.", "Staff who deal with {t} should read the general rules first and ask when something is unclear.", "Earlier versions of these rules treated {t} differently and are no longer valid.",
          "Questions about {t} are collected every month and discussed in the regular meeting.", "A short training on {t} is offered twice a year and takes about half a day.", "Records about {t} are kept in the shared archive and reviewed on a regular basis.",
          "In practice most cases of {t} are simple and need no further decision.", "Exceptions for {t} are possible when there is a good reason that is written down.", "The teams compared several ways of organising {t} before they settled on the present one.", "Experience shows that good preparation prevents most problems with {t}."]


def build(seed):
    """(name, text, metadata, facts): facts[topic][kind] = sentence, with the kinds far apart inside the document."""
    rnd = random.Random(seed)
    title = list(TOPICS)[seed % len(TOPICS)]
    topics, facts, pages = TOPICS[title], {}, []

    def prose(topic, count):
        return [rnd.choice(FILLER).format(t=topic) for _ in range(count)]

    headings = []
    for number, topic in enumerate(topics, 1):
        own = facts[topic] = {
            "limit": f"The upper limit is {rnd.randint(11, 99) * 10} units per request.",
            "owner": f"{rnd.choice(OWNERS)} is responsible for {topic}.",
            "deadline": f"Requests have to arrive within {rnd.randint(3, 60)} days, counted from the first notice.",
            "reason": f"The rule on {topic} was introduced after {rnd.choice(['an audit', 'a complaint', 'an accident', 'a court ruling', 'a survey'])} in {rnd.randint(1998, 2024)}."}
        # A long section: its heading names the topic, its later paragraphs only say "the upper limit", "requests".
        heading = f"{number}. {topic.capitalize()}"
        paragraphs = [prose(topic, 4) + prose("such work", 3), prose("these cases", 5) + [own["limit"]] + prose("the matter", 4), prose("the process", 4) + [own["deadline"]] + prose("this work", 5)]
        for index, paragraph in enumerate(paragraphs):
            headings.append((len(pages) + 1, heading)) if index == 0 else None
            pages.append((heading + "\n\n" if index == 0 else "") + " ".join(paragraph))
    for start in range(0, 8, 4):  # who and why stand in an annex, far from the section
        pages.append(f"Annex {start // 4 + 1}. Responsibilities\n\n" + " ".join(s for t in topics[start:start + 4] for s in [facts[t]["owner"]] + prose("the annex", 4)))
    pages += [f"Annex {3 + i // 4}. History\n\n" + " ".join(s for t in topics[i:i + 4] for s in prose("the history", 4) + [facts[t]["reason"]]) for i in range(0, 8, 4)]
    text, page_map = "", []
    for number, page in enumerate(pages, 1):
        page_map.append({"page": number, "start": len(text), "end": len(text) + len(page)})
        text += page + "\n\n"
    return f"{title} {seed}.pdf", text, {"pages": len(pages), "page_map": page_map, "headings": [{"page": p, "heading": h} for p, h in headings]}, facts


def reworded():
    """48 questions that name every topic in other words; what is asked for keeps its usual word or gets another one."""
    out = []
    for seed in range(12):
        document = build(seed)
        facts, rnd = document[3], random.Random(300 + seed)
        a, b, c, d = rnd.sample(list(facts), 4)
        out += [("other words", document, f"Who is in charge of {REWORDED[a]}?", [facts[a]["owner"]]), ("other words", document, f"What is the most I can ask for when it comes to {REWORDED[b]}?", [facts[b]["limit"]]),
                ("other words", document, f"How long do I have to send in a request about {REWORDED[c]}?", [facts[c]["deadline"]]), ("other words", document, f"What led to the rule about {REWORDED[d]}?", [facts[d]["reason"]])]
    return out


def questions():
    """100 questions: one place, the later part of a section, two to four places, and the same facts for two topics."""
    out = []
    for seed in range(12):
        document = build(seed)
        topics, facts, rnd = list(document[3]), document[3], random.Random(100 + seed)
        a, b, c = rnd.sample(topics, 3)
        out += [
            ("one", document, f"Who is responsible for {a}?", [facts[a]["owner"]]),
            ("section", document, f"What is the upper limit for {b}?", [facts[b]["limit"]]),
            ("section", document, f"How many days do I have to request something about {c}?", [facts[c]["deadline"]]),
            ("two parts", document, f"Who is responsible for {a}, and what is the upper limit for it?", [facts[a]["owner"], facts[a]["limit"]]),
            ("two topics", document, f"Compare the upper limits for {a} and {b}.", [facts[a]["limit"], facts[b]["limit"]]),
            ("two topics", document, f"Who looks after {b}? And why was the rule on {c} introduced?", [facts[b]["owner"], facts[c]["reason"]]),
            ("many", document, f"For {c}: who is responsible, what is the limit, what is the deadline and why does the rule exist?", [facts[c][k] for k in ("owner", "limit", "deadline", "reason")]),
            ("many", document, f"Give me the deadlines for {a}, {b} and {c}.", [facts[t]["deadline"] for t in (a, b, c)]),
        ]
    rnd = random.Random(7)
    for seed in range(4):
        document = build(seed)
        topic = rnd.choice(list(document[3]))
        out.append(("one", document, f"In which year was the rule on {topic} introduced?", [document[3][topic]["reason"]]))
    return out


KEYS = {"owner": r"^(\w+ \w+) is", "limit": r"(\d+) units", "deadline": r"(\d+) days", "reason": r"after an? ([\w ]+?) in (\d{4})"}


def wanted(sentences):
    """The words a right answer must have: the person, the number, the year."""
    import re
    return [group for sentence in sentences for pattern in KEYS.values() for match in [re.search(pattern, sentence)] if match for group in match.groups()]


def with_model(count, old, seed=3, asked_for=None):
    """The real way: a PDF attached to a new chat in a temporary profile, the local model answers, 8k context."""
    import json
    import tempfile
    import pymupdf
    from bench_conversation import ROOT, Runner
    model = next(path for path in sorted((ROOT / "Models").glob("**/Qwen3.5-9B*.gguf")) if "mmproj" not in path.name.lower())
    run, folder, right, flagged, rows = Runner(model, 8192), Path(tempfile.mkdtemp(prefix="os-doc-")), 0, 0, []
    try:
        config = run.app.load_config()
        run.app.save_config({**config, "evidence_engine": "off" if old else "on"})
        asked = random.Random(seed).sample((asked_for or questions)(), count)  # the same mixed sample for old and new
        for kind, (name, text, meta, _), question, needed in asked:
            path = folder / name
            if not path.exists():
                pdf = pymupdf.open()
                for row in meta["page_map"]:
                    pdf.new_page().insert_textbox((50, 50, 545, 800), text[row["start"]:row["end"]], fontsize=10)
                pdf.save(path)
            run.backend.new_chat()
            started = time.perf_counter()
            answer = run.ask(question, files=[str(path)])
            values = wanted(needed)
            good = all(value.casefold() in answer["answer"].replace(",", "").casefold() for value in values)
            metrics = json.loads(run.backend.store.con.execute("SELECT metrics FROM messages WHERE role='assistant' ORDER BY id DESC LIMIT 1").fetchone()[0] or "{}")
            missing = (metrics.get("document_check") or {}).get("missing")
            right += good
            flagged += bool(missing)
            rows.append(time.perf_counter() - started)
            print(f"{'ok ' if good else 'BAD'} {kind:<10} {rows[-1]:5.1f} s  {question}  want {values}  flagged {missing}" + ("" if good else "\n     " + " ".join(answer["answer"].split())[:400]), flush=True)
    finally:
        run.close()
    rows.sort()
    print(f"MODEL {'old' if old else 'new'} search: right {right}/{len(rows)}  flagged {flagged}  p50 {rows[len(rows) // 2]:.1f} s")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget", type=int, default=9000)
    parser.add_argument("--old", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--reworded", action="store_true", help="questions that name the topics in other words")
    parser.add_argument("--meaning", action="store_true", help="with the local text encoder, as the app does")
    parser.add_argument("--model", type=int, default=0)
    parser.add_argument("--seed", type=int, default=3, help="another number: another sample of the questions")
    options = parser.parse_args()
    if options.model:
        return with_model(options.model, options.old, options.seed, reworded if options.reworded else questions)
    import rag_engine
    if options.old:
        rag_engine.EVIDENCE_ENGINE = False
    if options.meaning:
        from knowledge_engine import LocalEmbedding
        folder = Path(__file__).resolve().parents[2] / "Models" / "Embedding" / "all-MiniLM-L6-v2"
        rag_engine.document_encoder = lambda: LocalEmbedding(folder / "onnx" / "model_quint8_avx2.onnx", folder / "vocab.txt")
    rows, spent = {}, []
    for kind, (name, text, meta, _), question, needed in reworded() if options.reworded else questions():
        started = time.perf_counter()
        context = " ".join(rag_engine.document_evidence([(name, text, meta)], question, options.budget).split())
        spent.append((time.perf_counter() - started) * 1000)
        have = [sentence for sentence in needed if sentence in context]
        rows.setdefault(kind, []).append((len(have), len(needed), len(context)))
        if options.verbose and len(have) < len(needed):
            print(f"  {kind}: {question}  missing: {[s for s in needed if s not in have]}")
    every = [row for found in rows.values() for row in found]
    for kind, found in (*rows.items(), ("all", every)):
        print(f"{kind:<11} complete {sum(a == b for a, b, _ in found)}/{len(found)}   sentences {sum(a for a, _, _ in found)}/{sum(b for _, b, _ in found)}   characters {sum(c for *_, c in found) // len(found)}")
    spent.sort()
    print(f"search p50 {spent[len(spent) // 2]:.1f} ms  p90 {spent[len(spent) * 9 // 10]:.1f} ms  document {len(build(0)[1])} characters")


if __name__ == "__main__":
    main()
