"""A1-A3: plain questions go to direct chat, effort adapts, and thinking never eats the answer.

The 80 phrasings in fixtures/route_phrases.jsonl include Saket's messages from the 2026-11-18 recording.
"""
import contextlib
import io
import json
import os
import unittest

from conversation_memory import reasoning_profile
from model_runtime import answer_reserve, capped_answer_messages, reasoning_cap
from router import get_relevant_tools, route_decision, route_request

HERE = os.path.dirname(os.path.abspath(__file__))
PHRASES = [json.loads(line) for line in open(os.path.join(HERE, 'fixtures', 'route_phrases.jsonl'), encoding='utf-8') if line.strip()]


def decide(text):
    with contextlib.redirect_stdout(io.StringIO()):
        return route_decision(text)


class RouteSetTests(unittest.TestCase):
    def test_set_has_80_phrases_over_all_routes(self):
        self.assertEqual(len(PHRASES), 80)
        self.assertEqual({p['route'] for p in PHRASES}, {'chat', 'tools', 'agent', 'image'})

    def test_routing_accuracy_is_at_least_97_percent(self):
        misses = [(p['text'], p['route'], decide(p['text'])['route']) for p in PHRASES if decide(p['text'])['route'] != p['route']]
        accuracy = 1 - len(misses) / len(PHRASES)
        self.assertGreaterEqual(accuracy, 0.97, misses)

    def test_saket_messages_go_to_direct_chat_with_no_tools(self):
        for text in ('explain me about LLM and SLM in short in table format', 'explain about llm model in briefly detailed way'):
            d = decide(text)
            self.assertEqual(d['route'], 'chat', d)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(get_relevant_tools(route_request(text), text), [])

    def test_tool_words_in_questions_do_not_grant_tools(self):
        for text in ('what tools does a carpenter use', 'what is an AI agent', 'explain how TCP works step by step'):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(route_request(text).get('wants_agent'), text)
                self.assertEqual(get_relevant_tools(route_request(text), text), [], text)

    def test_every_decision_has_a_reason(self):
        for p in PHRASES[:20]:
            self.assertTrue(decide(p['text'])['reason'])


class EffortTests(unittest.TestCase):
    def test_auto_picks_low_for_formatting_and_high_for_proofs(self):
        self.assertEqual(reasoning_profile('explain me about LLM and SLM in short in table format', {'category': 'factual'}, 'auto')['mode'], 'quick')
        self.assertEqual(reasoning_profile('summarize the french revolution in 5 bullets', {'category': 'exact_format'}, 'auto')['mode'], 'quick')
        self.assertEqual(reasoning_profile('prove that sqrt 2 is irrational', {'category': 'normal'}, 'auto')['mode'], 'deep')

    def test_explicit_high_stays_high(self):
        self.assertEqual(reasoning_profile('explain me about LLM and SLM in short in table format', {'category': 'factual'}, 'deep')['mode'], 'deep')


class BudgetTests(unittest.TestCase):
    def test_reasoning_cap_leaves_room_and_reserve_is_at_least_2k(self):
        self.assertIsNone(reasoning_cap('off', 2400))
        self.assertLess(reasoning_cap('high', 2400), 2400)
        self.assertLessEqual(reasoning_cap('high', 900), 900 - 64)
        self.assertGreaterEqual(answer_reserve(600), 2048)

    def test_capped_answer_messages_keep_the_request_and_ask_for_the_answer(self):
        msgs = [{'role': 'system', 'content': 'S'}, {'role': 'user', 'content': 'Q'}]
        out = capped_answer_messages(msgs, 'notes ' * 2000)
        self.assertEqual(msgs[1]['content'], 'Q')
        self.assertTrue(out[1]['content'].startswith('Q\n\n[Private working notes'))
        self.assertIn('final answer', out[1]['content'])
        self.assertLess(len(out[1]['content']), 3600)


if __name__ == '__main__':
    unittest.main()
