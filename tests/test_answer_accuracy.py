"""Fact-checked battery failures (2026-11-14): calculator hijack, guessed finance maths, live data, search subject."""
import os
import tempfile
import unittest
from unittest import mock

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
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
        self.assertEqual(learn_home_city("i live in pune with my family", allowed=True), "Pune")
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

    def test_source_labels_become_one_checked_mark(self):
        from intelligence_engine import finalize_citations
        source = {"id": "K1", "title": "Nexon EV safety", "url": "https://example.com/nexon", "excerpt": "The car has a 5-star BNCAP safety rating."}
        packet = {"sources": [{"id": "K0", "title": "x", "url": "https://example.com/x"}, source], "contextSourceIds": ["K0", "K1"]}
        text, check = finalize_citations("| | Nexon EV | Other |" + NL + "|---|---|---|" + NL + "| Safety | 5-star BNCAP [Source 2] | — [Source 9] |", packet)
        self.assertEqual(check["citedSourceIds"], ["K1"])
        self.assertEqual(text.split(NL)[-1], "| Safety | 5-star BNCAP [2] | — |")


class EvidenceFocusTests(unittest.TestCase):
    """Real app 20261114w: the Chandrayaan-3 article was cut from the evidence and the answer took another mission's cost."""
    QUERY = "Search the web and give me complete, detailed information about India's Chandrayaan-3 mission."

    def test_subjects_own_article_goes_first(self):
        from intelligence_engine import subject_first
        sources = [{"title": "Chandrayaan programme", "url": "https://en.wikipedia.org/wiki/Chandrayaan_programme"},
                   {"title": "ISRO news", "url": "https://news.example/isro"},
                   {"title": "Chandrayaan-3", "url": "https://en.wikipedia.org/wiki/Chandrayaan-3"}]
        self.assertEqual(subject_first(self.QUERY, sources)[0]["title"], "Chandrayaan-3")

    def test_notes_keep_facts_not_praise(self):
        from intelligence_engine import fact_notes
        page = ("Chandrayaan-3 is the third mission in the Chandrayaan programme. "
                + " ".join(f"Congratulations to Chandrayaan-3 team number {n}, said leader {n}." for n in range(12))
                + " It touched down near the lunar south pole on 23 August 2023. "
                "The estimated cost would be around ₹615 crore. Chandrayaan-3 logo.png is the insignia of Chandrayaan-3.")
        notes = fact_notes(page, self.QUERY, 400, "Chandrayaan-3")
        self.assertIn("23 August 2023", notes)
        self.assertIn("₹615 crore", notes)
        self.assertNotIn("Congratulations", notes)

    def test_rights_match_right(self):
        from intelligence_engine import fact_notes
        page = "The Act was debated in India in 2019. Right to access personal data. Right to correction and erasure of data."
        notes = fact_notes(page, "summarise the key points of the act: user rights", 400)
        self.assertIn("Right to correction", notes)

    def test_figures_must_come_from_sources(self):
        from intelligence_engine import citation_context
        context, _ = citation_context([{"id": "K1", "title": "t", "url": "https://a.example", "excerpt": "x" * 50, "fetchStatus": "FETCHED"}],
                                      query="DPDP Act penalties")
        self.assertIn("left out, not supplied from memory", context)
        self.assertIn("show code only when a source shows it", context)


class AnswerShapeTests(unittest.TestCase):
    def test_named_parts_get_sections(self):
        from intelligence import response_plan
        plan = response_plan("Should a small Indian bakery business move from cash billing to a UPI and POS system? "
                             "Give the advantages, risks, rough costs and a step-by-step rollout plan.", {})
        self.assertEqual(plan["kind"], "structured")
        self.assertIn("step-by-step rollout plan", plan["guidance"])

    def test_writing_never_invents_experience(self):
        from intelligence import response_plan
        plan = response_plan("Write a professional 300-word cover letter for a junior data analyst role for a fresher with Python, SQL and Power BI skills.", {})
        self.assertEqual(plan["kind"], "writing")
        self.assertIn("Never invent the user's experience", plan["guidance"])

    def test_expert_science_thinks(self):
        from conversation_memory import reasoning_profile
        text = "Explain how vaccines train the immune system, first for a 10-year-old and then for a university biology student."
        self.assertEqual(reasoning_profile(text, {"category": "normal"})["mode"], "deep")
        self.assertEqual(reasoning_profile("what is the capital of France", {"category": "factual"})["mode"], "quick")

    def test_electric_cars_have_kwh_and_range_not_mileage(self):
        from intelligence_engine import page_specs
        specs = page_specs("A 45 kWh battery with a claimed range of 489 km. Mileage 65 km/l.", ["Tata Nexon EV", "MG ZS EV"])
        self.assertEqual(specs["Battery pack"], ("45", "kWh"))
        self.assertEqual(specs["Range"], ("489", "km"))
        self.assertNotIn("Mileage", specs)
        self.assertNotIn("Range", page_specs("range of 489 km", ["iPhone 16", "Google Pixel 9"]))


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
        self.assertIn("never write that the items are the same", comparison_instruction(self.QUERY))  # asks for a table
        # Comparisons carry a table by default (owner 2026-12-02); prose is used when the user rules tables out.
        self.assertIn("never call the items equal", comparison_instruction(self.QUERY.replace(", in a table", " without a table")))


