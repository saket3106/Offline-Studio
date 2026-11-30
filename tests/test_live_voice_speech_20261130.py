"""Live Voice speech fixes from the 2026-11-30 app sweep.

Stopping speech also stops the speech worker's work on that reply (owner 2026-11-30: fastest live voice).

Barge-in measured in the app: the answer to the interruption was ready 0.1 s after the transcript but started speaking
3.2 s later, because the interrupted reply's two queued sentences kept synthesizing in both Kokoro sessions. In the
worker alone: a short answer behind two long sentences took 11.6 s; with a cancel 1.6 s.
"""
import json, os, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import Mock
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication
import voice_runtime

KOKORO = Path(ROOT).parent / 'Application' / 'kokoro'


class ControllerCancelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def controller(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(tmp.cleanup)
        controller = voice_runtime.make_controller(None, tmp.name, {'speech_engine': 'sapi'}, lambda cfg: None, cache_dir=tmp.name)
        controller.process = Mock(); controller.process.state.return_value = QProcess.ProcessState.Running
        return controller

    def test_stop_with_chunks_in_flight_cancels_them_in_the_worker(self):
        controller = self.controller(); controller.token = 'reply-1'; controller.inflight = 2
        controller.stop()
        sent = [json.loads(call.args[0].decode()) for call in controller.process.write.call_args_list]
        self.assertEqual(sent, [{'action': 'cancel', 'id': 'reply-1'}])
        self.assertEqual(controller.token, '')

    def test_nothing_in_flight_sends_nothing(self):
        controller = self.controller(); controller.token = 'reply-1'; controller.inflight = 0
        controller.stop()
        controller.process.write.assert_not_called()

    def test_a_stopped_worker_is_left_alone(self):
        controller = self.controller(); controller.token = 'reply-1'; controller.inflight = 1
        controller.process.state.return_value = QProcess.ProcessState.NotRunning
        controller.stop()
        controller.process.write.assert_not_called()


@unittest.skipUnless((KOKORO / 'model_quantized.onnx').is_file(), 'Kokoro assets not installed')
class WorkerCancelTests(unittest.TestCase):
    def test_cancelled_reply_frees_the_worker_for_the_next_answer(self):
        cache = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(cache.cleanup)
        code = f'import sys;sys.path.insert(0,{ROOT!r});import voice_runtime;voice_runtime.worker_main({str(KOKORO)!r},{cache.name!r})'
        worker = subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.addCleanup(lambda: (worker.kill(), worker.wait(10)))
        results = []
        threading.Thread(target=lambda: [results.append(json.loads(line)) for line in worker.stdout], daemon=True).start()
        send = lambda d: (worker.stdin.write(json.dumps(d) + '\n'), worker.stdin.flush())
        def wait_for(request_id, seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                found = [r for r in results if r.get('id') == request_id]
                if found: return found[0]
                time.sleep(0.02)
        send({'action': 'warmup', 'id': 'w', 'voice': 'af_heart'}); self.assertIsNotNone(wait_for('w', 60)); time.sleep(3)
        long = ('Once upon a time, high in the misty mountains, there lived a young dragon who could not fly, and every '
                'morning he watched his brothers and sisters soar over the valley while he practised alone on the rocks.')
        for i in range(2):
            send({'id': 'old', 'index': i, 'text': long, 'voice': 'af_heart', 'speed': 1.0, 'path': str(Path(cache.name, f'old{i}.wav'))})
        time.sleep(0.4); send({'action': 'cancel', 'id': 'old'})
        started = time.monotonic()
        send({'id': 'new', 'index': 0, 'text': 'Two plus two is four.', 'voice': 'af_heart', 'speed': 1.0, 'path': str(Path(cache.name, 'new.wav'))})
        result = wait_for('new', 30)
        self.assertIsNotNone(result); self.assertNotIn('error', result)
        self.assertLess(time.monotonic() - started, 5.0, 'the next answer waited for the cancelled reply')
        time.sleep(0.5)
        self.assertEqual([r for r in results if r.get('id') == 'old'], [], 'cancelled chunks must not be reported')



class SpokenMathTests(unittest.TestCase):
    """The calculator's answer card text was read out as "Calculation: 2 + 2 = 4" in a live call."""

    def test_calculator_results_are_said_like_a_person(self):
        say = voice_runtime.sanitize_spoken_text
        self.assertEqual(say('Calculation: 2 + 2 = 4'), '2 plus 2 equals 4')
        self.assertEqual(say('Calculation: (2 + 3) * 4 = 20'), '(2 plus 3) times 4 equals 20')
        self.assertEqual(say('Calculation: 12 × 7 = 84'), '12 times 7 equals 84')
        self.assertEqual(say('Calculation: 100 / 8 = 12.5'), '100 divided by 8 equals 12 point 5')

    def test_text_that_only_looks_like_math_is_unchanged(self):
        say = voice_runtime.sanitize_spoken_text
        for text in ('FY 2025-26 rules', 'a - b', 'The ratio 3 x 4 grid', 'pages 10/12'):
            self.assertEqual(say(text), text)
        self.assertEqual(say('**Bold** text'), 'Bold text')

if __name__ == '__main__':
    unittest.main()
