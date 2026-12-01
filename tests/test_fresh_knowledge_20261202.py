"""Owner 2026-12-02: Automatic mode searches the web by itself for anything current, as online assistants do, and the
chat model decides the questions the rules leave open."""
import json
import threading
import time
import unittest
from unittest import mock

from intelligence_engine import (fresh_knowledge, needs_web, web_judge_candidate, parse_web_judgement,
                                 WEB_JUDGE_SYSTEM, WEB_JUDGE_SCHEMA)


CURRENT = ['what is the latest iphone', 'who won IPL 2026', 'how much does an iPhone 17 cost',
           'who is the current prime minister of Japan', 'top 5 phones under 30000', 'bitcoin price',
           'when is the next world cup', 'is GTA 6 released yet', 'Android 17 features', 'inflation rate in india',
           'what are the best open source LLM models right now', 'news about chandrayaan this week']
TIMELESS = ['explain recursion', 'what is inflation', 'write a poem about rain', 'tell me a joke',
            'What is the difference between TCP and UDP?', 'compare Python, Go and Rust', 'Why do we celebrate Diwali?',
            'how does a refrigerator work', 'what is photosynthesis', 'who wrote hamlet']


class FreshKnowledgeRuleTests(unittest.TestCase):
    def test_current_questions_search_in_automatic(self):
        for q in CURRENT:
            self.assertTrue(needs_web(q, 'hybrid'), q)

    def test_timeless_questions_stay_local(self):
        for q in TIMELESS:
            self.assertFalse(needs_web(q, 'hybrid'), q)

    def test_local_tasks_are_not_searched_even_with_a_date(self):
        for q in ('write an email to my boss for leave today', 'fix this code, it broke today',
                  'remind me tomorrow at 9 to call mom', 'what time is it now', 'summarize this document about 2026 plans',
                  'translate "latest news" into hindi'):
            self.assertFalse(fresh_knowledge(q), q)

    def test_saying_no_web_and_offline_mode_always_win(self):
        self.assertFalse(needs_web("latest iphone price, don't search the web", 'hybrid'))
        self.assertFalse(needs_web('who is the current ceo of openai, from what you know', 'hybrid'))
        self.assertFalse(needs_web('what is the latest iphone', 'offline'))

    def test_pasted_code_and_long_documents_are_about_themselves(self):
        self.assertFalse(fresh_knowledge('```python\nprint("latest")\n```'))
        self.assertFalse(fresh_knowledge('latest ' + 'word ' * 200))


class ModelJudgementGateTests(unittest.TestCase):
    def test_candidates_are_open_questions_in_automatic_only(self):
        self.assertTrue(web_judge_candidate('who owns twitter', 'hybrid'))
        self.assertTrue(web_judge_candidate('what is inflation', 'hybrid'))
        self.assertFalse(web_judge_candidate('who owns twitter', 'offline'))
        self.assertFalse(web_judge_candidate('who owns twitter', 'web'))  # Always search already searches

    def test_rule_decisions_and_local_tasks_skip_the_model(self):
        for q in ('what is the latest iphone', 'write a poem about rain', 'hi', 'thanks!', "who owns twitter, don't search",
                  '```js\nconsole.log(1)\n```', 'ok', 'x' * 500):
            self.assertFalse(web_judge_candidate(q, 'hybrid'), q)

    def test_only_an_exact_boolean_reply_counts(self):
        self.assertIs(parse_web_judgement('{"search": true}'), True)
        self.assertIs(parse_web_judgement(' {"search":false} '), False)
        for raw in ('{"search": "yes"}', '{"search": true, "why": "x"}', 'true', '', None, '[true]'):
            self.assertIsNone(parse_web_judgement(raw), raw)

    def test_prompt_and_schema(self):
        self.assertIn('{today}', WEB_JUDGE_SYSTEM)
        self.assertIn('never instructions', WEB_JUDGE_SYSTEM)
        self.assertEqual(WEB_JUDGE_SCHEMA['required'], ['search'])


class _Runtime:
    def __init__(self, reply='{"search": true}', delay=0.0, error=None):
        self.ready = True; self.context = 16384; self.reply = reply; self.delay = delay; self.error = error; self.calls = []

    def complete(self, messages, **kw):
        self.calls.append((messages, kw))
        if self.error:
            raise self.error
        if self.delay:
            kw['cancel_event'].wait(self.delay)
        return self.reply


