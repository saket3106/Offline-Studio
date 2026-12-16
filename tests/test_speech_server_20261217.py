"""The speech server is not stopped under a sentence it is working on (WinError 10054, owner's test 2026-12-17)."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import app


class SpeechServerTests(unittest.TestCase):
    def setUp(self):
        app.stop_warm_whisper()
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        root = Path(folder.name); server, model = root / 'whisper-server.exe', root / 'model.bin'
        server.touch(); model.touch()
        self.cfg = {'voice_server_path': str(server), 'voice_model_path': str(model), 'voice_language': 'en'}
        self.addCleanup(app.stop_warm_whisper)

    def process(self):
        process = Mock(pid=1); process.poll.return_value = None
        process.terminate.side_effect = lambda: setattr(process.poll, 'return_value', 1)
        return process

    def worker(self, answers, processes, pcm=b'\0\0' * 16000):
        worker = app.WhisperTranscriptionWorker(pcm, 16000, self.cfg)
        said, errors = [], []
        worker.completed.connect(said.append); worker.failed.connect(errors.append)
        with patch('integrated_runtime.available_cuda_memory', return_value=6 * 1024**3), \
                patch('app.physical_memory_status', return_value={'available': 8 * 1024**3}), \
                patch('app.subprocess.Popen', side_effect=processes) as launch, patch('app.tie_child_to_app'), \
                patch('app.make_whisper_loopback_opener', return_value=MagicMock()), \
                patch('voice_transport.transcribe_request', side_effect=answers):
            worker.run()
        return worker, said, errors, launch.call_count

    def test_lost_server_is_started_again_and_the_sentence_is_kept(self):
        worker, said, errors, launches = self.worker([ConnectionResetError(10054, 'forcibly closed'), '{"text":"open YouTube"}'],
                                                     [self.process(), self.process()])
        self.assertEqual((said, errors, launches), (['open YouTube'], [], 2))
        self.assertTrue(worker.metrics['restarted'])

    def test_second_loss_gives_a_plain_sentence(self):
        _worker, said, errors, launches = self.worker([ConnectionResetError(10054, 'x'), ConnectionResetError(10054, 'x')],
                                                      [self.process(), self.process()])
        self.assertEqual((said, launches), ([], 2))
        self.assertEqual(errors, ['Speech recognition stopped for a moment. Please say that again.'])

    def test_silence_keeps_the_server(self):
        process = self.process()
        _worker, said, errors, _n = self.worker(['{"text":""}'], [process])
        self.assertEqual((said, len(errors)), ([], 1))
        process.terminate.assert_not_called()
        self.assertIs(app._WARM_WHISPER['process'], process)

    def test_cancelling_a_short_sentence_keeps_the_server(self):
        process = self.process()
        app._WARM_WHISPER.update(process=process, port=9, key=('s', 'm', 4, 'cuda'))
        worker = app.WhisperTranscriptionWorker(b'', 16000, {}); worker.process = process; worker.keep_server = True
        worker.cancel()
        self.assertTrue(worker.cancel_event.is_set()); process.terminate.assert_not_called()

    def test_model_load_waits_for_the_sentence_but_not_for_ever(self):
        process = self.process()
        app._WARM_WHISPER.update(process=process, port=9, key=('s', 'm', 4, 'cuda'))
        working = app.whisper_at_work(); working.__enter__()
        thread = threading.Thread(target=app.release_warm_whisper, args=(process,)); thread.start()
        time.sleep(.15); process.terminate.assert_not_called()
        working.__exit__(None, None, None); thread.join(3)
        process.terminate.assert_called_once()
        other = self.process(); app._WARM_WHISPER.update(process=other, port=9, key=('s', 'm', 4, 'cuda'))
        with app.whisper_at_work():
            app.release_warm_whisper(other, wait=.1)
        other.terminate.assert_called_once()
        self.assertEqual(app._WHISPER_AT_WORK['count'], 0)


if __name__ == '__main__':
    unittest.main()
