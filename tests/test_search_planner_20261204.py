"""The chat model plans the web searches and a second round (live test of 20 web questions, 2026-12-04)."""
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import research_network; research_network._LOCAL_SEARCH.update(ok=False, checked=float('inf'))  # never the PC's real local search engine
import intelligence_engine as ie
from code_engine import extract_code_blocks
from intelligence_engine import (IntelligenceEngine, NetworkGrant, citation_context, finalize_citations, parse_missing, parse_search_plan,
                                 planned_on_topic, planned_searches, rule_search, spread_sites, topic_query, web_judge_candidate, needs_web)
from math_engine import extract_and_evaluate_math
from memory_manager import calculate_dynamic_context_budget
from pc_control import quick_command
from router import route_request


def row(search, title, url='https://example.org/a', snippet=''):
    return {'searchQuery': search, 'title': title, 'url': url, 'snippet': snippet}


class ParseTests(unittest.TestCase):
    def test_plan_is_cleaned_and_bounded(self):
        raw = json.dumps({'queries': ['site:evil.example tides moon', 'https://x.example', 'Tides MOON', 'tides moon', 'neap tide cause', 'x'], 'follow_up': True})
        plan = parse_search_plan(raw, 3)
        self.assertEqual(plan['queries'], ['tides moon', 'neap tide cause'])
        self.assertTrue(plan['follow_up'])

    def test_unusable_replies_fall_back(self):
        for raw in ('', 'no json', '[]', '{"queries": []}', '{"queries": "a b"}', None):
            self.assertIsNone(parse_search_plan(raw), raw)
            self.assertEqual(parse_missing(raw), {'missing': [], 'queries': []})

    def test_follow_up_never_repeats_a_search(self):
        raw = json.dumps({'missing': ['birth date'], 'queries': ['Maria Example date of birth', 'tide height']})
        self.assertEqual(parse_missing(raw, 3, ['Tide height']), {'missing': ['birth date'], 'queries': ['Maria Example date of birth']})
        self.assertEqual(parse_missing(json.dumps({'missing': [], 'queries': ['more']}))['queries'], [])

    def test_measured_rule_plans_stay(self):
        for text in ('weather in Pune tomorrow', 'convert 250 US dollars to Indian rupees', 'compare the iPhone 16 and the Google Pixel 9', 'petrol price in Nagpur today'):
            self.assertTrue(rule_search(text), text)
        self.assertFalse(rule_search('Who won the last chess world championship?'))

    def test_current_question_also_asks_the_news(self):
        self.assertIn(('chess champion', ['bingnews']), planned_searches({'queries': ['chess champion', 'chess final score']}, 'Who is the current chess champion?'))


class ResultTests(unittest.TestCase):
    def test_encyclopedia_articles_match_by_title(self):
        wiki = 'https://en.wikipedia.org/wiki/X'
        for search, title in (('solid-state battery energy density electric cars', 'Solid'), ('React useEffectEvent stable version 2026', 'Firefox'), ('Edwin Hubble date of birth', 'Milky Way'), ('Lip-Bu Tan company', 'Lip')):
            self.assertFalse(planned_on_topic(row(search, title, wiki, search)), title)
        for search, title in (('QUIC handshake steps', 'QUIC'), ('UPI payment flow steps', 'Unified Payments Interface'), ('solid-state battery energy density', 'Solid-state battery'),
                              ('photosynthesis', 'Photosynthesis'), ('Intel CEO 2026', 'Intel'), ('Edwin Hubble date of birth', 'Edwin Hubble')):
            self.assertTrue(planned_on_topic(row(search, title, wiki)), title)

    def test_long_searches_need_three_shared_words(self):
        search = 'solid-state battery electric car timeline Toyota'
        self.assertFalse(planned_on_topic(row(search, 'Solid wood furniture for your car', 'https://shop.example/solid')))
        self.assertTrue(planned_on_topic(row(search, 'Toyota solid-state battery plan for electric cars')))

    def test_a_plus_model_is_another_model(self):
        page = {'title': 'Basalt S26+ - Full phone specifications', 'url': 'https://specs.example/basalt_s26+_5g.php'}
        self.assertTrue(ie.foreign_model(['Basalt S26', 'Zircon 17'], page))
        self.assertFalse(ie.foreign_model(['Basalt S26+', 'Zircon 17'], page))
        self.assertFalse(ie.foreign_model(['Basalt S26', 'Zircon 17'], {'title': 'Basalt S26 - Full phone specifications', 'url': 'https://specs.example/basalt_s26'}))

    def test_two_pages_of_one_site_first(self):
        urls = [f'https://www.a.org/{i}' for i in range(4)] + ['https://b.org/1']
        self.assertEqual(spread_sites(urls), ['https://www.a.org/0', 'https://www.a.org/1', 'https://b.org/1', 'https://www.a.org/2', 'https://www.a.org/3'])


