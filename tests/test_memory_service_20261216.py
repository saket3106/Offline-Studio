"""One memory for chat, voice, Agent tasks and the PC assistant (Offline Studio 2.0 R4, Studio Live phase 7). Nothing touches the real PC."""
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import assistant_memory as am  # noqa: E402
from memory_service import MemoryService, ends, lines, subject  # noqa: E402


def service():
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("CREATE TABLE memories(id INTEGER PRIMARY KEY,text TEXT,category TEXT,embedding BLOB,created REAL,updated REAL)")
    con.execute("CREATE TABLE studio_memories(id TEXT PRIMARY KEY,kind TEXT,project_id TEXT,title TEXT,content TEXT,provenance TEXT,created REAL,updated REAL,expires REAL,version INTEGER DEFAULT 1)")
    return MemoryService(con, threading.RLock())


def found(memory, query, **kw):
    return [item["text"] for item in memory.relevant(query, **kw)]


class Rules(unittest.TestCase):
    def setUp(self):
        self.m = service()

    def test_a_newer_statement_replaces_the_older_one(self):
        self.m.state("remember that I live in Pune")
        new = self.m.state("Remember that I moved to Mumbai")
        self.assertEqual(len(new["replaced"]), 1)
        self.assertEqual(found(self.m, "which city do I live in?"), ["I moved to Mumbai"])
        self.assertEqual([i["status"] for i in self.m.items(everything=True)], ["active", "replaced"], "the older one is kept")
        back = self.m.state("remember that I live in Pune")
        self.assertFalse(back["duplicate"]); self.assertEqual(found(self.m, "which city do I live in?"), ["I live in Pune"])

    def test_my_phone_is_replaced_but_a_second_sister_is_not(self):
        self.m.state("my phone is a Pixel 8"); self.assertEqual(len(self.m.state("my phone is an iPhone 17")["replaced"]), 1)
        self.m.state("my sister is called Priya"); self.assertEqual(self.m.state("my second sister is called Anu")["replaced"], [])
        self.assertEqual(len(found(self.m, "what are my sisters called")), 2)

    def test_the_same_thing_twice_is_one_memory(self):
        self.m.state("remember that I am allergic to peanuts")
        self.assertTrue(self.m.state("I'm allergic to peanuts.")["duplicate"] or len(self.m.items()) == 1)
        self.assertFalse(self.m.state("I am not allergic to peanuts")["duplicate"], "the opposite is not the same")

    def test_time_limits(self):
        wednesday = time.mktime((2026, 12, 16, 10, 0, 0, 0, 0, -1))
        day = lambda text: time.strftime("%Y-%m-%d", time.localtime(ends(text, wednesday)))
        self.assertEqual(day("I am in Delhi until Friday"), "2026-12-18"); self.assertEqual(day("I work from home this week"), "2026-12-20")
        self.assertEqual(day("on leave till 5 January"), "2027-01-05"); self.assertEqual(day("no sugar for the next 3 days"), "2026-12-19")
        self.assertEqual(day("no calls today"), "2026-12-16"); self.assertIsNone(ends("my exam is on 5 May", wednesday))
        self.m.state("remember that I am in Delhi until Friday")
        with patch("memory_service.time.time", lambda now=time.time: now() + 9 * 86400):
            self.assertEqual(self.m.items(), []); self.assertEqual(self.m.items(everything=True)[0]["status"], "expired")

    def test_secrets_are_never_saved(self):
        for text in ("remember that my password is hunter2", "remember my card 4111 1111 1111 1111", "remember the api key sk-abcdefghijklmnop1234"):
            self.assertEqual(self.m.state(text)["reason"], "sensitive", text)
        self.assertEqual(self.m.items(), [])
        with self.assertRaises(ValueError):
            self.m.correct(self.m.state("my phone is a Pixel")["id"], "my password is hunter2")

    def test_projects_do_not_leak(self):
        self.m.state("the launch colour is green", project="one")
        self.assertEqual(found(self.m, "what is the launch colour", project="one"), ["The launch colour is green"])
        self.assertEqual(found(self.m, "what is my launch colour"), []); self.assertEqual(found(self.m, "what is my launch colour", project="two"), [])

    def test_both_old_stores_are_read_and_switched_off_ones_are_not(self):
        with self.m.con:
            self.m.con.execute("INSERT INTO memories VALUES(1,'Remember that my car is a Nexon','user instruction',NULL,1,1)")
            for ident, kind, off in (("a", "preference", False), ("b", "preference", True), ("c", "procedure", False)):
                self.m.con.execute("INSERT INTO studio_memories VALUES(?,?,?,?,?,?,1,1,NULL,1)", (ident, kind, "", "Units", f"Use metric units {ident}", json.dumps({"disabled": off})))
        self.assertEqual(found(self.m, "what is my car"), ["Use metric units a", "My car is a Nexon"])

    def test_standing_wishes_come_always_but_only_once_per_subject(self):
        self.m.state("Remember to keep answers short"); self.m.state("call me Sam"); self.m.state("answer in Hindi"); self.m.state("use metric units")
        self.assertEqual(len(found(self.m, "What is the capital of France?")), 3, "the name and two wishes")
        self.assertNotIn("Keep answers short", found(self.m, "x", preferences=9, covered=("answer length",)))
        self.m.state("I prefer long answers"); self.assertNotIn("Keep answers short", found(self.m, "x", preferences=9))

    def test_everything_on_request_and_the_budget(self):
        for n in range(12):
            self.m.state(f"my item number {'abcdefghijkl'[n]}x is in box {n}")
        self.assertGreater(len(found(self.m, "What do you know about me?")), 9)
        self.assertLessEqual(sum(i["tokens"] for i in self.m.relevant("where is my item", budget=40)), 40)

    def test_suggestions_need_the_users_own_words_and_a_yes(self):
        said = "well I am a nurse and I work nights, can you help me sleep"
        self.assertIsNone(self.m.propose("The user is a pilot", quote="I am a pilot", said=said))
        offer = self.m.propose("I am a nurse", quote="I am a nurse", said=said, chat="c1")
        self.assertEqual(self.m.items(), [], "nothing is used before the yes"); self.assertEqual(len(self.m.suggestions()), 1)
        self.assertIsNone(self.m.propose("I am a nurse", quote="I am a nurse", said=said), "asked once")
        self.m.confirm(offer["id"]); self.assertEqual(self.m.items()[0]["origin"], "inferred"); self.assertEqual(self.m.suggestions(), [])
        other = self.m.propose("I work nights", quote="I work nights", said=said, chat="c1"); self.m.refuse(other["id"])
        self.assertIsNone(self.m.propose("I work nights", quote="I work nights", said=said), "a no is remembered")
        third = self.m.propose("Help me sleep better", quote="can you help me sleep", said=said, chat="c1"); self.assertTrue(third)
        self.m.forget_chat("c1"); self.assertEqual(self.m.suggestions(), [])

    def test_correct_and_forget(self):
        ident = self.m.state("my shoe size is 9")["id"]
        self.m.correct(ident, "my shoe size is 10"); self.assertEqual(found(self.m, "what is my shoe size"), ["My shoe size is 10"])
        self.assertTrue(self.m.forget(ident)); self.assertFalse(self.m.forget(ident)); self.assertEqual(self.m.items(everything=True), [])

    def test_subjects(self):
        self.assertEqual(subject("my mother's birthday is 2 May"), "my mother's birthday"); self.assertEqual(subject("I'm vegan now"), "diet")
        self.assertEqual(subject("I like tea"), ""); self.assertEqual(subject("I work at Lotus"), "job")


