"""Phone access (2026-12-01): the opt-in home-network server, driven on loopback with a fake model. Nothing is
reachable from outside this test; no real model, chat or network interface is used."""
import http.client
import json
import threading
import unittest
from pathlib import Path
from unittest import mock

from companion.server import PhoneAccess, allowed_client, clean_messages

SOURCE = Path(__file__).resolve().parents[1]


class PhoneAccessTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def answer(messages, on_token, cancel_event):
            self.calls.append(messages)
            for part in ('Hello', ' from', ' the PC'):
                on_token(part)
        self.access = PhoneAccess(answer, host='127.0.0.1', port=47715)
        self.assertTrue(self.access.start(), self.access.error)
        self.addCleanup(self.access.stop)

    def request(self, method, path, body=None, headers=None, cookie=''):
        connection = http.client.HTTPConnection('127.0.0.1', self.access.port, timeout=10)
        sent = {'Host': f'127.0.0.1:{self.access.port}'}
        if body is not None:
            sent.update({'Content-Type': 'application/json', 'X-Studio': '1'})
        if cookie:
            sent['Cookie'] = cookie
        sent.update(headers or {})
        connection.request(method, path, body=json.dumps(body) if body is not None else None, headers=sent)
        response = connection.getresponse()
        data = response.read().decode('utf-8')
        connection.close()
        return response, data

    def pair(self):
        response, _ = self.request('POST', '/api/pair', {'code': self.access.code})
        self.assertEqual(response.status, 200)
        cookie = response.getheader('Set-Cookie')
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=Strict', cookie)
        return cookie.split(';')[0]

    def test_page_is_served_with_a_strict_policy(self):
        response, page = self.request('GET', '/')
        self.assertEqual(response.status, 200)
        self.assertIn('Offline Studio', page)
        self.assertIn("connect-src 'self'", response.getheader('Content-Security-Policy'))
        self.assertEqual(response.getheader('X-Frame-Options'), 'DENY')
        self.assertEqual(self.request('GET', '/secret')[0].status, 404)

    def test_pairing_then_chat_streams_the_reply(self):
        cookie = self.pair()
        response, state = self.request('POST', '/api/state', {}, cookie=cookie)
        self.assertTrue(json.loads(state)['paired'])
        response, text = self.request('POST', '/api/chat', {'messages': [{'role': 'user', 'content': 'Hi'}]}, cookie=cookie)
        self.assertEqual(response.status, 200)
        self.assertEqual(text, 'Hello from the PC')
        self.assertEqual(self.calls, [[{'role': 'user', 'content': 'Hi'}]])

    def test_chat_needs_a_paired_phone_and_a_new_code_signs_phones_out(self):
        chat = {'messages': [{'role': 'user', 'content': 'Hi'}]}
        self.assertEqual(self.request('POST', '/api/chat', chat)[0].status, 401)
        self.assertEqual(self.request('POST', '/api/chat', chat, cookie='studio_phone=guess')[0].status, 401)
        cookie = self.pair()
        self.access.new_code()
        self.assertEqual(self.request('POST', '/api/chat', chat, cookie=cookie)[0].status, 401)
        self.assertEqual(self.calls, [])

    def test_wrong_codes_lock_out_after_five_tries(self):
        wrong = '000000' if self.access.code != '000000' else '111111'
        for _ in range(5):
            self.assertEqual(self.request('POST', '/api/pair', {'code': wrong})[0].status, 401)
        response, text = self.request('POST', '/api/pair', {'code': self.access.code})
        self.assertEqual(response.status, 403)  # even the right code waits out the lockout
        self.assertIn('Too many wrong codes', text)

    def test_other_hosts_and_cross_site_requests_are_refused(self):
        self.assertEqual(self.request('GET', '/', headers={'Host': 'evil.example:80'})[0].status, 421)  # DNS rebinding
        cookie = self.pair()
        response, _ = self.request('POST', '/api/chat', {'messages': [{'role': 'user', 'content': 'Hi'}]},
                                   headers={'X-Studio': ''}, cookie=cookie)
        self.assertEqual(response.status, 403)  # no custom header: not the page itself
        self.assertEqual(self.calls, [])
        for address, ok in (('192.168.1.20', True), ('10.0.0.5', True), ('127.0.0.1', True),
                            ('8.8.8.8', False), ('203.0.113.9', False), ('100.64.0.1', False), ('172.32.0.1', False), ('not-an-ip', False)):
            self.assertEqual(allowed_client(address), ok, address)

    def test_messages_are_bounded(self):
        self.assertEqual(clean_messages([{'role': 'user', 'content': 'x'}]), [{'role': 'user', 'content': 'x'}])
        for bad in ([], [{'role': 'system', 'content': 'x'}], [{'role': 'user', 'content': 'x' * 8001}],
                    [{'role': 'user', 'content': 'a'}, {'role': 'assistant', 'content': 'b'}],
                    [{'role': 'user', 'content': 'x'}] * 41, 'hello'):
            with self.subTest(bad=str(bad)[:40]), self.assertRaises(ValueError):
                clean_messages(bad)

    def test_stop_closes_the_port(self):
        port = self.access.port
        self.access.stop()
        self.assertFalse(self.access.running)
        self.assertEqual(self.access.url, '')
        with self.assertRaises(OSError):
            http.client.HTTPConnection('127.0.0.1', port, timeout=2).request('GET', '/')


class PhonePreferenceTests(unittest.TestCase):
    def test_off_by_default_and_wired(self):
        import app
        config = {}
        with mock.patch.object(app, 'load_config', lambda: dict(config)), \
                mock.patch.object(app, 'save_config', lambda c: config.update(c)), \
                mock.patch.object(app, 'start_at_login_enabled', lambda: False), \
                mock.patch.object(app, '_phone_access', None):
            prefs = app.desktop_preferences()
            self.assertFalse(prefs['phone_access'])
            self.assertEqual(prefs['phone_url'], '')
            with self.assertRaises(ValueError):
                app.save_desktop_preferences({'phone_access': 'yes'})
        source = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn("if load_config().get('phone_access') is True:start_phone_access(self.backend.engines,self.backend)", source)
        self.assertIn("save_desktop_preferences(json.loads(raw),self.backend.engines,self.backend)", source)
        spec = (SOURCE / 'Offline GPT.spec').read_text(encoding='utf-8')
        self.assertIn("'companion', 'companion.server'", spec)
        product = (SOURCE / 'frontend-source' / 'src' / 'product.jsx').read_text(encoding='utf-8')
        self.assertIn('save({ phone_access: on })', product)


if __name__ == '__main__':
    unittest.main()
