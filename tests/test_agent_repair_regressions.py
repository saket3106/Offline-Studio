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

    def test_a_read_after_an_edit_gives_the_hash_the_next_patch_needs(self):
        # Real app 13h: after one patch the model had no fresh hash and invented one.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp) / 'p'; root.mkdir(); (root / 'a.py').write_text('x = 1\ny = 1\n', encoding='utf-8')
            grants = GrantAuthority(b'k' * 32); tools = WorkspaceTools(WorkspaceAccess(root), grants)
            for old, new in (('x = 1', 'x = 2'), ('y = 1', 'y = 2')):
                sha = tools.call('read_local_file', {'path': 'a.py'})['sha256']
                args = {'path': 'a.py', 'old': old, 'new': new, 'expected_sha256': sha}
                tools.call('apply_code_patch', args, grants.issue('apply_code_patch', args))
            self.assertEqual((root / 'a.py').read_text(encoding='utf-8'), 'x = 2\ny = 2\n')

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


class StaleHash(unittest.TestCase):
    def test_refused_patch_reports_the_current_hash(self):
        # Real app 13i: a stale sha256 in risky-only mode ended the whole task instead of being retried.
        import hashlib
        from agent_runtime import current_source_identity
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp) / 'p'; root.mkdir(); (root / 'a.py').write_text('x = 2\n', encoding='utf-8')
            note = current_source_identity(WorkspaceAccess(root), {'path': 'p/a.py'})
            self.assertIn(hashlib.sha256('x = 2\n'.encode()).hexdigest(), note)
            self.assertEqual(current_source_identity(WorkspaceAccess(root), {'path': 'missing.py'}), '')
