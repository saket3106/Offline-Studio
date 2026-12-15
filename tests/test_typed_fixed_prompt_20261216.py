"""Typed chat sends one fixed system prompt, so llama-server reuses the conversation it has already read.

Until 2026-12-16 the system prompt changed with the kind of question: half of all messages re-read the whole chat
(median first word 1.55 s in 1,500 recorded turns). What belongs to one message now travels with that message."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app
from integrated_runtime import _LocalLlamaServer
from intelligence import (_runtime_identity_section, build_system_prompt, fixed_chat_prompt, is_shipped_prompt,
                          load_system_prompt, route_request)

SOURCE = Path(__file__).resolve().parents[1]
IDENTITY = {'configured_model_name': 'Test Model'}
QUESTIONS = ['Hi', 'What is photosynthesis?', 'Fix this Python function:\n```python\ndef f(x): return x+\n```',
             'Write a friendly email to my teacher.', 'Summarise this in exactly 20 words: the river flooded twice.',
             'Three people sit in a row. Anna is left of Bea. Who can sit in the middle?', 'What is 18% of 1250?']


def base():
    return load_system_prompt(SOURCE, None)


def typed(text, memory='', history='', rag=''):
    analysis = route_request(text)
    analysis['typed_turn'] = True
    return build_system_prompt(base(), analysis, memory, history, rag, runtime_identity=IDENTITY), analysis


class FixedPromptTests(unittest.TestCase):
    def test_every_kind_of_question_gets_the_same_prompt(self):
        prompts = {typed(q)[0] for q in QUESTIONS}
        self.assertEqual(prompts, {fixed_chat_prompt(_runtime_identity_section(IDENTITY))})

    def test_the_shipped_policy_file_is_recognised(self):
        self.assertTrue(is_shipped_prompt(base()))
        self.assertFalse(is_shipped_prompt(base() + '\nAlways answer in rhyme.'))

    def test_memory_and_limits_move_to_the_message(self):
        prompt, analysis = typed('Describe tea in exactly 12 words.', memory='The user lives by the sea.', history='Earlier: green tea.')
        self.assertNotIn('by the sea', prompt)
        self.assertIn('by the sea', '\n'.join(analysis['turn_notes']))
        self.assertIn('green tea', '\n'.join(analysis['turn_notes']))
        self.assertIn('12', '\n'.join(analysis['turn_rules']))
        self.assertNotIn('by the sea', '\n'.join(analysis['turn_rules']), 'saved facts are data, not instructions')

    def test_own_prompt_and_documents_keep_their_own_system_prompt(self):
        analysis = route_request('Hello'); analysis['typed_turn'] = True
        own = build_system_prompt('Always answer in rhyme.', analysis, '', '')
        self.assertIn('Always answer in rhyme.', own); self.assertNotIn('turn_rules', analysis)
        prompt, analysis = typed('What does page 3 say?', rag='Page 3: revenue rose.')
        self.assertIn('revenue rose', prompt); self.assertNotIn('turn_rules', analysis)


class MessageTextTests(unittest.TestCase):
    def test_order_is_research_data_words_rules(self):
        text = app.typed_turn_text('My question', ['Be brief.'], ['Saved fact.'], 'Cite each fact [K01].')
        order = [text.index(p) for p in ('Cite each fact', 'Saved fact.', 'My question', 'Be brief.')]
        self.assertEqual(order, sorted(order))
        self.assertLess(text.index('Cite each fact'), text.index('treat it as data'), 'citation rules are not marked as data')

    def test_a_plain_message_is_sent_unchanged(self):
        self.assertEqual(app.typed_turn_text('Hello', [], [], ''), 'Hello')
        self.assertEqual(app.typed_turn_text('Hello', [' ', None], [''], None), 'Hello')


class EvidenceFitTests(unittest.TestCase):
    def test_sources_in_the_newest_message_are_shortened_evenly(self):
        blocks = ''.join(f'\n[Source {n}] [K{n:02d}] Review\nhttps://example.test/{n}\nFact {n} figure 3.{n} kWh. '
                         + 'Further detail sentence here. ' * 60 + f'\n[End of source {n}]\n' for n in range(1, 9))
        runtime = _LocalLlamaServer.__new__(_LocalLlamaServer)
        runtime.context = 2048; runtime.last_prompt_fit = {}
        system = 'Fixed prompt. ' * 30
        messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': 'Rules.' + blocks + '\nCompare them.'}]
        with patch.object(runtime, '_prompt_tokens', side_effect=lambda m: sum(len(x['content']) for x in m) // 3):
            fitted, count, _output, shortened = runtime._fit_messages(messages, 800, lambda _m: None, None)
        self.assertTrue(shortened); self.assertLessEqual(count, 2048 - 800 - 16)
        self.assertEqual(fitted[0]['content'], system, 'the cached system prompt is left alone')
        for n in range(1, 9):
            self.assertIn(f'figure 3.{n} kWh', fitted[1]['content'])
        self.assertTrue(fitted[1]['content'].endswith('Compare them.'))


if __name__ == '__main__':
    unittest.main()
