"""Fact-checked battery failures (2026-11-14): calculator hijack, guessed finance maths, live data, search subject."""
import os
import tempfile
import unittest
from unittest import mock

from intelligence import finance_facts, india_new_regime_tax, learn_home_city, home_city, resolve_deterministic_task, user_context_line
from intelligence_engine import compact_query, deep_queries, fan_out, needs_web, weather_place
from math_engine import extract_and_evaluate_math

WEB = {"research_provider": "web", "research_max_queries": 8}


class CalculatorTests(unittest.TestCase):
    def test_year_range_is_not_a_subtraction(self):
        self.assertIsNone(extract_and_evaluate_math("income tax for FY 2025-26"))
        self.assertIsNone(resolve_deterministic_task({"route_target": "CALCULATOR",
            "text": "Search the web and explain India's new income tax regime for FY 2025-26 for 15 lakh. Show the calculation."}))

    def test_bare_arithmetic_still_answers(self):
        self.assertEqual(resolve_deterministic_task({"route_target": "CALCULATOR", "text": "what is 45*12+3"})["value"], 543)

    def test_a_fragment_of_a_word_problem_is_not_the_answer(self):
        self.assertIsNone(resolve_deterministic_task({"route_target": "CALCULATOR",
            "text": "I had 40 apples and gave 3+4 away to 2 friends"}))


class FinanceTests(unittest.TestCase):
    def test_sip_matches_sip_calculators(self):
        text = finance_facts("I invest 10,000 rupees every month in a SIP for 15 years at 12% expected annual return.")
        self.assertIn("₹50,45,760", text)
        self.assertIn("₹18,00,000", text)
        self.assertIn("₹32,45,760", text)

    def test_emi(self):
        self.assertIn("₹43,391 a month", finance_facts("EMI on a home loan of 50 lakh at 8.5% for 20 years?"))

    def test_lump_sum(self):
        text = finance_facts("If I invest 2 lakh in an FD at 7% for 5 years how much will I get?")
        self.assertIn("₹2,80,510", text)
        self.assertIn("₹2,82,956", text)

    def test_new_regime_tax(self):
        tax = india_new_regime_tax(1500000)
        self.assertEqual((tax["taxable"], tax["slab_tax"], round(tax["total"])), (1425000, 93750, 97500))
        self.assertEqual(india_new_regime_tax(1275000)["total"], 0)
        # Marginal relief: tax never exceeds the income above ₹12 lakh taxable.
        self.assertAlmostEqual(india_new_regime_tax(1285000)["after_rebate"], 10000)
        text = finance_facts("how much tax someone earning 15 lakh rupees a year would pay under India's new income tax regime for FY 2025-26")
        self.assertIn("₹97,500", text)
        self.assertEqual(finance_facts("income tax on 15 lakh under the old regime"), "")
        self.assertEqual(finance_facts("tax regime for FY 2023-24 on 15 lakh income tax"), "")

    def test_no_numbers_no_facts(self):
        self.assertEqual(finance_facts("What is a SIP?"), "")


class LiveDataTests(unittest.TestCase):
    def test_daily_values_search_the_web(self):
        for text in ("Convert 250 US dollars to Indian rupees at today's rate.", "What is the price of petrol in Mumbai today?",
                     "gold rate today", "latest news about ISRO", "dollar rate today", "Nifty today"):
            self.assertTrue(needs_web(text, "auto"), text)
        for text in ("Write a poem about gold", "What is 18% GST on 45,000 rupees?", "Translate hello into Hindi"):
            self.assertFalse(needs_web(text, "auto"), text)
        self.assertFalse(needs_web("gold rate today", "offline"))


class ExchangeRateTests(unittest.TestCase):
    def test_pairs(self):
        from intelligence_engine import currency_pair
        self.assertEqual(currency_pair("Convert 250 US dollars to Indian rupees at today's rate."), ("USD", "INR", "250"))
        self.assertEqual(currency_pair("what is the exchange rate of Australian dollars to INR"), ("AUD", "INR", "1"))
        self.assertEqual(currency_pair("convert 5000 rupees to AED"), ("INR", "AED", "5000"))
        self.assertIsNone(currency_pair("What is 18% GST on 45,000 rupees?"))
        self.assertIsNone(currency_pair("convert 2 km to miles"))
        self.assertEqual(fan_out("Convert 250 US dollars to Indian rupees at today's rate.", "Convert 250", WEB)[0], ("USD INR 250", ["fx"]))

    def test_rate_page_converts_the_amount(self):
        from research_network import SearchProviders
        from tests.test_web_provider import FakeClient
        body = '{"amount":1.0,"base":"USD","date":"2026-11-13","rates":{"INR":94.25}}'
        p = SearchProviders(FakeClient({"api.frankfurter.dev": (200, body, "application/json")}), {"research_provider": "web", "research_max_queries": 2})
        rows = p.search("USD INR 250", engines=["fx"])
        self.assertEqual(rows[0]["provider"], "fx")
        page = p.fetch_result(rows[0])
        self.assertIn("1 USD = 94.25 INR", page["text"])
        self.assertIn("250 USD = 23,562.50 INR", page["text"])
        self.assertIn("2026-11-13", page["text"])
        self.assertTrue(all(robots for _, robots in p.client.urls))