class Planner:
    def __init__(self, plan, more=()): self.reply = plan; self.next = {'missing': ['something'] if more else [], 'queries': list(more)}; self.notes = None; self.planned = 0
    def plan(self, query, limit): self.planned += 1; return self.reply
    def more(self, query, notes, limit, known=()): self.notes = notes; return self.next


class Provider:
    """One page per search, its text says which; nothing leaves the PC."""
    CAPABILITIES = research_network.SearchProviders.CAPABILITIES
    searches = []
    refuse = ()

    def __init__(self, client, settings, secret=''): self.query_count = 0; self.query_budget = 9; self.responses = []; self.trace = []
    @staticmethod
    def capabilities(provider): return {'breadth': 'test', 'images': False}
    def search(self, query, engines=None, **_):
        self.query_count += 1; Provider.searches.append(query); slug = query.replace(' ', '-')
        return [dict(title=f'{query} page {i}', url=f'https://s{i}.example/{slug}', snippet=query, provider='ddg') for i in range(4)]
    def fetch_result(self, found):
        if any(part in found['url'] for part in Provider.refuse): raise research_network.ResearchError('Website returned HTTP 403')
        text = f"{found['title']}. The {found['searchQuery']} is described here in one long and complete sentence for the reader."
        return {'url': found['url'], 'title': found['title'], 'text': text, 'contentFingerprint': found['url'], 'fetchStatus': 'FETCHED'}


class PrepareTests(unittest.TestCase):
    QUERY = 'Search the web: how old is the winner of the Basalt Prize?'

    def setUp(self):
        from workspace_services import LocalWorkspace, migrate_database
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); root = Path(tmp.name)
        con = sqlite3.connect(root / 'offline_gpt.sqlite3', check_same_thread=False); self.addCleanup(con.close)
        migrate_database(con, root); self.ws = LocalWorkspace(con, threading.RLock(), root)
        Provider.searches = []; Provider.refuse = ()
        patch = mock.patch.object(ie, 'SearchProviders', Provider); patch.start(); self.addCleanup(patch.stop)

    def prepare(self, planner, query=None, **settings):
        query = query or self.QUERY
        engine = IntelligenceEngine(self.ws, {'intelligence_mode': 'hybrid', 'research_provider': 'web', **settings}, client_factory=lambda grant, *a, **k: SimpleNamespace(deadline=1e12, requests=0, bytes=0))
        if settings.get('local'): engine.search = lambda *a, **k: settings['local']
        return engine.prepare(query, chat='c', grant=NetworkGrant.issue('t', query), planner=planner)

    def test_second_round_searches_what_is_missing(self):
        planner = Planner({'queries': ['Basalt Prize winner'], 'follow_up': True}, ['Maria Example date of birth'])
        packet = self.prepare(planner)
        self.assertEqual(packet['searchPlan'], 'model')
        self.assertEqual(Provider.searches[-1], 'Maria Example date of birth')
        self.assertGreaterEqual(packet['followUp']['pagesRead'], 1)
        self.assertTrue(any('Maria-Example' in source['url'] for source in packet['sources']))

    def test_own_documents_never_reach_the_second_round(self):
        private = [{'id': 'K1', 'title': 'My diary', 'path': 'C:/diary.txt', 'excerpt': 'SECRET plan', 'fetchStatus': 'LOCAL'}]
        planner = Planner({'queries': ['Basalt Prize winner'], 'follow_up': True})
        self.prepare(planner, local=private)
        self.assertIn('Basalt Prize winner', planner.notes)
        self.assertNotIn('SECRET', planner.notes)
        self.assertNotIn('diary', planner.notes)

    def test_rules_search_without_a_usable_plan(self):
        for planner in (None, Planner(None)):
            Provider.searches = []
            packet = self.prepare(planner)
            self.assertEqual(packet['searchPlan'], 'rules')
            self.assertTrue(Provider.searches)

    def test_refused_pages_are_replaced(self):
        Provider.refuse = ('s0.', 's1.')
        packet = self.prepare(Planner({'queries': ['Basalt Prize winner', 'Basalt Prize history'], 'follow_up': False}))
        self.assertGreaterEqual(packet['counts']['analyzed'], 3)


