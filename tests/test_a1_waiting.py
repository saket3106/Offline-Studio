"""PARITY A1: one waiting indicator, real model-load progress, Unload after idle (Never), retrieval decision."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from integrated_runtime import load_progress_text, process_read_bytes

ROOT = Path(__file__).resolve().parents[1]


class LoadProgressTests(unittest.TestCase):
    def test_progress_text_names_the_model_and_share(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / 'Qwen3.5-9B-Q4_K_M.gguf'
            model.write_bytes(b'x' * 1000)
            self.assertEqual(load_progress_text(model, 620), 'Loading Qwen3.5 9B… 62%')
            self.assertEqual(load_progress_text(model, 5000), 'Loading Qwen3.5 9B… 99%')
            self.assertIsNone(load_progress_text(model, 0))
            self.assertIsNone(load_progress_text(Path(folder) / 'missing.gguf', 10))

    @unittest.skipUnless(sys.platform == 'win32', 'Windows I/O counters')
    def test_read_bytes_of_a_child_process(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / 'blob.bin'
            data.write_bytes(b'y' * 2_000_000)
            child = subprocess.Popen([getattr(sys, '_base_executable', sys.executable), '-c', f'open(r"{data}","rb").read();import time;time.sleep(2)'])
            try:
                time.sleep(1.2)
                self.assertGreaterEqual(process_read_bytes(child) or 0, 2_000_000)
            finally:
                child.wait(10)
        self.assertIsNone(process_read_bytes(SimpleNamespace()))


class SourceContractTests(unittest.TestCase):
    def setUp(self):
        self.app = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.runtime = (ROOT / 'integrated_runtime.py').read_text(encoding='utf-8')
        self.shell = (ROOT / 'frontend-source' / 'src' / 'shell.jsx').read_text(encoding='utf-8')
        self.main = (ROOT / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8')

    def test_warm_model_starts_with_thinking_not_engine_start(self):
        self.assertIn("first_status='Thinking…' if (getattr(engines,'loaded_model',None)", self.app)
        self.assertIn("'status':first_status", self.app)

    def test_idle_never_is_kept_and_honoured(self):
        self.assertIn("merged['model_keepalive_seconds']=0 if keep<=0 else max(5,keep)", self.app)
        self.assertEqual(self.runtime.count('return  # Unload after idle: Never'), 2)
        # The idle choices moved to settingsLogic.js (Settings clean-up 2026-12-13) so tests can import them.
        logic = (ROOT / 'frontend-source' / 'src' / 'settingsLogic.js').read_text(encoding='utf-8')
        self.assertIn('[[0, "Never"], [90, "90 seconds"], [600, "10 minutes"], [1800, "30 minutes"], [3600, "1 hour"]]', logic)
        self.assertIn('import { keepLoadedOptions, keepLoadedValue } from "./settingsLogic.js";', self.main)

    def test_header_chip_never_repeats_the_step(self):
        self.assertIn('const label = note || (busy ? "Working" : attention || "Ready");', self.shell)
        self.assertNotIn('status-chip-time', self.shell)

    def test_answer_row_names_only_real_blocking_steps(self):
        self.assertIn('"Searching your files"', self.main)
        self.assertNotIn('? "Reading context" :', self.main)
        self.assertIn('{loadProgress || `${phase}…`}', self.main)

    def test_turn_waiting_on_warm_load_sees_its_progress_and_chip_turns_ready(self):
        self.assertIn('engines.ensure_chat(progress=forward)', self.app)
        self.assertIn("if not text.startswith('Loading '):return", self.app)
        self.assertIn("self.backend._push_model_health('loaded')", self.app)

    def test_prompt_prefill_is_not_a_file_search(self):
        import re
        self.assertIn('/^(?!Reading [\\d,]+ local prompt tokens).*\\b(?:reading|retriev|search)/i', self.main)
        search = re.compile(r'^(?!Reading [\d,]+ local prompt tokens).*\b(?:reading|retriev|search)', re.I)
        self.assertIsNone(search.search('Reading 845 local prompt tokens · reserving 192 answer tokens…'))
        self.assertIsNone(search.search('Reading 1,881 local prompt tokens…'))
        self.assertTrue(search.search('Searching relevant local history…'))
        self.assertTrue(search.search('Reading the attached document…'))

    def test_retrieval_decision_reaches_metrics(self):
        self.assertIn("analysis['retrieval_decision']=retrieval_decision", self.app)
        self.assertIn("'retrieval_decision':self.analysis.get('retrieval_decision')", self.app)
        self.assertIn('["Retrieval decision"', self.main)


if __name__ == '__main__':
    unittest.main()