class DateAndRateTests(unittest.TestCase):
    def test_bare_weekday_gets_its_date(self):
        import datetime
        from intelligence import calendar_facts
        saturday = datetime.date(2026, 11, 14)
        self.assertIn("Monday 16 November 2026", calendar_facts("asking for leave on Monday for a family function", saturday))
        self.assertIn("never a placeholder", calendar_facts("submit by Friday", saturday))
        self.assertEqual(calendar_facts("every Monday I go to the gym", saturday), "")

    def test_fuel_and_gold_read_rate_pages(self):
        self.assertEqual(fan_out("What is the price of petrol in Mumbai today?", "price petrol Mumbai today", WEB)[0],
                         ("petrol price in Mumbai today per litre", ["ddg"]))
        self.assertIn("per 10 gram", fan_out("gold rate today", "gold rate today", WEB)[0][0])


class ReleaseAndRateFollowUpTests(unittest.TestCase):
    def test_other_releases_are_off_topic(self):
        from intelligence_engine import other_release
        query = "list the main new features of Windows 11 version 24H2"
        self.assertTrue(other_release(query, "Windows 11 version 26H2 is imminent"))
        self.assertFalse(other_release(query, "Windows 11 24H2 update rolls out"))
        self.assertFalse(other_release(query, "Why is the update from Windows 11 24H2 to 25H2 so fast?"))
        self.assertFalse(other_release("Windows 11 features", "Windows 11 version 26H2"))

    def test_currency_subject_is_the_pair(self):
        self.assertEqual(compact_query("Convert 250 US dollars to Indian rupees at today's rate."), "USD to INR exchange rate")

    def test_fd_names_maturity_and_interest(self):
        text = finance_facts("If I invest 2 lakh in an FD at 7% for 5 years, how much will I get?")
        self.assertIn("simple interest ₹2,70,000 (interest ₹70,000)", text)
        self.assertIn("(interest ₹82,956)", text)


class HomeCityTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"OFFLINE_GPT_DATA_DIR": self.folder.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.folder.cleanup()

    def test_city_is_learned_and_used_for_weather(self):
        self.assertEqual(weather_place("What's the weather like today?"), "")
        self.assertEqual(learn_home_city("i live in pune with my family"), "Pune")
        self.assertEqual(home_city(), "Pune")
        self.assertEqual(weather_place("What's the weather like today?"), "Pune")
        self.assertEqual(weather_place("weather in Delhi tomorrow"), "Delhi")
        self.assertEqual(weather_place("explain how weather forecasting models work"), "")

    def test_not_a_city(self):
        for text in ("I live in India", "I am from the IT team", "I'm in trouble"):
            self.assertEqual(learn_home_city(text), "", text)

    def test_context_line(self):
        line = user_context_line({"country": "India", "zone": "IST", "utcOffset": "UTC+05:30", "currency": "INR", "symbol": "₹", "city": ""})
        self.assertIn("ask which city", line)
        self.assertIn("instead of placeholders like [Date]", line)
        self.assertIn("lives in Pune", user_context_line({"country": "India", "city": "Pune"}))


