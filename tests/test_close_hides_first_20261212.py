"""Closing the app hides the window before the ~4 s model shutdown (Run diagnostics 2026-12-12: EngineManager.shutdown
4.1-4.3 s on the UI thread at every exit, with the window still on screen)."""
import unittest
from types import SimpleNamespace
from unittest import mock

import app


class CloseHidesFirstTests(unittest.TestCase):
    def test_window_hides_before_engines_stop(self):
        order = []
        bridge = SimpleNamespace(agent=SimpleNamespace(worker=None), _cancel_pending_speech=lambda: None,
                                 speech_prepare_thread=None, workspace_jobs={}, setLiveVoiceMode=lambda on: None,
                                 speech=SimpleNamespace(shutdown=lambda: order.append('speech')),
                                 _wake_tray_icon=None, completion_tray=None)
        backend = SimpleNamespace(busy=False, voice_mode_active=True, cancel_voice_input=lambda: None,
                                  voice_intent_worker=None, voice_prewarm_worker=None, voice_worker=None,
                                  engines=SimpleNamespace(shutdown=lambda: order.append('engines')))
        window = SimpleNamespace(_allow_close=False, _draft_close_done=True, bridge=bridge, backend=backend,
                                 hide=lambda: order.append('hide'))
        event = mock.Mock()
        with mock.patch.object(app, 'save_window_geometry'), mock.patch.object(app, 'stop_wake_whisper'), \
                mock.patch.object(app.QApplication, 'instance', return_value=None):
            app.DesktopWindow.closeEvent(window, event)
        self.assertEqual(order, ['hide', 'speech', 'engines'])
        event.accept.assert_called_once()
        self.assertTrue(window._allow_close)


if __name__ == '__main__':
    unittest.main()
