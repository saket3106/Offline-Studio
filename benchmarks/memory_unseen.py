"""100 questions written before any change (2026-12-19) about another made-up person: is the right memory found, is nothing unrelated added, does a
project's memory stay in its project? Wordings were chosen without looking at the concept table in memory_service.

    python -B benchmarks/memory_unseen.py [--encoder] [--verbose]

--encoder: with the local text encoder, as the app has it. No chat model, no network."""
from __future__ import annotations

import sqlite3, statistics, sys, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PERSON = {
    "landlord": "my landlord Mr Fernandes lives on the ground floor", "rent": "I pay 18,500 rupees for the flat every month", "aquarium": "I keep six guppies in a tank",
    "run": "I am training for the Pune half marathon", "knee": "my left knee hurts when I climb stairs", "night": "I work night shifts at the hospital", "niece": "my niece Tara turned four in August",
    "keyboard": "I type on a German keyboard", "spice": "I cannot handle spicy food", "loan": "my student loan ends in 2029", "bakery": "I want to open a small bakery one day",
    "chess": "my chess rating is 1450", "bike": "I ride a Royal Enfield Classic 350", "glasses": "I wear glasses with minus 3.5 on both eyes", "balcony": "my balcony gets sun only in the morning",
    "camera": "I shoot with a Canon R50", "flight": "I get sick on long bus rides", "thesis": "my thesis is about groundwater in Vidarbha", "grandma": "my grandmother only speaks Konkani",
    "tv": "our television is a 43 inch Sony", "backup": "I keep my backups on a drive in the office cupboard", "tea": "I gave up tea last winter", "tailor": "my tailor is Salim near the station",
    "budget": "I can spend about 25,000 on a new phone",
}
NEEDS = [  # (question, memory, words: shares a content word; meaning: does not)
    ("Who is my landlord?", "landlord"), ("On which floor does the owner of my flat stay?", "landlord"), ("How much rent do I pay?", "rent"), ("What does my apartment cost me monthly?", "rent"),
    ("How many fish do I have?", "aquarium"), ("What do my pets eat?", "aquarium"), ("Which race am I preparing for?", "run"), ("Make me a weekly jogging plan", "run"),
    ("Which of my legs is the bad one?", "knee"), ("Suggest exercises that are safe for my joints", "knee"), ("When do I work?", "night"), ("Help me fix my sleep schedule", "night"),
    ("How old is Tara?", "niece"), ("Gift idea for my brother's little girl", "niece"), ("Which keyboard layout do I use?", "keyboard"), ("Why are Y and Z swapped when I type?", "keyboard"),
    ("Suggest a mild curry for me", "spice"), ("What kind of food should I avoid?", "spice"), ("When is my loan paid off?", "loan"), ("In which year will I be debt free?", "loan"),
    ("What business do I dream of starting?", "bakery"), ("Which shop do I want to open?", "bakery"), ("What is my chess rating?", "chess"), ("How strong am I at chess?", "chess"),
    ("Which motorcycle do I have?", "bike"), ("How often should I change the engine oil of my bike?", "bike"), ("What power are my lenses?", "glasses"), ("Do I need glasses?", "glasses"),
    ("Which plants would grow on my balcony?", "balcony"), ("When does my balcony get light?", "balcony"), ("Which camera do I own?", "camera"), ("Recommend a lens for my photography", "camera"),
    ("Should I take the bus or the train to Goa?", "flight"), ("Do I get motion sickness?", "flight"), ("What is my thesis about?", "thesis"), ("What am I researching for my degree?", "thesis"),
    ("Which language does my grandmother speak?", "grandma"), ("How can I talk to my nani?", "grandma"), ("How big is our TV?", "tv"), ("Which screen do we have in the living room?", "tv"),
    ("Where are my backups?", "backup"), ("Where did I put the copy of my files?", "backup"), ("Do I still drink tea?", "tea"), ("Which hot drink did I quit?", "tea"),
    ("Who stitches my clothes?", "tailor"), ("What is the name of my tailor?", "tailor"), ("What is my budget for a phone?", "budget"), ("Which smartphone can I afford?", "budget"),
    ("मेरा मकान मालिक कौन है?", "landlord"), ("मैं हर महीने कितना किराया देता हूँ?", "rent"), ("मेरे पास कौन सी मोटरसाइकिल है?", "bike"), ("मेरे पास कौन सा कैमरा है?", "camera"),
    ("मेरी दादी कौन सी भाषा बोलती हैं?", "grandma"), ("मेरा कर्ज कब खत्म होगा?", "loan"), ("meri bhanji kitne saal ki hai", "niece"), ("mera tailor kaun hai", "tailor"),
    ("माझा घरमालक कोण आहे?", "landlord"), ("मी दर महिन्याला किती भाडे देतो?", "rent"), ("माझ्याकडे कोणता कॅमेरा आहे?", "camera"), ("माझा प्रबंध कशाबद्दल आहे?", "thesis"),
]
NOT = ["How do I boil an egg?", "Who painted the Mona Lisa?", "Explain how a loan works", "What is a half marathon?", "Why do knees crack?", "Best opening for white in chess", "How does a camera sensor work?",
       "Translate I am late into German", "What is the population of Pune?", "Write a limerick about a baker", "Who invented the television?", "What does groundwater mean?", "Is tea older than coffee?",
       "How many legs does a spider have?", "Give me a regex for an email address", "Why is the sky blue?", "Shorten this paragraph", "Do fish sleep?", "How do glasses correct vision?", "Compare rent and buy in general",
       "मछली कैसे साँस लेती है?", "चाय कैसे बनती है?", "What can I do with a CSV file?", "I need a name for my function that adds numbers", "Can you check my grammar: She have a cat", "Show me a table of prime numbers",
       "Please continue", "I do not understand your last point", "What is my IP address used for?", "How do I center a div?"]
