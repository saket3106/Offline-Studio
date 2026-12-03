"""Runtime audit 2026-12-03: phone answers, rejected tool calls, the capped-thinking answer, private text in the log."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import integrated_runtime
from integrated_runtime import EmptyVisibleResponseError, ToolCallCompletion, _LocalLlamaServer
from companion.server import CODE_TRIES, PAGE, PhoneAccess
from tests.test_tool_workflow import ScriptedEngine, ToolWorkflowTests


class RejectedToolCallTests(unittest.TestCase):
    def check(self, rejected):
        engine = ScriptedEngine([rejected, 'Here is the answer without that tool.'])
        with patch('tool_registry.ToolRegistry.execute_tool_call') as execute:
            _, done, failed, metrics = ToolWorkflowTests.run_worker(None, engine)
        execute.assert_not_called()
        self.assertFalse(failed)
        self.assertEqual(done, ['Here is the answer without that tool.'])
        self.assertEqual(metrics[-1]['tool_workflow']['finalization_reason'], 'invalid_tool_call')
        self.assertEqual(engine.requests[-1][1]['allowed_tools'], [])

    def test_a_tool_that_was_not_offered_runs_nothing_and_still_answers(self):
        self.check(ToolCallCompletion([{'id': 'a', 'name': 'calculator', 'arguments': {'expression': '1+1'}},
                                       {'id': 'b', 'name': 'not_a_tool', 'arguments': {}}]))

    def test_malformed_arguments_run_nothing_and_still_answer(self):
        self.check(ToolCallCompletion([{'id': 'a', 'name': 'calculator', 'arguments': {'wrong': 1}}]))


class CappedThinkingTests(unittest.TestCase):
    def test_the_second_pass_offers_no_tools(self):
        offered = []

        def once(self, messages, context, max_tokens, temperature, cancel_event, on_token, progress, memory_profile=None,
                 connection_callback=None, top_p=None, allowed_tools=None, reasoning_effort=None, response_schema=None):
            offered.append(allowed_tools)
            if len(offered) == 1:
                self._capped_reasoning = 'notes so far'
                raise EmptyVisibleResponseError('capped')
            return 'The answer.'
        server = _LocalLlamaServer.__new__(_LocalLlamaServer)
        server.last_generation_diagnostics = {}
        with patch.object(_LocalLlamaServer, '_complete_once', once):
            answer = server.complete([{'role': 'user', 'content': 'q'}], 4096, 2000, .2, threading.Event(), lambda _: None,
                                     lambda _: None, allowed_tools=['calculator'], reasoning_effort='high')
        self.assertEqual(answer, 'The answer.')
        self.assertEqual(offered, [['calculator'], []])  # None would offer every tool


class GenerationLogTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'intelligence.log'
        self.addCleanup(integrated_runtime._generation_logs_checked.discard, str(self.path))

    def test_old_answer_previews_are_removed_and_the_rest_kept(self):
        rows = [{'event': 'chat_generation', 'raw_output_length': 9, 'raw_output_preview': 'said "hi" \\ then\nmore, {"x": 1}', 'final_present': True},
                {'event': 'frontend_render', 'ms': 4}, {'event': 'chat_generation', 'n': 1, 'raw_output_preview': ''}]
        self.path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
        integrated_runtime._trim_generation_log(self.path)
        kept = self.path.read_text(encoding='utf-8')
        self.assertNotIn('raw_output_preview', kept)
        self.assertNotIn('said', kept)
        self.assertEqual(json.loads(kept.splitlines()[0]), {'event': 'chat_generation', 'raw_output_length': 9, 'final_present': True})
        self.assertEqual(json.loads(kept.splitlines()[1]), rows[1])

    def test_a_large_log_keeps_its_newest_whole_lines(self):
        self.path.write_text(''.join(json.dumps({'n': n}) + '\n' for n in range(1000)), encoding='utf-8')
        integrated_runtime._trim_generation_log(self.path, limit=2000)
        rows = [json.loads(line) for line in self.path.read_text(encoding='utf-8').splitlines()]
        self.assertEqual(rows[-1], {'n': 999})
        self.assertLess(self.path.stat().st_size, 1001)


class PhoneTests(unittest.TestCase):
    def test_phone_answers_offer_no_tools(self):
        import app
        seen = {}
        app.phone_answer(SimpleNamespace(chat_completion=lambda messages, **kw: seen.update(kw)))([{'role': 'user', 'content': 'hi'}], print, None)
        self.assertEqual(seen['allowed_tools'], [])

    def test_many_wrong_codes_from_changing_addresses_retire_the_code(self):
        access = PhoneAccess(lambda *_: None, host='127.0.0.1')
        first = access.new_code()
        wrong = '000000' if first != '000000' else '111111'
        with patch('companion.server.secrets.randbelow', return_value=int(first) ^ 1):
            for n in range(CODE_TRIES):
                self.assertIsNone(access.pair(f'192.168.1.{n}', wrong))
        self.assertNotEqual(access.code, first)

    def test_text_that_is_not_ascii_is_a_wrong_code_not_a_crash(self):
        access = PhoneAccess(lambda *_: None, host='127.0.0.1')
        access.new_code()
        self.assertIsNone(access.pair('192.168.1.5', '１２３४५६'))
        access.tokens.add('abc')
        self.assertFalse(access.authorized('é'))

    def test_the_address_is_looked_up_again_at_every_start(self):
        access = PhoneAccess(lambda *_: None, port=47815)
        for address in ('127.0.0.1', '127.0.0.2'):
            with patch('companion.server.private_ipv4_addresses', return_value=[address]):
                self.assertTrue(access.start(), access.error)
                self.assertIn(address, access.url)
                access.stop()

    def test_a_refused_message_does_not_stay_in_the_phone_conversation(self):
        self.assertIn('history.splice(-2)', PAGE)
        self.assertIn('messages:outgoing()', PAGE)


class DownloadToolTests(unittest.TestCase):
    def test_a_model_cannot_open_or_confirm_a_download(self):
        from pc_control import PCControl
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'setup.exe').write_bytes(b'x')
            ran, started = [], []
            control = PCControl(runner=ran.append, starter=started.append)
            control.known_folders_fn = lambda: {'downloads': folder}
            result = control.run('open_recent_downloads', {'open_file': 'true', 'confirm': 'true'})
            self.assertEqual(result.get('action'), 'revealed')
            self.assertEqual(started, [])


if __name__ == '__main__':
    unittest.main()
