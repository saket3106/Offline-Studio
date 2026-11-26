"""Review fixes BUG-044 and BUG-047 (agent parts): follow-up prompt size, root-named subfolders,
DOCX search limits and byte-order marks."""
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from agent_desktop import agent_followup_prompt
from agent_mcp import WorkspaceTools, strip_root_cd
from agent_permissions import GrantAuthority
from agent_workspace import WorkspaceAccess


def agent_rows(request, reply):
    return [('user', request, '', json.dumps({'agent_resources': []})),
            ('assistant', reply, '', json.dumps({'agent_traces': []}))]


class FollowupTests(unittest.TestCase):
    def test_non_english_history_stays_under_the_agent_limit(self):
        rows = agent_rows('क' * 1000, 'ख' * 1500) + agent_rows('ग' * 1000, 'घ' * 1500)
        prompt = agent_followup_prompt('go ahead', rows)
        self.assertLessEqual(len(prompt.encode('utf-8')), 8000)
        self.assertTrue(prompt.startswith('go ahead'))

    def test_short_history_is_still_carried(self):
        prompt = agent_followup_prompt('go ahead', agent_rows('make a plan', 'Here is the plan'))
        self.assertIn('make a plan', prompt)


class RootCdTests(unittest.TestCase):
    def test_subfolder_named_like_the_root_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder, 'proj')
            (root / 'proj').mkdir(parents=True)
            self.assertEqual(strip_root_cd('cd proj && dir', root), 'cd proj && dir')

    def test_redundant_cd_into_the_root_is_still_dropped(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder, 'proj')
            root.mkdir()
            self.assertEqual(strip_root_cd('cd proj && dir', root), 'dir')


class DocumentTextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tools = WorkspaceTools(WorkspaceAccess(self.root), GrantAuthority(b'a' * 32))
        self.addCleanup(self.tools.access.close)

    def test_docx_text_is_found(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as z:
            z.writestr('word/document.xml', '<w:document><w:t>quarterly invoice summary</w:t></w:document>')
        (self.root / 'a.docx').write_bytes(data.getvalue())
        found = self.tools.document_text_matches('invoice summary', [{'path': 'a.docx', 'bytes': len(data.getvalue())}])
        self.assertEqual([f['path'] for f in found], ['a.docx'])

    def test_files_larger_than_the_read_limit_are_not_attempted(self):
        found = self.tools.document_text_matches('invoice', [{'path': 'big.docx', 'bytes': 3 * 1024 * 1024}])
        self.assertEqual(found, [])

    def test_byte_order_mark_is_not_part_of_the_text(self):
        (self.root / 'b.txt').write_bytes(b'\xef\xbb\xbfhello')
        self.assertEqual(self.tools.text('b.txt'), 'hello')


if __name__ == '__main__':
    unittest.main()
