"""The opt-in local API: off by default, 127.0.0.1 only, refuses web pages, speaks /v1 and Ollama-style /api."""
import http.client
import json
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import local_api
from local_api import LocalApi

ROOT = Path(__file__).resolve().parents[1]


class FakeEngine:
    def __init__(self):
        self.calls = []
        self.block = None

    def answer(self, messages, on_token, cancel_event, max_tokens=2048, temperature=0.6, top_p=None):
        self.calls.append({'messages': messages, 'max_tokens': max_tokens, 'temperature': temperature, 'top_p': top_p})
        if self.block is not None:
            self.block.wait(5)
            if cancel_event.wait(5):
                raise RuntimeError('cancelled')
        for word in ('Hello', ' from', ' this', ' PC'):
            if cancel_event.is_set():
                raise RuntimeError('cancelled')
            on_token(word)
        return {'text': 'Hello from this PC', 'prompt_tokens': 12, 'completion_tokens': 4, 'finish': 'stop'}

    def model(self):
        return {'id': 'Qwen3.5-9B-Q4_K_M', 'loaded': True, 'size': 5 * 1024**3, 'architecture': 'qwen35', 'context': 16384}


class LocalApiServes(unittest.TestCase):
    def setUp(self):
        self.engine = FakeEngine()
        self.api = LocalApi(self.engine.answer, self.engine.model, port=0).start()
        self.addCleanup(self.api.stop)
        self.port = self.api.server.server_address[1]

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        self.addCleanup(conn.close)
        data = json.dumps(body).encode() if body is not None else None
        conn.request(method, path, body=data, headers={'Content-Type': 'application/json', **(headers or {})})
        response = conn.getresponse()
        return response, response.read().decode('utf-8')

    def test_it_listens_on_loopback_only(self):
        self.assertEqual(self.api.server.server_address[0], '127.0.0.1')
        self.assertEqual(self.api.url, f'http://127.0.0.1:{self.port}')
        self.assertEqual(local_api.HOST, '127.0.0.1')

    def test_model_listings(self):
        r, text = self.request('GET', '/v1/models')
        self.assertEqual((r.status, json.loads(text)['data'][0]['id']), (200, 'Qwen3.5-9B-Q4_K_M'))
        r, text = self.request('GET', '/api/tags')
        self.assertEqual(json.loads(text)['models'][0]['details']['family'], 'qwen35')
        self.assertEqual(json.loads(self.request('GET', '/api/version')[1])['version'], local_api.OLLAMA_COMPAT_VERSION)
        show = json.loads(self.request('POST', '/api/show', {'model': 'x'})[1])
        self.assertEqual(show['model_info']['qwen35.context_length'], 16384)
        r, text = self.request('GET', '/')
        self.assertEqual((r.status, text), (200, 'Offline Studio local API is running'))

    def test_chat_completions(self):
        r, text = self.request('POST', '/v1/chat/completions', {'model': 'anything', 'messages': [
            {'role': 'developer', 'content': 'Be brief.'}, {'role': 'user', 'content': [{'type': 'text', 'text': 'Hi'}]}],
            'max_tokens': 99999, 'temperature': 0.1})
        reply = json.loads(text)
        self.assertEqual(r.status, 200)
        self.assertEqual(reply['choices'][0]['message'], {'role': 'assistant', 'content': 'Hello from this PC'})
        self.assertEqual((reply['choices'][0]['finish_reason'], reply['usage']['total_tokens'], reply['model']), ('stop', 16, 'Qwen3.5-9B-Q4_K_M'))
        call = self.engine.calls[-1]
        self.assertEqual(call['messages'], [{'role': 'system', 'content': 'Be brief.'}, {'role': 'user', 'content': 'Hi'}])
        self.assertEqual((call['max_tokens'], call['temperature']), (local_api.MAX_TOKENS, 0.1))
        self.assertIsNone(r.getheader('Access-Control-Allow-Origin'))

    def test_chat_completions_stream(self):
        r, text = self.request('POST', '/v1/chat/completions', {'messages': [{'role': 'user', 'content': 'Hi'}], 'stream': True,
                                                                'stream_options': {'include_usage': True}})
        self.assertEqual((r.status, r.getheader('Content-Type')), (200, 'text/event-stream'))
        events = [line[6:] for line in text.split('\n\n') if line.startswith('data: ')]
        self.assertEqual(events[-1], '[DONE]')
        chunks = [json.loads(e) for e in events[:-1]]
        self.assertEqual(chunks[0]['choices'][0]['delta'], {'role': 'assistant', 'content': ''})
        self.assertEqual(''.join(c['choices'][0]['delta'].get('content', '') for c in chunks), 'Hello from this PC')
        self.assertEqual((chunks[-1]['choices'][0]['finish_reason'], chunks[-1]['usage']['completion_tokens']), ('stop', 4))

    def test_ollama_chat_and_generate(self):
        r, text = self.request('POST', '/api/chat', {'model': 'qwen', 'messages': [{'role': 'user', 'content': 'Hi'}], 'options': {'num_predict': 64, 'temperature': 0.3}})
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        self.assertEqual(r.getheader('Content-Type'), 'application/x-ndjson')
        self.assertEqual(''.join(row['message']['content'] for row in rows), 'Hello from this PC')
        self.assertEqual((rows[-1]['done'], rows[-1]['eval_count'], rows[-1]['done_reason']), (True, 4, 'stop'))
        self.assertEqual((self.engine.calls[-1]['max_tokens'], self.engine.calls[-1]['temperature']), (64, 0.3))
        r, text = self.request('POST', '/api/chat', {'messages': [{'role': 'user', 'content': 'Hi'}], 'stream': False})
        self.assertEqual(json.loads(text)['message']['content'], 'Hello from this PC')
        r, text = self.request('POST', '/api/generate', {'prompt': 'Hi', 'system': 'Short.', 'stream': False, 'options': {'num_predict': -1}})
        self.assertEqual(json.loads(text)['response'], 'Hello from this PC')
        self.assertEqual(self.engine.calls[-1]['messages'][0], {'role': 'system', 'content': 'Short.'})

    def test_web_pages_and_rebinding_are_refused(self):
        for headers in ({'Host': 'attacker.example'}, {'Host': f'attacker.example:{self.port}'},
                        {'Origin': 'https://attacker.example'}, {'Origin': 'null'}, {'Origin': f'http://127.0.0.1:{self.port}'}):
            r, text = self.request('POST', '/v1/chat/completions', {'messages': [{'role': 'user', 'content': 'Hi'}]}, headers)
            self.assertEqual(r.status, 403, headers)
            self.assertIsNone(r.getheader('Access-Control-Allow-Origin'))
        self.assertEqual(self.engine.calls, [])
        r, _ = self.request('OPTIONS', '/v1/chat/completions', headers={'Origin': 'https://attacker.example', 'Access-Control-Request-Method': 'POST'})
        self.assertEqual((r.status, r.getheader('Access-Control-Allow-Origin')), (403, None))
        self.assertEqual(self.request('GET', '/v1/models', headers={'Host': f'localhost:{self.port}'})[0].status, 200)

    def test_a_refusal_does_not_spoil_the_next_request_on_the_same_connection(self):
        # Found on the installed app: a 403 sent before the body was read left the body on a kept-alive
        # connection, and the tool's next request came back 501 (the body was read as a request line).
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        self.addCleanup(conn.close)
        conn.request('POST', '/v1/chat/completions', body=json.dumps({'messages': [{'role': 'user', 'content': 'Hi'}]}).encode(),
                     headers={'Content-Type': 'application/json', 'Origin': 'https://attacker.example'})
        refused = conn.getresponse()
        refused.read()
        self.assertEqual(refused.status, 403)
        sock = conn.sock
        conn.request('GET', '/v1/models')
        self.assertEqual(conn.getresponse().status, 200)
        self.assertIs(conn.sock, sock)  # the same connection carried on
        self.assertEqual(self.engine.calls, [])

    def test_turning_it_off_also_ends_open_connections(self):
        # Found on the installed app: after Off, a tool's kept-alive connection was still answered.
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        self.addCleanup(conn.close)
        conn.request('GET', '/v1/models')
        first = conn.getresponse()
        first.read()
        self.assertEqual(first.status, 200)
        self.api.stop()
        try:
            conn.request('POST', '/v1/chat/completions', body=json.dumps({'messages': [{'role': 'user', 'content': 'Hi'}]}).encode(),
                         headers={'Content-Type': 'application/json'})
            answered = conn.getresponse().status
        except (OSError, http.client.HTTPException):
            answered = None
        self.assertIn(answered, (None, 503))
        self.assertEqual(self.engine.calls, [])

    def test_tools_pictures_and_bad_input_get_clear_errors(self):
        # Tool calling is supported since 2026-12-14 (test_local_api_tools_20261214); a malformed tool is still refused.
        cases = [({'messages': [{'role': 'user', 'content': 'Hi'}], 'tools': [{'type': 'function'}]}, 'Each tool must be'),
                 ({'messages': [{'role': 'user', 'content': 'Hi'}], 'tools': [{'type': 'function', 'function': {'name': 'bad name!'}}]}, 'tool name'),
                 ({'messages': [{'role': 'user', 'content': 'Hi'}], 'tools': [{'type': 'function', 'function': {'name': 'a'}}],
                   'tool_choice': {'type': 'function', 'function': {'name': 'b'}}}, 'not in tools'),
                 ({'messages': [{'role': 'user', 'content': [{'type': 'image_url', 'image_url': {'url': 'data:'}}]}]}, 'Pictures'),
                 ({'messages': []}, 'non-empty'),
                 ({'messages': [{'role': 'system', 'content': 'x'}]}, 'user message')]
        for body, words in cases:
            r, text = self.request('POST', '/v1/chat/completions', body)
            self.assertEqual(r.status, 400, body)
            self.assertIn(words, json.loads(text)['error']['message'])
        r, text = self.request('POST', '/api/chat', {'messages': [{'role': 'user', 'content': 'Hi', 'images': ['AAAA']}]})
        self.assertEqual((r.status, 'Pictures' in json.loads(text)['error']), (400, True))
        self.assertEqual(self.request('GET', '/v1/embeddings')[0].status, 404)
        self.assertEqual(self.engine.calls, [])

    def test_too_many_waiting_requests_get_busy(self):
        self.engine.block = threading.Event()
        threads = [threading.Thread(target=self.request, args=('POST', '/v1/chat/completions', {'messages': [{'role': 'user', 'content': 'Hi'}]}), daemon=True)
                   for _ in range(local_api.MAX_WAITING)]
        for t in threads:
            t.start()
        deadline = time.monotonic() + 5
        while len(self.engine.calls) < local_api.MAX_WAITING and time.monotonic() < deadline:
            time.sleep(0.02)
        r, text = self.request('POST', '/v1/chat/completions', {'messages': [{'role': 'user', 'content': 'Hi'}]})
        self.assertEqual((r.status, json.loads(text)['error']['type']), (503, 'server_busy'))
        self.engine.block.set()
        self.api.stop()  # stopping cancels what is still generating
        for t in threads:
            t.join(10)
        self.assertFalse(any(t.is_alive() for t in threads))

    def test_a_tool_that_hangs_up_stops_the_generation(self):
        cancelled, started = threading.Event(), threading.Event()

        def endless(messages, on_token, cancel_event, **_):
            started.set()
            while not cancel_event.is_set():
                on_token('word ')
                time.sleep(0.01)
            cancelled.set()
            raise RuntimeError('cancelled')
        import socket, struct
        api = LocalApi(endless, self.engine.model, port=0).start()
        self.addCleanup(api.stop)
        body = json.dumps({'messages': [{'role': 'user', 'content': 'go'}], 'stream': True}).encode()
        client = socket.create_connection(('127.0.0.1', api.server.server_address[1]), timeout=10)
        client.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n'
                       + f'Content-Length: {len(body)}\r\n\r\n'.encode() + body)
        self.assertIn(b'200 OK', client.recv(4096))
        # Hang up only once it is generating: a hang-up before that ends the request without generating at all.
        self.assertTrue(started.wait(5))
        client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))  # hang up hard
        client.close()
        self.assertTrue(cancelled.wait(5))

    def test_no_model_chosen(self):
        api = LocalApi(self.engine.answer, lambda: {}, port=0).start()
        self.addCleanup(api.stop)
        conn = http.client.HTTPConnection('127.0.0.1', api.server.server_address[1], timeout=10)
        self.addCleanup(conn.close)
        conn.request('GET', '/v1/models')
        r = conn.getresponse()
        self.assertEqual((r.status, json.loads(r.read())['error']['type']), (503, 'no_model'))

    def test_a_taken_default_port_falls_back(self):
        import socket
        holder = socket.socket(); self.addCleanup(holder.close)
        try:
            holder.bind(('127.0.0.1', local_api.DEFAULT_PORT)); holder.listen(1)
        except OSError:
            pass  # already taken on this PC: the fallback is exercised either way
        api = LocalApi(self.engine.answer, self.engine.model, port=local_api.DEFAULT_PORT)
        self.addCleanup(api.stop)
        with patch.object(local_api, 'FALLBACK_PORT', 0):
            api.start()
        self.assertTrue(api.running)
        self.assertNotEqual(api.server.server_address[1], local_api.DEFAULT_PORT)
        second = LocalApi(self.engine.answer, self.engine.model, port=api.server.server_address[1]).start()
        self.addCleanup(second.stop)
        self.assertFalse(second.running)  # a port in use is never shared
        self.assertIn('is in use', second.error)


