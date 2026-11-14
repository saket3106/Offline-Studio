"""The assistant knows the user's date, country, time zone and currency from this PC (2026-11-14)."""
import datetime
import unittest
from unittest import mock

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
import intelligence_engine as engine
from intelligence import user_context_line, user_locale

INDIA = {"iso": "IN", "country": "India", "zone": "IST", "utcOffset": "UTC+05:30", "currency": "INR", "symbol": "₹"}


class ContextLineTests(unittest.TestCase):
    def test_line_names_date_place_zone_currency(self):
        line = user_context_line(INDIA, datetime.date(2026, 11, 14))
        self.assertIn("Today is Saturday, 14 November 2026.", line)
        self.assertIn("The user is in India; local time zone IST (UTC+05:30).", line)
        self.assertIn("INR, ₹", line)

    def test_unknown_country_still_gives_date_and_offset(self):
        line = user_context_line({"utcOffset": "UTC+01:00"}, datetime.date(2026, 1, 2))
        self.assertIn("Friday, 2 January 2026", line)
        self.assertIn("UTC+01:00", line)
        self.assertNotIn("currency", line)

    def test_locale_reads_this_pc(self):
        locale = user_locale(refresh=True)
        self.assertRegex(locale["utcOffset"], r"^UTC[+-]\d\d:\d\d$")


class LocalSearchTests(unittest.TestCase):
    CFG = {**engine.DEFAULTS, "research_provider": "web", "research_max_queries": 8}

    def queries(self, text):
        base = engine.compact_query(text)
        rows = engine.fan_out(text, base, self.CFG)
        if engine.research_depth(text) == "deep":
            rows = engine.deep_queries(text, base, rows)
        return [row[0] for row in rows]

    def test_local_questions_add_the_users_country(self):
        with mock.patch.object(engine, "user_country", return_value="India"):
            self.assertIn("petrol price in India today per litre", self.queries("what is the price of petrol today"))
            self.assertTrue(any(q.endswith("India step by step guide") for q in self.queries("how do I apply for passport renewal online")))
            compare = self.queries("Search the web and compare the iPhone 16 and the Google Pixel 9: weight and launch price, in a table.")
            self.assertIn("iPhone 16 launch price", compare)
            self.assertIn("Google Pixel 9 price in India", compare)

    def test_other_places_and_general_facts_stay_global(self):
        with mock.patch.object(engine, "user_country", return_value="India"):
            self.assertNotIn("India", " ".join(self.queries("iPhone 16 price in the US")))
            self.assertNotIn("India", " ".join(self.queries("who won the 2024 Nobel Prize in Physics")))
        with mock.patch.object(engine, "user_country", return_value=""):
            self.assertNotIn("India", " ".join(self.queries("what is the price of petrol today")))

    def test_how_to_questions_do_not_search_list_pages(self):
        with mock.patch.object(engine, "user_country", return_value=""):
            rows = self.queries("Search the web: how do I renew a driving licence online?")
        self.assertFalse(any(q.startswith("list of") or "overview comparison" in q for q in rows), rows)


if __name__ == "__main__":
    unittest.main()
