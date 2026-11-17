"""Composer attachments: long pastes become a UTF-8 "Pasted text" file and every attachment reports its size."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import app


class PastedTextTests(unittest.TestCase):
    def test_long_paste_is_saved_exactly_as_typed(self):
        text = "naïve café — line\n" * 200
        with tempfile.TemporaryDirectory() as folder:
            item = app.save_pasted_text(text, folder)
            path = Path(item["path"])
            self.assertEqual(path.parent, Path(folder))
            self.assertTrue(path.name.startswith("pasted-text-") and path.suffix == ".txt")
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            self.assertEqual(item["kind"], "Pasted text")
            self.assertEqual(item["size"], path.stat().st_size)
            self.assertEqual(item["lines"], 201)
            self.assertEqual(item["chars"], len(text))

    def test_empty_or_oversized_paste_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                app.save_pasted_text("   \n", folder)
            with self.assertRaises(ValueError):
                app.save_pasted_text("x" * (app.PASTED_TEXT_LIMIT + 1), folder)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_attachment_size(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.bin"
            path.write_bytes(b"x" * 1234)
            self.assertEqual(app.attachment_size(path), 1234)
            self.assertEqual(app.attachment_size(Path(folder) / "missing"), 0)

    def test_bridge_slot_grants_the_new_file(self):
        bridge = MagicMock()
        with tempfile.TemporaryDirectory() as folder:
            original = app.DATA_DIR
            app.DATA_DIR = Path(folder)
            try:
                result = json.loads(app.DesktopBridge.attachPastedText(bridge, "y" * 2500))
            finally:
                app.DATA_DIR = original
            self.assertTrue(result["ok"])
            bridge.agent.grant_attachments.assert_called_once_with([result["file"]["path"]])
            self.assertTrue(result["file"]["path"].startswith(folder))
            failed = json.loads(app.DesktopBridge.attachPastedText(bridge, ""))
            self.assertFalse(failed["ok"])


if __name__ == "__main__":
    unittest.main()
