"""Review findings BUG-026 / BUG-046 / BUG-057 (image parts) / BUG-060. Temp dirs and mocks only; no network, no GPU."""
import base64
import inspect
import io
import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

import image_pipeline
import intelligence
import reference_workflow as rw
from image_pipeline import ImageOperation, recolor_intent, select_image_operation
from imaging.text_layer import apply_text_layer


def _png_bytes(size=(40, 30), color=(255, 255, 255)):
    buffer = io.BytesIO()
    Image.new('RGB', size, color).save(buffer, 'PNG')
    return buffer.getvalue()


def _rotated(image, path, fmt):
    exif = Image.Exif()
    exif[0x0112] = 6
    image.save(path, fmt, exif=exif)


class RecolorTests(unittest.TestCase):
    def test_negated_request_is_not_fast_recolor(self):
        prompt = 'Do not paint the car red; add a tree'
        self.assertIsNone(recolor_intent(prompt))
        operation, _ = select_image_operation(prompt, has_image=True)
        self.assertNotEqual(operation, ImageOperation.FAST_RECOLOR)

    def test_requires_image(self):
        self.assertIsNone(recolor_intent('Change the car to red', has_image=False))
        operation, _ = select_image_operation('Change the car to red', has_image=False)
        self.assertNotEqual(operation, ImageOperation.FAST_RECOLOR)
        operation, _ = select_image_operation('Change the car to red', has_image=True)
        self.assertEqual(operation, ImageOperation.FAST_RECOLOR)


