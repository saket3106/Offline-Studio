"""What reading 40 unseen answers showed: the newest figure wins, invented names get no borrowed facts, named documentation is opened."""
import datetime
import unittest

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
from intelligence import researched_calculation
from intelligence_engine import (FRESH_KNOWLEDGE, NAMED_DOCS, answer_shape, compact_query, comparison_items, conflict_note, documentation_note, documentation_first, documentation_words, citation_context, without_guessed_people, documentation_site, last_few, searches_for_last_few,
                                 drop_unsupported_figures, fact_table_context, finalize_citations, fitting_passages, only_about, page_blocks,
                                 product_items, request_dates, rule_search, strip_thinking_aloud, unknown_name)
from knowledge_engine import tokens
from research_evidence import asked_conflicts, newest_counts, unmentioned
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

    def test_who_joined_last_and_offered_numbers_are_looked_up(self):
        for query in ('Does NATO have 30, 31 or 32 members, and which country joined last?', 'Which was the last country to join the euro?', 'Does the EU have 27 or 28 states?',
                      'the newest member to join the team'):
            self.assertTrue(FRESH_KNOWLEDGE.search(query), query)
        for query in ('Pick 3 or 4 colours for me.', 'Who was first to climb it?', 'Write 2 or 3 lines about rain.', 'I left last.'):
            self.assertFalse(FRESH_KNOWLEDGE.search(query), query)

    def test_several_ids_in_one_bracket(self):
        from intelligence_engine import finalize_citations
        ids = ['K%016x' % n for n in (11, 12, 13)]
        rows = [dict(page(ident, 'The Basalt Tower in Oslo is 214 metres high and opened in 1998.', title='Basalt Tower'), id=ident) for ident in ids]
        packet = {'sources': rows, 'contextSourceIds': ids}
        for cited in (f'[{ids[0]}, {ids[1]}]', f'[{ids[0]}; {ids[1]},, {ids[2]}, ]', f'[{ids[0]}, 2]'):
            text, _ = finalize_citations(f'The Basalt Tower in Oslo is 214 metres high {cited}.', packet)
            self.assertNotRegex(text, r'K[0-9a-f]{12}|,,'); self.assertIn('[1]', text, text)
        text, _ = finalize_citations('The interval [0, 1] and the list [3, 4, 5] stay.', packet)
        self.assertIn('[0, 1]', text); self.assertIn('[3, 4, 5]', text)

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



