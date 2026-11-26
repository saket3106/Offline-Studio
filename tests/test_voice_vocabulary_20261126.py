"""Owner mic test 2026-11-26: the mic was clean; unfamiliar names and command wording failed."""
import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import app
import pc_control as pc
from live_voice import echoes_prompt, vocabulary_terms, whisper_prompt


class VocabularyPromptTests(unittest.TestCase):
    def test_terms_are_trimmed_deduplicated_and_capped(self):
        self.assertEqual(vocabulary_terms(' Karan Aujla, antigravity;\nAntigravity ,, "YouTube". '), ['Karan Aujla', 'antigravity', 'YouTube'])
        self.assertEqual(vocabulary_terms(''), [])
        many = ', '.join(f'Name{i}' for i in range(100))
        self.assertLessEqual(len(vocabulary_terms(many)), 40)
        self.assertLessEqual(len(whisper_prompt({'voice_vocabulary': 'x' * 59 + ', ' + many})), 400)

    def test_prompt_only_when_the_person_added_words(self):
        self.assertEqual(whisper_prompt({}), '')
        self.assertEqual(whisper_prompt({'voice_vocabulary': 'Karan Aujla, Antigravity'}), 'Karan Aujla, Antigravity.')

    def test_a_repeated_prompt_is_not_speech_but_one_listed_word_is(self):
        prompt = 'Karan Aujla, Antigravity.'
        self.assertTrue(echoes_prompt('Karan Aujla, Antigravity.', prompt))
        self.assertFalse(echoes_prompt('Antigravity.', prompt))
        self.assertFalse(echoes_prompt("Play Karan Aujla's most popular song.", prompt))
        self.assertFalse(echoes_prompt('Karan Aujla, Antigravity.', ''))

    def test_transcription_sends_the_prompt(self):
        source = Path(app.__file__).read_text(encoding='utf-8')
        self.assertIn("vocabulary=whisper_prompt(self.cfg)", source)
        self.assertIn("fields['prompt']=vocabulary", source)
        self.assertIn("echoes_prompt(text,vocabulary)", source)

    def test_setting_has_a_default_and_a_field(self):
        import integrated_runtime
        self.assertIn('"voice_vocabulary": ""', Path(integrated_runtime.__file__).read_text(encoding='utf-8'))
        ui = (Path(app.__file__).parent / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8')
        self.assertIn('field("Names and words", "voice_vocabulary"', ui)


class SpokenCommandTests(unittest.TestCase):
    def test_song_requests_play_music_instead_of_opening_an_app(self):
        for text in ("Open Karan Aujla's most popular song", "Open Karanaj Laz's most popular song.", "Open Arijit Singh songs"):
            with self.subTest(text=text):
                steps = pc.quick_command(text)
                self.assertEqual(steps[0]['tool'], 'play_music')
        self.assertEqual(pc.quick_command('open spotify')[0]['tool'], 'open_app')

    def test_browser_tabs_close_the_browser(self):
        for text in ('Close the Chrome tab', 'Close all the chrome tabs.', 'close chrome tabs'):
            with self.subTest(text=text):
                self.assertEqual(pc.quick_command(text)[0]['tool'], 'close_app')
                self.assertEqual(pc.quick_command(text)[0]['args']['name'].casefold(), 'chrome')

    def test_close_everything_never_names_an_app_the_or_all(self):
        for text in ('close all the windows', 'Close all windows.', 'close all tabs', 'close all apps'):
            with self.subTest(text=text):
                self.assertIsNone(pc.quick_command(text))

    def test_hyphenated_and_background_names_find_the_window(self):
        windows = [{'process': 'Antigravity', 'title': 'project - Antigravity', 'handle': 1},
                   {'process': 'chrome', 'title': 'YouTube - Google Chrome', 'handle': 2}]
        for name in ('anti-gravity', 'anti gravity', 'Anti-Gravity which is opened in the background', 'antigravity running'):
            with self.subTest(name=name):
                self.assertEqual([w['handle'] for w in pc.PCControl.resolve_windows_to_close(windows, name)], [1])
        self.assertEqual(pc.quick_command('Close anti-gravity which is opened in background'), [{'tool': 'close_app', 'args': {'name': 'anti-gravity'}}])

    def test_process_fallback_drops_hyphens(self):
        control = pc.PCControl.__new__(pc.PCControl)
        control.windows_fn = lambda: []
        runner = MagicMock(return_value=MagicMock(returncode=0))
        control.runner = runner
        control.close_app('anti-gravity')
        self.assertEqual(runner.call_args.args[0], ['taskkill', '/IM', 'antigravity.exe'])


if __name__ == '__main__':
    unittest.main()
