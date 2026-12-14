"""A file request that points back ("export this table to Excel") is made from the previous answer, not written anew.
Found by the 2026-12-14 installed battery: the export of an Indian-states table came back as invented energy data."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from document_tools import has_markdown_table, read_table, refers_to_previous_answer

STATES = ("## Top 5 Largest Indian States by Area\n\n| Rank | State | Area (sq km) | Capital |\n| :--- | :--- | :--- | :--- |\n"
          "| 1 | Rajasthan | 342,239 | Jaipur |\n| 2 | Madhya Pradesh | 308,245 | Bhopal |\n| 3 | Maharashtra | 307,713 | Mumbai |\n")


class Spotting(unittest.TestCase):
    def test_back_references_and_new_topics(self):
        for text in ("Export this table to Excel.", "turn it into slides", "save the answer above as a PDF", "make a presentation of this",
                     "Create an Excel sheet from the table above", "put these numbers in a spreadsheet", "export to pdf", "Make it a word document"):
            self.assertTrue(refers_to_previous_answer(text), text)
        for text in ("Create a presentation about this year's sales", "Create an Excel sheet to track my monthly budget.",
                     "make a powerpoint about dogs", "create a spreadsheet of this month expenses", "Create a 10 slide pitch deck for a startup"):
            self.assertFalse(refers_to_previous_answer(text), text)
        self.assertTrue(has_markdown_table(STATES))
        self.assertFalse(has_markdown_table("Rajasthan is the largest state | by area."))


class Engine:
    def __init__(self):
        self.calls = []

    def ensure_chat(self, *args):
        return "Qwen"

    def chat_completion(self, messages, **kw):
        self.calls.append(messages)
        return "# Deck\n\n# Rajasthan\n- 342,239 sq km\n\n# Madhya Pradesh\n- 308,245 sq km\n"


class TheWorker(unittest.TestCase):
    def run_worker(self, text, ext, previous):
        import app
        engine, out = Engine(), []
        with tempfile.TemporaryDirectory() as folder, patch.object(app, "DATA_DIR", Path(folder)):
            worker = app.CreateDocumentWorker("", text, ext, engine)
            worker.previous_answer = previous
            worker.done.connect(out.append)
            worker.failed.connect(lambda e: out.append("FAILED " + e))
            worker.run()
            result = json.loads(out[0]) if out and not out[0].startswith("FAILED") else {"error": out}
            table = read_table(result["path"]) if result.get("path", "").endswith(".xlsx") else None
        return engine, result, table

    def test_an_excel_export_saves_the_previous_table_without_the_model(self):
        engine, result, table = self.run_worker("Export this table to Excel.", ".xlsx", STATES)
        self.assertEqual(engine.calls, [])
        self.assertEqual([r["State"] for r in table["rows"][:3]], ["Rajasthan", "Madhya Pradesh", "Maharashtra"])
        self.assertEqual(table["rows"][0]["Area (sq km)"], 342239)

    def test_a_deck_from_the_previous_answer_gives_it_to_the_model(self):
        engine, result, _ = self.run_worker("turn it into slides", ".pptx", STATES)
        self.assertEqual(len(engine.calls), 1)
        self.assertIn("Rajasthan | 342,239", engine.calls[0][-1]["content"])
        self.assertTrue(result["path"].endswith(".pptx"))

    def test_without_a_back_reference_the_app_passes_nothing(self):
        import app

        class Store:
            def messages(self, cid):
                return [("user", "table please", ""), ("assistant", STATES, ""), ("user", "now this", "")]
        fake = type("A", (), {"current": "c1", "store": Store()})()
        self.assertEqual(app.App.previous_answer_for(fake, "Export this table to Excel."), STATES)
        self.assertEqual(app.App.previous_answer_for(fake, "make a powerpoint about dogs"), "")

    def test_a_bare_table_is_named_after_the_question(self):
        import app
        from document_tools import title_from_request
        bare = STATES.split("\n\n", 1)[1]

        class Store:
            def messages(self, cid):
                return [("user", "Give me a table of the 5 largest Indian states by area with their capital.", ""), ("assistant", bare, ""),
                        ("user", "Export this table to Excel.", "")]
        fake = type("A", (), {"current": "c1", "store": Store()})()
        self.assertTrue(app.App.previous_answer_for(fake, "Export this table to Excel.").startswith("# 5 largest Indian states by area\n\n| Rank"))
        self.assertEqual(title_from_request("list of top 10 rivers in India, with length"), "Top 10 rivers in India")
        engine, result, table = self.run_worker("Export this table to Excel.", ".xlsx", bare)  # no heading at all: never a table row as the name
        self.assertNotIn("|", Path(result["path"]).name)
        self.assertEqual(table["rows"][0]["State"], "Rajasthan")


if __name__ == "__main__":
    unittest.main()
