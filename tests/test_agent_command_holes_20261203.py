"""Master audit 2026-12-03: commands that cmd.exe reads differently from the risk check."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_mcp import command_risk  # noqa: E402


class CommandHoles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'project'; (self.root / 'node_modules' / '.bin').mkdir(parents=True)
        self.app = Path(self.tmp.name) / 'app'; self.app.mkdir()

    def tier(self, command, root=None, protected=None):
        return command_risk(command, str(root or self.root), protected=[str(self.app)] if protected is None else protected)['tier']

    def test_delimiters_do_not_hide_the_real_command(self):
        for command in (r'del/q/s;C:\Users\x\Desktop\*;.\type', r'del/q;.\type', 'del,a.txt', 'rd/s/q;src;.\\dir', 'erase=a.txt', r'copy/y,a.py,b.py', 'start;calc',
                        r'dir && del/q;.\type', r'type;..\..\secret.txt', r'type a.txt;..\..\secret.txt', r'type a.txt,C:\Windows\win.ini', 'call/x;more'):
            self.assertNotEqual(self.tier(command), 'safe', command)
        self.assertEqual(self.tier(r'format/q;.\type'), 'blocked')

    def test_read_only_programs_with_writing_options_ask(self):
        for command in ('cmake -E rm -rf src', 'cmake -E env cmd /c calc', 'git grep -Ocalc foo', 'git grep --open-files-in-pager=calc foo', 'git diff --output=src.py', 'git diff --ext-diff',
                        'rg --pre evil.bat x', 'rg --pre=evil.bat x', 'sort a.txt /o b.py', 'sort -o b.py a.txt', 'find . -name x -delete', 'find . -exec calc ;'):
            self.assertNotEqual(self.tier(command), 'safe', command)

    def test_a_folder_holding_the_app_never_runs_commands(self):
        parent = Path(self.tmp.name)
        for command in (r'cd app && type settings.json', 'findstr /s /i password *.json', 'rd /s /q app', 'cd app && rd /s /q data', 'dir'):
            self.assertEqual(self.tier(command, root=parent), 'blocked', command)
        self.assertEqual(self.tier('dir', root=self.app / 'x', protected=[]), 'safe')

    def test_everyday_commands_still_run_without_asking(self):
        for command in ('dir /s /b', 'git diff --stat', 'git log --oneline -5', 'git grep -n foo', 'rg -n "a;b" src', 'sort a.txt', 'cmake --build build', 'python -m pytest -q', './gradlew test',
                        'node_modules/.bin/eslint src', 'findstr /s /i todo *.py', 'type src\\a.py', 'python run.py --name=x', 'cmake -DCMAKE_BUILD_TYPE=Release ..\\project'):
            self.assertEqual(self.tier(command), 'safe', command)


if __name__ == '__main__':
    unittest.main()
