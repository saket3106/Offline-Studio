"""The cached prompt prefix survives a change of question type, and a warm load pre-reads it (2026-11-29).

turn_trace showed cachedTokens = 0 whenever a chat moved between a plain question (direct path, opening with
DEFAULT_SYSTEM_PROMPT) and a coding or writing one (opening with the shipped policy file), and on the first reply
after every model load. Both prompts now open with shared_prompt_head(), and a warm load reads that head once.
"""
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from intelligence import _runtime_identity_section, build_system_prompt, fixed_chat_prompt, load_system_prompt, shared_prompt_head

SRC = Path(__file__).resolve().parents[1]
IDENTITY = {"displayName": "Qwen3.5 9B", "selectedModel": "Qwen3.5 9B",
            "modelPath": r"C:\Models\Chat\Qwen3.5-9B-Q4_K_M.gguf", "backend": "bundled"}


def analysis(category, route="DIRECT"):
    return {"category": category, "route_target": route, "factual_grounding_state": "SUPPORTED", "constraints": {}}


class SharedHeadTests(unittest.TestCase):
    def setUp(self):
        self.base = load_system_prompt(SRC)
        self.head = shared_prompt_head(_runtime_identity_section(IDENTITY))

    def test_plain_coding_writing_and_logic_share_one_opening(self):
        prompts = {category: build_system_prompt(self.base, analysis(category), runtime_identity=IDENTITY)
                   for category in ("normal", "factual", "coding", "writing", "logic")}
        for category, prompt in prompts.items():
            self.assertTrue(prompt.startswith(self.head), category)
        # The detailed shipped policy is still there for the non-direct path, after the shared head.
        self.assertIn("Programming & Code Excellence", prompts["coding"])
        self.assertIn("Active Category: coding", prompts["coding"])
        self.assertNotIn("Programming & Code Excellence", prompts["normal"])

    def test_head_carries_style_and_identity(self):
        self.assertIn("How to communicate:", self.head)
        self.assertIn("Qwen3.5 9B", self.head)
        self.assertEqual(shared_prompt_head(""), shared_prompt_head())

    def test_custom_policy_still_opens_the_prompt(self):
        prompt = build_system_prompt("My own rules.", analysis("coding"), runtime_identity=IDENTITY)
        self.assertTrue(prompt.startswith("My own rules."))
        self.assertIn("Qwen3.5 9B", prompt)


class FakeRuntime:
    ready = True
    context = 4096

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def complete(self, messages, context, max_tokens, temperature, cancel_event, on_token, progress, **kwargs):
        if self.fail:
            raise RuntimeError("server gone")
        self.calls.append((messages, max_tokens, kwargs))
        return "x"


class FakeEngines:
    def __init__(self, runtime):
        self.runtime, self.leases = runtime, 0

    @contextmanager
    def resource_lease(self, cancel_event=None):
        self.leases += 1
        yield


class PrefillTests(unittest.TestCase):
    def bridge(self, busy=False):
        backend = SimpleNamespace(busy=busy, voice_mode_active=False, model="m",
                                  _chat_runtime_identity=lambda _m: IDENTITY)
        return SimpleNamespace(backend=backend)

    def test_reads_the_exact_head_once_under_the_lease(self):
        import app
        engines = FakeEngines(FakeRuntime())
        ms = app.DesktopBridge._prefill_prompt_head(self.bridge(), engines)
        self.assertIsInstance(ms, int)
        self.assertEqual(engines.leases, 1)
        (messages, max_tokens, kwargs), = engines.runtime.calls
        self.assertEqual(messages[0], {"role": "system", "content": fixed_chat_prompt(_runtime_identity_section(IDENTITY))})
        self.assertEqual(max_tokens, 1)
        self.assertEqual(kwargs.get("allowed_tools"), [])

    def test_skipped_while_busy_not_ready_or_failing(self):
        import app
        engines = FakeEngines(FakeRuntime())
        self.assertIsNone(app.DesktopBridge._prefill_prompt_head(self.bridge(busy=True), engines))
        engines.runtime.ready = False
        self.assertIsNone(app.DesktopBridge._prefill_prompt_head(self.bridge(), engines))
        self.assertEqual(engines.runtime.calls, [])
        self.assertIsNone(app.DesktopBridge._prefill_prompt_head(self.bridge(), FakeEngines(FakeRuntime(fail=True))))


class TraceTests(unittest.TestCase):
    def test_turn_trace_names_model_lock_wait_and_load_time(self):
        import json, tempfile
        from unittest.mock import patch
        import app
        engine = SimpleNamespace(last_request_timing={"requestedAt": 102.5, "leaseWaitMs": 1234.5, "ensureMs": 8.0,
                                                      "model": "Qwen3.5-9B-Q4_K_M.gguf"})
        worker = SimpleNamespace(engine=engine, analysis={"category": "normal"}, chat_id="c1", messages=[], created_at=100.0)
        with tempfile.TemporaryDirectory() as folder, patch.object(app, "DATA_DIR", Path(folder)):
            app.write_turn_trace(worker, {"prompt_tokens": 10, "timings": {"cache_n": 5}})
            record = json.loads((Path(folder) / "logs" / "turn_trace.jsonl").read_text(encoding="utf-8"))
        self.assertEqual((record["leaseWaitMs"], record["ensureMs"], record["model"]), (1234.5, 8.0, "Qwen3.5-9B-Q4_K_M.gguf"))
        self.assertEqual(record["cacheReused"], 5)
        self.assertEqual(record["sinceWorkerMs"], 2500.0)

    def test_chat_completion_records_request_timing(self):
        text = (SRC / "integrated_runtime.py").read_text(encoding="utf-8")
        start = text.index("    def chat_completion(self, messages")
        body = text[start:start + 4000]
        self.assertLess(body.index("requested=time.monotonic()"), body.index("with self.resource_lease(cancel_event):"))
        self.assertIn("'leaseWaitMs'", body)
        self.assertIn("['ensureMs']", body)


if __name__ == "__main__":
    unittest.main()
