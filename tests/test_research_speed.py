"""Research speed: page reading does not wait for the slowest page, and sites' robots files are fetched in parallel.

Synthetic pages and sleeps only; no network."""
import threading
import time
import unittest
from unittest import mock

import intelligence_engine as ie
from research_network import NetworkGrant, SafeWebClient


def reader(delays, failing=()):
    def read(url):
        time.sleep(delays[url])
        if url in failing:raise ValueError('blocked')
        return {'url': url}
    return read


class ReadPagesTests(unittest.TestCase):
    def test_stops_when_the_best_ranked_pages_are_in(self):
        delays = {'a': .05, 'b': .05, 'c': 3.0}
        begun = time.monotonic()
        rows = ie.read_pages(reader(delays), ['a', 'b', 'c'], enough=2, budget=10)
        self.assertLess(time.monotonic() - begun, 1.0)
        self.assertEqual([(url, page is not None) for url, page, _ in rows], [('a', True), ('b', True), ('c', False)])

    def test_a_failed_page_is_replaced_by_the_next_candidate(self):
        rows = ie.read_pages(reader({'a': .02, 'b': .02, 'c': .05}, failing={'b'}), ['a', 'b', 'c'], enough=2, budget=5)
        self.assertEqual([url for url, page, _ in rows if page], ['a', 'c'])

    def test_a_slow_better_ranked_page_gets_only_a_short_grace(self):
        with mock.patch.object(ie, 'READ_GRACE', .3):
            begun = time.monotonic()
            rows = ie.read_pages(reader({'a': 3.0, 'b': .02, 'c': .02}), ['a', 'b', 'c'], enough=2, budget=10)
        self.assertLess(time.monotonic() - begun, 1.5)
        self.assertEqual([url for url, page, _ in rows if page], ['b', 'c'])
        self.assertIsInstance(rows[0][2], TimeoutError)

    def test_budget_ends_reading(self):
        begun = time.monotonic()
        rows = ie.read_pages(reader({'a': 3.0, 'b': 3.0}), ['a', 'b'], enough=2, budget=.3)
        self.assertLess(time.monotonic() - begun, 1.5)
        self.assertTrue(all(page is None for _, page, _ in rows))


class RobotsParallelTests(unittest.TestCase):
    def test_two_sites_fetch_robots_at_the_same_time(self):
        client = SafeWebClient(NetworkGrant.issue('x', 'q'))
        active = []; peak = []; lock = threading.Lock()

        def request(url, headers=None, limit=None, timeout=None):
            with lock:active.append(url);peak.append(len(active))
            time.sleep(.2)
            with lock:active.remove(url)
            return {'status': 404, 'headers': {}, 'body': b''}
        client._request = request
        threads = [threading.Thread(target=client.check_robots, args=(f'https://site{i}.example/page',)) for i in range(2)]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        self.assertEqual(max(peak), 2)

    def test_robots_requests_use_the_short_timeout(self):
        client = SafeWebClient(NetworkGrant.issue('x', 'q')); seen = []
        client._request = lambda url, headers=None, limit=None, timeout=None: seen.append(timeout) or {'status': 404, 'headers': {}, 'body': b''}
        client.check_robots('https://example.org/a')
        client.check_robots('https://example.org/b')  # same site: fetched once
        self.assertEqual(seen, [SafeWebClient.ROBOTS_TIMEOUT])


class SearchWaitTests(unittest.TestCase):
    def setUp(self):
        import research_network
        self.rn = research_network
        self.saved = (research_network._WIKI_COOLDOWN[0], research_network._DDG_PAUSED_UNTIL[0])

    def tearDown(self):
        self.rn._WIKI_COOLDOWN[0], self.rn._DDG_PAUSED_UNTIL[0] = self.saved

    def provider(self, fetch):
        provider = self.rn.SearchProviders(mock.Mock(fetch=fetch, check=lambda: None), {'research_provider': 'web', 'research_max_queries': 9})
        provider.query_budget = 50
        return provider

    def test_wikipedia_refusing_twice_is_skipped_for_a_while_not_waited_on(self):
        calls = []
        def fetch(url, **_):
            calls.append(url); raise self.rn.ResearchError('Website returned HTTP 429')
        provider = self.provider(fetch)
        self.rn._WIKI_COOLDOWN[0] = 0.0
        with mock.patch.object(self.rn.time, 'sleep'):
            with self.assertRaises(self.rn.ResearchError):provider._json('https://en.wikipedia.org/w/api.php?a=1')
            begun = time.monotonic()
            with self.assertRaisesRegex(self.rn.ResearchError, 'limiting'):provider._json('https://en.wikipedia.org/w/api.php?a=2')
        self.assertEqual(len(calls), 2)  # the second call asked nothing
        self.assertLess(time.monotonic() - begun, .1)

    def test_a_hanging_duckduckgo_is_paused(self):
        def fetch(url, **_):raise TimeoutError('The website request timed out.')
        provider = self.provider(fetch)
        self.rn._DDG_PAUSED_UNTIL[0] = 0.0
        with self.assertRaisesRegex(self.rn.ResearchError, 'did not answer'):provider._duckduckgo('phone', 5)
        with self.assertRaisesRegex(self.rn.ResearchError, 'paused'):provider._duckduckgo('phone', 5)

    def test_engines_of_one_search_run_together_and_keep_their_order(self):
        provider = self.provider(lambda url, **_: None)
        def slow(source, query, images, page, limit):
            time.sleep(.3)
            return [{'url': f'https://{source}.example/{query}', 'title': source, 'snippet': ''}]
        provider._search = slow
        with mock.patch.object(self.rn, 'local_search_available', return_value=True):
            begun = time.monotonic()
            rows = provider.search('battery news', engines=['ddg', 'wikimedia', 'bingnews'])
        self.assertLess(time.monotonic() - begun, .6)
        self.assertEqual([row['title'] for row in rows], ['local', 'wikimedia', 'bingnews'])


if __name__ == '__main__':
    unittest.main()
