"""Citations are compared with the page they name, stand beside the claim, and follow the answer into tables, drawings, copies and speech."""
import unittest
from types import SimpleNamespace

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
import intelligence_host as host
from intelligence_engine import correct_comparison_direction, finalize_citations
from research_evidence import cited_source_list, strip_marks

IDS = ['K28c63470625cddcb', 'Kf1d4e03f7e682931', 'K0a1b2c3d4e5f6071']
SOURCES = [
    {'id': IDS[0], 'url': 'https://a.org', 'title': 'Tower facts', 'fetchStatus': 'FETCHED', 'excerpt': 'The Basalt Tower is 300 metres high and has 72 floors. It opened in 2021.'},
    {'id': IDS[1], 'url': 'https://b.org', 'title': 'Pier report', 'fetchStatus': 'FETCHED', 'excerpt': 'The Granite Pier is 140 metres long. The harbour office approves the design, then divers inspect the piles.'},
    {'id': IDS[2], 'url': 'https://c.org', 'title': 'Summary', 'fetchStatus': 'SEARCH_RESULT_SNIPPET', 'excerpt': 'Ticket prices at the Basalt Tower rose to 18 euros in 2026.'}]


def finalize(text, **more):
    return finalize_citations(text, {'sources': SOURCES, 'contextSourceIds': IDS, **more})


class ClaimTests(unittest.TestCase):
    def test_a_supported_citation_stays_at_its_claim(self):
        text, check = finalize('The Basalt Tower is 300 metres high [1]. The Granite Pier is 140 metres long [2].')
        self.assertEqual(text, 'The Basalt Tower is 300 metres high [1]. The Granite Pier is 140 metres long [2].')
        self.assertEqual((check['status'], check['unsupported']), ('PASS', []))

    def test_a_citation_to_the_wrong_page_moves_to_the_right_one(self):
        text, check = finalize('The Granite Pier is 140 metres long [1].')
        self.assertEqual(text, 'The Granite Pier is 140 metres long [2].')
        self.assertEqual(check['claimAssociations'][0]['action'], 'moved')

    def test_a_wrong_number_loses_its_citation_and_is_recorded(self):
        text, check = finalize('The Basalt Tower is 450 metres high [1].')
        self.assertNotIn('[1]', text)
        self.assertEqual(len(check['unsupported']), 1); self.assertIn('450', check['unsupported'][0])
        self.assertNotEqual(check['status'], 'PASS')

    def test_the_opposite_of_a_page_is_not_supported_by_it(self):
        _, check = finalize('The Basalt Tower did not open in 2021 [1].')
        self.assertNotIn(IDS[0], check['citedSourceIds'])

    def test_an_invented_source_or_link_is_never_shown_as_one(self):
        text, check = finalize('The Basalt Tower has 72 floors [9]. See [the study](https://made-up.example/x) [Kaaaaaaaaaaaaaaaa].')
        self.assertNotIn('made-up.example', text); self.assertNotIn('Kaaaa', text)
        self.assertIn('https://made-up.example/x', check['unverifiedCitationIds'])
        self.assertTrue(all(0 < n <= 3 for mark in check['marks'] for n in mark['sources']))

    def test_a_search_summary_can_be_cited_but_stays_one(self):
        text, check = finalize('Tickets at the Basalt Tower rose to 18 euros in 2026 [3].')
        self.assertIn('[3]', text); self.assertEqual(SOURCES[2]['fetchStatus'], 'SEARCH_RESULT_SNIPPET')

    def test_general_advice_gets_no_mark(self):
        text, _ = finalize('It is a good idea to bring warm clothes.')
        self.assertEqual(text, 'It is a good idea to bring warm clothes.')

    def test_the_switch_hides_the_marks_but_keeps_the_check(self):
        text, check = finalize('The Basalt Tower is 300 metres high [1].', showCitations=False)
        self.assertEqual(text, 'The Basalt Tower is 300 metres high.'); self.assertEqual(check['citedSourceIds'], [IDS[0]])


