"""Response planning: each message gets an answer shape that fits it, never a fixed template (2026-11-14)."""
import unittest

from intelligence import (CONVERSATION_STYLE, DEFAULT_SYSTEM_PROMPT, analyze_request, build_system_prompt,
                          response_guidance_message, response_plan)


def kind(text, history=0):
    return response_plan(text, analyze_request(text), history)["kind"]


class PlanKindTests(unittest.TestCase):
    def test_message_kinds(self):
        cases = {
            "What's the capital of Australia?": "factual",
            "Explain how a hash map handles collisions.": "explanation",
            "ugh my code keeps breaking lol, rough day": "casual",
            "hey, how's it going?": "casual",
            "thanks!": "casual",
            "Can you fix it?": "ambiguous",
            "What is the boiling point of water in Celsius, who discovered penicillin, and what's 15% of 240?": "multi_part",
            "Compare SSD and HDD for a gaming PC.": "comparison",
            "My laptop Wi-Fi keeps disconnecting every few minutes on Windows 11. What should I check?": "troubleshooting",
            "Write a Python function that checks if a string is a palindrome.": "code",
            "Make a table of the first four planets with one fun fact each.": "table",
            "write a haiku about rain": "creative",
        }
        for text, expected in cases.items():
            self.assertEqual(kind(text), expected, text)

    def test_conversation_aware_kinds(self):
        self.assertEqual(kind("Hmm, I thought it was 1991?", history=1), "correction")
        self.assertEqual(kind("No, adults have 212 bones.", history=1), "correction")
        self.assertNotEqual(kind("no worries, thanks", history=1), "correction")
        # Measured on 20261114d: a corrected user was told "You are correct" while the answer kept 1989.
        self.assertIn('never "You are correct"', response_plan("Hmm, I thought it was 1991?", {}, 1)["guidance"])
        self.assertEqual(kind("Explain the second one in more detail.", history=1), "follow_up")
        # The same short reference with history is not "ambiguous": the earlier messages resolve it.
        self.assertNotEqual(kind("Can you fix it?", history=2), "ambiguous")
        # Without history, pushback has nothing to re-check.
        self.assertNotEqual(kind("are you sure?"), "correction")

    def test_venting_about_code_is_not_a_code_request(self):
        self.assertEqual(kind("ugh my code keeps breaking lol"), "casual")
        self.assertEqual(kind("ugh, write a python function to parse dates"), "code")

    def test_multi_task_contract_is_left_alone(self):
        self.assertEqual(response_plan("1. a\n2. b", {"multi_task": True})["guidance"], "")


class GuidanceTests(unittest.TestCase):
    def test_note_is_marked_as_not_from_the_user(self):
        note = response_guidance_message(response_plan("Compare SSD and HDD.", {}))
        self.assertTrue(note.startswith("\n\n(Offline Studio response note, not written by the user:"))
        self.assertEqual(response_guidance_message({"guidance": ""}), "")

    def test_guidance_is_short(self):
        for text in ("Compare SSD and HDD.", "Explain TCP.", "Write a Python function to sort a list.", "hi"):
            self.assertLess(len(response_plan(text, {})["guidance"].split()), 60, text)


class StyleInPromptTests(unittest.TestCase):
    def test_style_is_in_every_main_prompt_and_stable(self):
        analysis = analyze_request("What's the capital of Australia?")
        direct = build_system_prompt(DEFAULT_SYSTEM_PROMPT, analysis)
        self.assertIn(CONVERSATION_STYLE, direct)
        self.assertEqual(direct, build_system_prompt(DEFAULT_SYSTEM_PROMPT, analysis))
        coding = build_system_prompt("Custom base prompt.", analyze_request("Write a Python function to sort a list."))
        self.assertIn(CONVERSATION_STYLE, coding)

    def test_style_rules_cover_the_brief(self):
        for phrase in ("No stock openers", "Match length to the request", "Finish every sentence", "false premise",
                       "If the user corrects you", "never invent sources", "Offer a next step only when"):
            self.assertIn(phrase, CONVERSATION_STYLE)


class BaselineDefectTests(unittest.TestCase):
    """Defects measured in the 2026-11-14 conversation baseline on the installed build."""

    def test_calculation_inside_a_multi_part_question_does_not_replace_the_answer(self):
        from intelligence import resolve_deterministic_task
        text = "What is the boiling point of water at sea level in Celsius, who discovered penicillin, and what's 15% of 240?"
        analysis = analyze_request(text)
        self.assertIsNone(resolve_deterministic_task({"id": 1, "text": text, "route_target": analysis.get("route_target")}))
        self.assertIn("36", analysis.get("tool_context") or "")  # the model still gets the verified figure
        alone = "What is 37 * 48 + 1250 / 25?"
        self.assertIn("1826", resolve_deterministic_task({"id": 1, "text": alone, "route_target": analyze_request(alone).get("route_target")})["answer"])

    def test_saved_notes_are_optional_background_not_a_report_format(self):
        from intelligence_engine import citation_context
        note = {"id": "Kabc", "title": "Old research", "path": "notes.md", "excerpt": "Some saved text.", "fetchStatus": "CACHED_LOCAL_RESEARCH"}
        text, used = citation_context([note])
        self.assertEqual(used, ["Kabc"])
        self.assertIn("saved knowledge", text)
        self.assertIn("If no note is relevant, answer normally", text)
        self.assertNotIn("search overview", text)
        self.assertNotIn("key takeaways", text)
        self.assertIn("[General Knowledge]", text)  # named only to forbid it

    def test_capabilities_are_not_advertised_unprompted(self):
        self.assertIn("Mention these only when the user asks what you can do", DEFAULT_SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main()