class FabricationGuardTests(unittest.TestCase):
    EVIDENCE = ("[Source 1] iPhone 16 - Wikipedia. The iPhone 16 has a 6.1-inch display and weighs 170 g. [End of source 1]\n"
                "[Source 2] Pixel 9 - Wikipedia. The Pixel 9 has a 4,700 mAh battery. [End of source 2]")

    def test_unread_table_figures_become_dashes(self):
        from intelligence_engine import drop_unsupported_figures
        answer = ("The Pixel 9 weighs 189 g, lighter than the iPhone.\n\n"
                  "| Feature | iPhone 16 | Google Pixel 9 |\n|---|---|---|\n"
                  "| Weight | 170 g [K1] | 189 g |\n| Display | 6.1 inches | 6.1 inches |\n| Battery | — | 4,700 mAh |")
        fixed, numbers = drop_unsupported_figures(answer, self.EVIDENCE)
        self.assertIn("| Weight | 170 g [K1] | — |", fixed)
        self.assertIn("| Display | 6.1 inches | — |", fixed)  # the iPhone's size is not the Pixel's
        self.assertIn("4,700 mAh", fixed)
        self.assertNotIn("189 g", fixed)
        self.assertEqual(numbers, ["189", "6.1"])

    def test_supported_table_is_unchanged(self):
        from intelligence_engine import drop_unsupported_figures
        answer = "| Feature | iPhone 16 | Google Pixel 9 |\n|---|---|---|\n| Weight | 170 g | — |"
        self.assertEqual(drop_unsupported_figures(answer, self.EVIDENCE), (answer, []))


class AskedPartsTests(unittest.TestCase):
    QUERY = ("Search the web and summarise the key points of the Digital Personal Data Protection Act 2023 in India: "
             "who it applies to, user rights, company duties and penalties.")

    def test_multi_part_request_is_deep_and_searches_each_part(self):
        from intelligence_engine import asked_parts, research_depth
        parts = asked_parts(self.QUERY)
        self.assertGreaterEqual(len(parts), 3)
        self.assertTrue(parts[-1].endswith("penalties"))
        self.assertEqual(research_depth(self.QUERY), "deep")
        rows = deep_queries(self.QUERY, compact_query(self.QUERY), [])
        self.assertTrue(any(q.endswith("penalties") and engines == ["ddg"] for q, engines in rows))

    def test_plain_question_stays_standard(self):
        from intelligence_engine import research_depth
        self.assertEqual(research_depth("What is the capital of Australia?"), "standard")


class OwnArticleTests(unittest.TestCase):
    def test_snippet_of_own_article_is_not_promoted(self):
        from intelligence_engine import subject_first
        query = "When did Chandrayaan-3 land?"
        other = {"title": "ISRO", "url": "https://en.wikipedia.org/wiki/ISRO"}
        snippet = {"title": "Chandrayaan-3", "url": "https://en.wikipedia.org/wiki/Chandrayaan-3", "fetchStatus": "SEARCH_RESULT_SNIPPET"}
        page = dict(snippet, fetchStatus="FETCHED")
        self.assertEqual(subject_first(query, [other, snippet])[0], other)
        self.assertEqual(subject_first(query, [other, page])[0], page)


