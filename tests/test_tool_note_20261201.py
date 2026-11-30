"""Required-tool note placement (DECISIONS 2026-11-30): the one-round note goes on the newest user message so the
system prompt, and llama-server's cached prefix, stays identical between tool rounds."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import app  # noqa: E402

NOTE = 'Call the calculator tool.'


class ToolNoteTests(unittest.TestCase):
    def test_note_on_last_user_text_and_input_untouched(self):
        msgs = [{'role': 'system', 'content': 'SYS'}, {'role': 'user', 'content': 'What is 2 plus 2?'}]
        out = app.with_tool_note(msgs, NOTE)
        self.assertEqual(out[0], {'role': 'system', 'content': 'SYS'})
        self.assertEqual(out[1]['content'], 'What is 2 plus 2?\n\n' + NOTE)
        self.assertEqual(msgs[1]['content'], 'What is 2 plus 2?')

    def test_round_two_shares_system_prefix(self):
        msgs = [{'role': 'system', 'content': 'SYS'}, {'role': 'user', 'content': 'q'}]
        first = app.with_tool_note(msgs, NOTE)
        second = msgs + [{'role': 'assistant', 'content': '', 'tool_calls': []}, {'role': 'tool', 'content': '4'}]
        self.assertEqual(first[0], second[0])

    def test_multimodal_user_content(self):
        parts = [{'type': 'text', 'text': 'what is this'}, {'type': 'image_url', 'image_url': {'url': 'data:x'}}]
        msgs = [{'role': 'system', 'content': 'SYS'}, {'role': 'user', 'content': parts}]
        out = app.with_tool_note(msgs, NOTE)
        self.assertEqual(out[1]['content'][-1], {'type': 'text', 'text': NOTE})
        self.assertEqual(len(parts), 2)

    def test_fallbacks(self):
        msgs = [{'role': 'system', 'content': 'SYS'}, {'role': 'tool', 'content': '4'}]
        self.assertEqual(app.with_tool_note(msgs, NOTE)[0]['content'], 'SYS\n\n' + NOTE)
        self.assertEqual(app.with_tool_note([], NOTE), [{'role': 'system', 'content': NOTE}])


if __name__ == '__main__':
    unittest.main()
