"""The speech worker starts off the UI thread (2026-12-02, diagnostics run 7adfb873: QProcess.start held the window
3.2 s on startWakeVoice). A real child process echoes lines back; a slow process creation is simulated with a
patched Popen. Nothing is spoken and no audio device is touched."""
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QCoreApplication, QEventLoop, QProcess, QTimer

import voice_runtime

ECHO = 'import sys\nfor line in sys.stdin:\n    print(line.strip().upper(), flush=True)\nsys.stderr.write("bye")\n'


def wait_until(predicate, seconds=10):
    loop, deadline = QEventLoop(), time.monotonic() + seconds
    while not predicate() and time.monotonic() < deadline:
        QTimer.singleShot(20, loop.quit)
        loop.exec()
    return predicate()


class BackgroundProcessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def make(self, script=ECHO):
        process = voice_runtime.background_process_class()()
        process.setProgram(sys.executable)
        process.setArguments(['-c', script])
        self.addCleanup(process.kill)
        return process

    def test_start_returns_at_once_even_when_windows_is_slow_to_create_the_process(self):
        real = subprocess.Popen

        def slow(*args, **kwargs):
            time.sleep(1.0)
            return real(*args, **kwargs)

        process, lines, finished = self.make(), [], []
        process.readyReadStandardOutput.connect(lambda: lines.append(process.readAllStandardOutput()))
        process.finished.connect(lambda code, *_: finished.append(code))
        with mock.patch.object(subprocess, 'Popen', side_effect=slow):
            began = time.monotonic()
            process.start()
            self.assertEqual(process.write(b'hello\n'), 6)  # queued until the process exists
            self.assertLess(time.monotonic() - began, 0.2)
            self.assertEqual(process.state(), QProcess.ProcessState.Starting)
            self.assertTrue(wait_until(lambda: b'HELLO' in b''.join(lines)))
        self.assertEqual(process.state(), QProcess.ProcessState.Running)
        process.write(b'again\n')
        self.assertTrue(wait_until(lambda: b'AGAIN' in b''.join(lines)))
        process.kill()
        self.assertTrue(wait_until(lambda: finished))
        self.assertEqual(process.state(), QProcess.ProcessState.NotRunning)
        self.assertEqual(process.write(b'late\n'), -1)

    def test_output_printed_just_before_exit_arrives_before_finished(self):
        process, seen = self.make('import sys\nprint("last words", flush=True)\nsys.stderr.write("trace")\n'), []
        process.readyReadStandardOutput.connect(lambda: seen.append(('out', process.readAllStandardOutput())))
        process.finished.connect(lambda code, *_: seen.append(('finished', code)))
        process.start()
        self.assertTrue(wait_until(lambda: any(kind == 'finished' for kind, _ in seen)))
        kinds = [kind for kind, _ in seen]
        self.assertLess(kinds.index('out'), kinds.index('finished'))
        self.assertIn(b'last words', b''.join(v for k, v in seen if k == 'out'))
        self.assertEqual(process.readAllStandardError(), b'trace')

    def test_a_program_that_cannot_start_reports_an_error(self):
        process, errors = self.make(), []
        process.setProgram(str(Path(__file__).with_name('no-such-worker.exe')))
        process.errorOccurred.connect(errors.append)
        process.start()
        self.assertTrue(wait_until(lambda: errors))
        self.assertEqual(process.state(), QProcess.ProcessState.NotRunning)
        self.assertTrue(process.errorString())

    def test_kill_before_the_process_exists_still_ends_it(self):
        process, finished = self.make(), []
        process.finished.connect(lambda code, *_: finished.append(code))
        process.start()
        process.kill()
        self.assertTrue(wait_until(lambda: finished))

    def test_speech_controller_uses_it(self):
        source = (Path(__file__).resolve().parents[1] / 'voice_runtime.py').read_text(encoding='utf-8')
        self.assertIn('self.process = background_process_class()(self)', source)
        self.assertNotIn('self.process = QProcess(self)', source)


if __name__ == '__main__':
    unittest.main()
