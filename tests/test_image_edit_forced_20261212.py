"""Image editor > Edit whole image always runs an edit, whatever words the prompt uses (feature check 2026-12-12)."""
import unittest
from types import SimpleNamespace
from unittest import mock

import app


class EditWholeImageTests(unittest.TestCase):
    def test_prompt_without_edit_verb_is_still_an_edit(self):
        self.assertEqual(app._attached_image_action('the same apple but green'), 'answer')
        seen = {}
        fake = SimpleNamespace(frontend_bridge=None, variation_resolution={'target_width': 1024, 'target_height': 1024},
                               _forced_image_action=None)
        fake.analyze = lambda text, att: seen.update(text=text, att=att, forced=fake._forced_image_action)
        with mock.patch.object(app, 'load_config', return_value={}):
            app.App.image(fake, 'edit_image', 'the same apple but green', 'C:/x/apple.png')
        self.assertEqual(seen, {'text': 'the same apple but green', 'att': 'C:/x/apple.png', 'forced': 'edit_image'})

    def test_prepared_edit_does_not_go_back_through_analysis(self):
        fake = SimpleNamespace(frontend_bridge=None, variation_resolution=None, _forced_image_action=None)
        fake.analyze = mock.Mock()
        fake.set_busy = mock.Mock(side_effect=RuntimeError('stop here'))
        fake.bubble = mock.Mock(side_effect=RuntimeError('stop here'))
        with mock.patch.object(app, 'load_config', return_value={}), self.assertRaises(Exception):
            app.App.image(fake, 'edit_image', 'green apple', 'C:/x/apple.png', prompt_prepared=True)
        fake.analyze.assert_not_called()


class _Signal:
    def connect(self, *a):
        pass


class _Worker:
    made = []

    def __init__(self, *a):
        self.done = self.failed = self.cancelled = self.progress = self.token = _Signal()
        self.run = None
        _Worker.made.append(self)

    def moveToThread(self, thr):
        pass


class _Thread:
    def __init__(self):
        self.started = _Signal()

    def start(self):
        pass


class VisionWorkerGetsActionTests(unittest.TestCase):
    def analyze(self, text, forced=None):
        _Worker.made.clear()
        fake = SimpleNamespace(model='m', engines=None, _forced_image_action=forced, request_image_paths=[],
                               emit_frontend=mock.Mock(), bubble=mock.Mock(), register_worker=mock.Mock(),
                               on_worker_progress=None, on_chat_token=None, vision_done=None, vision_failed=None,
                               worker_cancelled=None)
        with mock.patch.object(app, 'VisionWorker', _Worker), mock.patch.object(app, 'QThread', _Thread):
            app.App.analyze(fake, text, 'C:/x/apple.png')
        return _Worker.made[0].action, fake._forced_image_action

    def test_forced_edit_reaches_the_worker(self):
        self.assertEqual(self.analyze('the same apple but green', forced='edit_image'), ('edit_image', None))

    def test_unforced_question_stays_a_question(self):
        self.assertEqual(self.analyze('what fruit is this?')[0], 'answer')


if __name__ == '__main__':
    unittest.main()