class TextLayerTests(unittest.TestCase):
    def test_path_object_blank_text_and_no_leftovers(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'art.png'
            Image.new('RGB', (200, 120), (30, 30, 30)).save(target)
            self.assertFalse(apply_text_layer(target, '   '))
            self.assertTrue(apply_text_layer(target, 'Hello', place='top'))
            self.assertEqual([p.name for p in Path(folder).iterdir()], ['art.png'])

    def test_failed_replace_leaves_no_temp(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'art.png'
            Image.new('RGB', (200, 120)).save(target)
            with mock.patch('os.replace', side_effect=OSError('boom')):
                with self.assertRaises(OSError):
                    apply_text_layer(str(target), 'Hello')
            self.assertEqual([p.name for p in Path(folder).iterdir()], ['art.png'])

    def test_tiny_image_does_not_crash(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'tiny.png'
            Image.new('RGB', (8, 8)).save(target)
            self.assertTrue(apply_text_layer(target, 'Hello world', place='left'))


class HomeCityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.profile = Path(self.temp.name) / 'user_profile.json'
        patcher = mock.patch.object(intelligence, '_profile_path', return_value=self.profile)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.temp.cleanup)

    def test_not_persisted_by_default(self):
        intelligence.learn_home_city('I live in Pune')
        self.assertFalse(self.profile.exists())

    def test_persisted_when_allowed(self):
        self.assertEqual(intelligence.learn_home_city('I live in Pune', allowed=True), 'Pune')
        self.assertEqual(json.loads(self.profile.read_text(encoding='utf-8'))['homeCity'], 'Pune')
        self.assertEqual([p.name for p in Path(self.temp.name).iterdir()], ['user_profile.json'])

    def test_pronouns_rejected(self):
        for text in ("I'm from my hometown", "I live in our office", "I am from your side"):
            self.assertEqual(intelligence.learn_home_city(text, allowed=True), '', text)
        self.assertFalse(self.profile.exists())


class BriefTests(unittest.TestCase):
    def test_a4_does_not_eat_subject_and_matches_trailing(self):
        from imaging import brief
        pattern = next(p for p, _, _, label in brief.FORMATS if label == 'a4')
        self.assertTrue(re.search(pattern, 'a poster in a4', re.I))
        self.assertEqual(re.search(pattern, 'a4 poster', re.I).group(0).lower(), 'a4')


class ReferencePathTests(unittest.TestCase):
    def test_unc_and_streams_rejected(self):
        for bad in ('\\\\server\\share\\a.png', '//server/share/a.png', '\\\\?\\UNC\\server\\share\\a.png',
                    'C:\\x\\a.png:stream', 'a.png:Zone.Identifier'):
            with self.assertRaises(PermissionError, msg=bad):
                rw._regular(bad, False)

    def test_normal_path_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'a.png'
            target.write_bytes(_png_bytes())
            self.assertEqual(rw._regular(target), Path(os.path.abspath(target)))


class ReferenceImageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def test_save_edit_mask_checks_length_before_decode(self):
        huge = 'data:image/png;base64,' + 'A' * 17_000_000
        with mock.patch('base64.b64decode', side_effect=AssertionError('decoded')):
            with self.assertRaises(ValueError):
                rw.save_edit_mask(huge, self.root)

    def test_save_edit_mask_atomic(self):
        buffer = io.BytesIO()
        Image.new('L', (20, 20), 255).save(buffer, 'PNG')
        url = 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()
        path, covered = rw.save_edit_mask(url, self.root)
        self.assertEqual(covered, 1.0)
        self.assertEqual([p.name for p in self.root.iterdir()], [path.name])

    def test_exif_rotation_consistent_for_mask(self):
        source = self.root / 'rot.jpg'
        _rotated(Image.new('RGB', (60, 40), (10, 120, 200)), source, 'JPEG')
        working = rw.working_reference(source, self.root / 'cache')
        with Image.open(working) as image:
            self.assertEqual(image.size, (40, 60))
        mask = self.root / 'mask.png'
        Image.new('L', (20, 30), 255).save(mask)
        fitted = rw.fit_mask(mask, source, self.root / 'cache')
        with Image.open(fitted) as image:
            self.assertEqual(image.size, (40, 60))
        self.assertEqual([p for p in (self.root / 'cache').iterdir() if '.part' in p.name], [])

    def test_prepare_reference_checks_size_before_hash(self):
        source = self.root / 'big.png'
        source.write_bytes(_png_bytes())
        with mock.patch.object(rw, 'MAX_REFERENCE_BYTES', 10), mock.patch.object(rw, '_sha', side_effect=AssertionError('hashed')):
            with self.assertRaises(ValueError):
                rw.prepare_reference(source, self.root / 'cache')

    def test_prepare_reference_atomic(self):
        source = self.root / 'ok.png'
        source.write_bytes(_png_bytes())
        result = rw.prepare_reference(source, self.root / 'cache')
        self.assertEqual([p.name for p in (self.root / 'cache').iterdir()], [result['imageHash'] + '.png'])


class ProfileAndValidateTests(unittest.TestCase):
    def test_nvidia_smi_not_spawned_without_binary(self):
        profile = image_pipeline.ImageRunProfile('test')
        with mock.patch('image_pipeline.shutil.which', return_value=None), \
                mock.patch('image_pipeline.subprocess.run', side_effect=AssertionError('spawned')) as run:
            profile.start_sampling()
            time.sleep(0.3)
            profile.stop_event.set()
            profile.sampler.join(3)
            self.assertFalse(run.called)

    def test_exif_rotated_png_validates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'rot.png'
            _rotated(Image.new('RGB', (60, 40), (1, 2, 3)), path, 'PNG')
            image, info = image_pipeline.validate_image_file(path, stage='exif')
            self.assertEqual((info.width, info.height), (image.width(), image.height()))

    def test_write_normalized_unique_partial_and_extension(self):
        from PySide6.QtGui import QImage
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'o.jpeg'
            image_pipeline.write_normalized_image(QImage(32, 32, QImage.Format_RGB32), out, size=(32, 32), output_format='jpeg')
            self.assertEqual([p.name for p in Path(folder).iterdir()], ['o.jpeg'])

    def test_copy_validated_image_invalid_source_leaves_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / 'bad.png'
            bad.write_bytes(b'not an image' * 10)
            with self.assertRaises(image_pipeline.ImageValidationError):
                image_pipeline.copy_validated_image(bad, Path(folder) / 'out.png', stage='copy')
            self.assertFalse((Path(folder) / 'out.png').exists())


class DownloadReferenceTests(unittest.TestCase):
    def test_no_redundant_full_decode(self):
        import intelligence_engine
        source = inspect.getsource(intelligence_engine.IntelligenceEngine.download_reference)
        self.assertNotIn('image.load()', source)
        self.assertNotIn('.convert(', source)


if __name__ == '__main__':
    unittest.main()