class WikipediaRetryTests(unittest.TestCase):
    def test_rate_limited_article_is_retried_once(self):
        import research_network
        from research_network import ResearchError, SearchProviders
        provider = SearchProviders.__new__(SearchProviders)
        calls = []
        def fetch(url, headers=None, robots=False, limit=0):
            calls.append(url)
            if len(calls) == 1:
                raise ResearchError("HTTP 429 from en.wikipedia.org")
            return {"url": url, "body": '{"ok": 1}', "sha256": "x", "headers": {"content-type": "application/json"}}
        provider.client = mock.Mock(fetch=fetch)
        provider.responses = []
        with mock.patch.object(research_network, "WIKI_GAP_SECONDS", (0, 0)), mock.patch.object(research_network, "_WIKI_LAST", [0.0, 0.0]), \
                mock.patch.object(research_network.time, "sleep") as sleep:
            data, _ = provider._json("https://en.wikipedia.org/w/api.php?x=1")
        self.assertEqual(data, {"ok": 1})
        self.assertEqual(len(calls), 2)
        sleep.assert_called_once()


class GeneralComparisonTests(unittest.TestCase):
    """General rules, checked on products outside the tuning battery (owner, 2026-11-14: improve every answer)."""

    def test_each_item_is_searched_for_the_asked_aspects(self):
        query = ("Search the web and compare the Dell XPS 13 and the MacBook Air M3: price, battery life, weight "
                 "and ports.")
        rows = deep_queries(query, compact_query(query), fan_out(query, compact_query(query), WEB))[:12]
        for item in ("Dell XPS 13", "MacBook Air M3"):
            self.assertTrue(any(q.startswith(item + " price") and "ports" in q for q, _ in rows), rows)

    def test_near_duplicate_pages_are_dropped(self):
        from intelligence_engine import drop_near_duplicates
        pages = [{"title": "Ather 450X On Road Price in " + town + " (Nov 2026)", "url": "https://cars.example/ather/450x/price-in-" + town.lower()}
                 for town in ("Pune", "Nashik", "Nagpur")]
        pages.append({"title": "Ather 450X review", "url": "https://cars.example/ather/450x/review"})
        self.assertEqual([p["url"].rsplit("/", 1)[1] for p in drop_near_duplicates(pages)], ["price-in-pune", "review"])

    def test_older_generation_pages_go_last_and_lose_to_current_figures(self):
        from intelligence_engine import balance_by_item, comparison_specs, older_model
        items = ["Ola S1 Pro", "Ather 450X"]
        old = {"id": "o", "title": "Ola S1 Pro 2021-2023 Specifications", "url": "https://bikes.example/ola-s1-pro-2021-2023/specs",
               "specs": {"Range": ("181", "km")}}
        new = {"id": "n", "title": "Ola S1 Pro specifications", "url": "https://bikes.example/ola-s1-pro/specs",
               "specs": {"Range": ("195", "km")}}
        other = {"id": "x", "title": "Ather Rizta review", "url": "https://bikes.example/ather-rizta"}
        ather = {"id": "a", "title": "Ather 450X", "url": "https://bikes.example/ather-450x"}
        self.assertTrue(older_model(old, 2026))
        self.assertFalse(older_model({"title": "Ola S1 Pro 2025-2026"}, 2026))
        order = [s["id"] for s in balance_by_item(items, [old, other, new, ather])]
        self.assertEqual(order, ["n", "a", "o", "x"])
        self.assertEqual(comparison_specs(items, [old, new])["Ola S1 Pro"]["Range"]["value"], "195")
        self.assertEqual(comparison_specs(items, [old])["Ola S1 Pro"]["Range"]["value"], "181")  # only figure known

    def test_encyclopedia_base_article_counts_for_its_item(self):
        from intelligence_engine import source_item
        items = ["Samsung Galaxy S25", "OnePlus 13 5G"]
        self.assertEqual(source_item(items, {"title": "OnePlus 13", "url": "https://en.wikipedia.org/wiki/OnePlus_13"}), "OnePlus 13 5G")
        self.assertEqual(source_item(items, {"title": "OnePlus 13", "url": "https://shop.example/oneplus-13"}), "")