class SearchSubjectTests(unittest.TestCase):
    def test_subject_keeps_versions_and_drops_filler(self):
        self.assertEqual(compact_query("Search the web and list the main new features of Windows 11 version 24H2 in bullet points."),
                         "Windows 11 version 24H2 features")
        self.assertEqual(compact_query("Search the web and give me complete, detailed information about India's Chandrayaan-3 mission."),
                         "India's Chandrayaan-3 mission")
        self.assertEqual(compact_query("Search the web and explain India's new income tax regime for FY 2025-26: the slab rates, "
                                       "the standard deduction. Show the calculation."), "India's new income tax regime FY 2025-26")
        self.assertEqual(compact_query("who won IPL 2026"), "IPL 2026 winner")

    def test_named_subject_reads_its_own_article(self):
        query = "Search the web and give me complete, detailed information about India's Chandrayaan-3 mission."
        rows = deep_queries(query, compact_query(query), fan_out(query, compact_query(query), WEB))
        self.assertIn(("India's Chandrayaan-3 mission", ["wikimedia"]), rows)
        self.assertFalse(any(row[0].startswith("list of") for row in rows))

    def test_feature_questions_read_whats_new(self):
        query = "Search the web and list the main new features of Windows 11 version 24H2 in bullet points."
        self.assertIn(("what's new in Windows 11 version 24H2", ["ddg"]), fan_out(query, compact_query(query), WEB))


class SearchBudgetTests(unittest.TestCase):
    """Battery r3 DPDP: a repeated news search used the query budget and the Act's encyclopedia article was never searched."""

    def test_encyclopedia_before_news_and_no_repeat(self):
        from research_network import SearchProviders
        from tests.test_web_provider import FakeClient
        p = SearchProviders(FakeClient({}), {"research_provider": "web", "research_max_queries": 3})
        calls = []
        p._search = lambda provider, query, images, page, limit: calls.append(provider) or [
            {"url": "https://" + provider + ".example/1", "title": provider, "provider": provider}]
        p.search("Digital Personal Data Protection Act 2023 India")
        p.search("Digital Personal Data Protection Act 2023 India", engines=["bingnews"])
        p.search("Digital Personal Data Protection Act 2023 India", engines=["bingnews"])
        self.assertLess(calls.index("wikimedia"), calls.index("bingnews"))
        self.assertEqual(calls.count("bingnews"), 1)

    def test_general_knowledge_tags_are_removed(self):
        from intelligence_engine import finalize_citations
        text, _ = finalize_citations("Users can withdraw consent [General Knowledge].", {"sources": [], "contextSourceIds": []})
        self.assertEqual(text.strip(), "Users can withdraw consent.")


class ComparisonBalanceTests(unittest.TestCase):
    QUERY = ("Search the web and compare the iPhone 16 and the Google Pixel 9: battery capacity, display size, "
             "weight and launch price, in a table.")

    def test_each_item_reads_its_own_article(self):
        rows = deep_queries(self.QUERY, compact_query(self.QUERY), fan_out(self.QUERY, compact_query(self.QUERY), WEB))[:8]
        self.assertIn(("Google Pixel 9", ["wikimedia"]), rows)
        self.assertIn(("iPhone 16", ["wikimedia"]), rows)

    def test_sources_alternate_between_items(self):
        from intelligence_engine import balance_by_item
        items = ["iPhone 16", "Google Pixel 9"]
        phones = [{"id": str(n), "title": "iPhone 16 review " + str(n), "url": "https://a.example/" + str(n)} for n in range(4)]
        pixel = {"id": "p", "title": "Pixel 9", "url": "https://en.wikipedia.org/wiki/Pixel_9"}
        both = {"id": "b", "title": "iPhone 16 vs Pixel 9", "url": "https://b.example/vs"}
        order = [s["id"] for s in balance_by_item(items, phones + [both, pixel])]
        self.assertEqual(order[:3], ["0", "p", "1"])
        self.assertIn("b", order)

    def test_wordy_empty_cells_become_dashes(self):
        from intelligence_engine import correct_comparison_table
        table = "| Feature | iPhone 16 | Google Pixel 9 |\n|---|---|---|\n| Launch price | US$799 [K1] | Not in sources |"
        fixed, _ = correct_comparison_table(table, {})
        self.assertIn("| US$799 [K1] | — |", fixed)
        self.assertIn("Not stated here.", correct_comparison_table("Not stated here.\n| a | b |", {})[0])

    def test_missing_item_is_never_called_equal(self):
        from intelligence_engine import comparison_instruction, spec_facts_text
        specs = {"iPhone 16": {"Weight": {"value": "170", "unit": "g", "sources": ["K1"], "others": {}}}}
        text = spec_facts_text(specs, ["iPhone 16", "Google Pixel 9"])
        self.assertIn("No figures were read for Google Pixel 9", text)
        self.assertNotIn("No figures were read", spec_facts_text(specs, ["iPhone 16"]))
        self.assertIn("never write that the items are the same", comparison_instruction(self.QUERY))


if __name__ == "__main__":
    unittest.main()