class AnswerTests(unittest.TestCase):
    SOURCES = [{'id': 'K28c63470625cddcb', 'url': 'https://a.org', 'title': 'A', 'fetchStatus': 'FETCHED', 'excerpt': 'The tide turns twice a day.'},
               {'id': 'Kf1d4e03f7e682931', 'url': 'https://b.org', 'title': 'B', 'fetchStatus': 'FETCHED', 'excerpt': 'The moon pulls the sea.'}]

    def test_unknown_citations_are_not_shown(self):
        packet = {'sources': self.SOURCES, 'contextSourceIds': [s['id'] for s in self.SOURCES]}
        text, check = finalize_citations('The tide turns twice a day [Kaaaaaaaaaaaaaaaa]. The moon pulls the sea [Kf1d4e03f7e682391].', packet)
        self.assertEqual(text, 'The tide turns twice a day. The moon pulls the sea [2].')
        self.assertEqual(check['unverifiedCitationIds'], ['Kaaaaaaaaaaaaaaaa'])
        self.assertEqual(check['citedSourceIds'], ['Kf1d4e03f7e682931'])  # two digits swapped: clearly this source

    def test_code_keeps_its_brackets(self):
        packet = {'sources': self.SOURCES, 'contextSourceIds': [s['id'] for s in self.SOURCES]}
        code = "```python\n@app.get('/')\ndef root():\n    rows = [1]\n    return open_db()  # see {}\n```"
        text, check = finalize_citations('Call `close()` once ([K28c63470625cddcb]). It ends [1] .\n' + code.format('[K28c63470625cddcb]') + '\nThen the moon pulls the sea [2].', packet)
        self.assertEqual(text, 'Call `close()` once. It ends.\n' + code.format('').replace('see ', 'see') + '\nThen the moon pulls the sea [2].')
        self.assertEqual(check['citedSourceIds'], ['Kf1d4e03f7e682931'])  # "Call close() once" is in neither page
        self.assertEqual(len(check['unsupported']), 2)

    def test_an_open_fence_is_code_too(self):
        packet = {'sources': self.SOURCES, 'contextSourceIds': [s['id'] for s in self.SOURCES]}
        self.assertIn('run([1])', finalize_citations('So [1]:\n```python\nrun([1])', packet)[0])

    def test_plans_whose_date_has_passed_are_marked(self):
        day = __import__('datetime').date(2026, 12, 4); note = '[planned; that date has passed]'
        for text in ('Commercial operation is expected in the first half of 2026.', 'The plant is scheduled to start in March 2026.', 'Production will begin by 2025.', 'It was due in Q3 2026.', 'It is on track, with commercial operation expected in H1 2026.'):
            self.assertIn(note, ie.mark_passed_plans(text, day), text)
        for text in ('Commercial operation is expected in 2027.', 'It is planned for late 2026.', 'The plant opened in March 2024.', 'It will begin in 2025 and reach full output in 2028.', 'Sales grew in 2024.\nMore is expected.'):
            self.assertEqual(ie.mark_passed_plans(text, day), text)

    def test_a_one_column_table_is_read(self):
        self.assertEqual(research_network.table_lines([['Basalt'], ['Granite']]), ['Basalt', 'Granite'])

    def test_diagram_request_asks_for_a_diagram(self):
        text, _ = citation_context(self.SOURCES, query='Search the web for how tides work and draw a flowchart of it')
        self.assertIn('mermaid', text.rsplit('Write the answer now', 1)[1])

    def test_todays_date_stands_beside_current_evidence_only(self):
        self.assertIn('Today is', citation_context(self.SOURCES, query='What is the latest on the tide plant?')[0])
        self.assertNotIn('Today is', citation_context(self.SOURCES, query='Look up how tides work')[0])

    def test_a_sourced_report_has_room_in_a_large_window(self):
        self.assertEqual(calculate_dynamic_context_budget(category='detailed', total_context=16384)[0], 2000)
        self.assertEqual(calculate_dynamic_context_budget(category='detailed', total_context=4096)[0], 1000)

    def test_a_component_is_not_checked_as_python(self):
        self.assertEqual(extract_code_blocks('Use it:\n```jsx\nimport { useEffect } from "react";\nexport default App;\n```\n'), [])
        self.assertEqual(extract_code_blocks('import os\nprint(os.name)'), ['import os'])
        self.assertEqual(extract_code_blocks('```python\nx = 1\n```'), ['x = 1'])


