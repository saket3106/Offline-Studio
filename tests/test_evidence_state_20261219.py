"""Is what was read enough? States worked out from the pages (2026-12-19)."""
import unittest

from evidence_state import CONFLICTING, INCOMPLETE, SUFFICIENT, asked_of, assess, checked_sums, memory_note, open_parts, to_work_out, unstated, wants


def page(text, title="Harbour bridge", url="https://a.example/x"):
    return {"id": url, "url": url, "title": title, "excerpt": text}


class EvidenceStateTests(unittest.TestCase):
    def test_kinds_follow_the_question_words(self):
        self.assertEqual(wants("When was the harbour bridge opened?"), ["date"])
        self.assertEqual(wants("How long is the harbour bridge?"), ["number"])
        self.assertEqual(wants("Who designed the harbour bridge?"), ["name"])
        self.assertEqual(wants("Why does the harbour bridge sway?"), [])

    def test_a_page_about_the_subject_without_the_value_is_not_enough(self):
        question = "When was the harbour bridge opened?"
        self.assertEqual(assess(question, [], [page("The harbour bridge was opened with a parade.")])["state"], INCOMPLETE)
        self.assertEqual(assess(question, [], [page("The harbour bridge was opened in 1987 with a parade.")])["state"], SUFFICIENT)
        self.assertEqual(assess(question, [], [])["state"], INCOMPLETE)

    def test_the_open_part_is_named(self):
        result = assess("Who designed the harbour bridge and when was the harbour tunnel flooded?", [], [page("The harbour bridge was designed by Nora Lindqvist.")])
        self.assertEqual(result["state"], INCOMPLETE)
        self.assertEqual(len(open_parts(result)), 1)
        self.assertIn("tunnel", open_parts(result)[0])

    def test_a_part_that_leans_on_the_one_before_starts_no_search(self):
        pages = [page("The harbour bridge was designed by Nora Lindqvist.")]
        self.assertEqual(assess("Who designed the harbour bridge, and what was it called before?", [], pages)["state"], SUFFICIENT)

    def test_a_page_in_other_words_counts_when_the_names_are_there(self):
        pages = [page("Applications using REPEATABLE READ must retry failed transactions.", title="Isolation")]
        self.assertEqual(assess("What must an application be ready to do under REPEATABLE READ?", [], pages)["state"], SUFFICIENT)
        self.assertEqual(assess("What must an application be ready to do under SERIALIZABLE?", [], pages)["state"], INCOMPLETE)

    def test_conflicts_are_told_not_counted(self):
        pages = [page("The harbour bridge was opened in 1987."), page("The harbour bridge was opened in 1989.", url="https://b.example/y")]
        self.assertEqual(assess("When was the harbour bridge opened?", [], pages, [{"unit": "year"}])["state"], CONFLICTING)

    def test_how_to_search_is_not_a_question(self):
        self.assertEqual(asked_of("Use the web"), "")
        self.assertEqual(asked_of("I have read 59, 60 and 61"), "")
        self.assertIn("how long", asked_of("According to the documentation, how long is a token valid?"))

    def test_a_table_is_not_one_sentence(self):
        self.assertEqual(assess("Make a table of the bridges with length and year", [], [page("Bridges are long.")])["state"], SUFFICIENT)

    def test_figures_from_memory_are_found(self):
        pages = [page("The harbour bridge is 1,642 metres long and opened in 1987. It has 24 cables.")]
        self.assertEqual(unstated("It is 1,642 m long, opened in 1987 and has 24 cables.", pages), [])
        self.assertEqual(unstated("It is about 1,600 m long.", pages), [])  # rounded
        self.assertEqual(unstated("It has been open for 39 years as of 2026.", pages, "today 2026"), [])  # worked out
        self.assertEqual([row["figures"] for row in unstated("It opened in 1987. It cost 715 million euros.", pages)], [["715"]])
        self.assertEqual([row["figures"] for row in unstated("It opened in 1986.", pages)], [["1986"]])  # a year is never rounded
        self.assertEqual(unstated("Run `wait 777` first.", pages), [])

    def test_a_calculation_is_recognised_by_its_question_words(self):
        for question in ("How many years passed between the two floods?", "Which tower is taller, and by how much?", "How old was she when the war ended?", "What is the difference between their populations?"):
            self.assertTrue(to_work_out(question), question)
        for question in ("How many moons does Mars have?", "Who built the tower?", "How much does a pass cost?"):
            self.assertFalse(to_work_out(question), question)

    def test_a_wrong_sum_is_put_right_everywhere(self):
        text, fixes = checked_sums("The ridge is higher by about 2,400 metres.\n\nCalculation: 4,310 m [1] - 2,910 m [2] = 2,400 m")
        self.assertEqual(text, "The ridge is higher by about 1,400 metres.\n\nCalculation: 4,310 m [1] - 2,910 m [2] = 1,400 m")
        self.assertEqual(len(fixes), 1)
        self.assertEqual(checked_sums("It took 64 years: 1967 − 1904 = 64 years.")[0], "It took 63 years: 1967 − 1904 = 63 years.")
        self.assertEqual(checked_sums("12.5 + 3.25 = 14.75 kg")[0], "12.5 + 3.25 = 15.75 kg")
        self.assertEqual(checked_sums("48 × 25 = 1,300")[0], "48 × 25 = 1,200")
        self.assertEqual(checked_sums("**7 hours** in total.\n\n**Sum:** 4 + 0 + 5 = 7 hours.")[0], "**9 hours** in total.\n\n**Sum:** 4 + 0 + 5 = 9 hours.")
        self.assertEqual(checked_sums("- 4 + 5 = 8\n* 6 + 6 = 13")[0], "- 4 + 5 = 9\n* 6 + 6 = 12")

    def test_a_sum_that_uses_a_corrected_one_follows(self):
        self.assertEqual(checked_sums("3 + 2 + 11 = 26 minutes\n26 minutes × 2 = 52 minutes")[0], "3 + 2 + 11 = 16 minutes\n16 minutes × 2 = 32 minutes")

    def test_a_wrong_sum_that_is_talked_about_stays(self):
        for text, question in (("Your 17 + 25 = 43 is a slip; it makes 42.", "Is 17 + 25 = 43 right?"), ("17 + 25 = 43 is wrong.", "")):
            self.assertEqual(checked_sums(text, question), (text, []))

    def test_right_rounded_and_unclear_sums_stay(self):
        for text in ("6,000 m - 4,500 m = 1,500 m", "10 ÷ 3 = 3.33", "1,642 − 571 ≈ 1,070 m", "3 km - 500 m = 2.5 km", "`2 + 2 = 5`", "(4 + 5) × 2 = 18", "2 + 3 × 4 = 14", "x2 - 3 = 7",
                     "Uruguay won 4-2 and 2021-22 = a season", "44 BC + 14 = 57 years", "200 × 15% = 30", "2026-12-19 = Saturday", "5 × 12 months = 5 years", "3 − 5 = -2", "75 ÷ 4 = 18 remainder 3", "75 ÷ 4 = 18 R3", "75 ÷ 4 = 18 full boxes", "3P + 40 = 100", "2x + 3x = 10", "4y × 3 = 60", "a * 4 + 5 = 8", "2 * 4 + 5 = 14", "2*4 + 5 = 14", "2^3 + 1 = 9", "10:30 + 45 = 11:15",
                     "```\n2 + 2 = 5\n```", "It costs 2 × 1,500 = 3,000 rupees", "100 - 10 - 5 = 85"):
            self.assertEqual(checked_sums(text), (text, []), text)

    def test_the_note_names_the_figures(self):
        self.assertEqual(memory_note([]), "")
        self.assertIn("936", memory_note([{"claim": "", "figures": ["936"]}]))
        self.assertEqual(memory_note([{"claim": "", "figures": [str(n) for n in range(11, 20)]}]), "")


if __name__ == "__main__":
    unittest.main()