class LocalApiSetting(unittest.TestCase):
    def test_off_by_default_and_only_on_or_off(self):
        import app
        from integrated_runtime import DEFAULT_CONFIG
        self.assertNotIn('local_api', DEFAULT_CONFIG)
        with patch.object(app, 'load_config', return_value={}), patch.object(app, 'start_at_login_enabled', return_value=False):
            prefs = app.desktop_preferences()
        self.assertEqual((prefs['local_api'], prefs['local_api_running'], prefs['local_api_url']), (False, False, ''))
        with self.assertRaises(ValueError):
            app.save_desktop_preferences({'local_api': 'yes'})
        with self.assertRaises(ValueError):
            app.save_desktop_preferences({'local_api_port': 80})

    def test_the_switch_starts_and_stops_it(self):
        import app
        engine = FakeEngine()
        saved = {}
        with patch.object(app, 'update_config', side_effect=lambda **kw: saved.update(kw)), \
             patch.object(app, 'load_config', side_effect=lambda: dict(saved, local_api_port=0)), \
             patch.object(app, 'start_at_login_enabled', return_value=False), \
             patch.object(app, 'local_api_answer', return_value=engine.answer), patch.object(app, 'local_api_model', return_value=engine.model), \
             patch.object(app, '_local_api', None):
            with self.assertRaises(ValueError):
                app.save_desktop_preferences({'local_api': True})  # needs the running app's engine
            prefs = app.save_desktop_preferences({'local_api': True}, engines=object())
            try:
                self.assertTrue(prefs['local_api'] and prefs['local_api_running'])
                self.assertTrue(prefs['local_api_url'].startswith('http://127.0.0.1:'))
            finally:
                prefs = app.save_desktop_preferences({'local_api': False}, engines=object())
            self.assertEqual((prefs['local_api'], prefs['local_api_running']), (False, False))
            self.assertEqual(saved['local_api'], False)

    def test_the_app_answers_with_its_own_model_and_no_tools(self):
        import app
        calls = []

        class Engines:
            last_completion_identity = {'promptTokens': 30, 'generatedTokens': 5, 'completionReason': 'length'}
            loaded_model = 'C:/Models/Qwen3.5-9B-Q4_K_M.gguf'
            runtime = type('R', (), {'context': 16384, 'model_descriptor': type('D', (), {'architecture': 'qwen35'})()})()

            def chat_completion(self, messages, **kw):
                calls.append(kw); kw['on_token']('Hi'); return 'Hi'
        out = app.local_api_answer(Engines())([{'role': 'user', 'content': 'x'}], lambda t: None, threading.Event(), max_tokens=10)
        self.assertEqual(out, {'text': 'Hi', 'prompt_tokens': 30, 'completion_tokens': 5, 'finish': 'length'})
        self.assertEqual((calls[0]['allowed_tools'], calls[0]['max_tokens']), ([], 10))
        with patch.object(app, 'load_config', return_value={'chat_backend': 'bundled', 'chat_context': 8192}):
            info = app.local_api_model(Engines())()
        self.assertEqual((info['id'], info['architecture'], info['context'], info['loaded']), ('Qwen3.5-9B-Q4_K_M', 'qwen35', 16384, True))

    def test_settings_offer_it_with_plain_words(self):
        page = (ROOT / 'frontend-source' / 'src' / 'product.jsx').read_text(encoding='utf-8')
        self.assertIn('<PrefSwitch label="Local API for coding tools" checked={!!prefs?.local_api} onChange={on => save({ local_api: on })} />', page)
        self.assertNotIn('OpenAI', page)
        self.assertIn("'local_api.py'", (ROOT / 'tools' / 'release_inplace.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