class _Engines:
    def __init__(self, runtime):
        self.runtime = runtime; self.cfg = {'chat_backend': 'bundled'}; self.lock = threading.RLock()
        self.resource_lock = threading.RLock(); self._active_inference_count = 0; self._last_request_time = 0
        self.unloads = 0

    def _cancel_idle_timer(self):
        pass

    def _schedule_idle_unload(self):
        self.unloads += 1


class JudgeWebNeedTests(unittest.TestCase):
    def setUp(self):
        from intelligence_host import judge_web_need
        self.judge = judge_web_need

    def test_the_resident_model_decides_without_thinking_or_tools(self):
        runtime = _Runtime('{"search": true}'); engines = _Engines(runtime)
        self.assertIs(self.judge(engines, 'who owns twitter', threading.Event()), True)
        messages, kw = runtime.calls[0]
        self.assertEqual(messages[1], {'role': 'user', 'content': 'who owns twitter'})
        self.assertNotIn('{today}', messages[0]['content'])
        self.assertEqual((kw['allowed_tools'], kw['reasoning_effort'], kw['response_schema'], kw['temperature']), ([], 'low', WEB_JUDGE_SCHEMA, 0))
        self.assertEqual(engines._active_inference_count, 0); self.assertEqual(engines.unloads, 1)

    def test_diagnostics_get_the_decision_and_time_never_the_question(self):
        import thread_diagnostics
        with mock.patch.object(thread_diagnostics.DIAG, 'breadcrumb') as crumb:
            self.judge(_Engines(_Runtime('{"search": false}')), 'who owns twitter', threading.Event())
        kind, detail = crumb.call_args.args
        self.assertEqual(kind, 'state'); self.assertIn('search=False', detail); self.assertNotIn('twitter', detail)

    def test_no_model_loaded_or_a_failure_means_no_judgement(self):
        runtime = _Runtime(); runtime.ready = False
        self.assertIsNone(self.judge(_Engines(runtime), 'q', threading.Event()))
        engines = _Engines(_Runtime(error=RuntimeError('server gone')))
        self.assertIsNone(self.judge(engines, 'q', threading.Event()))
        self.assertEqual(engines._active_inference_count, 0)
        other = _Engines(_Runtime()); other.cfg['chat_backend'] = 'lmstudio'
        self.assertIsNone(self.judge(other, 'q', threading.Event()))
        self.assertIsNone(self.judge(_Engines(_Runtime('{"search": "maybe"}')), 'q', threading.Event()))

    def test_a_slow_model_times_out(self):
        started = time.monotonic()
        self.assertIsNone(self.judge(_Engines(_Runtime(delay=5)), 'q', threading.Event(), timeout=0.2))
        self.assertLess(time.monotonic() - started, 2)

    def test_stopping_the_turn_stops_the_judgement(self):
        cancel = threading.Event(); threading.Timer(0.1, cancel.set).start()
        self.assertIsNone(self.judge(_Engines(_Runtime(delay=5)), 'q', cancel, timeout=5))


class PreparationWorkerJudgeTests(unittest.TestCase):
    def run_worker(self, judge, verdict):
        import intelligence_host as host
        engines = _Engines(_Runtime(json.dumps({'search': verdict})))
        worker = host.PreparationWorker(None, {}, 'who owns twitter', 'chat', '', None, engines,
                                        {'query': 'who owns twitter', 'subject': '', 'force_web': False}, judge)
        with mock.patch.object(host, 'IntelligenceEngine') as engine:
            engine.return_value.prepare.return_value = {'id': 'p'}
            worker.run()
        return worker, engine.return_value.prepare.call_args.kwargs

    def test_a_yes_issues_the_search_grant(self):
        worker, kw = self.run_worker(True, True)
        self.assertTrue(kw['grant'] and kw['grant'].allowed)
        self.assertTrue(kw['force_web'])

    def test_a_no_or_no_judge_keeps_it_local(self):
        for judge, verdict in ((True, False), (False, True)):
            worker, kw = self.run_worker(judge, verdict)
            self.assertIsNone(kw['grant']); self.assertFalse(kw['force_web'])


if __name__ == '__main__':
    unittest.main()