class Recall(unittest.TestCase):
    def test_the_120_questions(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
        from memory_recall import run
        result = run()
        self.assertGreaterEqual(result["foundPercent"], 90, result); self.assertLess(result["unrelatedPercent"], 5, result)
        self.assertEqual(result["leaks"], 0); self.assertTrue(result["ownProject"])

    def test_another_person_the_rules_were_not_written_for(self):
        m = service()
        facts = ["my son Arjun is in class 7", "my flat number is 402", "I take metformin every morning", "my bike is a Royal Enfield", "I support Chennai Super Kings",
                 "my landlord is Mr Joshi", "I have a meeting with Neha on 22 December", "my website is built with Django", "I prefer window seats on trains", "the spare key is under the blue pot"]
        for text in facts:
            m.state("remember that " + text)
        asked = {"Which class is my son in?": 0, "Help Arjun with his homework": 0, "What's my flat number?": 1, "Which tablet do I take in the morning, metformin?": 2, "Which bike do I ride?": 3,
                 "What is my landlord's name?": 5, "When do I meet Neha?": 6, "What is my website built with?": 7, "Book a train, which seats do I like?": 8, "Where is my spare key?": 9, "मेरा बेटा कौन सी कक्षा में है?": 0}
        right = sum(any(facts[index][3:] in text for text in found(m, question)) for question, index in asked.items())
        self.assertGreaterEqual(right, 10, {q: found(m, q) for q in asked})
        for question in ("What is the capital of Japan?", "Explain gravity", "Who invented the bicycle?", "Write a haiku about winter", "What does a landlord do?"):
            self.assertEqual(found(m, question), [], question)


def audit(folder, rows):
    path = Path(folder) / "assistant_audit.jsonl"
    path.write_text("".join(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(at)), "tool": tool, "args": args, "status": status}) + "\n" for at, tool, args, status in rows), encoding="utf-8")
    return path


