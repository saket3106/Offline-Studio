"""Review fix BUG-005: the app window never navigates away from its own UI."""
import os
import tempfile
import types
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage

import app
from app import GuardedWebPage, navigation_decision


class NavigationDecisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ui = Path(self.tmp.name, 'ui')
        (self.ui / 'assets').mkdir(parents=True)

    def url(self, path):
        return QUrl.fromLocalFile(str(path)).toString()

    def test_own_ui_files_load(self):
        self.assertEqual(navigation_decision(self.url(self.ui / 'index.html'), self.ui), 'allow')
        self.assertEqual(navigation_decision(self.url(self.ui / 'assets' / 'a.js'), self.ui, False), 'allow')

    def test_other_local_files_are_blocked(self):
        self.assertEqual(navigation_decision(self.url(Path(self.tmp.name, 'secret.html')), self.ui), 'block')
        self.assertEqual(navigation_decision(self.url(Path(self.tmp.name, 'ui-other', 'x.html')), self.ui), 'block')

    def test_web_links_go_outside_only_from_the_main_frame(self):
        self.assertEqual(navigation_decision('https://example.com/a', self.ui), 'external')
        self.assertEqual(navigation_decision('mailto:a@b.c', self.ui), 'external')
        self.assertEqual(navigation_decision('https://example.com/a', self.ui, False), 'block')
        for url in ('javascript:alert(1)', 'ftp://x', 'offlinegpt://chat/1', 'chrome://settings'):
            self.assertEqual(navigation_decision(url, self.ui), 'block', url)

    def test_preview_frames_keep_inline_documents(self):
        self.assertEqual(navigation_decision('about:srcdoc', self.ui, False), 'allow')
        self.assertEqual(navigation_decision('data:text/html,x', self.ui, False), 'allow')
        self.assertEqual(navigation_decision('data:text/html,x', self.ui, True), 'block')

    def test_clicked_link_is_refused_in_place(self):
        opened = []
        fake = types.SimpleNamespace(ui_dir=self.ui, _open_outside=opened.append)
        original = app.QTimer.singleShot
        app.QTimer.singleShot = staticmethod(lambda ms, fn: fn())
        try:
            allowed = GuardedWebPage.acceptNavigationRequest(fake, QUrl('https://example.com'),
                                                             QWebEnginePage.NavigationType.NavigationTypeLinkClicked, True)
            typed = GuardedWebPage.acceptNavigationRequest(fake, QUrl('https://example.com'),
                                                           QWebEnginePage.NavigationType.NavigationTypeTyped, True)
        finally:
            app.QTimer.singleShot = original
        self.assertFalse(allowed)
        self.assertFalse(typed)
        self.assertEqual([u.toString() for u in opened], ['https://example.com'])


if __name__ == '__main__':
    unittest.main()
