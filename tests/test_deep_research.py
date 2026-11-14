"""Deep research: detailed requests read more pages and every page contributes fact sentences (2026-11-14)."""
import unittest

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
from intelligence_engine import DEFAULTS, citation_context, compact_query, deep_queries, fact_notes, fan_out, research_depth

QUERY = "Search the web and compare the iPhone 16 and the Google Pixel 9: battery capacity, display size, weight and launch price, in a table."


class DepthTests(unittest.TestCase):
    def test_detail_and_comparisons_are_deep(self):
        self.assertEqual(research_depth(QUERY), "deep")
        self.assertEqual(research_depth("Tell me everything about black holes"), "deep")
        self.assertEqual(research_depth("Give me a detailed overview of the Indian budget 2026"), "deep")
        self.assertEqual(research_depth("What is the capital of France?"), "standard")
        self.assertEqual(research_depth("weather in Pune"), "standard")

    def test_deep_queries_cover_each_item_and_price(self):
        cfg = {**DEFAULTS, "research_provider": "web", "research_max_queries": 6}
        from intelligence_engine import DEEP_LIMITS
        rows = deep_queries(QUERY, compact_query(QUERY), fan_out(QUERY, compact_query(QUERY), cfg))
        planned = [q for q, _ in rows[:DEEP_LIMITS["research_max_queries"]]]  # the app runs only this many
        self.assertIn("iPhone 16 launch price", planned)
        self.assertIn("Google Pixel 9 launch price", planned)
        self.assertEqual(len(rows), len({(q.casefold(), tuple(e or ())) for q, e in rows}))


class ForeignModelTests(unittest.TestCase):
    """Real app 20261114n read Pro/Fold/Pixel 10/iPhone 17 pages for 'iPhone 16 vs Pixel 9'."""
    ITEMS = ["iPhone 16", "Google Pixel 9"]

    def test_other_models_are_foreign(self):
        from intelligence_engine import foreign_model
        for title, url in [("Pixel 9 Pro Fold", "https://en.wikipedia.org/wiki/Pixel_9_Pro_Fold"),
                           ("iPhone 16 Pro Max vs. Pixel 9 Pro XL", "https://www.gsmarena.com/iphone_16_pro_max_vs_pixel_9_pro_xl"),
                           ("Google Pixel 10 vs Google Pixel 9: Price, Specs", "https://www.news18.com/tech/google-pixel-10-vs-google-pixel-9"),
                           ("Apple iPhone 17 vs iPhone 16 vs iPhone 16e", "https://www.moneycontrol.com/technology/apple-iphone-17-vs-i"),
                           ("IPhone XR", "https://en.wikipedia.org/wiki/IPhone_XR")]:
            self.assertTrue(foreign_model(self.ITEMS, {"title": title, "url": url}), title)

    def test_own_pages_are_kept(self):
        from intelligence_engine import foreign_model
        for title, url in [("Compare Google Pixel 9 vs. Apple iPhone 16 - GSMArena.com", "https://www.gsmarena.com/compare.php3?idPhone1=13219&idPhone2=13317"),
                           ("iPhone 16 - Technical Specifications - Apple", "https://www.apple.com/iphone-16/specs/"),
                           ("Pixel 9", "https://en.wikipedia.org/wiki/Pixel_9"),
                           ("Google Pixel 9 - Full phone specifications", "https://www.gsmarena.com/google_pixel_9-13219.php")]:
            self.assertFalse(foreign_model(self.ITEMS, {"title": title, "url": url}), title)
        self.assertFalse(foreign_model(["iPhone 16 Pro", "Pixel 9 Pro"], {"title": "iPhone 16 Pro vs Pixel 9 Pro", "url": "u"}))


class NotesTests(unittest.TestCase):
    def test_keeps_figures_drops_boilerplate(self):
        text = ("Cookie policy and terms of use apply here today. The iPhone 16 has a 6.1-inch display. "
                "Weight: 6.00 ounces (170 grams). Starting at $799 at launch. Sign up for our newsletter now.")
        notes = fact_notes(text, QUERY)
        self.assertIn("6.1-inch", notes)
        self.assertIn("$799", notes)
        self.assertNotIn("Cookie", notes)
        self.assertNotIn("newsletter", notes)
        self.assertLessEqual(len(fact_notes(text * 50, QUERY, limit=300)), 300)

    def test_deep_context_fits_twelve_pages(self):
        sources = [{"id": f"K{i:015d}", "url": f"https://example.com/{i}", "title": f"Page {i}", "fetchStatus": "FETCHED",
                    "excerpt": "The iPhone 16 battery is 3561 mAh and the Pixel 9 battery is 4700 mAh. " * 12} for i in range(12)]
        _, standard = citation_context(sources, budget=5200, query=QUERY)
        _, deep = citation_context(sources, budget=5600, query=QUERY, depth="deep")
        self.assertEqual(len(deep), 12)
        self.assertGreater(len(deep), len(standard))


if __name__ == "__main__":
    unittest.main()
