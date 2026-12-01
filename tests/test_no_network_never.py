"""Internet access = Never ('offline'): no request may reach the network, whatever the question or grant.

Every socket entry point is replaced with a tripwire, so a single DNS lookup or connect fails the test."""
import socket, sqlite3, tempfile, threading, unittest, urllib.request
from pathlib import Path
from unittest.mock import patch

from workspace_services import LocalWorkspace, migrate_database
from research_network import NetworkGrant
from intelligence_engine import IntelligenceEngine, needs_web
from intelligence_actions import AgentIntelligence


class Tripwire(AssertionError):
    pass


CALLS = []


def trip(*args, **kwargs):
    # Recorded first: code that swallows exceptions must not hide a network attempt.
    CALLS.append(args[:2])
    raise Tripwire('network used: %r' % (args[:2],))


class NoNetworkWhenNeverTests(unittest.TestCase):
    QUESTIONS = (
        'What is the weather in Paris today?',
        'Latest news about the stock market this morning',
        'Read https://example.org/orchid and summarise it',
        'search the web for the newest Python release',
    )

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); root = Path(tmp.name)
        con = sqlite3.connect(root / 'offline_gpt.sqlite3', check_same_thread=False); self.addCleanup(con.close)
        migrate_database(con, root)
        self.ws = LocalWorkspace(con, threading.RLock(), root)
        self.engine = IntelligenceEngine(self.ws, {'intelligence_mode': 'offline', 'research_permission': 'always'})
        self.tripwires = [patch('socket.create_connection', trip), patch('socket.getaddrinfo', trip),
                          patch.object(socket.socket, 'connect', trip), patch.object(socket.socket, 'connect_ex', trip),
                          patch('urllib.request.urlopen', trip)]
        for wire in self.tripwires: wire.start(); self.addCleanup(wire.stop)
        CALLS.clear()

    def test_fresh_installs_can_search_when_automatic_but_ask_first(self):
        # Automatic promised "searches the web when a question needs current facts", but a fresh install had no
        # provider (2026-12-01). The default is the built-in web search; each search still asks before going online.
        from integrated_runtime import DEFAULT_CONFIG
        from intelligence_engine import settings
        values = settings(DEFAULT_CONFIG)
        self.assertEqual(values['intelligence_mode'], 'hybrid')
        self.assertEqual(values['research_provider'], 'web')
        self.assertEqual(values['research_permission'], 'ask')
        source = (Path(__file__).resolve().parents[1] / 'intelligence_host.py').read_text(encoding='utf-8')
        self.assertIn("config.get('research_provider')=='web' and config.get('intelligence_mode','hybrid')!='offline'", source)

    def test_needs_web_is_false_in_never_mode(self):
        for question in self.QUESTIONS:
            self.assertFalse(needs_web(question, 'offline'), question)

    def test_prepare_never_touches_the_network_even_with_a_grant_or_force(self):
        for question in self.QUESTIONS:
            grant = NetworkGrant.issue('test', question)
            for kwargs in ({}, {'grant': grant}, {'grant': grant, 'force_web': True}, {'mode': 'web', 'grant': grant}):
                with self.subTest(question=question, kwargs=sorted(kwargs)):
                    try:
                        result = self.engine.prepare(question, **kwargs)
                    except Tripwire:
                        raise
                    except Exception:
                        continue  # refusing is fine; reaching the network is not
                    fetched = (result or {}).get('counts', {}).get('fetched', 0) if isinstance(result, dict) else 0
                    self.assertEqual(fetched, 0)
        self.assertEqual(CALLS, [])

    def test_positive_control_web_mode_does_reach_for_the_network(self):
        """Proves the tripwire works: the same request with Internet access = Always search tries to connect."""
        web = IntelligenceEngine(self.ws, {'intelligence_mode': 'web', 'research_permission': 'always'})
        question = 'Read https://example.org/orchid and summarise it'
        try:
            web.prepare(question, grant=NetworkGrant.issue('test', question))
        except Exception:
            pass
        self.assertTrue(CALLS, 'the tripwire never fired in web mode, so the Never test would prove nothing')

    def test_agent_tools_offer_no_web_research(self):
        agent = AgentIntelligence.__new__(AgentIntelligence)
        agent.engine = self.engine; agent.grant = NetworkGrant.issue('test', 'anything')
        self.assertNotIn('research_web', agent.available())


if __name__ == '__main__':
    unittest.main()
