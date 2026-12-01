"""Web comparisons: one search per compared item and a side-by-side table instruction (2026-11-14)."""
import unittest

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
from intelligence_engine import citation_context, comparison_items, fan_out, interleave_by_search, item_on_topic, page_blocks

CFG = {"research_provider": "web", "research_max_queries": 3}


class ComparisonItemTests(unittest.TestCase):
    def test_common_phrasings(self):
        cases = {
            "Search the web and compare the iPhone 16 and Google Pixel 9 specs: display, chip, battery, cameras.": ["iPhone 16", "Google Pixel 9"],
            "iPhone 16 vs Pixel 9": ["iPhone 16", "Pixel 9"],
            "Ryzen 7 7800X3D versus Core i7-14700K for gaming?": ["Ryzen 7 7800X3D", "Core i7-14700K"],
            "what is the difference between TCP and UDP": ["TCP", "UDP"],
            "compare Python, Go and Rust performance": ["Python", "Go", "Rust"],
            "should I buy the Galaxy S24 or the Pixel 8?": ["Galaxy S24", "Pixel 8"],
            "look up on the web: Honda City vs Hyundai Verna mileage": ["Honda City", "Hyundai Verna"],
        }
        for text, expected in cases.items():
            self.assertEqual(comparison_items(text), expected, text)

    def test_non_comparisons(self):
        for text in ("search the web for the latest iPhone news", "tell me about rainbows", "is it raining in Pune",
                     "compare them", "tea or coffee", "write a poem about the sea and the sky"):
            self.assertEqual(comparison_items(text), [], text)


class FanOutTests(unittest.TestCase):
    def test_each_item_gets_its_own_search(self):
        queries = fan_out("compare the iPhone 16 and Pixel 9 specs", "iPhone 16 Pixel 9 specifications", CFG)
        self.assertEqual(queries, [("iPhone 16 Pixel 9 specifications", None), ("iPhone 16 specifications", None), ("Pixel 9 specifications", None)])
        self.assertEqual(len(fan_out("compare A1, B2 and C3 prices", "A1 B2 C3 price", CFG)), 3)  # capped by research_max_queries

    def test_other_questions_unchanged(self):
        self.assertEqual(fan_out("rainbows", "rainbows", CFG)[1][0], "list of rainbows")


class InstructionTests(unittest.TestCase):
    SOURCES = [{"id": "Kabc", "title": "Spec sheet", "url": "https://example.com/a", "excerpt": "Battery 4700 mAh.", "fetchStatus": "FETCHED"}]

    def test_table_requested_only_for_comparisons(self):
        context, used = citation_context(self.SOURCES, query="compare the iPhone 16 and Pixel 9 battery in a table")
        self.assertIn("Markdown table with one column per item (iPhone 16, Pixel 9)", context)
        self.assertIn("main camera is not ultrawide", context)
        self.assertEqual(used, ["Kabc"])
        plain, _ = citation_context(self.SOURCES, query="how big is the Pixel 9 battery")
        self.assertNotIn("Markdown table", plain)
        self.assertNotIn("Markdown table", citation_context(self.SOURCES)[0])
        prose, _ = citation_context(self.SOURCES, query="compare the iPhone 16 and Pixel 9 battery without a table")
        table, _ = citation_context(self.SOURCES, query="compare the iPhone 16 and Pixel 9 battery")
        self.assertIn("Markdown table with one column per item (iPhone 16, Pixel 9)", table)
        self.assertIn("do NOT write a table", prose)
        self.assertIn("### How they compare", prose)


class EvidenceTests(unittest.TestCase):
    def test_instruction_comes_after_the_sources(self):
        context, _ = citation_context(InstructionTests.SOURCES, query="iPhone 16 vs Pixel 9 battery")
        self.assertGreater(context.index("Markdown table"), context.index("[End of source 1]"))

    def test_spec_table_rows_survive_as_blocks(self):
        text = "Display\n6.1 inches\nBattery\n3561 mAh\nChip\nA18\n" + "A long paragraph of prose that easily exceeds forty characters."
        blocks = page_blocks(text)
        self.assertIn("Battery · 3561 mAh", blocks[0])
        self.assertEqual(blocks[1], "A long paragraph of prose that easily exceeds forty characters.")
        self.assertEqual(page_blocks("ok\n\nno"), [])

    def test_per_item_page_is_on_topic(self):
        items = ["iPhone 16", "Pixel 9"]
        self.assertTrue(item_on_topic(items, "Google Pixel 9 - Full phone specifications"))
        self.assertTrue(item_on_topic(items, "Apple iPhone 16 specs"))
        self.assertFalse(item_on_topic(items, "Samsung Galaxy S24 review"))
        # Measured 2026-11-14: substring matching let a Pixel 10 page through as a Pixel 9 source.
        self.assertFalse(item_on_topic(items, "Pixel 10 - Wikipedia. Launched in 2019 the Pixel line"))


class SourceSubjectTests(unittest.TestCase):
    def test_single_item_pages_are_labelled(self):
        from intelligence_engine import source_subject
        items = ["iPhone 16", "Pixel 9"]
        self.assertIn("about Pixel 9 only", source_subject(items, "Google Pixel 9 - Full phone specifications"))
        self.assertEqual(source_subject(items, "Compare Google Pixel 9 vs. Apple iPhone 16"), " · compares iPhone 16 and Pixel 9")
        self.assertEqual(source_subject(items, "Pixel 10 review"), "")
        self.assertEqual(source_subject(items, "Google Pixel 9 Pro XL specs"), "")
        self.assertIn("about Galaxy S24 Ultra only", source_subject(["Galaxy S24 Ultra", "iPhone 16 Pro"], "Samsung Galaxy S24 Ultra specs"))
        self.assertEqual(source_subject([], "Pixel 9"), "")

    def test_label_reaches_the_context(self):
        source = {"id": "Kp9", "title": "Google Pixel 9 - Full phone specifications", "url": "https://example.com/p9",
                  "excerpt": "6.3 inches · 4700 mAh", "fetchStatus": "FETCHED"}
        context, _ = citation_context([source], query="compare the iPhone 16 and Pixel 9 battery")
        self.assertIn("about Pixel 9 only", context)


class InterleaveTests(unittest.TestCase):
    def test_round_robin_across_searches(self):
        rows = [{"url": u, "searchQuery": q} for q, u in
                [("both", "a"), ("both", "b"), ("both", "c"), ("one", "d"), ("one", "a"), ("two", "e")]]
        self.assertEqual(interleave_by_search(rows), ["a", "d", "e", "b", "c"])
        self.assertEqual(interleave_by_search([]), [])


if __name__ == "__main__":
    unittest.main()