class TableHygieneTests(unittest.TestCase):
    def test_cell_without_the_rows_unit_becomes_dash(self):
        from intelligence_engine import sanitize_table_units
        table = "| Feature | Ather 450X | Ola S1 Pro |" + NL + "|---|---|---|" + NL + "| Charging time | 700 W [1] | 6 hrs |" + NL +                 "| Top speed | 90 km/h | 120 |" + NL + "| Display refresh rate | 120 Hz | 60 Hz |"
        fixed = sanitize_table_units(table)
        self.assertIn("| Charging time | — | 6 hrs |", fixed)
        self.assertIn("| Top speed | 90 km/h | — |", fixed)
        self.assertIn("| Display refresh rate | 120 Hz | 60 Hz |", fixed)

    def test_dash_cells_cite_nothing(self):
        from intelligence_engine import finalize_citations
        source = {"id": "K1", "title": "MG ZS (crossover)", "url": "https://en.wikipedia.org/wiki/MG_ZS_(crossover)", "excerpt": "It has a range of 461 km."}
        packet = {"sources": [source], "contextSourceIds": ["K1"]}
        text, check = finalize_citations("| | MG ZS |" + NL + "|---|---|" + NL + "| Range | 461 km [1] |" + NL + "| Price | — [1] |", packet)
        self.assertEqual(text.split(NL)[2:], ["| Range | 461 km [1] |", "| Price | — |"])
        self.assertEqual(check["citedSourceIds"], ["K1"])

    def test_sibling_model_and_old_year_prices_are_not_the_items(self):
        from intelligence_engine import page_prices
        text = "The Tata Nexon starts at Rs 8.99 lakh. The Tata Nexon EV is priced at Rs 12.49 lakh."
        self.assertEqual(page_prices(text, ["Tata Nexon EV", "MG ZS EV"], "Tata Nexon EV"), {"Tata Nexon EV": {"INR": "12,49,000"}})
        text = "In 2020, the Creta was launched at Rs 9.99 lakh. The Hyundai Creta now starts at Rs 11.11 lakh."
        self.assertEqual(page_prices(text, ["Hyundai Creta", "Kia Seltos"], "Hyundai Creta"), {"Hyundai Creta": {"INR": "11,11,000"}})

    def test_rates_no_source_states_are_removed(self):
        from intelligence_engine import drop_unsupported_percentages
        evidence = "[Source 1] A 5% rate applies to delivery services from 1 November 2026."
        answer = ("A 5% rate applies to delivery services [1]. The standard slabs remain 5%, 12%, 18% and 28% [1]." + NL +
                  "- The new phone's battery is 50% larger than the old one.")
        fixed, rates = drop_unsupported_percentages(answer, evidence)
        self.assertNotIn("28%", fixed)
        self.assertIn("A 5% rate applies", fixed)
        self.assertIn("50% larger", fixed)  # a derived comparison is not a stated rate
        self.assertEqual(rates, ["12%", "18%", "28%"])

    def test_figure_from_a_page_naming_both_items_needs_this_items_name_nearby(self):
        from intelligence_engine import drop_unsupported_figures
        evidence = ("[Source 1] Redmi Note 14 Pro vs Realme 14 Pro. " + "x " * 200 +
                    "The Realme 14 Pro has a 6.77-inch screen and a 6000 mAh battery. [End of source 1]")
        answer = ("| Aspect | Redmi Note 14 Pro | Realme 14 Pro |" + NL + "|---|---|---|" + NL +
                  "| Battery | 6000 mAh | 6000 mAh |")
        fixed, _ = drop_unsupported_figures(answer, evidence)
        self.assertIn("| Battery | — | 6000 mAh |", fixed)

    def test_limited_search_is_disclosed(self):
        from intelligence_engine import LIMITED_NOTE, IntelligenceEngine
        engine = IntelligenceEngine.__new__(IntelligenceEngine)
        engine.knowledge = mock.Mock()
        packet = {"query": "What is the repo rate?", "sources": [], "contextSourceIds": [], "counts": {}, "webSearchLimited": True}
        answer, _ = engine.complete(packet, "The repo rate is 5.5%.")
        self.assertTrue(answer.endswith(LIMITED_NOTE))
        packet = {"query": "What is the repo rate?", "sources": [], "contextSourceIds": [], "counts": {}}
        self.assertNotIn(LIMITED_NOTE, engine.complete(packet, "The repo rate is 5.5%.")[0])

    def test_comparison_of_an_unknown_aspect_is_removed(self):
        from intelligence_engine import drop_unbacked_comparisons
        answer = NL.join([
            "| Aspect | Kia Sonet | Nissan Magnite |", "|---|---|---|",
            "| Price | — | ₹6.14 lakh [2] |", "| Engine | 1.2 L [1] | 1.0 L [2] |",
            "", "The Sonet is far more expensive than the Magnite. The Sonet has the larger engine [1].",
            "- **Price:** The Magnite is cheaper.", "",
            "### Which to choose", "The Magnite is the more affordable pick."])
        fixed = drop_unbacked_comparisons(answer)
        self.assertNotIn("more expensive", fixed)
        self.assertNotIn("cheaper", fixed)
        self.assertIn("The Sonet has the larger engine [1].", fixed)  # a known aspect may still be compared
        self.assertIn("### Which to choose" + NL + "The sources did not give matching figures", fixed)
        self.assertEqual(drop_unbacked_comparisons("| A | x | y |" + NL + "The x is cheaper."), "| A | x | y |" + NL + "The x is cheaper.")

    def test_unknown_said_in_words_is_a_gap(self):
        from intelligence_engine import drop_unbacked_comparisons, mark_unknown_cells
        answer = NL.join([
            "| Aspect | Tata Punch | Hyundai Exter |", "|---|---|---|",
            "| Price | ₹6 lakh [1] | Not covered in provided search results. |",
            "| Mileage | N/A | *Data not available* |", "| Engine | 1.2 L [1] | 1.2 L [2] |",
            "", "The Punch is much cheaper than the Exter [1]."])
        fixed = mark_unknown_cells(answer)
        self.assertIn("| Price | ₹6 lakh [1] | — |", fixed)
        self.assertIn("| Mileage | — | — |", fixed)
        self.assertIn("| Engine | 1.2 L [1] | 1.2 L [2] |", fixed)
        self.assertNotIn("cheaper", drop_unbacked_comparisons(fixed))
        self.assertEqual(mark_unknown_cells("| Status | Not launched yet in India |"), "| Status | Not launched yet in India |")

    def test_lone_figure_far_from_other_pages_is_not_used(self):
        from intelligence_engine import comparison_specs
        items = ["Kia Sonet", "Nissan Magnite"]
        page = lambda n, value: {"id": f"W{n}", "title": "Kia Sonet review", "url": f"https://site{n}.example/kia-sonet",
                                 "specs": {"Boot space": (value, "L")}}
        self.assertNotIn("Boot space", comparison_specs(items, [page(1, "385"), page(2, "600")]).get("Kia Sonet", {}))
        self.assertEqual(comparison_specs(items, [page(1, "385"), page(2, "392")])["Kia Sonet"]["Boot space"]["value"], "385")
        self.assertEqual(comparison_specs(items, [page(1, "385"), page(2, "600"), page(3, "385")])["Kia Sonet"]["Boot space"]["value"], "385")


