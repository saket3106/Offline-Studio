"""What reading 40 unseen answers showed: the newest figure wins, invented names get no borrowed facts, named documentation is opened."""
import datetime
import unittest

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
from intelligence import researched_calculation
from intelligence_engine import (FRESH_KNOWLEDGE, NAMED_DOCS, compact_query, conflict_note, documentation_site, fact_table_context, finalize_citations,
                                 fitting_passages, only_about, page_blocks, request_dates, unknown_name)
from knowledge_engine import tokens
from research_evidence import asked_conflicts, newest_counts
from research_network import ResearchError, extract_page


def page(ident, excerpt, published='', title='Page', host=''):
    return {'id': ident, 'url': f'https://{host or ident.lower()}.org/x', 'title': title, 'excerpt': excerpt, 'published': published, 'fetchStatus': 'FETCHED'}


class NewestFigureTests(unittest.TestCase):
    QUERY = 'How many confirmed moons does the planet Zorbin have?'
    PAGES = [page('K1', 'In March 2025 Zorbin reached 274 moons.', '2025-03-11'),
             page('K2', 'Zorbin has 293 confirmed moons as of August 2026, and Quell has 115 moons.', '2026-08-20'),
             page('K3', 'An additional 128 moons of Zorbin were announced. Only 64 moons of Zorbin have names.', '2026-09-01')]

    def test_the_latest_dated_count_is_first(self):
        row = newest_counts(self.PAGES, self.QUERY)[0]
        self.assertEqual((row['newest']['value'], row['newest']['asOf'], row['newest']['sourceIds']), ('293', 'as of August 2026', ['K2']))
        self.assertEqual([old['value'] for old in row['older']], ['274'])

    def test_the_model_is_told_which_one_is_newest(self):
        note = conflict_note({'sources': self.PAGES, 'potentialConflicts': newest_counts(self.PAGES, self.QUERY)})
        self.assertIn('newest figure is 293 (as of August 2026, source 2)', note); self.assertIn('274', note)

    def test_a_count_without_a_day_is_not_ranked(self):
        self.assertEqual(newest_counts([page('K1', 'Zorbin has 274 moons.'), page('K2', 'Zorbin has 293 moons.')], self.QUERY), [])

    def test_only_counted_things_are_compared(self):
        pages = [page('K1', 'timeout 30 seconds, head 2', '2026-01-01'), page('K2', 'timeout 10 seconds, head 3', '2026-02-01')]
        for query in ('What is the default timeout of the health check?', 'Which heading sizes does the page use?'):
            self.assertEqual(newest_counts(pages, query) + asked_conflicts(pages, query), [])


class RequestTests(unittest.TestCase):
    TODAY = datetime.date(2026, 12, 4)

    def test_this_year_is_a_year(self):
        self.assertIn('"this year" means 2026', request_dates('Who won the prize this year?', self.TODAY))
        self.assertIn('"last year" means 2025', request_dates('Who won it last year?', self.TODAY))
        self.assertEqual(request_dates('Who won the 2024 prize?', self.TODAY), '')

    def test_records_are_looked_up_and_geography_is_not(self):
        for query in ('What is the tallest bridge in the world?', 'Older pages say 146 moons. Is that right?', 'I have read 146 and 274.'):
            self.assertTrue(FRESH_KNOWLEDGE.search(query), query)
        for query in ('What is the highest mountain in the world?', 'What is the longest river in the world?', 'Write a poem about the sea.'):
            self.assertFalse(FRESH_KNOWLEDGE.search(query), query)

    def test_documentation_asked_for_by_name(self):
        for query, site in (('According to the Docker documentation, what is the default?', 'docs.docker.com'), ('Check MDN for Array.at', 'developer.mozilla.org'),
                            ('What do the Python docs say about batched?', 'docs.python.org')):
            self.assertTrue(NAMED_DOCS.search(query), query); self.assertEqual(documentation_site(query), site)
        self.assertTrue(NAMED_DOCS.search('According to RFC 9110, what is 418?'))
        search = compact_query('According to the official Docker documentation, what are the defaults of HEALTHCHECK?')
        self.assertNotIn('ccording', search); self.assertIn('Docker', search); self.assertIn('HEALTHCHECK', search)
        for query in ('Summarise my documentation', 'I keep a python in a tank'):
            self.assertEqual(documentation_site(query), '')

    def test_a_looked_up_formula_is_calculated(self):
        self.assertTrue(researched_calculation('Look up the rocket equation and calculate delta-v for 450 s and a mass ratio of 10.'))
        for query in ('Look up the rocket equation.', 'Write a Python function to compute 10 primes', 'Who won in 2026?'):
            self.assertFalse(researched_calculation(query), query)