class Assistant(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)

    def rows(self, name, times, hours=0, tool="open_app", status="done"):
        key = "query" if tool == "play_music" else "name"
        return [(time.time() - 86400 * day - 3600 * hours - 60, tool, {key: name}, status) for day in range(1, times + 1)]

    def test_the_usual(self):
        path = audit(self.dir.name, self.rows("Spotify", 4) + self.rows("Excel", 3, hours=6) + self.rows("Word", 9, status="error") + self.rows("lofi beats", 3, tool="play_music"))
        step = lambda tool, value: [{"tool": tool, "args": {"query" if tool == "play_music" else "name": value}}]
        self.assertEqual(am.fill_usual(path, step("open_app", "usual"))[0][0]["args"], {"name": "Spotify"})
        self.assertEqual(am.fill_usual(path, step("play_music", "my usual music"))[0][0]["args"], {"query": "lofi beats"})
        self.assertEqual(am.fill_usual(path, step("open_app", "Notepad")), (step("open_app", "Notepad"), ""))
        self.assertEqual(am.fill_usual(path, step("open_app", "The Usual Suspects"))[1], "")

    def test_the_usual_asks_when_it_cannot_know(self):
        step = [{"tool": "open_app", "args": {"name": "usual"}}]
        steps, question = am.fill_usual(Path(self.dir.name) / "none.jsonl", step)
        self.assertEqual(steps, []); self.assertIn("What should I open?", question)
        steps, question = am.fill_usual(audit(self.dir.name, self.rows("Excel", 4) + self.rows("Word", 4)), step)
        self.assertEqual(steps, []); self.assertIn("Do you mean", question)

    def agent(self, cfg=None):
        from assistant_agent import AssistantAgent
        import pc_control
        host = SimpleNamespace(data_dir=self.dir.name, index=SimpleNamespace(resolve=lambda *a, **k: []))
        agent = AssistantAgent(host, pc_control.PCControl(app_index=host.index), lambda *_: None, lambda: cfg or {})
        agent.memory = service()
        return agent

    def ask(self, agent, text):
        run = agent.start(text)
        for _ in range(300):
            if run["status"] in ("done", "error", "cancelled"):
                break
            time.sleep(.01)
        return run

    def test_remember_and_forget_by_the_assistant(self):
        agent = self.agent()
        self.assertEqual(self.ask(agent, "remember that my editor is Notepad++")["reply"], "I'll remember that.")
        self.assertEqual(found(agent.memory, "open my editor"), ["My editor is Notepad++"])
        self.assertIn("It replaces", self.ask(agent, "please remember my editor is VS Code")["reply"])
        self.assertIn("no longer remember", self.ask(agent, "forget my editor")["reply"]); self.assertEqual(agent.memory.items(), [])
        self.assertIn("don't save passwords", self.ask(agent, "remember my password is hunter2")["reply"])

    def test_planning_sees_the_fact_and_makes_no_extra_call(self):
        agent = self.agent(); agent.memory.state("my editor is Sublime Text"); agent.memory.state("my sister's birthday is 5 March")
        seen = []
        engine = SimpleNamespace(chat_completion=lambda messages, **kw: seen.append(messages) or '{"steps": [], "reply": "ok"}')
        agent.engine_getter = lambda: engine
        with patch("assistant_actions.assistant_model_kw", lambda engine: {}):
            agent._model_plan("could you start my editor for me")
        self.assertEqual(len(seen), 1); self.assertIn("My editor is Sublime Text", seen[0][0]["content"]); self.assertNotIn("birthday", seen[0][0]["content"])

    def test_switched_off(self):
        agent = self.agent({"live_memory": "off"})
        self.assertIsNone(agent._memory()); self.assertIsNone(self.agent({"memory_service": "off"})._memory())

    def test_must_not_remember(self):
        memory = service()
        for text in ("do you remember the titanic", "I remember that day", "remember when we talked about cats", "what should I remember for the exam", "this reminds me of home", "I live in Pune",
                     "can you recall my last question", "he said remember the milk", "forget it", "never mind, forget that"):
            self.assertEqual(am.request(memory, text), "", text)
        self.assertEqual(memory.items(), [])


if __name__ == "__main__":
    unittest.main()
