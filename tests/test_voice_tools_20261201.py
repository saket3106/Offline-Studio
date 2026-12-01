"""Live Voice offers the same tools every turn (DECISIONS 2026-12-01): Qwen3.5's template writes the tool list ahead
of the system prompt, so a turn that added the calculator re-read the whole prompt (cache_n 0, ~1 s)."""
import inspect
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import app  # noqa: E402


class _Runtime:
    ready = True
    context = 4096

    def __init__(self):
        self.calls = []

    def complete(self, messages, context, max_tokens, temperature, cancel, on_token, on_status, allowed_tools=None, reasoning_effort=None):
        self.calls.append(allowed_tools)


class _Lease:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Engines:
    def __init__(self):
        self.runtime = _Runtime()

    def resource_lease(self, _purpose):
        return _Lease()


class _Backend:
    model = None

    def _chat_runtime_identity(self, _model):
        return {}


class VoiceToolTests(unittest.TestCase):
    def test_voice_tools_lead_in_fixed_order(self):
        self.assertEqual(app.voice_tool_list([]), ['calculator'])
        self.assertEqual(app.voice_tool_list(None), ['calculator'])
        self.assertEqual(app.voice_tool_list(['calculator']), ['calculator'])
        self.assertEqual(app.voice_tool_list(['datetime', 'calculator']), ['calculator', 'datetime'])

    def test_prefill_reads_the_head_with_the_given_tools(self):
        engines = _Engines()
        self.assertIsNotNone(app.prefill_prompt_head(_Backend(), engines, app.VOICE_TOOLS))
        self.assertIsNotNone(app.prefill_prompt_head(_Backend(), engines))
        self.assertEqual(engines.runtime.calls, [['calculator'], []])

    def test_voice_turns_use_the_voice_tool_list(self):
        source = inspect.getsource(app)
        self.assertIn("if self.analysis.get('voice_mode') and isinstance(relevant_tools,list):relevant_tools=voice_tool_list(relevant_tools)", source)
        self.assertIn('prefill_prompt_head(self,engines,VOICE_TOOLS)', source)


if __name__ == '__main__':
    unittest.main()
