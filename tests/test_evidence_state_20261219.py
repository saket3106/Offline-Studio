"""Is what was read enough? States worked out from the pages (2026-12-19)."""
import unittest

from evidence_state import CONFLICTING, INCOMPLETE, SUFFICIENT, asked_of, assess, memory_note, open_parts, to_work_out, unstated, wants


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

    def test_the_note_names_the_figures(self):
        self.assertEqual(memory_note([]), "")
        self.assertIn("936", memory_note([{"claim": "", "figures": ["936"]}]))
        self.assertEqual(memory_note([{"claim": "", "figures": [str(n) for n in range(11, 20)]}]), "")


if __name__ == "__main__":
    unittest.main()
