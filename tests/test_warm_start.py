"""PARITY A1: the chat model loads in the background after start, so the first answer has no load wait."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app


class WarmStartTests(unittest.TestCase):
    def bridge(self, busy=False, loaded=None, ready=False):
        self.loaded = threading.Event()
        self.shown, self.health = [], []

        def ensure_chat(progress=lambda _s: None):
            progress('Loading Qwen3.5 9B… 40%'); progress('Qwen3.5 9B is ready')
            engines.loaded_model = 'qwen.gguf'; self.loaded.set()
        engines = SimpleNamespace(loaded_model=loaded, runtime=SimpleNamespace(ready=ready), ensure_chat=ensure_chat)
        backend = SimpleNamespace(busy=busy, voice_mode_active=False, engines=engines, active_kind='chat',
                                  on_worker_progress=self.shown.append, _push_model_health=self.health.append)
        return SimpleNamespace(backend=backend, assistantMainCall=SimpleNamespace(emit=lambda fn: fn()),
                               _prefill_prompt_head=lambda _engines: 321)

    def run_warm(self, bridge, cfg=None, available=16 * 1024**3):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        with patch.object(app, 'load_config', return_value=cfg or {}), \
             patch.object(app, 'physical_memory_status', return_value={'available': available}), \
             patch.object(app, 'DATA_DIR', Path(tmp.name)):
            result = app.DesktopBridge._warm_chat_model(bridge)
            if result == 'loading':
                self.assertTrue(self.loaded.wait(5))
                for _ in range(50):
                    trace = Path(tmp.name) / 'logs' / 'turn_trace.jsonl'
                    if trace.exists() and trace.read_text(encoding='utf-8').strip(): break
                    threading.Event().wait(0.05)
                self.trace = [json.loads(line) for line in trace.read_text(encoding='utf-8').splitlines()]
        return result

    def test_loads_in_background_and_records_the_load_time(self):
        bridge = self.bridge()
        self.assertEqual(self.run_warm(bridge), 'loading')
        self.assertEqual(bridge.backend.engines.loaded_model, 'qwen.gguf')
        self.assertEqual(self.trace[-1]['purpose'], 'warm_start')
        self.assertIsInstance(self.trace[-1]['modelLoadMs'], int)
        self.assertEqual(self.health, ['loaded'])
        self.assertEqual(self.shown, [])  # nothing waiting: no turn to show progress to

    def test_a_turn_waiting_on_the_warm_load_sees_load_progress_only(self):
        bridge = self.bridge()
        bridge.backend.busy = False
        real = bridge.backend.engines.ensure_chat

        def busy_then_load(progress=lambda _s: None):
            bridge.backend.busy = True; real(progress)
        bridge.backend.engines.ensure_chat = busy_then_load
        self.assertEqual(self.run_warm(bridge), 'loading')
        self.assertEqual(self.shown, ['Loading Qwen3.5 9B… 40%'])

    def test_skipped_when_off_low_ram_busy_resident_or_short_of_memory(self):
        self.assertEqual(self.run_warm(self.bridge(), {'model_warm_start': 'off'}), 'off')
        self.assertEqual(self.run_warm(self.bridge(), {'model_lifecycle_mode': 'low_ram'}), 'low_ram')
        self.assertEqual(self.run_warm(self.bridge(busy=True)), 'busy')
        self.assertEqual(self.run_warm(self.bridge(loaded='already.gguf')), 'resident')
        self.assertEqual(self.run_warm(self.bridge(ready=True)), 'resident')
        self.assertEqual(self.run_warm(self.bridge(), available=2 * 1024**3), 'memory')

    def store(self, messages):
        import sqlite3
        con = sqlite3.connect(':memory:'); self.addCleanup(con.close)
        con.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY, chat_id TEXT, role TEXT, content TEXT)')
        for n in range(messages): con.execute("INSERT INTO messages(chat_id,role,content) VALUES('c','user','x')")
        return SimpleNamespace(lock=threading.Lock(), con=con)

    def test_waits_for_the_first_run_welcome_then_loads_the_model_picked_there(self):
        # A fresh profile: the welcome is about to offer a model that suits this PC, so the default one is not loaded first.
        bridge = self.bridge(); bridge.backend.store = self.store(0)
        self.assertEqual(self.run_warm(bridge, {}), 'welcome')
        self.assertEqual(self.run_warm(bridge, {'ui_welcome': 'pending'}), 'welcome')
        self.assertIsNone(bridge.backend.engines.loaded_model)
        # Welcome finished: the warm start runs as before.
        self.assertEqual(self.run_warm(bridge, {'ui_welcome': 'done'}), 'loading')
        # An upgraded profile that never saved the flag but already has chats sees no welcome, so it is not held back.
        bridge = self.bridge(); bridge.backend.store = self.store(2)
        self.assertEqual(self.run_warm(bridge, {}), 'loading')
        source = (Path(app.__file__).resolve().parent / 'app.py').read_text(encoding='utf-8')
        self.assertIn("if values.get('ui_welcome')=='done':QTimer.singleShot(1500,self._warm_chat_model)", source)

    def test_scheduled_at_start_and_exposed_in_settings(self):
        root = Path(app.__file__).resolve().parent
        self.assertIn('QTimer.singleShot(2500,self._warm_chat_model)', (root / 'app.py').read_text(encoding='utf-8'))
        self.assertIn('"model_warm_start": "on"', (root / 'integrated_runtime.py').read_text(encoding='utf-8'))
        self.assertIn('field("Load model at startup", "model_warm_start"', (root / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
