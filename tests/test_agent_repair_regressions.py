"""Real-app regressions from the agentproj2 multi-file fix (2026-11-13)."""
import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_mcp import WorkspaceTools, strip_root_cd
from agent_permissions import GrantAuthority
from agent_workspace import WorkspaceAccess
from agent_runtime import request_tool_policy


class Grants(unittest.TestCase):
    def test_root_prefixed_patch_path_is_approved_and_applied(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp) / 'agentproj2'; (root / 'shop').mkdir(parents=True)
            (root / 'shop' / 'cart.py').write_text('x = 1\n', encoding='utf-8')
            grants = GrantAuthority(b'k' * 32); tools = WorkspaceTools(WorkspaceAccess(root), grants)
            prep = tools.call('prepare_code_patch', {'path': 'agentproj2/shop/cart.py', 'old': 'x = 1', 'new': 'x = 2'})
            args = {'path': 'agentproj2/shop/cart.py', 'old': 'x = 1', 'new': 'x = 2', 'expected_sha256': prep['sourceSha256']}
            tools.call('apply_code_patch', args, grants.issue('apply_code_patch', args))
            self.assertEqual((root / 'shop' / 'cart.py').read_text(encoding='utf-8'), 'x = 2\n')

    def test_long_sessions_are_not_locked_out_and_replay_is_still_refused(self):
        now = [1000.0]; g = GrantAuthority(b'k' * 32, clock=lambda: now[0])
        for i in range(200):
            ticket = g.issue('t', {'i': i}); g.consume(ticket, 't', {'i': i})
            with self.assertRaises(PermissionError): g.consume(ticket, 't', {'i': i})
            now[0] += 1
        with self.assertRaises(PermissionError): g.consume(g.issue('t', {'a': 1}), 't', {'a': 2})


class Commands(unittest.TestCase):
    def test_cd_into_the_workspace_itself_is_dropped(self):
        root = os.path.join(tempfile.gettempdir(), 'agentproj2')
        self.assertEqual(strip_root_cd('cd agentproj2 && python -m unittest -v', root), 'python -m unittest -v')
        self.assertEqual(strip_root_cd(f'cd /d "{root}" && npm test', root), 'npm test')
        self.assertEqual(strip_root_cd('cd . && dir', root), 'dir')
        for keep in ('cd sub && make', 'cd .. && dir', 'python -m pytest'):
            self.assertEqual(strip_root_cd(keep, root), keep)


if __name__ == '__main__':
    unittest.main()
