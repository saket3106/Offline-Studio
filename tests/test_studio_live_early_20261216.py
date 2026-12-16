"""Studio Live starts a complete, harmless command while the end-of-sentence pause is still running (owner 2026-12-16: "fast
snappier and accurate"): the action comes sooner, never twice, and never from half a sentence."""
import base64, json, time, types, unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app, assistant_actions, live_tasks
from test_live_voice_bridge import FakeWhisper
import test_studio_live_voice_20261216 as shared

APPS = [{'name': n, 'source': 'test', 'target': n} for n in
        ('Spotify', 'Google Chrome', 'Visual Studio', 'Visual Studio Code', 'Notepad', 'Word', 'WordPad', 'Paint')]


class CompleteCommand(unittest.TestCase):
    index = types.SimpleNamespace(_apps=APPS)

    def test_whole_harmless_commands_start_early(self):
        for text, tool in (('Open Spotify.', 'open_app'), ('Please open Chrome.', 'open_app'), ('Open Google Chrome.', 'open_app'), ('Open Word.', 'open_app'), ('Can you open Notepad?', 'open_app'), ('Open Visual Studio Code.', 'open_app'),
                           ('Volume up.', 'volume'), ('Set the volume to 40%.', 'volume'), ('Mute.', 'volume'), ('Open my downloads folder.', 'open_folder'),
                           ('Take a screenshot.', 'screenshot'), ('Show the desktop.', 'show_desktop'), ('Open YouTube.', None)):
            with self.subTest(text=text):
                steps = live_tasks.complete_command(text, self.index); self.assertTrue(steps)
                if tool: self.assertEqual(steps[0]['tool'], tool)

    def test_half_sentences_and_anything_that_matters_wait_for_the_pause(self):
        for text in ('Open', 'Open Visual.', 'Open Visual Studio.', 'Open Google.', 'Open Spotty.', 'Play', 'Play Believer.', 'Next.', 'Back.', 'Close Chrome.', 'Lock the PC.',
                     'Shut down the PC.', 'Set a timer for 5 minutes.', 'Send an email to Riya.', 'Open Chrome and open Spotify.', 'What is on my screen?',
                     'How do I open Chrome?', 'What is the capital of Japan?', 'Turn off the Wi-Fi.', ''):
            with self.subTest(text=text): self.assertIsNone(live_tasks.complete_command(text, self.index))


class LevelCommands(unittest.TestCase):
    def test_up_or_down_to_a_number_sets_that_level(self):
        import pc_control
        for text, tool, level in (('Volume up to 80%.', 'volume', 80), ('Turn the volume down to 20.', 'volume', 20), ('Increase the brightness to 70 percent.', 'brightness', 70)):
            with self.subTest(text=text): self.assertEqual(pc_control.quick_command(text), [{'tool': tool, 'args': {'level': level}}])
        self.assertIsNone(pc_control.quick_command('Lower the volume to 300.') or None)