class SecondReadingTests(unittest.TestCase):
    """From reading the third question set (20 questions) once."""

    def test_a_table_with_named_columns_is_no_comparison(self):
        self.assertEqual(comparison_items('Make a table of the last five chess championships with year, host and winner'), [])
        self.assertEqual(comparison_items('Make a table of iPhone 16 and Pixel 9 with price and battery'), ['iPhone 16', 'Pixel 9'])
        self.assertEqual(comparison_items('Create a comparison table of iPhone 16 with Pixel 9'), ['iPhone 16', 'Pixel 9'])

    def test_kinds_of_things_are_not_searched_like_products(self):
        query = 'Compare heat pumps and gas boilers: efficiency and lifetime'
        self.assertEqual(comparison_items(query), ['heat pumps', 'gas boilers'])
        self.assertEqual(product_items(query), []); self.assertFalse(rule_search(query))
        for query in ('iPhone 16 vs Pixel 9', 'nexon vs creta', 'compare nexus and lotus'):
            self.assertEqual(len(product_items(query)), 2, query); self.assertTrue(rule_search(query), query)

    def test_a_backed_figure_about_a_kind_of_thing_stays(self):
        table = '| Aspect | Heat pumps | Gas boilers |\n|---|---|---|\n| Efficiency | 300% | 85% |\n| Life | 20 years | 77 years |'
        evidence = '[Source 1] An A-rated model runs at 85 per cent. Such pumps reach 300% and last 20 years.'
        shown, dropped = drop_unsupported_figures(table, evidence, named=False)
        self.assertIn('85%', shown); self.assertNotIn('77', shown); self.assertEqual(dropped, ['77'])

    def test_what_no_page_mentions_is_missing(self):
        query = 'Where and in what year was the architect of the Basalt Tower born?'
        self.assertEqual(unmentioned(query, [page('K1', 'Ada Stone designed the Basalt Tower.')]), ['date or place of birth'])
        self.assertEqual(unmentioned(query, [page('K1', 'Ada Stone, born in Oslo, designed it.')]), [])
        self.assertEqual(unmentioned('Explain how stars are born', [page('K1', 'Gas collapses.')]), [])

    def test_a_building_is_not_born(self):
        query = 'Where and in what year was the architect of the Basalt Tower born?'
        for text in ('Chicago, where the skyscraper was born.', 'A new style was born with it.', 'At the age of steel it stood alone.'):
            self.assertEqual(unmentioned(query, [page('K1', text)]), ['date or place of birth'], text)
        for text in ('Ada Stone (born 1 April 1941) designed it.', 'Ada Stone (b. 1941) designed it.', 'Ada Stone was born in Oslo.', 'She was born April 1, 1941.',
                     'The architect, aged 84, died.', 'Birthplace: Oslo'):
            self.assertEqual(unmentioned(query, [page('K1', text)]), [], text)

    def test_the_last_few_are_counted_back_from_today(self):
        query = "Make a table of the last five men's football World Cups with year, host and winner."
        self.assertEqual(last_few(query), "men's football World Cups")
        for other in ('What happened in the last five years?', 'Repeat the last three messages', 'Who won the cup in 2026?', 'the last 10 minutes of the film'):
            self.assertEqual(last_few(other), '', other)
        found = [row[0] for row in searches_for_last_few(query, [('World Cup winners 2002 2006 2010 2014 2018 2022', None), ('World Cup hosts', ['ddg'])], '2026')]
        self.assertTrue(any('2026' in row for row in found)); self.assertIn('World Cup winners', found); self.assertIn('World Cup hosts', found)
        self.assertFalse(any('2002' in row for row in found))
        self.assertEqual(searches_for_last_few('cup of 2026', [('a 2001 2002 2003', None)], '2026'), [('a 2001 2002 2003', None)])
        note = request_dates(query, datetime.date(2026, 12, 4))
        self.assertIn('4 December 2026', note); self.assertEqual(request_dates('Who won the cup in 2026?', datetime.date(2026, 12, 4)), '')

    def test_the_named_documentation_counts(self):
        sources = [{'id': 'K1', 'url': 'https://github.com/python/cpython/issues/1', 'fetchStatus': 'FETCHED'},
                   {'id': 'K2', 'url': 'https://docs.python.org/3/library/x.html', 'fetchStatus': 'FETCHED'},
                   {'id': 'K3', 'url': 'https://notdocs.python.org.example/x', 'fetchStatus': 'FETCHED'}]
        note = documentation_note('Look in the Python docs: what is the limit?', sources)
        self.assertIn('is source 2.', note); self.assertEqual(documentation_note('What is the limit in Python?', sources), '')
        self.assertEqual(documentation_note('Look in the Python docs: what is the limit?', sources[:1]), '')

    def test_the_named_documentation_is_searched_with_few_words(self):
        self.assertEqual(documentation_words('Docker HEALTHCHECK default interval timeout official documentation')[-1], 'HEALTHCHECK default')
        self.assertEqual(documentation_words('Python ProcessPoolExecutor max_workers limit Windows 2026')[-1], 'ProcessPoolExecutor max_workers limit')
        self.assertEqual(documentation_words('Git rebase options'), ['Git rebase options'])

    def test_the_passage_with_the_answer_is_not_cut_off(self):
        other = 'This long paragraph is about another part of the module and says nothing that helps here at all. '
        text = '\n'.join([other * 4] * 5 + ['On Windows, max_workers must be at most 61.'])
        source = dict(page('K1a2b3c4d5e6f7a8b', text, title='Reference'), id='K1a2b3c4d5e6f7a8b')
        shown, used = citation_context([source], budget=2600, query='What is the highest max_workers on Windows?')
        self.assertIn('at most 61', shown); self.assertEqual(len(used), 1)

    def test_the_first_searches_name_no_one_from_memory(self):
        query = 'Where was the architect of the tallest building in the United States born?'
        plan = ['tallest building in the United States architect', 'birthplace and birth year of William Van Alen']
        self.assertEqual(without_guessed_people(plan, query), plan[:1])
        for query, plan in (('When was Ada Stone born?', ['Ada Stone birth date', 'Ada Stone biography']), ('Who is older?', ['Ada Stone age']),
                            ('birth of the United States Navy', ['United States Navy birth'])):
            self.assertEqual(without_guessed_people(plan, query), plan)

    def test_the_fitting_page_of_the_documentation_is_opened_first(self):
        site = 'docs.docker.com'; base = 'https://docs.docker.com/'
        rows = [{'url': 'https://blog.example/healthcheck', 'title': 'HEALTHCHECK interval timeout retries', 'snippet': ''},
                {'url': base + 'compose/init/', 'title': 'Use init containers', 'snippet': 'Containers that run first.'},
                {'url': base + 'reference/dockerfile/', 'title': 'Dockerfile reference', 'snippet': 'The health check runs interval seconds after the start period.'}]
        urls = documentation_first(site, [row['url'] for row in rows], rows, 'Docker docs: default interval, start period and retries of HEALTHCHECK?')
        self.assertEqual(urls, [rows[2]['url'], rows[1]['url'], rows[0]['url']])

    def test_the_documentation_is_quoted_beside_the_request(self):
        sources = [{'id': 'K1', 'url': 'https://github.com/python/cpython/issues/1', 'fetchStatus': 'FETCHED', 'excerpt': 'The limit of max_workers on Windows should be 60, I think.'},
                   {'id': 'K2', 'url': 'https://docs.python.org/3/library/x.html', 'fetchStatus': 'FETCHED', 'excerpt': 'On Windows, max_workers must be less than or equal to 61.\nSomething else is written on this other line.'}]
        note = documentation_note('Look in the Python docs: what is the highest max_workers on Windows?', sources)
        self.assertIn('equal to 61', note); self.assertNotIn('should be 60', note)

    def test_the_model_is_loaded_before_the_searches(self):
        import intelligence_host
        from types import SimpleNamespace
        from unittest import mock
        asked = []
        for ready, grant, backend, loads in ((False, 'g', 'bundled', 1), (True, 'g', 'bundled', 0), (False, None, 'bundled', 0), (False, 'g', 'lmstudio', 0)):
            asked.clear()
            engines = SimpleNamespace(runtime=SimpleNamespace(ready=ready), cfg={'chat_backend': backend}, resource_lock=__import__('threading').RLock(),
                                      ensure_chat=lambda **k: (asked.append(k['model']), (_ for _ in ()).throw(RuntimeError('no memory'))))
            worker = intelligence_host.PreparationWorker(None, {}, 'x', 'c', '', grant, engines, plan=True, model='m.gguf'); out = []
            worker.done.connect(out.append); worker.failed.connect(out.append)
            with mock.patch.object(intelligence_host, 'IntelligenceEngine') as engine:
                engine.return_value.prepare.return_value = {'ok': 1}; worker.run()
            self.assertEqual(asked, ['m.gguf'] * loads); self.assertEqual(out, [{'ok': 1}])  # a failed load is left to the answer

    def test_math_needs_no_import_in_a_calculation(self):
        from code_engine import run_compute
        self.assertIn('2.302', run_compute('ratio = 10\nprint(math.log(ratio))').stdout)

    def test_a_formula_is_asked_for_as_one(self):
        self.assertIn('LaTeX', answer_shape('Look up the Nernst equation and explain every symbol'))
        self.assertIn('numbers put in', answer_shape('Look up how the period follows from the axis and calculate it for 7000 km'))
        self.assertNotIn('LaTeX', answer_shape('Who won the cup in 2026?'))

    def test_thinking_aloud_is_left_out(self):
        text = '- The cup was held in 2022 [1].\n- The host won (Italy hosted; wait, correction: Germany hosted).\nOne. Wait, no, it was two. Three.'
        self.assertEqual(strip_thinking_aloud(text), '- The cup was held in 2022 [1].\nOne. Three.')
        for kept in ('Please wait, the server is starting.', 'Wait, then press Enter.', '```\n# wait, no\n```'):
            self.assertEqual(strip_thinking_aloud(kept), kept)

if __name__ == '__main__':
    unittest.main()
