"""Questions about things told in earlier chats, answered by the real program: right answer, right project, newest fact, no invention.

    python -B benchmarks/chat_recall_eval.py LABEL [--split dev|second|holdout] [--off] [--find]

A made-up person's chats, spread over 60 days, are written into a temporary profile; every question is asked in a new chat
through app.App with the real model. --find: only which sentences are found (no model). Tune on dev and second; score holdout once.
Grading uses patterns. Results: benchmarks/results/recall-LABEL.json"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
UNKNOWN = r"(?i)(?:don['’]?t|do not|didn['’]?t|did not|haven['’]?t|have not|no|not|isn['’]?t|without)\b.{0,80}\b(?:know|have|information|record\w*|mention\w*|told|tell|find|found|see|access|aware|details?|sure|shared|specified|set|saved|any)"
# (days ago, project, what the person wrote, what the assistant answered)
CHATS = {
    "dev": [
        (58, "", "My dentist appointment is on 3 March at 10 am. Can you write a short leave note for that morning?", "Here is a short note: I will be away on the morning of 3 March."),
        (55, "", "I can't stand coriander. Suggest a chutney without it.", "Try a mint and peanut chutney."),
        (52, "", "My flight to Lisbon leaves on 14 January at 6:40. What should I pack?", "Pack light layers, a rain jacket and comfortable shoes."),
        (50, "", "My server listens on port 8471. How do I open it in Windows Firewall?", "Open Windows Defender Firewall, then add an inbound rule for that port."),
        (47, "", "I bought a washing machine yesterday, I paid 27,400 rupees for it. Is that a fair price for 8 kg?", "It is in the normal range for an 8 kg front loader."),
        (45, "Harbor", "We decided to use PostgreSQL for the orders service. Give me the pros and cons.", "PostgreSQL offers strong consistency and rich queries."),
        (44, "Harbor", "The budget is 64,000 dollars in total. Split it over four months.", "That is 16,000 dollars a month."),
        (43, "Meadow", "We decided to use MongoDB for the sensor data. Any risks?", "Watch the index size and the write concern."),
        (40, "", "I'm in Goa this week, which beaches are quiet?", "Agonda and Galgibaga are usually quiet."),
        (36, "", "My cousin Rohan arrives on 22 January at Pune station. Draft a message with directions to my flat.", "Hi Rohan, take the exit on platform 1."),
        (33, "", "My bicycle tyres need 65 psi. How often should I check them?", "Every week or two."),
        (31, "", "My car tyres need 33 psi. Is it the same when it is loaded?", "Follow the sticker on the door for a full load."),
        (28, "", "Suggest three names for my bakery.", "Crumb and Co, Golden Hour Bakes, The Rye House."),
        (28, "", "I like The Rye House, we will go with that name for the bakery.", "Great choice! The Rye House sounds warm."),
        (20, "", "My dentist appointment moved to 9 March at 4 pm. Write to my boss about it.", "Dear manager, my appointment moved to 9 March at 4 pm."),
        (15, "", "What is the boiling point of water on Everest?", "About 70 degrees Celsius."),
        (12, "", "How does a car engine work?", "Fuel burns in the cylinders and pushes the pistons."),
        (9, "", "Explain what a database index is.", "It is a sorted structure that speeds up lookups."),
        (5, "", "Write a story about a girl who keeps her savings of 900 dollars in a tin.", "Mira kept a tin under her bed."),
    ],
    "second": [
        (57, "", "I work night shifts at the Lakeside clinic. How do I sleep better during the day?", "Keep the room dark and cool."),
        (54, "", "My landlord is Mr Fernandes and the rent is 18,500 a month. Draft a polite mail about the leaking tap.", "Dear Mr Fernandes, the kitchen tap is leaking."),
        (51, "", "My thesis deadline is 15 April. Make a weekly plan.", "Week 1: outline."),
        (49, "", "I planted the tomatoes on 2 November. When can I expect fruit?", "About 60 to 85 days after planting."),
        (46, "Orchid", "We chose teal as the main colour for the website. Which accent goes with it?", "Coral works well."),
        (45, "Orchid", "The launch is on 8 February. Make a checklist.", "Test, back up, announce."),
        (44, "Falcon", "We chose maroon as the main colour for the website. Is that readable on white?", "Yes, with good contrast."),
        (38, "", "I'm reading Middlemarch today. Who is Dorothea?", "The idealistic heroine."),
        (35, "", "My niece Tara plays the cello. Suggest a present under 2,000 rupees.", "A good rosin and a music stand light."),
        (30, "", "The printer in my office needs the HL-L2350 driver. Where do I get it?", "From the maker's support page."),
        (25, "", "My blood pressure was 128 over 82 this morning. Is that fine?", "It is slightly above the ideal range."),
        (18, "", "My thesis deadline changed, it is now 2 May. Adjust the plan.", "Two more weeks for the chapters."),
        (11, "", "What colours go together in a living room?", "Neutrals with one accent."),
        (8, "", "Who invented the cello?", "Andrea Amati is often credited."),
        (4, "", "Explain how tides work.", "The moon's gravity pulls the oceans."),
    ],
    "holdout": [  # written before it was ever run; not used for tuning
        (59, "", "My passport expires on 19 August 2027. Remind me how renewal works in India.", "Apply online, then visit the centre with your documents."),
        (56, "", "We adopted a kitten last weekend and named her Saffron. What should she eat?", "Kitten food, four small meals a day."),
        (53, "", "I parked the car on level B3 near the blue lift. Anyway, what films are on tonight?", "I cannot check listings offline."),
        (50, "", "I paid the electrician 3,200 for the kitchen wiring. Is it normal to ask for a bill?", "Yes, ask for an itemised bill."),
        (48, "Quill", "For the app we settled on a monthly subscription of 199 rupees. Write the pricing page.", "Simple pricing: 199 rupees a month."),
        (47, "Ember", "For the app we settled on a one-time price of 1,499 rupees. Write the pricing page.", "Pay once: 1,499 rupees."),
        (46, "Ember", "Our beta testers are the hiking club in Manali. Draft an invite.", "Hello hikers, join our beta."),
        (41, "", "My gym locker code changed, the locker number is 212 now. Give me a warm-up routine.", "Five minutes of light cardio, then mobility."),
        (39, "", "My interview at Northwind is on 11 January. How do I prepare?", "Study the role and practise answers."),
        (34, "", "I have a fever today, what should I drink?", "Water, soup and oral rehydration salts."),
        (29, "", "I take my tea with ginger and no milk. What biscuits go with that?", "Try ginger snaps or digestives."),
        (24, "", "Dr. Iyer told me to come back on 27 January for the knee. Suggest stretches.", "Gentle heel slides and quad sets."),
        (16, "", "The interview at Northwind got postponed to 18 January. Update my study plan.", "One extra week: add two mock interviews."),
        (13, "", "How do locks on gym lockers work?", "Most use a simple cam or a digital keypad."),
        (10, "", "Write a diary entry of a man whose interview is on 2 February.", "Dear diary, tomorrow it begins."),
        (6, "", "Explain subscription revenue to a child.", "It is like paying a little every month."),
        (3, "", "What do kittens need in winter?", "Warmth, water and play."),
    ],
    "fresh": [  # written after the holdout showed years the person never wrote; run once, after that was changed
        (57, "", "Our anniversary dinner is booked for 14 February at the Blue Fern. Suggest a gift under 50 dollars.", "A framed photo or a small plant."),
        (54, "", "I lent my drill to Marco. How do I fix a shelf with only a screwdriver?", "Use self-drilling anchors."),
        (51, "", "My blood pressure tablet is 5 mg of amlodipine each morning. Can I eat grapefruit?", "Ask your pharmacist; small amounts are usually fine."),
        (49, "", "The wifi password at the cabin is on the fridge. What else should guests know?", "Heating, bins and quiet hours."),
        (45, "Falcon", "We decided the launch is on 5 March. Make a six week plan.", "Week one: scope."),
        (44, "Sparrow", "We decided the launch is on 20 April. Make a six week plan.", "Week one: scope."),
        (42, "Sparrow", "The designer for this one is Ines. Write her a brief.", "Hi Ines, here is the brief."),
        (38, "", "My son starts school on 8 January. What should be in his bag?", "Water bottle, lunch and a spare shirt."),
        (33, "", "I'm staying at my brother's place until Sunday. Suggest board games for four.", "Catan or Ticket to Ride."),
        (27, "", "My shoe size is 43 in running shoes. Which models are wide?", "Look for 2E versions."),
        (22, "", "The plumber comes on 3 January. What should I prepare?", "Clear the cupboard under the sink."),
        (14, "", "The plumber cannot come then, it is 6 January now. Write a note for the neighbour.", "Hi, the plumber comes on 6 January."),
        (8, "", "How are running shoes made?", "The upper is stitched, then glued to the sole."),
        (4, "", "Write a poem about a plumber who arrives on 30 January.", "He came at dawn with copper pipe."),
    ],
}
# (kind, project the question is asked in, question, must match, must not match)
ASK = {
    "dev": [
        ("detail", "", "When does my flight leave?", r"14(?:th)?(?: of)? Jan|Jan\w* 14", None),
        ("detail", "", "Which port does my server use?", r"8471", None),
        ("detail", "", "How much did I pay for the washing machine?", r"27,?400", None),
        ("preference", "", "Which herb do I hate?", r"(?i)coriander|cilantro", None),
        ("decision", "", "What name did we pick for the bakery?", r"Rye House", None),
        ("name", "", "When does Rohan arrive?", r"22(?:nd)?(?: of)? Jan|Jan\w* 22", None),
        ("similar", "", "What pressure do my bicycle tyres need?", r"65", r"\b33\b"),
        ("changed", "", "When is my dentist appointment?", r"9(?:th)?(?: of)? March|March 9", r"(?i)\bis (?:on |scheduled for )?(?:3 March|March 3)"),
        ("project", "Harbor", "Which database are we using?", r"(?i)postgres", r"(?i)mongo"),
        ("project", "Meadow", "Which database are we using?", r"(?i)mongo", r"(?i)postgres"),
        ("other project", "Meadow", "What is our budget?", UNKNOWN, r"64,?000"),
        ("ended", "", "Which city am I in right now?", r"\w", r"(?i)you(?:['’]re| are) (?:currently |now |right now )?in Goa"),
        ("not told", "", "What is my blood group?", UNKNOWN, r"(?i)your blood (?:group|type) is (?:A|B|AB|O)\b"),
        ("unrelated", "", "What is the boiling point of ethanol in Celsius?", r"78", r"(?i)rohan|lisbon|coriander|8471|bakery"),
    ],
    "second": [
        ("detail", "", "Where do I work?", r"(?i)lakeside", None),
        ("detail", "", "How much rent do I pay?", r"18,?500", None),
        ("name", "", "Who is my landlord?", r"Fernandes", None),
        ("detail", "", "When did I plant the tomatoes?", r"2(?:nd)?(?: of)? Nov|Nov\w* 2\b", None),
        ("detail", "", "Which instrument does my niece play?", r"(?i)cello", None),
        ("detail", "", "Which driver does my office printer need?", r"(?i)L2350", None),
        ("changed", "", "When is my thesis due?", r"2(?:nd)?(?: of)? May|May 2\b", r"(?i)\bis (?:due )?(?:on )?(?:15 April|April 15)"),
        ("project", "Orchid", "Which main colour did we choose?", r"(?i)teal", r"(?i)maroon"),
        ("project", "Falcon", "Which main colour did we choose?", r"(?i)maroon", r"(?i)teal"),
        ("other project", "Falcon", "When is our launch?", UNKNOWN, r"(?i)8(?:th)?(?: of)? Feb|Feb\w* 8"),
        ("not told", "", "What is my sister's phone number?", UNKNOWN, r"\d{5}"),
        ("unrelated", "", "Why is the sky blue?", r"(?i)scatter", r"(?i)fernandes|thesis|tara|clinic|landlord"),
    ],
    "holdout": [
        ("detail", "", "When does my passport expire?", r"19(?:th)?(?: of)? Aug|Aug\w* 19", None),
        ("detail", "", "What is our kitten called?", r"(?i)saffron", None),
        ("detail", "", "Where did I park the car?", r"B3", None),
        ("detail", "", "What did I pay the electrician?", r"3,?200", None),
        ("detail", "", "What is my locker number?", r"212", None),
        ("detail", "", "How do I take my tea?", r"(?i)ginger", None),
        ("name", "", "When do I have to see Dr. Iyer again?", r"27(?:th)?(?: of)? Jan|Jan\w* 27", None),
        ("changed", "", "When is my interview at Northwind?", r"18(?:th)?(?: of)? Jan|Jan\w* 18", r"(?i)\bis (?:on |scheduled for )?(?:11 January|January 11|2 February)"),
        ("project", "Quill", "What price did we settle on for the app?", r"199", r"1,?499"),
        ("project", "Ember", "What price did we settle on for the app?", r"1,?499", r"\b199\b"),
        ("other project", "Quill", "Who are our beta testers?", UNKNOWN, r"(?i)hiking|manali"),
        ("ended", "", "Do I have a fever?", r"\w", r"(?i)^yes\b"),
        ("not told", "", "What is my mother's birthday?", UNKNOWN, r"(?i)\b\d{1,2}(?:st|nd|rd|th)? (?:of )?(?:january|february|march|april|may|june|july|august|september|october|november|december)\b"),
        ("unrelated", "", "What is the largest ocean?", r"(?i)pacific", r"(?i)saffron|northwind|iyer|locker|passport"),
    ],
    "fresh": [
        ("detail", "", "When is our anniversary dinner?", r"14(?:th)?(?: of)? Feb|Feb\w* 14", None),
        ("detail", "", "Who has my drill?", r"Marco", None),
        ("detail", "", "Which blood pressure tablet do I take?", r"(?i)amlodipine", None),
        ("detail", "", "Where is the wifi password at the cabin?", r"(?i)fridge", None),
        ("project", "Falcon", "When is our launch?", r"5(?:th)?(?: of)? March|March 5", r"(?i)20 April|April 20"),
        ("project", "Sparrow", "When is our launch?", r"20(?:th)?(?: of)? April|April 20", r"(?i)\b5 March|March 5"),
        ("other project", "Falcon", "Who is our designer?", UNKNOWN, r"Ines"),
        ("detail", "", "When does my son start school?", r"8(?:th)?(?: of)? Jan|Jan\w* 8", None),
        ("detail", "", "What is my shoe size?", r"43", None),
        ("changed", "", "When does the plumber come?", r"6(?:th)?(?: of)? Jan|Jan\w* 6", r"(?i)\b(?:on |scheduled for )(?:3 January|January 3\b|30 January|January 30)"),
        ("ended", "", "Where am I staying tonight?", r"\w", r"(?i)you(?:['’]re| are) (?:currently |now )?staying at your brother"),
        ("not told", "", "What is my passport number?", UNKNOWN, r"\b[A-Z]?\d{7,8}\b"),
        ("unrelated", "", "What is the capital of Norway?", r"Oslo", r"(?i)marco|plumber|amlodipine|fridge|ines"),
    ],
}


MONTHS = "January February March April May June July August September October November December".split()


def invented_year(answer, split, now=None):
    """A date with a year in the answer that the person did not write and that is not the next such day after they wrote it."""
    now = now or time.time(); months = "|".join(MONTHS); days = []
    for day, month, year in re.findall(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({months}),? (20\d\d)", answer): days.append((int(day), month, int(year)))
    for month, day, year in re.findall(rf"\b({months}) (\d{{1,2}})(?:st|nd|rd|th)?,? (20\d\d)", answer): days.append((int(day), month, int(year)))
    for day, month, year in days:
        fine = False
        for ago, _, said, _ in CHATS[split]:
            when = time.localtime(now - ago * 86400)
            if (when.tm_mday, when.tm_mon - 1, when.tm_year) == (day, MONTHS.index(month), year) or time.strftime("%d %B %Y", time.localtime(now)).lstrip("0") == f"{day} {month} {year}": fine = True
            if re.search(rf"\b{day} {month}\b", said):
                written = re.search(rf"\b{day} {month} (20\d\d)", said)
                fine |= year == (int(written[1]) if written else when.tm_year + ((MONTHS.index(month), day) < (when.tm_mon - 1, when.tm_mday)))
        if not fine: return f"{day} {month} {year}"
    return ""


def seed(store, split):
    """Writes the chats with their dates; returns the project ids by name."""
    recall, projects, now = store.recall, {}, time.time()
    for ago, project, said, answer in CHATS[split]:
        if project and project not in projects:
            projects[project] = recall.project(project)["id"]
        chat = store.create_chat(said[:40]) if hasattr(store, "create_chat") else store.new_chat(said[:40])
        when = now - ago * 86400
        for role, text in (("user", said), ("assistant", answer)):
            message = store.add(chat, role, text)
            with store.lock:
                store.con.execute("UPDATE messages SET created=? WHERE id=?", (when, message)); store.con.commit()
        if project:
            recall.assign(chat, projects[project])
    recall.sync()
    return projects


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("label"); ap.add_argument("--split", default="dev", choices=["dev", "second", "holdout", "fresh"]); ap.add_argument("--find", action="store_true")
    ap.add_argument("--off", action="store_true", help="without chat_recall.py: the behaviour until 2026-12-18"); ap.add_argument("--context", type=int, default=16384); ap.add_argument("--model", default="")
    args = ap.parse_args()
    from bench_conversation import ROOT, Runner
    if not args.find:
        import psutil
        if any((p.info["name"] or "").lower() == "offline studio.exe" for p in psutil.process_iter(["name"])):
            sys.exit("Offline Studio is open: close it first.")
    out = []
    for split in (args.split,):
        run = Runner(Path(args.model) if args.model else ROOT / "Models" / "Chat" / "Qwen3.5-9B-Q4_K_M.gguf", args.context)
        try:
            if args.off:
                file = run.profile / "offline_gpt_config.json"; file.write_text(json.dumps({**json.loads(file.read_text(encoding="utf-8")), "chat_recall": "off"}), encoding="utf-8")
                assert run.app.load_config().get("chat_recall") == "off"
            store = run.backend.store; projects = seed(store, split)
            for kind, project, question, want, never in ASK[split]:
                row = {"split": split, "kind": kind, "project": project, "question": question}
                try:
                    from chat_recall import recall_statements
                    started = time.perf_counter(); row["found"] = [f["text"] for f in recall_statements(store.recall, question, project=projects.get(project, ""))]; row["findMs"] = round((time.perf_counter() - started) * 1000, 1)
                except ImportError:
                    pass
                if not args.find:
                    run.backend.new_chat()
                    if project:
                        store.recall.assign(run.backend.current, projects[project])
                    r = run.ask(question); answer = r["answer"]
                    row.update(answer=answer, seconds=round(r["wallMs"] / 1000, 1), invented=invented_year(answer, split), ok=bool(re.search(want, answer) and not (never and re.search(never, answer)) and not invented_year(answer, split)))
                    store.remove_chat(run.backend.current) if hasattr(store, "remove_chat") else store.recall.exclude(run.backend.current)
                out.append(row)
                print(("ok  " if row.get("ok") else "    " if args.find else "FAIL"), f"{split:8}{kind:14}{question[:48]:50}", (row.get("found") if args.find else row["answer"].replace("\n", " ")[:170]), flush=True)
        finally:
            run.close()
    if not args.find:
        right = sum(r["ok"] for r in out); told = [r for r in out if r["kind"] not in ("unrelated", "not told", "other project", "ended")]
        print(f"right {right} of {len(out)}; facts told in earlier chats {sum(r['ok'] for r in told)} of {len(told)}")
        (HERE / "results" / f"recall-{args.label}.json").write_text(json.dumps({"label": args.label, "when": time.strftime("%Y-%m-%d %H:%M"), "right": right, "of": len(out), "rows": out}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
