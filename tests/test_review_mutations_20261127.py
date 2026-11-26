"""Review fixes BUG-003 and BUG-020b: recoverable workspace edits, renames and deletes."""
import os
import tempfile
import unittest
from pathlib import Path

from agent_mcp import WorkspaceTools, validate_arguments
from agent_permissions import GrantAuthority
from agent_runtime import bind_reviewed_identity
from agent_workspace import WorkspaceAccess


class MutationGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.docs = Path(self.tmp.name, 'Documents')
        self.protected = self.docs / 'OfflineGPT' / 'UserData'
        self.protected.mkdir(parents=True)
        (self.docs / 'notes.txt').write_text('hello\n', encoding='utf-8')
        (self.docs / 'report.pdf').write_bytes(b'%PDF-1.4 binary \xff\xfe')
        (self.docs / 'bad.txt').write_bytes(b'\xff\xfe\x00binary')
        self.access = WorkspaceAccess(self.docs, protected=[self.protected])
        self.addCleanup(self.access.close)

    def test_rename_into_a_protected_folder_is_refused(self):
        with self.assertRaises(PermissionError):
            self.access.prepare_mutation('rename', 'notes.txt', new_path='OfflineGPT/UserData/notes.txt')
        ticket = {'action': 'rename', 'path': 'notes.txt', 'new_path': 'OfflineGPT/UserData/notes.txt',
                  'expected_sha256': '', 'ticket_id': 'a' * 32}
        with self.assertRaises(PermissionError):
            self.access.rename_file('notes.txt', 'OfflineGPT/UserData/notes.txt', approval_ticket=ticket)
        self.assertTrue((self.docs / 'notes.txt').is_file())
        self.assertFalse((self.protected / 'notes.txt').exists())

    def test_rename_ticket_must_match_destination(self):
        ticket = self.access.prepare_mutation('rename', 'notes.txt', new_path='a.txt')
        with self.assertRaises(PermissionError):
            self.access.rename_file('notes.txt', 'b.txt', approval_ticket=ticket)

    def test_binary_and_non_text_files_cannot_be_edited(self):
        with self.assertRaises(ValueError):
            self.access.prepare_mutation('edit', 'report.pdf', new_content='x')
        with self.assertRaises(ValueError):
            self.access.prepare_mutation('edit', 'bad.txt', new_content='x')
        self.assertEqual((self.docs / 'report.pdf').read_bytes(), b'%PDF-1.4 binary \xff\xfe')

    def test_text_edit_still_works_and_rolls_back(self):
        ticket = self.access.prepare_mutation('edit', 'notes.txt', new_content='changed\n')
        receipt = self.access.edit_file('notes.txt', 'changed\n', approval_ticket=ticket)
        self.assertEqual((self.docs / 'notes.txt').read_text(encoding='utf-8'), 'changed\n')
        self.access.rollback_mutation(receipt['transaction_id'])
        self.assertEqual((self.docs / 'notes.txt').read_text(encoding='utf-8'), 'hello\n')

    @unittest.skipUnless(os.name == 'nt', 'junctions are Windows-only')
    def test_folder_swapped_for_a_junction_is_refused(self):
        import subprocess
        (self.docs / 'sub').mkdir()
        (self.docs / 'sub' / 'a.txt').write_text('a', encoding='utf-8')
        ticket = self.access.prepare_mutation('delete', 'sub/a.txt')
        outside = Path(self.tmp.name, 'outside')
        outside.mkdir()
        (outside / 'a.txt').write_text('a', encoding='utf-8')
        os.rename(self.docs / 'sub', self.docs / 'sub-old')
        made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.docs / 'sub'), str(outside)], capture_output=True)
        if made.returncode:
            self.skipTest('could not create a junction')
        try:
            with self.assertRaises((PermissionError, OSError)):
                self.access.delete_file('sub/a.txt', approval_ticket=ticket)
            self.assertTrue((outside / 'a.txt').is_file())
        finally:
            os.rmdir(self.docs / 'sub')


class ReviewedIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'a.txt').write_text('one\n', encoding='utf-8')
        self.access = WorkspaceAccess(self.root)
        self.addCleanup(self.access.close)
        self.tools = WorkspaceTools(self.access, GrantAuthority(b'\x00' * 32))

    def test_change_after_review_is_refused(self):
        args = {'path': 'a.txt', 'content': 'two\n'}
        preview = self.tools.preview('edit_local_file', args)
        bound = bind_reviewed_identity('edit_local_file', args, preview)
        self.assertEqual(validate_arguments('edit_local_file', bound), bound)
        (self.root / 'a.txt').write_text('edited elsewhere\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.tools.call('edit_local_file', bound, self.tools.grants.issue('edit_local_file', bound))
        self.assertEqual((self.root / 'a.txt').read_text(encoding='utf-8'), 'edited elsewhere\n')

    def test_unchanged_file_applies(self):
        args = {'path': 'a.txt', 'content': 'two\n'}
        bound = bind_reviewed_identity('edit_local_file', args, self.tools.preview('edit_local_file', args))
        self.tools.call('edit_local_file', bound, self.tools.grants.issue('edit_local_file', bound))
        self.assertEqual((self.root / 'a.txt').read_text(encoding='utf-8'), 'two\n')


if __name__ == '__main__':
    unittest.main()
