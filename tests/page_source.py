"""The app page's source as one text, for tests that check wording or wiring. The page was one file until 2026-12-16."""
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / 'frontend-source' / 'src'
PAGE_FILES = ('main', 'appCore', 'modelSelector', 'imageViews', 'imageLibrary', 'messageView', 'composer', 'settingsDialog')


def page_source():
    return '\n'.join((SRC / f'{name}.jsx').read_text(encoding='utf-8') for name in PAGE_FILES)