class RequestTests(unittest.TestCase):
    def test_asking_for_sources_or_a_lookup_searches(self):
        for text in ('Look up how the QUIC handshake works', 'Research how heat pumps work and give me a block diagram', 'Check the current React documentation', 'Explain tides with sources'):
            self.assertTrue(needs_web(text, 'hybrid'), text)
        for text in ('Look up my notes', 'Explain why the sky is blue'):
            self.assertFalse(needs_web(text, 'hybrid'), text)

    def test_only_a_named_browser_opens_one(self):
        for text in ('Search the web for how a UPI payment works and draw a flowchart of it', 'search the web for solar panel prices', 'search google for heat pumps and explain them'):
            self.assertNotIn('open_website', [step['tool'] for step in quick_command(text) or []], text)
        self.assertEqual(quick_command('search google for heat pumps')[0]['tool'], 'open_website')

    def test_only_a_file_is_looked_for_in_the_folders(self):
        for text in ('where is Paris', 'find the derivative of x^2 sin x', 'find the loss function of DPO online and explain each term', 'find a good recipe for dal',
                     'search for the best phone under 20000', 'find three synonyms for happy', 'find the roots of x^2-5x+6'):
            self.assertNotIn('find_files', [step['tool'] for step in quick_command(text) or []], text)
        for text in ('find my resume', 'where is report.pdf', 'find the invoice pdf from March', 'search for my holiday photos', 'find the file notes'):
            self.assertEqual(quick_command(text)[0]['tool'], 'find_files', text)

    def test_a_long_find_online_request_searches(self):
        self.assertTrue(ie.needs_web('Find the loss function of direct preference optimization (DPO) online and explain each term.', 'hybrid'))
        self.assertFalse(ie.needs_web('Find a catchy title for an essay about teenagers and how they behave when shopping online', 'hybrid'))

    def test_any_language_can_need_the_web(self):
        self.assertTrue(web_judge_candidate('भारत में अभी रेपो रेट कितना है?', 'hybrid'))
        self.assertIn('रेपो', topic_query('भारत में अभी रेपो रेट कितना है?'))

    def test_an_address_is_no_calculation_and_no_code(self):
        self.assertIsNone(extract_and_evaluate_math('Read https://blog.python.org/2026/10/python-3150-final/ and list the features'))
        self.assertNotEqual(route_request('Read https://blog.python.org/2026/10/final/ and list the features')['category'], 'coding')
        self.assertNotEqual(route_request('What is the latest stable version of Python?')['category'], 'coding')
        self.assertEqual(route_request('Write a Python function that prints the latest version')['category'], 'coding')


if __name__ == '__main__':
    unittest.main()
