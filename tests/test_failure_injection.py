"""F5 failure injection at unit level: each failure gives a plain message, leaves no partial file and starts nothing.

Covered here: a full disk while an image is saved, an encode that writes a truncated file, and a missing chat model.
The GPU out-of-memory retry is covered by test_flux_worker_image_flow (test_cuda_oom_retries_once_with_smaller_diffusion_graph,
test_oom_in_performance_returns_to_conservative_placement); the chat model coming back after an unload by
test_voice_whisper_first.test_chat_unloaded_to_make_room_is_reloaded. Renderer-kill and cancel-mid-load need the
installed app and are run by the real-app tier.
"""
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path
from unittest.mock import patch

from PySide6.QtGui import QImage, QColor

import image_pipeline
from image_pipeline import ImageValidationError, write_normalized_image
from integrated_runtime import _LocalLlamaServer

Usage = namedtuple('Usage', 'total used free')


class FullDiskWriter:
    """Stands in for QImageWriter on a full disk: writes a few bytes, then fails."""
    def __init__(self, path, fmt):
        self.path = path
        Path(path).write_bytes(b'\x89PNG\r\n')
    def setQuality(self, _q):
        pass
    def write(self, _image):
        return False
    def errorString(self):
        return 'Device error'
    def device(self):
        return None


def image():
    img = QImage(64, 32, QImage.Format_RGB32)
    img.fill(QColor(200, 40, 40))
    return img


class ImageSaveFailures(unittest.TestCase):
    def test_full_disk_leaves_no_file_and_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            final = Path(d) / 'out.png'
            with patch.object(image_pipeline, 'QImageWriter', FullDiskWriter), \
                 patch.object(image_pipeline.shutil, 'disk_usage', return_value=Usage(10**12, 10**12, 5 * 1024 * 1024)):
                with self.assertRaises(ImageValidationError) as caught:
                    write_normalized_image(image(), final, size=(64, 32), output_format='png')
            self.assertIn('the disk is full (5 MB free)', str(caught.exception))
            self.assertIn('Free some space', str(caught.exception))
            self.assertEqual(list(Path(d).iterdir()), [], 'no partial or final file is left behind')

    def test_failed_encode_with_free_space_keeps_the_technical_reason(self):
        with tempfile.TemporaryDirectory() as d:
            final = Path(d) / 'out.png'
            with patch.object(image_pipeline, 'QImageWriter', FullDiskWriter):
                with self.assertRaises(ImageValidationError) as caught:
                    write_normalized_image(image(), final, size=(64, 32), output_format='png')
            self.assertIn('image encoder failed', str(caught.exception))
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_truncated_file_never_replaces_an_existing_image(self):
        with tempfile.TemporaryDirectory() as d:
            final = Path(d) / 'out.png'
            final.write_bytes(b'previous image')
            with patch.object(image_pipeline, 'validate_image_file', side_effect=ImageValidationError('truncated PNG')):
                with self.assertRaises(ImageValidationError):
                    write_normalized_image(image(), final, size=(64, 32), output_format='png')
            self.assertEqual(final.read_bytes(), b'previous image')
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ['out.png'])

    def test_successful_write_reports_the_final_path(self):
        with tempfile.TemporaryDirectory() as d:
            final = Path(d) / 'out.png'
            info = write_normalized_image(image(), final, size=(64, 32), output_format='png')
            self.assertEqual(Path(info.path), final)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ['out.png'])


class MissingModel(unittest.TestCase):
    def test_missing_chat_model_names_the_file_and_the_settings_page(self):
        with tempfile.TemporaryDirectory() as d:
            runtime = _LocalLlamaServer(d)
            with patch.object(runtime, '_check_runtime_files'), patch.object(runtime, '_server_binary', return_value=Path(d) / 'llama-server.exe'), \
                 patch('integrated_runtime.subprocess.Popen') as launch:
                with self.assertRaises(RuntimeError) as caught:
                    runtime.start(Path(d) / 'Qwen3-4B-Q4_K_M.gguf', 4096, 0, lambda _s: None)
            launch.assert_not_called()
            self.assertIn('The chat model Qwen3-4B-Q4_K_M.gguf was not found', str(caught.exception))
            self.assertTrue(str(caught.exception).endswith('Fix in Settings ▸ Models.'))


if __name__ == '__main__':
    unittest.main()