class UnknownNameTests(unittest.TestCase):
    PAGES = [page('K1', 'Valtrex is taken as 500 mg twice a day.', title='Valtrex dosage')]

    def test_a_name_no_page_mentions(self):
        self.assertEqual(unknown_name('What is the adult dose of Velturexin?', self.PAGES), 'Velturexin')

    def test_known_names_languages_and_formats_are_fine(self):
        for query in ('What is the adult dose of Valtrex?', 'Explain the dose of Valtrex in Spanish', 'Draw the dose of Valtrex as a Mermaid diagram',
                      'Latest Medicine Dosage Guidance About Common Treatments'):
            self.assertEqual(unknown_name(query, self.PAGES), '', query)

    def test_accents_do_not_hide_a_name(self):
        self.assertEqual(unknown_name('Who killed Olof Palmér then?', [page('K1', 'Olof Palmer was shot in 1986.')]), '')

    def test_pages_stay_when_the_request_names_something_else_too(self):
        self.assertTrue(only_about('What is the adult dose of Velturexin?', 'Velturexin'))
        self.assertFalse(only_about('Compare the climate of Berlin and Xandorf', 'Xandorf'))

    def test_without_pages_nothing_is_claimed(self):
        self.assertEqual(unknown_name('What is the dose of Velturexin?', []), '')


class PassageTests(unittest.TestCase):
    def chosen(self, text, query, limit=900):
        return str(fitting_passages(page_blocks(text), set(tokens(query)), limit))

    def test_the_reason_before_a_therefore_comes_too(self):
        filler = '\n\n'.join(f'Section {n} covers caching rules for shared proxies and their stored replies in some detail.' for n in range(12))
        text = filler + '\n\nAn April joke of 1998 was implemented by many servers.\n\nTherefore, the teapot code is reserved and cannot be assigned.\n\n' + filler
        self.assertIn('April joke of 1998', self.chosen(text, 'why is the teapot code reserved'))

    def test_later_version_notes_about_the_same_thing_come_too(self):
        filler = '\n\n'.join(f'Paragraph {n} describes futures and callbacks in general terms for the reader.' for n in range(12))
        text = (filler + '\n\nChanged in version 3.5: If max_workers is None, the default worker count is the processors multiplied by 5.'
                '\n\nChanged in version 3.6: A thread_name_prefix argument was added.'
                '\n\nChanged in version 3.8: Default value of max_workers is changed to min(32, processors + 4) so worker threads are kept.\n\n' + filler)
        self.assertIn('min(32', self.chosen(text, 'default max_workers worker count multiplied'))


MARKDOWN = """---
title: Probe reference
date: 2026-03-04
---
# Probe

![logo](x.png) See [the guide](https://e.org/a_(b)) for the whole story of probes and how they are started.

The options that can appear before the command are:

- `--interval=DURATION` (default: `30s`)
- `--start-period=DURATION` (default: `0s`)
- `--retries=N` (default: `3`)
"""


class MarkdownPageTests(unittest.TestCase):
    def read(self, kind='text/markdown; charset=utf-8', body=MARKDOWN):
        return extract_page({'url': 'https://docs.e.org/probe/', 'headers': {'content-type': kind}, 'body': body.encode(), 'sha256': 'x'})

    def test_a_site_may_answer_in_markdown(self):
        read = self.read()
        self.assertEqual((read['title'], read['published'], read['extraction']['method']), ('Probe reference', '2026-03-04', 'markdown'))
        self.assertIn('See the guide for the whole story', read['text'])
        for gone in ('title:', 'logo', 'https://e.org'):
            self.assertNotIn(gone, read['text'])

    def test_the_defaults_of_an_option_list_are_found_together(self):
        blocks = page_blocks(self.read()['text'])
        chosen = fitting_passages(blocks, set(tokens('probe default interval start period retries')), 400)
        self.assertTrue(all(value in str(chosen) for value in ('30s', '0s', '`3`')), chosen)

    def test_other_kinds_are_still_refused(self):
        with self.assertRaises(ResearchError):
            self.read('application/zip')


class AnswerTests(unittest.TestCase):
    def test_a_spliced_source_id_never_reaches_the_reader(self):
        sources = [page('K5b88b8e421fceba13', 'PostgreSQL 18 was released in 2025.'), page('Kf1d4e03f7e682931', 'SQLite is small.')]
        for slip in ('K5K88b8e421fceba130', 'K5b88b8e421fceba13K5b88'):
            text, _ = finalize_citations(f'PostgreSQL 18 was released in 2025 [{slip}].', {'sources': sources, 'contextSourceIds': [s['id'] for s in sources]})
            self.assertNotIn('K5', text)

    def test_ordinary_brackets_stay(self):
        text, _ = finalize_citations('Press [Kontrollzentrum] or read [K2].', {'sources': [page('K5b88b8e421fceba13', 'x')], 'contextSourceIds': []})
        self.assertIn('[Kontrollzentrum]', text); self.assertIn('[K2]', text)

    def test_a_table_that_is_mostly_empty_is_dropped(self):
        fact = {'item': 'Nokia 3310', 'attribute': 'Battery', 'value': '900 mAh', 'variant': '', 'evidence': 'Battery: 900 mAh', 'label': 'Battery'}
        packet = {'sources': [{**page('K1', 'Battery: 900 mAh', title='Nokia 3310 specs'), 'facts': [fact]}], 'contextSourceIds': []}
        context = fact_table_context(packet, 'Compare the Nokia 3310 and the Nokia 8210 in a table: battery, display, weight, price')
        self.assertEqual(context, ''); self.assertTrue(packet['factTable']['dropped']); self.assertEqual(packet['factTable']['markdown'], '')


if __name__ == '__main__':
    unittest.main()
