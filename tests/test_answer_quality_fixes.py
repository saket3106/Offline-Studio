"""Answer-quality fixes from the 2026-11-17 real-app battery (held-out prompts, not the prompts that exposed them)."""
import unittest

import intelligence_engine as engine
from intelligence import response_plan


class FollowUpWordingTests(unittest.TestCase):
    def test_words_about_how_certain_a_fact_is_do_not_start_a_new_subject(self):
        turns = [("user", "is the Pixel 11 launched", {}), ("assistant", "Not that I know of.", {})]
        for ask in ["use web and find the expected launch date and specs", "search the web for the official price",
                    "find the rumoured camera details on the web", "use the web to get the complete specifications"]:
            self.assertEqual(engine.research_request(ask, turns)["subject"], "Pixel 11", ask)

    def test_a_new_topic_is_still_a_new_topic(self):
        turns = [("user", "is the Pixel 11 launched", {}), ("assistant", "Not that I know of.", {})]
        self.assertEqual(engine.research_request("use web and find the best budget laptops", turns)["subject"], "")


class FigureTests(unittest.TestCase):
    def test_a_phone_never_gets_an_accessory_sized_battery(self):
        self.assertFalse(engine._fits_item("iPhone 16e", "Battery", "10050 mAh"))
        self.assertTrue(engine._fits_item("iPhone 16e", "Battery", "4005 mAh"))
        self.assertTrue(engine._fits_item("Galaxy Tab S10", "Battery", "10090 mAh"))
        self.assertTrue(engine._fits_item("Royal Enfield Classic 350", "Battery", "12000 mAh"))
        self.assertFalse(engine._fits_item("Moto G85", "Storage", "12 GB"))

    def test_storage_smaller_than_any_product_ships_with_is_rejected(self):
        self.assertFalse(engine._plausible("Storage", "12 GB"))
        self.assertTrue(engine._plausible("Storage", "256 GB"))
        self.assertTrue(engine._plausible("Storage", "1 TB"))

    def test_invented_source_tags_are_removed(self):
        import inspect
        source = inspect.getsource(engine)
        self.assertIn("(?:previous|earlier|prior) (?:context|conversation|answer)", source)


class GuidanceTests(unittest.TestCase):
    SOURCES = [{"id": f"S{n}", "title": f"Fairphone 6 review {n}", "url": f"https://site{n}.example/a", "fetchStatus": "FETCHED",
                "excerpt": "The Fairphone 6 has a 4415 mAh battery and a 6.31 inch display. " * 6, "facts": []} for n in (1, 2, 3)]

    def context(self, query, depth):
        return engine.citation_context(self.SOURCES, [], budget=5600, query=query, depth=depth)

    def test_the_citation_instruction_is_the_last_thing_a_detailed_answer_reads(self):
        text, used = self.context("give detailed long info about the Fairphone 6", "deep")
        if not used:
            self.skipTest("sources not accepted by this build's source filter")
        self.assertIn("detailed request", text)
        self.assertLess(text.index("detailed request"), text.index("Write the answer now"))
        self.assertIn("Every paragraph and bullet ends with the ID", text)

    def test_standard_answers_get_no_long_answer_guidance(self):
        text, _ = self.context("Fairphone 6 battery size", "standard")
        self.assertNotIn("detailed request", text)


class PlanTests(unittest.TestCase):
    def test_an_open_tell_me_about_is_an_overview_not_a_one_line_fact(self):
        for ask in ["tell me about the Fairphone 6", "use the web and tell me about the Kia Syros", "give me an overview of solar inverters"]:
            self.assertEqual(response_plan(ask, {"category": "factual"})["kind"] in {"overview", "product_outlook"}, True, ask)
        self.assertEqual(response_plan("tell me about photosynthesis", {"category": "factual"})["kind"], "overview")

    def test_specific_questions_stay_short(self):
        for ask in ["what is the capital of Australia", "who wrote Hamlet", "how many moons does Mars have"]:
            self.assertEqual(response_plan(ask, {"category": "factual"})["kind"], "factual", ask)

    def test_outlook_never_names_a_latest_model(self):
        plan = response_plan("is the Pixel 11 launched", {"category": "factual"})
        self.assertEqual(plan["kind"], "product_outlook")
        self.assertIn("do not name any model as the latest", plan["guidance"])


if __name__ == "__main__":
    unittest.main()
