"""Navigation while answering (2026-11-29): a reply stays bound to the chat it started in, other chats can be
opened and read meanwhile, and reopening the answering chat shows the reply so far."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

SRC = Path(__file__).resolve().parents[1]


class FakeStore:
    def __init__(self, titles):
        self.titles = titles

    def active_chat_title(self, cid):
        return self.titles.get(cid)


def backend(**kw):
    ns = SimpleNamespace(busy=True, current='A', operation_event_id='op1', voice_mode_active=False,
                         store=FakeStore({'A': 'Owner', 'B': 'Other'}), cancelled=0)
    ns.cancel_voice_input = lambda: setattr(ns, 'cancelled', ns.cancelled + 1)
    ns.__dict__.update(kw)
    return ns


class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.qt = QApplication.instance() or QApplication([])
        import app
        cls.app = app

    def bind(self, b):
        App = self.app.App
        b.live_reply_for = lambda cid: App.live_reply_for(b, cid)
        return b

    def bridge(self, b, rows=None):
        rows = rows or {'A': [{'id': 1, 'role': 'user', 'content': 'q'}], 'B': [{'id': 7, 'role': 'user', 'content': 'old'}]}
        return SimpleNamespace(backend=b, workspace_jobs={}, workspace_finished_ids=set(),
                               messages_for=lambda cid: [dict(m) for m in rows.get(cid, [])],
                               _cancel_pending_speech=lambda: self.fail('read-aloud of the reply must keep going'))

    def stream(self, b):
        App = self.app.App
        for event in ({'type': 'chat', 'id': 'op1', 'chatId': 'A', 'message': {'id': 'op1', 'role': 'assistant', 'status': 'Thinking'}},
                      {'type': 'append', 'id': 'op1', 'chatId': 'A', 'text': 'Hello '},
                      {'type': 'append', 'id': 'op1', 'chatId': 'A', 'text': 'world'},
                      {'type': 'activity', 'id': 'op1', 'chatId': 'A', 'activity': {'phase': 'Writing'}},
                      {'type': 'append', 'id': 'other', 'chatId': 'A', 'text': 'ignored'},
                      {'type': 'busy', 'chatId': 'A', 'value': True}):
            App._note_live_reply(b, event)

    def test_snapshot_folds_the_reply_like_the_page(self):
        b = self.bind(backend())
        self.stream(b)
        live = b.live_reply_for('A')
        self.assertEqual(live['content'], 'Hello world')
        self.assertTrue(live['streaming'])
        self.assertEqual(live['activity'], {'phase': 'Writing'})
        self.assertIsNone(b.live_reply_for('B'))
        b.busy = False
        self.assertIsNone(b.live_reply_for('A'))

    def test_opening_another_chat_keeps_the_reply_on_its_own_chat(self):
        b = self.bind(backend())
        self.stream(b)
        bridge = self.bridge(b)
        shown = json.loads(self.app.DesktopBridge._view_chat_while_busy(bridge, 'B'))
        self.assertEqual([m['id'] for m in shown], [7])
        self.assertEqual(b.current, 'A')
        self.assertEqual(b.view_chat, 'B')
        back = json.loads(self.app.DesktopBridge._view_chat_while_busy(bridge, 'A'))
        self.assertEqual([m['id'] for m in back], [1, 'op1'])
        self.assertEqual(back[-1]['content'], 'Hello world')
        self.assertIsNone(b.view_chat)

    def test_live_voice_agent_jobs_and_missing_chats_still_refuse(self):
        b = self.bind(backend(voice_mode_active=True))
        self.assertIn('error', json.loads(self.app.DesktopBridge._view_chat_while_busy(self.bridge(b), 'B')))
        b = self.bind(backend())
        bridge = self.bridge(b)
        bridge.workspace_jobs = {'job': object()}
        self.assertIn('error', json.loads(self.app.DesktopBridge._view_chat_while_busy(bridge, 'B')))
        bridge.workspace_jobs = {}
        self.assertIn('error', json.loads(self.app.DesktopBridge._view_chat_while_busy(bridge, 'gone')))
        self.assertFalse(hasattr(b, 'view_chat'))

    def test_viewed_chat_becomes_current_only_after_the_task_ends(self):
        App = self.app.App
        b = backend(view_chat='B')
        App._adopt_viewed_chat(b)
        self.assertEqual(b.current, 'A')  # still answering
        b.busy = False
        App._adopt_viewed_chat(b)
        self.assertEqual((b.current, b.view_chat), ('B', None))
        b = backend(busy=False, view_chat='deleted')
        App._adopt_viewed_chat(b)
        self.assertEqual(b.current, 'A')

    def test_wiring(self):
        text = (SRC / 'app.py').read_text(encoding='utf-8')
        load = text[text.index('    def loadChat(self,cid):'):][:400]
        self.assertIn('return self._view_chat_while_busy(cid)', load)
        self.assertIn('App._note_live_reply(self,event)', text)
        self.assertIn('QTimer.singleShot(0,lambda:App._adopt_viewed_chat(self))', text)
        # Chat-changing calls must keep refusing while a reply is written, or the owner chat could vanish mid-reply.
        for name in ('deleteChat(self,cid)', 'manageChats(self,raw_ids,restore=False)', 'switchBranch(self,fork_index,slot)', '_retry_last(self,note=\'\')'):
            self.assertRegex(text, r'def ' + __import__('re').escape(name) + r':\s+if self\.backend\.busy')

    def test_review_fixes(self):
        # Review 2026-11-29: queued stream events are filtered again when drawn (a switch inside one frame drew the
        # other chat's empty reply bubble), and Esc no longer stops a reply that is being written in another chat.
        main = (SRC / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8')
        self.assertIn('const events = pendingEvents.filter(e => !e.chatId || !currentChatRef.current || e.chatId === currentChatRef.current)', main)
        self.assertIn('busy && !(busyChatId && chatId && busyChatId !== chatId) && !voiceMode', main)
        titles = []
        b = backend(busy=False, view_chat='B', title=SimpleNamespace(setText=titles.append))
        self.app.App._adopt_viewed_chat(b)
        self.assertEqual((b.current, titles), ('B', ['Other']))  # the native title follows the adopted chat


if __name__ == '__main__':
    unittest.main()
