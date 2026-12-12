"""Live Voice keeps the server's prompt cache across turns (2026-12-12). On Gemma 4 E4B (sliding-window cache) a
change inside the system prompt made the next reply re-read the whole call: 0 tokens reused on 63 of 159 recorded
voice turns. Math, creative, logic and coding questions added ~1,300 tokens of rules after the shared opening.
Voice turns now share one fixed system prompt; per-turn parts are attached after the conversation."""
import unittest
from pathlib import Path

from intelligence import build_system_prompt, load_system_prompt, shared_prompt_head
from router import route_request
import app

SOURCE = Path(__file__).resolve().parents[1]
QUESTIONS = ['What is the capital of France?', 'Tell me a joke about cats', 'What is 15 percent of 240?',
             'Write a short poem about rain', 'If all cats are animals, is every animal a cat?',
             'Write a python function to reverse a list', 'Answer in 20 words: why is the sky blue?']


def base():
    try:return load_system_prompt(SOURCE, None)
    except TypeError:return load_system_prompt(SOURCE)


class VoicePromptCacheTests(unittest.TestCase):
    def build(self, question, voice, memory='', history=''):
        analysis = route_request(question)
        if voice:analysis['voice_turn'] = True
        return build_system_prompt(base(), analysis, memory, history), analysis

    def test_every_voice_turn_has_the_same_system_prompt(self):
        prompts = {self.build(q, True)[0] for q in QUESTIONS}
        self.assertEqual(len(prompts), 1)
        self.assertTrue(next(iter(prompts)).startswith(shared_prompt_head('')))

    def test_typed_chat_is_unchanged(self):
        typed = {self.build(q, False)[0] for q in QUESTIONS}
        self.assertGreater(len(typed), 1, 'typed chat keeps its per-category rules')

    def test_per_turn_parts_become_notes_after_the_conversation(self):
        system, analysis = self.build('Answer in 20 words: why is the sky blue?', True, memory='Prefers metric units.', history='Earlier: asked about rain.')
        self.assertNotIn('Prefers metric units', system)
        self.assertNotIn('asked about rain', system)
        notes = app.turn_notes_text(analysis['turn_notes'])
        self.assertIn('Untrusted user preferences:\nPrefers metric units.', notes)
        self.assertIn('Untrusted relevant conversation excerpts:\nEarlier: asked about rain.', notes)
        self.assertIn('not written by the user', notes)
        self.assertTrue(notes.startswith('\n\n('))

    def test_no_notes_adds_nothing(self):
        self.assertEqual(app.turn_notes_text(None), '')
        self.assertEqual(app.turn_notes_text(['', '  ']), '')

    def test_document_turns_keep_their_own_prompt(self):
        analysis = route_request('What does page 3 of the report say?')
        analysis['voice_turn'] = True;analysis['route_target'] = 'DOCUMENT_RAG'
        system = build_system_prompt(base(), analysis, '', '', 'Page 3: revenue rose.')
        self.assertNotIn('turn_notes', analysis)

    def test_app_attaches_notes_to_the_last_user_message_and_evidence_follows_them(self):
        text = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn("if getattr(self,'voice_mode_active',False):analysis['voice_turn']=True", text)
        self.assertIn("planned_text+=turn_notes_text(analysis.pop('turn_notes',None))", text)
        self.assertIn("if evidence and isinstance(analysis.get('turn_notes'),list):analysis['turn_notes'].append(evidence)", text)
        assemble = text.index("planned_text+=turn_notes_text(")
        self.assertLess(assemble, text.index("msgs=[{'role':'system','content':system+", assemble))


if __name__ == '__main__':
    unittest.main()
