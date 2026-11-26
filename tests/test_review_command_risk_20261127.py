"""Review fixes BUG-001/BUG-002: agent shell commands are read with cmd.exe's own rules."""
import os
import tempfile
import unittest
from pathlib import Path

from agent_mcp import command_risk


class CmdParsingBypassTests(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.TemporaryDirectory()
        self.addCleanup(self.base.cleanup)
        self.root = os.path.join(self.base.name, 'proj')
        os.makedirs(os.path.join(self.root, 'src'))
        self.app = os.path.join(self.base.name, 'OfflineGPT', 'Application')
        self.data = os.path.join(self.base.name, 'OfflineGPT', 'UserData')
        os.makedirs(self.app)
        os.makedirs(self.data)

    def tier(self, command, protected=None):
        return command_risk(command, self.root, [self.app, self.data] if protected is None else protected)['tier']

    def test_single_quotes_do_not_hide_command_separators(self):
        for command in ("echo ' & calc.exe & '", "echo '|calc'", "dir ' > out.txt '"):
            self.assertNotEqual(self.tier(command), 'safe', command)

    def test_caret_escapes_are_not_safe(self):
        for command in ('echo ^" & calc.exe ^"', 'echo hi ^& calc', 'ech^o hi'):
            self.assertNotEqual(self.tier(command), 'safe', command)

    def test_inline_interpreter_flags(self):
        for command in ('python -c"import os"', 'python -Sc "print(1)"', 'python -Bc x', 'py -3 -c "1"', 'python -',
                        'python -m http.server', 'python -m shutil', 'python -mzipfile -e a.zip .', 'node -pe 1',
                        'node --eval=1', 'node --require ./x.js app.js', 'node https://example.com/x.js'):
            self.assertEqual(self.tier(command), 'risky', command)

    def test_test_and_build_modules_stay_safe(self):
        for command in ('python -m pytest -q', 'python -B -m unittest discover -s tests', 'python -m mypy src',
                        'python src/main.py', 'python -m ruff check .', 'python -m black --check .'):
            self.assertEqual(self.tier(command), 'safe', command)

    def test_sibling_folder_with_the_same_prefix_is_outside(self):
        sibling = self.root + '_secret'
        os.makedirs(sibling)
        self.assertEqual(self.tier('type "' + os.path.join(sibling, 'keys.txt') + '"'), 'risky')
        self.assertEqual(self.tier('type "' + os.path.join(self.root, 'src', 'a.py') + '"'), 'safe')

    def test_drive_relative_unc_and_slash_paths(self):
        for command in ('type C:secret.txt', 'type \\\\server\\share\\x.txt', 'type //server/share/x.txt', 'dir ~\\Desktop'):
            self.assertEqual(self.tier(command), 'risky', command)

    def test_every_file_handle_redirection_writes(self):
        for command in ('dir 0>out.txt', 'dir 3>out.txt', 'dir 9>> out.txt', 'dir 1>out.txt', 'dir >out.txt'):
            self.assertEqual(self.tier(command), 'risky', command)
        for command in ('python -m pytest 2>&1', 'dir > nul', 'dir 2>nul'):
            self.assertEqual(self.tier(command), 'safe', command)

    def test_obfuscated_system_commands_stay_blocked(self):
        for command in ('"shutdown" /s', 'C:\\Windows\\System32\\shutdown.exe /s /t 0', 'sh^utdown /s', 'icacls.exe x /grant y',
                        'sh""utdown /s', 'dir & "C:\\Windows\\System32\\diskpart.exe"', 'cmd /c "shut^down /s"', 'cipher /w:c'):
            self.assertEqual(self.tier(command), 'blocked', command)

    def test_protected_folders_cannot_be_reached_indirectly(self):
        rel = os.path.relpath(self.data, self.root)
        self.assertEqual(self.tier('type ' + rel + '\\offline_gpt_config.json'), 'blocked')
        self.assertEqual(self.tier('copy src\\a.py ' + rel.replace('\\', '/') + '/x.py'), 'blocked')
        os.environ['OFFLINE_REVIEW_TEST_DIR'] = self.data
        self.addCleanup(os.environ.pop, 'OFFLINE_REVIEW_TEST_DIR', None)
        self.assertEqual(self.tier('type %OFFLINE_REVIEW_TEST_DIR%\\x.json'), 'blocked')
        self.assertEqual(self.tier('type "' + self.app.replace('Application', 'Appl"ication') + '\\x"'), 'blocked')

    def test_flags_and_relative_names_are_not_paths(self):
        for command in ('dir /b /s', 'findstr /n TODO src\\a.py', 'go test ./...', 'git log --oneline -5 origin/main'):
            self.assertEqual(self.tier(command), 'safe', command)


if __name__ == '__main__':
    unittest.main()
