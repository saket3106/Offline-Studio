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


if __name__ == '__main__':
    unittest.main()