class ArtifactTests(unittest.TestCase):
    def test_each_table_row_keeps_its_own_source(self):
        text, _ = finalize('| Building | Size |\n|---|---|\n| Basalt Tower | 300 metres [1] |\n| Granite Pier | 140 metres [2] |\n| Chalk Gate | — [1] |')
        rows = text.split('\n')
        self.assertIn('[1]', rows[2]); self.assertIn('[2]', rows[3]); self.assertNotIn('[', rows[4])
        self.assertEqual({row.count('|') for row in rows}, {3})

    def test_a_drawing_is_compared_with_the_pages(self):
        drawing = '```mermaid\nflowchart TD\nA[Harbour office approves design] --> B[Divers inspect piles]\nB --> C[Wizard blesses rocket]\n```'
        text, check = finalize('The steps:\n\n' + drawing)
        self.assertIn(drawing, text)  # the drawing itself is never rewritten
        self.assertIn('*Diagram based on [2]*', text)
        self.assertEqual(check['diagrams'][0]['unmatched'], ['Wizard blesses rocket'])

    def test_formulas_and_code_are_untouched(self):
        body = '$$v = \\sqrt{2 g h}$$\n\n```python\nx = [1]\n```\nUse `rows[1]` too.'
        self.assertEqual(finalize(body)[0], body)


class DirectionTests(unittest.TestCase):
    TABLE = '\n\n| Detail | iPhone 17 | Samsung Galaxy S26 |\n|---|---|---|\n| Price in India | ₹89,100 [1] | ₹87,999 [2] |\n| Weight | 177 g | 167 g |\n| Battery | 3,692 mAh | 4,300 mAh |'

    def turn(self, text): return correct_comparison_direction(text + self.TABLE)[0].removesuffix(self.TABLE)

    def test_words_follow_the_figures_of_the_table(self):
        self.assertEqual(self.turn('The S26 is lighter and has a larger battery, while the iPhone 17 starts at a slightly lower price point.'),
                         'The S26 is lighter and has a larger battery, while the iPhone 17 starts at a slightly higher price point.')
        self.assertEqual(self.turn('The iPhone 17 is cheaper than the S26.'), 'The iPhone 17 is more expensive than the S26.')

    def test_right_or_unclear_sentences_stay(self):
        for text in ('The iPhone 17 is heavier, and the S26 is cheaper.', 'The iPhone 17 is not cheaper.', 'Buy the cheaper one.', 'The display of the iPhone 17 is smaller.'):
            self.assertEqual(self.turn(text), text)
        unknown = 'The iPhone 17 is cheaper.\n\n| Detail | iPhone 17 | Galaxy S26 |\n|---|---|---|\n| Price | — | ₹87,999 |'
        self.assertEqual(correct_comparison_direction(unknown)[0], unknown)


class ElsewhereTests(unittest.TestCase):
    def test_marks_leave_the_history_and_the_voice(self):
        text = 'It is 300 metres high [1][2]. `rows [1]` stays.\n\n*Diagram based on [2]*\n'
        self.assertEqual(strip_marks(text).strip(), 'It is 300 metres high. `rows [1]` stays.')
        from voice_runtime import sanitize_spoken_text
        self.assertNotRegex(sanitize_spoken_text('It is 300 metres high [1][2]. It opened in 2021 [1].'), r'\[|\b1\b')

    def test_an_exported_answer_lists_the_pages_it_cites(self):
        _, check = finalize('The Granite Pier is 140 metres long [2].')
        self.assertEqual(cited_source_list({'intelligence': {'sources': SOURCES, 'citationValidation': check}}), '- [2] Pier report: https://b.org')
        for other in (None, {}, {'intelligence': None}, {'intelligence': {'sources': SOURCES}}):
            self.assertEqual(cited_source_list(other), '')


class UnavailableTests(unittest.TestCase):
    def test_reasons_are_plain_words(self):
        for error, words in [('<urlopen error [Errno 11001] getaddrinfo failed>', 'could not reach the internet'), ('No search provider configured. Open', 'no search provider'),
                             ('https://a.org: Website returned HTTP 403', 'do not allow automated reading'), ('strange', 'no readable page')]:
            self.assertIn(words, host.unavailable_reason(error))

    def test_the_model_is_told_and_nothing_can_be_cited(self):
        packet = host.unavailable_packet('c1', '', 'Search the web for the Basalt Prize', 'this PC could not reach the internet')
        self.assertEqual((packet['state'], packet['sources'], packet['contextSourceIds']), ('UNAVAILABLE', [], []))
        self.assertIn('No web page was read', packet['context']); self.assertIn('Never invent', packet['context'])
        backend = SimpleNamespace(_intelligence_packet=packet, current='c1')
        self.assertEqual(host.finish(backend, 'I could not look it up [1].'), 'I could not look it up [1].')


if __name__ == '__main__':
    unittest.main()
