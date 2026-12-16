"""Studio Live in Live Voice: the microphone is open while a PC task runs; stopping speech and cancelling the task are two
different things (owner 2026-12-16: "stopping speech and cancelling the task must be independent"). Real window code, a
stand-in for hearing and speaking, and no real action on the PC."""
import base64, json, os, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import Mock, patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget
import app, tool_registry
from test_live_voice_bridge import FakeSpeech, FakeWhisper


class VoiceCase(unittest.TestCase):
    config = {'studio_live': 'on'}

    @classmethod
    def setUpClass(cls): cls.qt = QApplication.instance() or QApplication([])

    def wait(self, predicate, seconds=4, why=''):
        end = time.monotonic() + seconds
        while not predicate() and time.monotonic() < end: self.qt.processEvents(); time.sleep(.004)
        self.assertTrue(predicate(), why or 'did not happen in time')

    def idle(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end: self.qt.processEvents(); time.sleep(.004)

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(folder.cleanup)
        self.gates = {}; self.started = []; self.fail_on = set()
        real_config = app.load_config
        def execute(_adapter, spec, arguments, _context):
            name = next(iter(arguments.values()), spec.name); self.started.append(str(name).casefold())
            gate = self.gates.get(str(name).casefold())
            if gate: gate.wait(10)
            ok = str(name).casefold() not in self.fail_on
            return {'ok': ok, 'message': f'{name} is open.' if ok else f'{name} was not found.'}
        for p in (patch.object(app, 'DB_PATH', Path(folder.name) / 'test.sqlite3'), patch.object(app, 'DATA_DIR', Path(folder.name)),
                  patch.object(app, 'WhisperTranscriptionWorker', FakeWhisper), patch.object(app.App, '_media_watcher', lambda _s, start=True: None),
                  patch.object(app, 'load_config', lambda: {**real_config(), **self.config}),
                  patch.object(tool_registry.AssistantActionAdapter, 'execute', execute)):
            p.start(); self.addCleanup(p.stop)
        self.backend = app.App(); self.window = QWidget(); self.bridge = app.DesktopBridge(self.backend, self.window)
        self.backend.frontend_bridge = self.bridge; self.backend.prewarm_whisper = Mock(); self.backend.preload_voice_chat = Mock()
        self.speech = FakeSpeech(self.window); self.bridge.speech = self.speech; self.speech.changed.connect(self.bridge._speech_changed)
        self.said = []; self.talk_ms = 60; self.chats = []
        def speak(message_id, text):
            self.said.append(text); self.speech.message_id = message_id; self.speech.state = 'speaking'; self.speech.emit()
            QTimer.singleShot(self.talk_ms, self.speech.stop)
            return json.dumps({'ok': True})
        self.bridge.speakResponse = speak; self.backend.send = lambda text_override: self.chats.append(text_override)
        self.agent = self.bridge._assistant_agent()
        self.assertTrue(json.loads(self.bridge.setLiveVoiceMode(True))['ok']); self.live = self.backend.live_voice_session
        self.addCleanup(self.finish)

    def finish(self):
        for gate in self.gates.values(): gate.set()
        self.bridge.setLiveVoiceMode(False); self.wait(lambda: self.backend.voice_worker is None); self.idle(.1)
        self.backend.frontend_bridge = None; self.backend.close(); self.backend.store.con.close(); self.window.close(); self.qt.processEvents()

    def hold(self, *names):
        for name in names: self.gates[name] = threading.Event()

    def say(self, text):
        self.wait(lambda: self.live.capture_requested, 4, 'the microphone did not open: ' + self.live.state)
        ack = json.loads(self.bridge.startLiveVoiceInput(self.live.session_id, self.live.generation)); self.assertTrue(ack['ok'], ack)
        self.bridge.confirmLiveVoiceCapture(self.live.session_id, ack['turnId'])
        FakeWhisper.next_text = text
        self.bridge.pushLiveVoiceAudio(self.live.session_id, ack['turnId'], base64.b64encode(b'\x10\x00' * 6000).decode(), 16000)
        self.backend.voice_profiles[ack['turnId']]['stages']['LIVE_VOICED_MS'] = 900
        self.bridge.stopLiveVoiceInput(self.live.session_id, ack['turnId']); return ack['turnId']

    def task(self, *names):
        run = self.agent.start('open ' + ' and '.join(names), 'voice', planned=([{'tool': 'open_app', 'args': {'name': n}} for n in names], '', 'rules'), voice_session=self.live.session_id)
        return run

    def start_task(self, *names):
        """A spoken request whose first step is still working; the microphone is open again."""
        self.hold(*names)
        with patch('pc_control.quick_command', return_value=[{'tool': 'open_app', 'args': {'name': n}} for n in names]):
            self.say('open ' + ' and '.join(names)); self.wait(lambda: self.started)
        run = list(self.agent.runs.values())[-1]
        self.wait(lambda: self.live.capture_requested, 3, 'deaf while the task runs')
        self.assertEqual(run['status'], 'running'); return run


class ListeningWhileWorking(VoiceCase):
    def test_the_microphone_reopens_and_the_result_is_spoken_later(self):
        run = self.start_task('spotify'); self.assertEqual(self.said, [])
        self.gates['spotify'].set(); self.wait(lambda: self.said); self.assertIn('spotify is open', self.said[0].casefold())
        self.idle(.4); self.assertEqual(len(self.said), 1); self.assertTrue(run['spoken'])
        self.wait(lambda: self.live.capture_requested)

    def test_a_quick_command_still_answers_in_its_own_turn(self):
        self.say('Open Spotify.'); self.wait(lambda: self.said); self.assertEqual(self.started, ['spotify']); self.idle(.3)
        self.assertEqual(len(self.said), 1)

    def test_cancel_by_voice_stops_the_task_and_the_talk_about_it(self):
        run = self.start_task('spotify', 'chrome'); self.say('Cancel that.'); self.wait(lambda: run['status'] == 'cancelled')
        self.gates['spotify'].set(); self.gates['chrome'].set(); self.idle(.6)
        self.assertEqual(self.started, ['spotify']); self.assertEqual(self.said, ['Cancelled.']); self.assertTrue(self.live.active)

    def test_stop_talking_never_stops_the_task(self):
        run = self.start_task('spotify', 'chrome'); self.say('Stop talking.'); self.idle(.3); self.assertEqual(run['status'], 'running')
        self.gates['spotify'].set(); self.gates['chrome'].set(); self.wait(lambda: run['status'] == 'done'); self.idle(.3)
        self.assertEqual(self.started, ['spotify', 'chrome']); self.assertEqual(self.said, [])

    def test_a_failure_is_said_even_after_stop_talking(self):
        self.fail_on.add('spotify'); run = self.start_task('spotify'); self.say('Be quiet.'); self.idle(.2)
        self.gates['spotify'].set(); self.wait(lambda: run['status'] == 'error'); self.wait(lambda: self.said); self.assertIn('not found', self.said[0])

    def test_pause_and_continue_by_voice(self):
        run = self.start_task('spotify', 'chrome'); self.say('Pause.'); self.wait(lambda: self.said); self.gates['spotify'].set(); self.gates['chrome'].set(); self.idle(.3)
        self.assertEqual(self.started, ['spotify']); self.assertTrue(run['paused'])
        self.say('Continue.'); self.wait(lambda: run['status'] == 'done'); self.assertEqual(self.started, ['spotify', 'chrome'])
        self.wait(lambda: len(self.said) >= 3); self.assertEqual(self.said[:2], ['Paused. Say continue, or cancel.', 'Okay, carrying on.'])

    def test_plain_stop_pauses_and_asks(self):
        for answer, status in (('Yes.', 'cancelled'), ('No, keep going.', 'done')):
            with self.subTest(answer=answer):
                self.started.clear(); self.said.clear(); run = self.start_task('spotify', 'chrome'); self.say('Stop.')
                self.wait(lambda: self.said); self.assertEqual(self.said, ['Paused. Should I cancel it?'])
                self.gates['spotify'].set(); self.gates['chrome'].set(); self.say(answer); self.wait(lambda: run['status'] == status); self.idle(.3)
                self.assertEqual(self.started, ['spotify'] if status == 'cancelled' else ['spotify', 'chrome'])

    def test_another_question_goes_to_chat_while_the_task_works(self):
        run = self.start_task('spotify'); self.say('What is the capital of Japan?'); self.wait(lambda: self.chats)
        self.assertEqual(self.chats, ['What is the capital of Japan?']); self.assertEqual(run['status'], 'running')

    def test_the_question_of_a_later_step_is_asked_and_answered(self):
        self.hold('spotify')
        with patch('pc_control.quick_command', return_value=[{'tool': 'open_app', 'args': {'name': 'spotify'}}, {'tool': 'close_app', 'args': {'name': 'notepad'}}]):
            self.say('open spotify then close notepad'); self.wait(lambda: self.started)
        self.wait(lambda: self.live.capture_requested); self.gates['spotify'].set()
        self.wait(lambda: self.said); self.assertEqual(self.said, ['Should I close notepad? Say yes or no.'])
        self.say('Yes.'); self.wait(lambda: 'notepad' in self.started); self.wait(lambda: len(self.said) == 2)
        self.idle(.3); self.assertEqual(len(self.said), 2, self.said)

    def test_the_buttons(self):
        run = self.start_task('spotify', 'chrome'); control = lambda a: json.loads(self.bridge.liveTaskControl(a))
        self.assertTrue(control('pause')['ok']); self.assertTrue(run['paused']); self.assertTrue(control('resume')['ok']); self.assertFalse(run['paused'])
        self.assertTrue(control('cancel')['ok']); self.assertEqual(run['status'], 'cancelled'); self.assertFalse(control('cancel')['ok']); self.assertFalse(control('explode')['ok'])
        self.gates['spotify'].set(); self.idle(.3); self.assertEqual(self.said, []); self.assertTrue(self.live.active)

    def test_cancel_button_silences_the_question_about_that_task(self):
        self.talk_ms = 3000
        self.say('Close Notepad.'); self.wait(lambda: self.said and self.live.state == 'speaking')
        self.assertTrue(json.loads(self.bridge.liveTaskControl('cancel'))['ok']); self.wait(lambda: self.speech.state == 'ready', 1, 'still talking about a cancelled task')

    def test_ending_the_call_lets_the_task_finish_but_drops_its_questions(self):
        run = self.start_task('spotify'); waiting = self.agent.start('close notepad', 'voice', planned=([{'tool': 'close_app', 'args': {'name': 'notepad'}}], '', 'rules'), voice_session=self.live.session_id)
        self.wait(lambda: waiting['status'] == 'awaiting'); self.bridge.setLiveVoiceMode(False); self.assertEqual(waiting['status'], 'cancelled')
        self.assertEqual(run['status'], 'running'); self.gates['spotify'].set(); self.wait(lambda: run['status'] == 'done'); self.idle(.2); self.assertEqual(self.said, [])

    def test_a_result_waits_until_the_user_has_finished_talking(self):
        self.start_task('spotify'); ack = json.loads(self.bridge.startLiveVoiceInput(self.live.session_id, self.live.generation)); self.assertTrue(ack['ok'])
        self.bridge.confirmLiveVoiceCapture(self.live.session_id, ack['turnId']); self.bridge.markLiveVoiceSpeech(self.live.session_id, ack['turnId'])
        self.gates['spotify'].set(); self.idle(.5); self.assertEqual(self.said, [])
        FakeWhisper.next_text = 'What is the capital of Japan?'
        self.bridge.pushLiveVoiceAudio(self.live.session_id, ack['turnId'], base64.b64encode(b'\x10\x00' * 6000).decode(), 16000); self.backend.voice_profiles[ack['turnId']]['stages']['LIVE_VOICED_MS'] = 900
        self.bridge.stopLiveVoiceInput(self.live.session_id, ack['turnId']); self.wait(lambda: self.chats)


class SwitchedOff(VoiceCase):
    config = {'studio_live': 'off'}

    def test_the_turn_is_held_as_before(self):
        self.hold('spotify')
        with patch('pc_control.quick_command', return_value=[{'tool': 'open_app', 'args': {'name': 'spotify'}}]):
            self.say('open spotify'); self.wait(lambda: self.started)
        self.idle(1.0); self.assertEqual(self.live.state, 'transcribing'); self.gates['spotify'].set(); self.wait(lambda: self.said)


del VoiceCase
if __name__ == '__main__': unittest.main()
