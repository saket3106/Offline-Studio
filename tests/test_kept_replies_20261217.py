"""Short replies that are said often are made ahead of time (Studio Live, 2026-12-16). No worker runs and nothing is
spoken: the process is a stand-in that only records what it was asked."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QCoreApplication

import voice_runtime


class Worker:
    def __init__(self): self.asked = []
    def write(self, data): self.asked.append(json.loads(data)); return len(data)


class KeptRepliesTests(unittest.TestCase):
    def setUp(self):
        self.app = QCoreApplication.instance() or QCoreApplication([])
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.later = []
        with mock.patch('PySide6.QtCore.QTimer') as timer:  # make_controller keeps the one it finds
            timer.singleShot.side_effect = lambda ms, run: self.later.append((ms, run))
            self.speech = voice_runtime.make_controller(None, tmp.name, {'speech_engine': 'kokoro'}, lambda cfg: None, cache_dir=tmp.name)
        self.speech.catalog = [{'id': 'af_heart'}]; self.speech.process = self.worker = Worker()
        self.addCleanup(lambda: setattr(self.speech, 'process', None))

    def finish(self):
        """The worker made the phrase it was asked for."""
        self.speech.keep_id = ''; self.speech._keep_next()

    def test_one_phrase_at_a_time_and_each_only_once(self):
        self.speech.keep_phrases(['Done.', 'Cancelled.', 'Done.'])
        self.assertEqual([r['text'] for r in self.worker.asked], ['Done.'])
        self.finish(); self.finish()
        self.assertEqual([r['text'] for r in self.worker.asked], ['Done.', 'Cancelled.'])

    def test_a_phrase_already_on_disk_is_not_made_again(self):
        self.speech.keep_phrases(['Done.'])
        Path(self.worker.asked[0]['path']).write_bytes(b'x' * 100); self.speech.keep_id = ''
        self.speech.keep_phrases(['Done.', 'Cancelled.'])
        self.assertEqual([r['text'] for r in self.worker.asked], ['Done.', 'Cancelled.'])

    def test_a_real_reply_goes_first(self):
        self.speech.state = 'playing'
        self.speech.keep_phrases(['Done.'])
        self.assertEqual(self.worker.asked, []); self.assertEqual(self.later[0][0], 1500)
        self.speech.state = 'ready'; self.later[0][1]()
        self.assertEqual(len(self.worker.asked), 1)

    def test_nothing_is_made_for_the_windows_voice(self):
        self.speech.cfg['speech_engine'] = 'sapi'
        self.speech.keep_phrases(['Done.'])
        self.assertEqual(self.worker.asked, [])


if __name__ == '__main__':
    unittest.main()