NL = chr(10)


class ComparisonItemMatchingTests(unittest.TestCase):
    """Products here are in no held-out battery: the matcher must hold for any product or bank."""

    def test_category_and_topic_words_are_not_part_of_the_item(self):
        from intelligence_engine import comparison_items, comparison_topic
        self.assertEqual(comparison_items("Compare Bajaj Chetak electric scooter vs TVS iQube"), ["Bajaj Chetak", "TVS iQube"])
        self.assertEqual(comparison_items("ICICI vs Axis Bank home loan interest rates"), ["ICICI", "Axis Bank"])
        self.assertEqual(comparison_topic("ICICI vs Axis Bank home loan interest rates"), "home loan interest rates")
        self.assertEqual(comparison_topic("Compare Motorola Edge 50 and Nothing Phone 3a"), "")

    def test_pages_are_matched_to_their_own_model_only(self):
        from intelligence_engine import source_item
        items = ["Motorola Edge 50", "Nothing Phone 3a"]
        def item(title):
            return source_item(items, {"title": title, "url": "https://example.test/a"})
        self.assertEqual(item("Motorola Edge 50 - Full phone specifications"), "Motorola Edge 50")
        self.assertEqual(item("Nothing Phone (3a) review"), "Nothing Phone 3a")
        self.assertEqual(item("Motorola Edge 60 specs"), "")
        self.assertEqual(item("Motorola Edge 50 Pro review"), "")
        self.assertEqual(item("Nothing Phone 3a Pro hands-on"), "")


if __name__ == "__main__":
    unittest.main()