class EarlyStart(shared.ListeningWhileWorking.__mro__[1]):
    def setUp(self):
        super().setUp(); host = self.bridge._assistant_host(); host.index = assistant_actions.AppIndex([lambda: list(APPS)]); host.index.apps()

    def hear(self, text, more=False):
        """The user said `text` and has been quiet for a moment; the turn is still open. True when something started early."""
        self.wait(lambda: self.live.capture_requested, 4, 'the microphone did not open: ' + self.live.state)
        ack = json.loads(self.bridge.startLiveVoiceInput(self.live.session_id, self.live.generation)); self.turn = ack['turnId']
        self.bridge.confirmLiveVoiceCapture(self.live.session_id, self.turn); self.push(b'\x00\x20\x00\xe0' * 6000); self.push(b'\x00\x00' * 5600)
        spec = {'turn': self.turn, 'rate': 16000, 'bytes': len(self.backend.voice_audio)}
        if more: self.push(b'\x00\x20\x00\xe0' * 6000)
        return live_tasks.early_run(app.App, self.backend, spec, text)

    def push(self, pcm): self.bridge.pushLiveVoiceAudio(self.live.session_id, self.turn, base64.b64encode(pcm).decode(), 16000)

    def end(self, text):
        FakeWhisper.next_text = text; self.backend.voice_profiles[self.turn]['stages']['LIVE_VOICED_MS'] = 900
        self.bridge.stopLiveVoiceInput(self.live.session_id, self.turn)

    def test_the_action_starts_before_the_turn_ends_and_happens_once(self):
        self.assertTrue(self.hear('Open Spotify.')); self.wait(lambda: self.started)
        self.assertIn(self.live.state, ('listening', 'speech_detected')); self.assertEqual(self.said, [])
        self.end('Open Spotify.'); self.wait(lambda: self.said); self.idle(.4)
        self.assertEqual(self.started, ['spotify']); self.assertEqual(len(self.said), 1); self.assertEqual(len(self.agent.runs), 1)

    def test_more_speech_means_no_early_start(self):
        self.assertFalse(self.hear('Open Spotify.', more=True)); self.assertEqual(self.started, []); self.end("Open Notepad."); self.wait(lambda: self.said); self.assertEqual(self.started, ["notepad"])

    def test_a_longer_sentence_does_the_rest_and_not_the_first_part_again(self):
        self.assertTrue(self.hear('Open Spotify.')); self.wait(lambda: self.started); self.end('Open Spotify and open Notepad.')
        self.wait(lambda: len(self.started) >= 2); self.idle(.4); self.assertEqual(self.started, ['spotify', 'notepad'])

    def test_a_different_sentence_drops_what_has_not_happened_yet(self):
        self.hold('paint'); self.task('paint'); self.wait(lambda: self.started == ['paint'])  # something else is acting: the early run has to wait
        self.assertTrue(self.hear('Open Spotify.')); self.end('Open Notepad.'); self.idle(.3); self.gates['paint'].set()
        self.wait(lambda: 'notepad' in self.started); self.idle(.3); self.assertEqual(self.started, ['paint', 'notepad'])

    def test_a_sentence_that_goes_to_chat_leaves_no_late_done_behind(self):
        self.assertTrue(self.hear('Open Spotify.')); self.wait(lambda: self.started); self.end('What is the capital of Japan?')
        self.wait(lambda: self.chats); self.idle(.2); self.assertEqual(self.started, ['spotify']); self.assertIsNone(self.live.early)
        self.live.retry(); self.idle(.5); self.assertEqual(self.said, [])  # it cut off the next sentence

    def test_a_first_part_that_failed_is_still_told(self):
        self.fail_on.add('spotify'); self.assertTrue(self.hear('Open Spotify.')); self.wait(lambda: self.started); self.end('What is the capital of Japan?')
        self.wait(lambda: self.chats); self.live.retry(); self.wait(lambda: self.said); self.assertIn('not found', self.said[0])

    def test_the_model_finds_nothing_more_to_do(self):
        self.agent.plan_in_background = lambda text, callback, *a, **k: callback([{'tool': 'open_app', 'args': {'name': 'Spotify'}}], '', 'model')
        self.assertTrue(self.hear('Open Spotify.')); self.wait(lambda: self.started); self.end('Open Spotify for me if you would be so kind, my friend.')
        self.wait(lambda: self.said); self.idle(.4); self.assertEqual(self.started, ['spotify']); self.assertEqual(len(self.said), 1)

    def test_never_while_a_question_is_open_or_the_talk_key_is_down_or_muted(self):
        self.bridge.liveVoiceControl(self.live.session_id, 'hold'); self.assertFalse(self.hear('Open Spotify.')); self.end('Open Spotify.'); self.wait(lambda: self.said)
        self.bridge.liveVoiceControl(self.live.session_id, 'release'); self.said.clear(); self.started.clear()
        self.live.pending_intent = 'exit'; self.assertFalse(self.hear('Open Notepad.')); self.live.pending_intent = ''
        self.live.task_question = 'x'; self.assertFalse(live_tasks.early_run(app.App, self.backend, {'turn': self.turn, 'rate': 16000, 'bytes': len(self.backend.voice_audio)}, 'Open Notepad.'))
        self.live.task_question = ''; self.assertEqual(self.started, []); self.end('')

    def test_cancel_holds_the_task_at_once(self):
        run = self.start_task('spotify', 'notepad'); self.assertTrue(self.hear('Cancel.')); self.assertTrue(run['paused'])
        self.gates['spotify'].set(); self.gates['notepad'].set(); self.idle(.2); self.assertEqual(self.started, ['spotify'])
        self.end('Cancel.'); self.wait(lambda: run['status'] == 'cancelled'); self.idle(.2); self.assertEqual(self.started, ['spotify']); self.assertEqual(self.said, ['Cancelled.'])

    def test_a_sentence_that_only_began_like_cancel_lets_the_task_go_on(self):
        run = self.start_task('spotify', 'notepad'); self.assertTrue(self.hear('Cancel.')); self.gates['spotify'].set(); self.gates['notepad'].set()
        self.end('Cancel culture, what does it mean?'); self.wait(lambda: run['status'] == 'done'); self.assertEqual(self.started, ['spotify', 'notepad'])

    def test_200_repeated_sentences_never_act_twice(self):
        for i in range(200):
            self.started.clear(); self.said.clear(); self.talk_ms = 1
            early = self.hear('Open Spotify.'); self.assertTrue(early, i)
            again = live_tasks.early_run(app.App, self.backend, {'turn': self.turn, 'rate': 16000, 'bytes': len(self.backend.voice_audio)}, 'Open Spotify.')
            self.assertFalse(again); self.end('Open Spotify.'); self.wait(lambda: self.said); self.assertEqual(self.started, ['spotify'], i)


class SwitchedOff(shared.ListeningWhileWorking.__mro__[1]):
    config = {'studio_live': 'off'}

    def test_nothing_starts_early(self):
        self.assertFalse(app.App._studio_live(self.backend))
        self.say('Open Spotify.'); self.wait(lambda: self.said); self.assertEqual(self.started, ['spotify'])


if __name__ == '__main__': unittest.main()
