"""The window opens where it was closed: size, position and maximized state (2026-11-29)."""
import json
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]


class WindowGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.qt = QApplication.instance() or QApplication([])
        import app
        cls.app = app

    def test_size_round_trips_through_its_own_file(self):
        from PySide6.QtWidgets import QMainWindow
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "window-state.json"
            first = QMainWindow()
            first.resize(612, 434)  # inside the 800x600 offscreen screen
            self.assertTrue(self.app.save_window_geometry(first, path))
            self.assertEqual(sorted(json.loads(path.read_text(encoding="utf-8"))), ["geometry", "version"])
            second = QMainWindow()
            second.resize(700, 500)
            self.assertTrue(self.app.restore_window_geometry(second, path))
            self.assertEqual((second.width(), second.height()), (612, 434))

    def test_missing_or_damaged_file_keeps_the_default_size(self):
        from PySide6.QtWidgets import QMainWindow
        with tempfile.TemporaryDirectory() as folder:
            window = QMainWindow()
            window.resize(900, 600)
            self.assertFalse(self.app.restore_window_geometry(window, Path(folder) / "none.json"))
            broken = Path(folder) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            self.assertFalse(self.app.restore_window_geometry(window, broken))
            self.assertEqual((window.width(), window.height()), (900, 600))

    def test_window_restores_on_start_and_saves_on_close(self):
        text = (SRC / "app.py").read_text(encoding="utf-8")
        body = text[text.index("class DesktopWindow(QMainWindow):"):]
        self.assertIn("restore_window_geometry(self)", body[:3000])
        close = body.index("    def closeEvent(self,event):")
        self.assertLess(body.index("save_window_geometry(self)", close), body.index("if self._allow_close", close))


if __name__ == "__main__":
    unittest.main()
