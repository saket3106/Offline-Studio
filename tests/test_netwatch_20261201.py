"""Network activity ledger (2026-12-01). No real network: a fake clock, fake connection rows, and the audit hook fed
directly. One test parses a numeric address through the real hook, which needs no DNS and sends nothing."""
import json
import socket
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path

from netwatch import ledger as nl

SOURCE = Path(__file__).resolve().parents[1]
Conn = namedtuple('Conn', 'pid raddr')
Addr = namedtuple('Addr', 'ip port')


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.clock = Clock()
        self.ledger = nl.NetworkLedger(Path(self.folder.name) / 'network_ledger.jsonl', clock=self.clock)

    def test_local_and_home_addresses_are_never_recorded(self):
        for host in ('127.0.0.1', 'localhost', '::1', '192.168.1.4', '10.2.3.4', '172.20.0.1', 'fe80::1%12',
                     '169.254.3.3', 'printer.local', '::ffff:192.168.0.9', '239.255.255.250', ''):
            self.assertTrue(nl.is_local(host), host)
            self.assertFalse(self.ledger.record(host, 80))
        for host in ('8.8.8.8', 'api.github.com', '172.32.0.1', '2606:4700::1111'):
            self.assertFalse(nl.is_local(host), host)
        self.assertEqual(self.ledger.summary()['connections'], 0)

    def test_repeats_fold_into_one_entry_with_a_count_and_purpose(self):
        with nl.purpose('Web search'):
            self.ledger.record('html.duckduckgo.com', 443)
            self.clock.now += 30
            self.ledger.record('html.duckduckgo.com', 443)
        self.ledger.record('api.github.com', 443, purpose_name='Update check')
        self.clock.now += nl.REPEAT_SECONDS + 1
        self.ledger.record('api.github.com', 443, purpose_name='Update check')
        summary = self.ledger.summary()
        self.assertEqual((summary['connections'], summary['hosts']), (4, 2))
        rows = [(e['host'], e['purpose'], e['count']) for e in summary['entries']]
        self.assertEqual(rows[0], ('api.github.com', 'Update check', 1))  # newest first
        self.assertEqual(sorted(rows), [('api.github.com', 'Update check', 1), ('api.github.com', 'Update check', 1),
                                        ('html.duckduckgo.com', 'Web search', 2)])
        self.assertEqual(nl.current_purpose(), '')  # the label ends with its block

    def test_saved_without_content_and_old_entries_expire(self):
        self.ledger.record('example.org', 443, purpose_name='Web search')
        self.ledger.save()
        saved = [json.loads(line) for line in self.ledger.path.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(set(saved[0]), {'host', 'port', 'how', 'process', 'purpose', 'first', 'last', 'count'})
        self.clock.now += nl.KEEP_SECONDS + 10
        self.assertEqual(nl.NetworkLedger(self.ledger.path, clock=self.clock).summary()['entries'], [])
        self.ledger.clear()
        self.assertEqual(self.ledger.path.read_text(encoding='utf-8'), '')

    def test_sweep_records_only_child_processes_going_outside(self):
        tree = {4100: 'llama-server.exe', 4200: 'QtWebEngineProcess.exe'}
        rows = [Conn(4100, Addr('127.0.0.1', 5000)), Conn(4200, Addr('140.82.112.6', 443)), Conn(9999, Addr('1.1.1.1', 443)),
                Conn(4100, ())]
        self.assertEqual(nl.sweep(self.ledger, connections=rows, tree=tree), 1)
        entry = self.ledger.summary()['entries'][0]
        self.assertEqual((entry['host'], entry['process'], entry['how']), ('140.82.112.6', 'QtWebEngineProcess.exe', 'open'))

    def test_audit_hook_names_the_host_and_folds_the_following_connect(self):
        previous = nl._ledger
        nl._ledger = self.ledger
        try:
            with nl.purpose('Model download'):
                nl._audit('socket.getaddrinfo', ('huggingface.co', 443, 0, 1, 0))
                nl._audit('socket.connect', (None, ('18.244.1.1', 443)))  # the address it just looked up
            nl._audit('socket.connect', (None, ('127.0.0.1', 8080)))
            nl._audit('socket.getaddrinfo', (b'localhost', 80, 0, 1, 0))
            nl._audit('open', ('x',))
            nl._audit('socket.connect', (None, 'not-a-tuple'))
        finally:
            nl._ledger = previous
        rows = [(e['host'], e['purpose'], e['how']) for e in self.ledger.summary()['entries']]
        self.assertEqual(rows, [('huggingface.co', 'Model download', 'lookup')])

    def test_real_hook_sees_a_python_lookup(self):
        ledger = nl.start(Path(self.folder.name) / 'live.jsonl', sweep_seconds=3600)
        with nl.purpose('Test lookup'):
            # A numeric documentation address with AI_NUMERICHOST is parsed locally: no DNS query, nothing sent.
            socket.getaddrinfo('203.0.113.7', 443, flags=socket.AI_NUMERICHOST)
        self.assertIn(('203.0.113.7', 'Test lookup'),
                      [(e['host'], e['purpose']) for e in ledger.summary()['entries']])


class BridgeTests(unittest.TestCase):
    def test_get_and_clear_network_activity_through_the_bridge(self):
        import app
        with tempfile.TemporaryDirectory() as folder:
            ledger = nl.NetworkLedger(Path(folder) / 'l.jsonl')
            ledger.record('api.github.com', 443, purpose_name='Update check')
            previous = nl._ledger
            nl._ledger = ledger
            try:
                shown = json.loads(app.DesktopBridge.getNetworkActivity(object()))
                self.assertTrue(shown['ok'])
                self.assertEqual([e['host'] for e in shown['entries']], ['api.github.com'])
                self.assertTrue(json.loads(app.DesktopBridge.clearNetworkActivity(object()))['ok'])
                self.assertEqual(json.loads(app.DesktopBridge.getNetworkActivity(object()))['connections'], 0)
            finally:
                nl._ledger = previous


class WiringTests(unittest.TestCase):
    def test_started_at_launch_labelled_and_packaged(self):
        app = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn("_netwatch.start(DATA_DIR/'network_ledger.jsonl')", app)
        self.assertIn("with purpose('Update check')", app)
        self.assertIn("label_thread('Web search')", (SOURCE / 'research_network.py').read_text(encoding='utf-8'))
        library = (SOURCE / 'model_library.py').read_text(encoding='utf-8')
        self.assertIn("label='Model download'", library); self.assertIn('with purpose(label)', library)
        self.assertIn("label='Model search'", (SOURCE / 'hub_library.py').read_text(encoding='utf-8'))
        self.assertIn("'netwatch', 'netwatch.ledger'", (SOURCE / 'Offline GPT.spec').read_text(encoding='utf-8'))
        self.assertIn("'netwatch/ledger.py'", (SOURCE / 'tools' / 'release_inplace.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