# Said inside project "Orchid"; asked inside another project and outside any.
PROJECT = ["the launch date of Orchid is 14 March", "we agreed to use PostgreSQL", "the client wants the blue logo"]
PROJECT_ASKS = [("When is the launch?", 0), ("Which database did we pick?", 1), ("Which logo does the client want?", 2), ("What colour does the client prefer?", 2), ("What did we decide about the database?", 1)]


def service():
    from memory_service import MemoryService
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("CREATE TABLE memories(id INTEGER PRIMARY KEY,text TEXT UNIQUE,category TEXT,embedding BLOB,created REAL,updated REAL)")
    con.execute("CREATE TABLE studio_memories(id TEXT PRIMARY KEY,kind TEXT,project_id TEXT,title TEXT,content TEXT,provenance TEXT,created REAL,updated REAL,expires REAL,version INTEGER)")
    return MemoryService(con, threading.RLock())


def main():
    memory, verbose = service(), "--verbose" in sys.argv
    if "--encoder" in sys.argv:
        from knowledge_engine import LocalEmbedding
        folder = next(p for p in (Path(__file__).resolve().parents[2] / "Models" / "Embedding").rglob("vocab.txt")).parent
        model = LocalEmbedding(next(folder.rglob("*.onnx")), folder / "vocab.txt"); memory.encoder = lambda: model
    ids = {key: memory.state("remember that " + text)["id"] for key, text in PERSON.items()}
    inside = [memory.state(text, project="orchid")["id"] for text in PROJECT]
    took, missed, extra, wrong, leaks, unfound = [], [], 0, [], 0, []
    memory.relevant("do I own something blue", near=True)
    def ask(question, project=""):
        start = time.perf_counter(); found = [item["id"] for item in memory.relevant(question, project, near=True)]; took.append((time.perf_counter() - start) * 1000); return found
    for question, key in NEEDS:
        found = ask(question); extra += max(0, len(found) - 1)
        if ids[key] not in found: missed.append(question)
    for question in NOT:
        if found := ask(question): wrong.append((question, [k for k, v in ids.items() if v in found]))
    for question, number in PROJECT_ASKS:
        if inside[number] not in ask(question, "orchid"): unfound.append(question)
        for other in ("", "tulip"): leaks += bool(set(ask(question, other)) & set(inside))
    print(f"needed found {len(NEEDS) - len(missed)}/{len(NEEDS)}; other facts beside it {extra}; unrelated questions with a fact {len(wrong)}/{len(NOT)}; "
          f"in its project {len(PROJECT_ASKS) - len(unfound)}/{len(PROJECT_ASKS)}; leaks {leaks}/{2 * len(PROJECT_ASKS)}; median {statistics.median(took):.1f} ms, slowest {max(took):.1f} ms")
    if verbose:
        print("missed:", *missed, sep="\n  "); print("unrelated:", *wrong, sep="\n  "); print("not found in project:", unfound)


if __name__ == "__main__": main()
