"""View menu: zoom steps and full screen go through one bridge slot; unknown commands are refused."""
import json
import unittest
from unittest.mock import MagicMock

import app


class ZoomStepTests(unittest.TestCase):
    def test_steps(self):
        self.assertEqual(app.next_zoom(1.0, 1), 1.1)
        self.assertEqual(app.next_zoom(1.0, -1), 0.9)
        self.assertEqual(app.next_zoom(1.37, 0), 1.0)
        self.assertEqual(app.next_zoom(2.0, 1), 2.0)
        self.assertEqual(app.next_zoom(0.5, -1), 0.5)
        self.assertEqual(app.next_zoom("bad", 1), 1.1)


class WindowCommandTests(unittest.TestCase):
    def _bridge(self, fullscreen=False, zoom=1.0):
        bridge = MagicMock()
        bridge.window.isFullScreen.return_value = fullscreen
        bridge.window.isMaximized.return_value = True
        bridge.window.view.zoomFactor.return_value = zoom
        return bridge

    def test_zoom_in_sets_next_step(self):
        bridge = self._bridge(zoom=1.0)
        result = json.loads(app.DesktopBridge.windowCommand(bridge, "zoomIn"))
        self.assertTrue(result["ok"])
        bridge.window.view.setZoomFactor.assert_called_once_with(1.1)

    def test_fullscreen_toggles_and_restores_maximized(self):
        bridge = self._bridge(fullscreen=False)
        app.DesktopBridge.windowCommand(bridge, "fullscreen")
        bridge.window.showFullScreen.assert_called_once()
        bridge.window.isFullScreen.return_value = True
        app.DesktopBridge.windowCommand(bridge, "fullscreen")
        bridge.window.showMaximized.assert_called_once()

    def test_unknown_command(self):
        self.assertFalse(json.loads(app.DesktopBridge.windowCommand(self._bridge(), "format-disk"))["ok"])


if __name__ == "__main__":
    unittest.main()
