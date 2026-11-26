"""Review fixes BUG-018 (host part) and BUG-059 (cards): actions run on a private copy and the card list is bounded.
No real app is launched: the launcher is a stub."""
import tempfile
import threading
import time
import unittest
from unittest import mock
from pathlib import Path

import assistant_host
from assistant_host import AssistantHost


class _Index:
    def apps(self):
        return []

    def resolve(self, query, limit=5):
        return []


class HostCardTests(unittest.TestCase):
    def make(self, launcher):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        host = AssistantHost(Path(tmp.name), lambda: {"assistant_enabled": True}, lambda payload: None, app_index=_Index())
        host.launcher = launcher
        return host

    def card(self, host, card_id='c1', status='awaiting'):
        card = {"id": card_id, "kind": "launch", "source": "chat", "status": status, "createdAt": time.time(),
                "app": {"name": "Stub"}}
        host.cards[card_id] = card
        return card

    def test_readers_never_see_a_half_updated_card(self):
        started, release = threading.Event(), threading.Event()
        seen = []

        def launcher(app):
            started.set()
            release.wait(5)

        host = self.make(launcher)
        card = self.card(host)
        worker = threading.Thread(target=host.execute, args=('c1',))
        worker.start()
        self.assertTrue(started.wait(5))
        with host.lock:
            seen.append(dict(card))
        release.set()
        worker.join(5)
        self.assertEqual(seen[0]['status'], 'running')
        self.assertNotIn('summary', seen[0])
        self.assertEqual(card['status'], 'done')
        self.assertIn('Stub', card['summary'])

    def test_failure_is_published(self):
        def launcher(app):
            raise OSError('not found')

        host = self.make(launcher)
        card = self.card(host)
        result = host.execute('c1')
        self.assertFalse(result['ok'])
        self.assertEqual(card['status'], 'error')

    def test_finished_cards_are_bounded(self):
        host = self.make(lambda app: None)
        for index in range(assistant_host.MAX_CARDS + 50):
            self.card(host, f'old{index}', status='done')
        self.card(host, 'live', status='awaiting')
        host.power = mock.Mock()  # never query or change the real power plans
        with mock.patch.object(assistant_host.aa, 'detect', return_value={'kind': 'power', 'mode': 'normal'}):
            host.plan('use the balanced power plan', 'chat')
        self.assertLessEqual(len(host.cards), assistant_host.MAX_CARDS + 1)
        self.assertIn('live', host.cards)


if __name__ == '__main__':
    unittest.main()
