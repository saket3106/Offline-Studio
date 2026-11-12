"""Owner request 2026-11-13: the local agent should work like a desktop coding agent — run tests,
builds and read-only commands in the authorized folder on its own, and ask only before anything
risky (deleting, installing, network, leaving the folder). A few system commands are never run."""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from agent_mcp import TOOL_FIELDS, TOOL_OPTIONAL, MCPRegistry, command_risk, run_workspace_command


class CommandRiskTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = self.folder.name

    def tearDown(self):
        self.folder.cleanup()

    def tier(self, command, protected=()):
        return command_risk(command, self.root, protected)['tier']

    def test_reading_testing_and_building_run_without_asking(self):
        for command in ('python -m pytest -q', 'python -m unittest discover -s tests 2>&1 | findstr FAIL',
                        'git status', 'git diff --stat', 'git log --oneline -5', 'npm test', 'npm run build',
                        'dir /b', 'rg TODO', 'type README.md', 'python tools\\check.py', 'ruff check .',
                        'go test ./...', 'cargo test', 'node build.js', 'python -m pytest > nul'):
            self.assertEqual(self.tier(command), 'safe', command)

    def test_risky_commands_wait_for_approval(self):
        for command in ('del app.py', 'rmdir /s build', 'pip install requests', 'python -m pip install x',
                        'git push', 'git commit -m x', 'git reset --hard', 'git branch -D main', 'git clean -fd',
                        'python -c "print(1)"', 'node -e "1"', 'echo hi > out.txt', 'python -m pytest 2> log.txt',
                        'type C:\\Windows\\win.ini', 'curl https://example.com', 'python ..\\x.py', 'black .',
                        'npx create-app', 'npm install', 'go get example.com/x', 'copy a.txt %TEMP%\\a.txt',
                        'powershell Get-ChildItem', 'git status && del x', 'move a b'):
            self.assertEqual(self.tier(command), 'risky', command)

    def test_dangerous_commands_are_never_run(self):
        for command in ('format c:', 'diskpart', 'shutdown /s /t 0', 'bcdedit /set x', 'reg delete HKCU\\x /f',
                        'powershell -enc QQBCAEMARABFAEYARwBIAEkASgBLAEwA', 'powershell iex (x)', 'vssadmin delete shadows',
                        '', 'echo a\nformat c:'):
            self.assertEqual(self.tier(command), 'blocked', repr(command))

    def test_protected_application_folders_are_blocked(self):
        app_dir = os.path.join(self.root, '..', 'OfflineStudioApp')
        self.assertEqual(self.tier('type "' + os.path.abspath(app_dir) + '\\config.json"', (os.path.abspath(app_dir),)), 'blocked')

    def test_paths_inside_the_folder_stay_safe(self):
        inside = os.path.join(self.root, 'src', 'main.py')
        self.assertEqual(self.tier('python "' + inside + '"'), 'safe')

    def test_every_risky_answer_names_a_reason(self):
        risk = command_risk('git push --force', self.root)
        self.assertEqual(risk['tier'], 'risky')
        self.assertTrue(risk['reasons'])


class CommandRunnerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = self.folder.name
        Path(self.root, 'hello.py').write_text('import sys\nprint("hello from", sys.argv[1])\nsys.exit(3)\n', encoding='utf-8')

    def tearDown(self):
        self.folder.cleanup()

    def test_runs_in_the_folder_and_reports_exit_code(self):
        result = run_workspace_command(self.root, {'command': 'python hello.py agent'})
        self.assertEqual(result['exitCode'], 3)
        self.assertIn('hello from agent', result['stdout'])
        self.assertTrue(result['completed'])
        self.assertFalse(result['timedOut'])

    def test_blocked_commands_raise_without_running(self):
        with self.assertRaises(PermissionError):
            run_workspace_command(self.root, {'command': 'format c:'})

    def test_time_limit_ends_the_whole_process_tree(self):
        Path(self.root, 'slow.py').write_text('import subprocess,sys,time\n'
                                              'subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"])\n'
                                              'time.sleep(60)\n', encoding='utf-8')
        started = time.monotonic()
        result = run_workspace_command(self.root, {'command': 'python slow.py', 'timeout_seconds': '2'})
        self.assertLess(time.monotonic() - started, 15)
        self.assertTrue(result['timedOut'])
        self.assertIsNone(result['exitCode'])
        self.assertIn('error', result)

    def test_cancel_stops_the_command(self):
        Path(self.root, 'wait.py').write_text('import time\ntime.sleep(60)\n', encoding='utf-8')
        cancel = threading.Event()
        threading.Timer(1.0, cancel.set).start()
        started = time.monotonic()
        result = run_workspace_command(self.root, {'command': 'python wait.py'}, cancel_event=cancel)
        self.assertLess(time.monotonic() - started, 15)
        self.assertTrue(result['cancelled'])

    def test_large_output_keeps_the_start_and_the_end(self):
        Path(self.root, 'loud.py').write_text('for i in range(20000):print("line", i)\n', encoding='utf-8')
        result = run_workspace_command(self.root, {'command': 'python loud.py'})
        self.assertTrue(result['outputTruncated'])
        self.assertIn('line 0', result['stdout'])
        self.assertIn('line 19999', result['stdout'])
        self.assertLess(len(result['stdout']), 14000)


class CommandToolRegistrationTests(unittest.TestCase):
    def test_tool_is_registered_with_a_timeout_option(self):
        self.assertIn('command', TOOL_FIELDS['run_command'])
        self.assertIn('timeout_seconds', TOOL_OPTIONAL['run_command'])
        self.assertEqual(MCPRegistry.get_default().get_server_for_tool('run_command'), 'system_shell_mcp')


if __name__ == '__main__':
    unittest.main()
