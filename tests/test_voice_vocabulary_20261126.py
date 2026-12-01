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
        self.assertLessEqual(len(whisper_prompt({'voice_vocabulary': 'x' * 59 + ', ' + many})), 640)

    def test_own_words_come_first_and_common_names_need_no_typing(self):
        self.assertEqual(whisper_prompt({}, common=()), '')
        self.assertEqual(whisper_prompt({'voice_vocabulary': 'Karan Aujla, Antigravity'}, common=()), 'Karan Aujla, Antigravity.')
        built_in = whisper_prompt({})
        for name in ('Karan Aujla', 'Diljit Dosanjh', 'AP Dhillon', 'Arijit Singh', 'YouTube', 'Spotify'):
            self.assertIn(name, built_in)
        self.assertTrue(whisper_prompt({'voice_vocabulary': 'Zorblax'}).startswith('Zorblax, '))
        self.assertLessEqual(len(built_in), 640)

    def test_a_repeated_prompt_is_not_speech_but_one_listed_word_is(self):
        prompt = 'Karan Aujla, Antigravity.'
        self.assertTrue(echoes_prompt('Karan Aujla, Antigravity.', prompt))
        self.assertFalse(echoes_prompt('Antigravity.', prompt))
        self.assertFalse(echoes_prompt("Play Karan Aujla's most popular song.", prompt))
        self.assertFalse(echoes_prompt('Karan Aujla, Antigravity.', ''))
        # Owner test: quiet gaps came back as cut-off pieces of the built-in list.
        built_in = whisper_prompt({})
        self.assertTrue(echoes_prompt('R. Rahman, Shubh, Sonu Nigam, Lata Mangeshkar.', built_in))
        self.assertTrue(echoes_prompt('R. Rahman, Shubh, Sonu Nigam,', built_in))
        self.assertFalse(echoes_prompt('Play Karan Aujla, Spotify.', built_in))
        self.assertFalse(echoes_prompt('Spotify.', built_in))

    def test_transcription_sends_the_prompt(self):
        source = Path(app.__file__).read_text(encoding='utf-8')
        # 2026-12-01: recordings (keep segments) skip the open-app vocabulary; voice turns still send it.
        self.assertIn("vocabulary='' if keep else whisper_prompt(self.cfg,automatic)", source)
        self.assertIn("prompt=decode_prompt(context,vocabulary)", source)  # 2026-11-28: previous reply first, then the vocabulary
        self.assertIn("if prompt:fields['prompt']=prompt", source)
        self.assertIn("echoes_prompt(text,vocabulary)", source)

    def test_setting_has_a_default_and_a_field(self):
        import integrated_runtime
        self.assertIn('"voice_vocabulary": ""', Path(integrated_runtime.__file__).read_text(encoding='utf-8'))
        ui = (Path(app.__file__).parent / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8')
        self.assertIn('field("Names and words", "voice_vocabulary"', ui)


class AutomaticNamesTests(unittest.TestCase):
    WINDOWS = [{'process': 'Antigravity', 'title': 'proj - Antigravity'}, {'process': 'chrome', 'title': 'YouTube - Google Chrome'},
               {'process': 'Code', 'title': 'notes.md - repo - Visual Studio Code'}, {'process': 'explorer', 'title': 'Downloads'},
               {'process': 'WINWORD', 'title': 'Secret plan.docx - Word'}, {'process': 'notepad', 'title': 'todo.txt - Notepad'}]

    def test_open_apps_are_named_without_document_titles(self):
        from live_voice import app_names_from_windows
        names = app_names_from_windows(self.WINDOWS)
        self.assertEqual(names, ['Antigravity', 'Google Chrome', 'Visual Studio Code', 'Word', 'Notepad'])
        self.assertFalse(any('Secret' in n or 'todo' in n or 'YouTube' in n for n in names))

    def test_prompt_needs_no_typing(self):
        self.assertEqual(whisper_prompt({}, ['Antigravity', 'Google Chrome'], common=()), 'Antigravity, Google Chrome.')
        self.assertEqual(whisper_prompt({'voice_vocabulary': 'Karan Aujla, antigravity'}, ['Antigravity'], common=()), 'Karan Aujla, antigravity.')

    def test_transcription_adds_open_and_recent_apps(self):
        source = Path(app.__file__).read_text(encoding='utf-8')
        self.assertIn('app_names_from_windows(pc_control.win_list_windows())+list(pc_control.RECENT_APP_NAMES)', source)

    def test_misheard_artists_are_corrected(self):
        import assistant_actions as aa
        self.assertEqual(aa.normalize_music_query("Karanajla's most popular song"), 'Karan Aujla most popular song')
        self.assertEqual(aa.normalize_music_query("Karanaj Laz's most popular song"), 'Karan Aujla most popular song')
        self.assertEqual(aa.normalize_music_query('Ap dhilon songs'), 'AP Dhillon songs')
        self.assertEqual(aa.normalize_music_query('tailor made songs'), 'tailor made songs')
        # Misspellings seen in the 2026-11-26 accented eval.
        self.assertEqual(aa.normalize_music_query("Karen Aujla's most popular song"), 'Karan Aujla most popular song')
        self.assertEqual(aa.normalize_music_query('Diljit Dasanj songs'), 'Diljit Dosanjh songs')
        self.assertEqual(aa.normalize_music_query('A. P. Dillon'), 'AP Dhillon')
        self.assertEqual(aa.normalize_music_query('diljit songs'), 'Diljit Dosanjh songs')
        self.assertEqual(aa.normalize_music_query('some Arjit Singh songs'), 'Arijit Singh songs')

    def test_misheard_open_app_is_found(self):
        hits = pc.PCControl.resolve_windows_to_close(self.WINDOWS, 'antigravitty')
        self.assertEqual([w['process'] for w in hits], ['Antigravity'])
        self.assertEqual(pc.PCControl.resolve_windows_to_close(self.WINDOWS, 'spotify'), [])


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


class ModelNameRepairTests(unittest.TestCase):
    """Misheard names go to the local model only when nothing matched; a wrong or empty answer changes nothing."""
    def _control(self, repair, apps=()):
        control = pc.PCControl(starter=MagicMock(), windows=lambda: [], close_window=MagicMock(), is_window=lambda h: False)
        index = MagicMock(); index.apps.return_value = [{'name': n} for n in apps]
        def choice(q):
            for n in apps:
                if n.casefold() == q.casefold(): return {'name': n, 'path': n}
            raise ValueError('none')
        index.launch_choice.side_effect = choice
        control.app_index = index; control.name_repair = repair
        return control

    def test_misheard_app_is_opened_when_the_model_picks_an_installed_one(self):
        repair = MagicMock(return_value='Valorant')
        control = self._control(repair, ['Valorant', 'Spotify'])
        with patch('assistant_actions.launch_app') as launch:
            result = control.open_app('vela rant')
        self.assertEqual(result['message'], 'Opened Valorant.'); launch.assert_called_once()
        self.assertEqual(repair.call_args.args[0], 'app')

    def test_a_name_outside_the_list_is_refused(self):
        control = self._control(MagicMock(return_value='Photoshop'), ['Valorant'])
        with self.assertRaises(ValueError):
            control.open_app('photo shop')

    def test_known_names_never_reach_the_model(self):
        repair = MagicMock(return_value='Valorant')
        control = self._control(repair, ['Valorant'])
        with patch('assistant_actions.launch_app'):
            control.open_app('Valorant')
        repair.assert_not_called()

    def test_music_query_is_repaired_only_without_a_known_artist(self):
        repair = MagicMock(return_value='Arijit Singh Kesariya')
        control = self._control(repair)
        with patch('assistant_actions.play_music_action', return_value={'ok': True}) as play:
            control.play_music('Arjit Sing Kesariya')
            self.assertEqual(play.call_args.args[0], 'Arijit Singh Kesariya')
            repair.reset_mock()
            control.play_music('Arijit Singh Kesariya')
            repair.assert_not_called()

    def test_a_runaway_answer_is_ignored(self):
        control = self._control(MagicMock(return_value='a very long invented answer about many different songs and artists'))
        with patch('assistant_actions.play_music_action', return_value={'ok': True}) as play:
            control.play_music('lofi beats')
        self.assertEqual(play.call_args.args[0], 'lofi beats')

    def test_misheard_close_uses_open_apps_only(self):
        windows = [{'process': 'Antigravity', 'title': 'p - Antigravity', 'handle': 7}]
        repair = MagicMock(return_value='Antigravity')
        control = pc.PCControl(windows=lambda: windows, close_window=MagicMock(), is_window=lambda h: False)
        control.name_repair = repair
        result = control.close_app('and he gravity')
        self.assertTrue(result['closed']); self.assertEqual(repair.call_args.args[2], ['Antigravity'])

    def test_agent_asks_the_model_with_low_reasoning_and_reads_json(self):
        import assistant_agent
        engine = MagicMock(); engine.chat_completion.return_value = '{"name": "Spotify"}'
        agent = assistant_agent.AssistantAgent.__new__(assistant_agent.AssistantAgent)
        agent.engine_getter = lambda: engine
        with patch('model_runtime.engine_visible_text', side_effect=lambda e, r: r):
            self.assertEqual(agent.repair_name('app', 'spot if I', ['Spotify', 'Steam']), 'Spotify')
        self.assertEqual(engine.chat_completion.call_args.kwargs['reasoning_effort'], 'low')
        agent.engine_getter = lambda: None
        self.assertEqual(agent.repair_name('app', 'x', ['Spotify']), '')


if __name__ == '__main__':
    unittest.main()
