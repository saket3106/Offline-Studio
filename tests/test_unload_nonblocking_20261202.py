"""Unload never freezes the window (2026-12-02, diagnostics run 7adfb873: bridge.unloadModel held the UI thread 3.7 s in
_LocalLlamaServer.stop waiting for taskkill). The engine is forgotten at once and its process ends on a helper thread;
the next start or image handoff waits for it, so two engines never hold the graphics card together."""
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import integrated_runtime as ir


class NonBlockingStopTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.server = ir._LocalLlamaServer(Path(self.folder.name))

    def test_stop_without_waiting_returns_at_once_and_the_process_still_ends(self):
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.addCleanup(lambda: child.poll() is None and child.kill())
        handle = open(Path(self.folder.name) / 'llama-server.log', 'w', encoding='utf-8')
        self.server.process, self.server.log_handle, self.server.port = child, handle, 5123
        began = time.monotonic()
        self.server.stop(wait=False)
        self.assertLess(time.monotonic() - began, 0.5)
        self.assertIsNone(self.server.process)
        self.assertIsNone(self.server.port)
        self.assertIsNone(self.server.log_handle)
        self.server.wait_for_stop()
        self.assertIsNotNone(child.poll())
        self.assertTrue(handle.closed)

    def test_the_next_start_waits_for_the_previous_engine(self):
        order = []
        self.server._reaper = mock.Mock(is_alive=lambda: True, join=lambda timeout: order.append('waited'))
        with mock.patch.object(self.server, '_start_once', side_effect=lambda *a, **k: order.append('started') or 'ok'):
            self.assertEqual(self.server.start(str(Path(self.folder.name) / 'm.gguf'), 4096, 99, lambda _s: None), 'ok')
        self.assertEqual(order, ['waited', 'started'])

    def test_a_plain_stop_still_waits(self):
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.addCleanup(lambda: child.poll() is None and child.kill())
        self.server.process = child
        self.server.stop(graceful=False)
        self.assertIsNotNone(child.poll())


class UnloadRequestTests(unittest.TestCase):
    def test_unload_from_the_menu_does_not_wait(self):
        source = (Path(__file__).resolve().parents[1] / 'app.py').read_text(encoding='utf-8')
        self.assertEqual(source.count("_unload_chat(reason='Unloaded on request',wait=False)"), 2)

    def test_unload_chat_passes_the_choice_to_the_engine(self):
        manager = ir.EngineManager.__new__(ir.EngineManager)
        manager.runtime = mock.Mock()
        manager.lm_runtime = mock.Mock()
        manager.loaded_model = 'x'
        manager.chat_load_state = 'ready'
        manager._cancel_idle_timer = lambda: None
        manager.state_listeners = []
        manager._unload_chat(reason='Unloaded on request', wait=False)
        manager.runtime.stop.assert_called_once_with(graceful=True, wait=False)
        manager.runtime.reset_mock()
        manager._unload_chat(reason='Quit')
        manager.runtime.stop.assert_called_once_with(graceful=True)


if __name__ == '__main__':
    unittest.main()
