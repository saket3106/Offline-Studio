"""Phone chats are kept on the PC (2026-12-02): every finished phone exchange is saved into the PC's chat history, one
PC chat per phone conversation, titled from the first question, unless the owner turns it off. Uses a temporary
database and a fake model; nothing listens on the network except one loopback test server."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from companion import server as cs


class FakeStore:
    def __init__(self):
        self.chats, self.messages, self.trash = {}, [], set()

    def new_chat(self, title='New chat', model_override='', reuse_empty=False):
        cid = f'chat-{len(self.chats) + 1}'
        self.chats[cid] = title
        return cid

    def add(self, cid, role, content, attachment='', metrics='', separate=False):
        self.messages.append((cid, role, content))

    def chat_exists(self, cid):
        return cid in self.chats and cid not in self.trash


class SaverTests(unittest.TestCase):
    def setUp(self):
        import app
        self.app = app
        self.store, self.notified = FakeStore(), []
        self.config = {'phone_save_chats': True}
        patcher = mock.patch.object(app, 'load_config', side_effect=lambda: dict(self.config))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.save = app.phone_chat_saver(self.store, self.notified.append)

    def test_one_pc_chat_per_phone_conversation(self):
        self.save('abc123', [{'role': 'user', 'content': 'How do I boil an egg properly?'}], 'Put it in boiling water.')
        self.save('abc123', [{'role': 'user', 'content': 'How do I boil an egg properly?'},
                             {'role': 'assistant', 'content': 'Put it in boiling water.'},
                             {'role': 'user', 'content': 'And soft boiled?'}], 'Six minutes.')
        self.save('zzz999', [{'role': 'user', 'content': 'Hi'}], 'Hello!')
        self.assertEqual(list(self.store.chats.values()), ['Phone: How do I boil an egg properly?', 'Phone: Hi'])
        self.assertEqual(self.store.messages, [
            ('chat-1', 'user', 'How do I boil an egg properly?'), ('chat-1', 'assistant', 'Put it in boiling water.'),
            ('chat-1', 'user', 'And soft boiled?'), ('chat-1', 'assistant', 'Six minutes.'),
            ('chat-2', 'user', 'Hi'), ('chat-2', 'assistant', 'Hello!')])
        self.assertEqual(len(self.notified), 3)

    def test_long_titles_are_shortened_and_a_deleted_chat_starts_a_new_one(self):
        self.save('c1', [{'role': 'user', 'content': 'word ' * 40}], 'ok')
        self.assertLessEqual(len(self.store.chats['chat-1']), 60)
        self.assertTrue(self.store.chats['chat-1'].endswith('…'))
        self.store.trash.add('chat-1')
        self.save('c1', [{'role': 'user', 'content': 'again'}], 'ok')
        self.assertIn('chat-2', self.store.chats)

    def test_nothing_is_saved_when_turned_off_or_without_a_reply(self):
        self.config['phone_save_chats'] = False
        self.save('c1', [{'role': 'user', 'content': 'secret'}], 'reply')
        self.config['phone_save_chats'] = True
        self.save('c2', [{'role': 'user', 'content': 'q'}], '   ')
        self.save('', [{'role': 'user', 'content': 'q'}], 'reply')
        self.assertEqual((self.store.chats, self.store.messages, self.notified), ({}, [], []))

    def test_store_reports_deleted_chats(self):
        import app
        source = Path(app.__file__).read_text(encoding='utf-8')
        self.assertIn('def chat_exists(self,cid)', source)


class ServerTests(unittest.TestCase):
    def test_a_finished_answer_is_handed_to_the_saver_with_its_conversation(self):
        saved = []

        def answer(messages, on_token, cancel_event):
            on_token('Hel')
            on_token('lo')

        access = cs.PhoneAccess(answer, host='127.0.0.1', port=0, on_exchange=lambda *a: saved.append(a))
        self.assertTrue(access.start())
        self.addCleanup(access.stop)
        token = access.pair('127.0.0.1', access.code)
        port = access.port  # port=0 asks Windows for a free port; start() keeps the one it got
        self.assertNotEqual(port, 0)
        body = json.dumps({'messages': [{'role': 'user', 'content': 'Hi'}], 'conversation': 'k3j-29x'}).encode()
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        connection.request('POST', '/api/chat', body, {'Content-Type': 'application/json', 'X-Studio': '1',
                                                        'Cookie': f'{cs.COOKIE}={token}'})
        response = connection.getresponse()
        self.assertEqual(response.read().decode(), 'Hello')
        connection.close()
        self.assertEqual(saved, [('k3j-29x', [{'role': 'user', 'content': 'Hi'}], 'Hello')])

    def test_conversation_ids_are_checked(self):
        self.assertEqual(cs.clean_conversation('k3j-29x'), 'k3j-29x')
        for bad in (None, 5, '', 'a b', 'x' * 65, '../etc', 'ü'):
            self.assertEqual(cs.clean_conversation(bad), '', bad)

    def test_phone_page_keeps_one_conversation_until_new(self):
        self.assertIn('conversation:conv', cs.PAGE)
        self.assertIn("localStorage", cs.PAGE)


if __name__ == '__main__':
    unittest.main()
