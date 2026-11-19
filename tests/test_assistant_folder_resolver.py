import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pc_control as pc


class TestFolderResolver(unittest.TestCase):
    """Unit tests for folder opening and recent download discovery."""

    def test_open_folder_known_and_aliases(self):
        opened = []
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            known = {
                "downloads": root / "Downloads",
                "documents": root / "Documents",
                "desktop": root / "Desktop",
                "pictures": root / "Pictures",
                "music": root / "Music",
                "videos": root / "Videos",
                "home": root,
            }
            for p in known.values():
                p.mkdir(parents=True, exist_ok=True)

            c = pc.PCControl(starter=opened.append, known_folders=lambda: known)

            # Test canonical names
            res = c.open_folder("downloads")
            self.assertTrue(res["ok"])
            self.assertEqual(opened[-1], str(known["downloads"]))

            res = c.open_folder("documents")
            self.assertTrue(res["ok"])
            self.assertEqual(opened[-1], str(known["documents"]))

            # Test aliases
            res = c.open_folder("photos")
            self.assertTrue(res["ok"])
            self.assertEqual(opened[-1], str(known["pictures"]))

            res = c.open_folder("movies")
            self.assertTrue(res["ok"])
            self.assertEqual(opened[-1], str(known["videos"]))

            res = c.open_folder("download")
            self.assertTrue(res["ok"])
            self.assertEqual(opened[-1], str(known["downloads"]))

    def test_open_folder_unknown_raises(self):
        c = pc.PCControl()
        with self.assertRaises(ValueError):
            c.open_folder("some_nonexistent_custom_folder")

    def test_open_recent_downloads_empty(self):
        opened = []
        with tempfile.TemporaryDirectory() as tmpdir:
            dl_dir = Path(tmpdir) / "Downloads"
            dl_dir.mkdir()
            c = pc.PCControl(starter=opened.append, known_folders=lambda: {"downloads": dl_dir})
            res = c.open_recent_downloads()
            self.assertTrue(res["ok"])
            self.assertIsNone(res["path"])
            self.assertEqual(opened, [])
            self.assertIn("No files found", res["message"])

    def test_open_recent_downloads_reveals_pdf_by_default(self):
        opened = []
        runner_calls = []
        with tempfile.TemporaryDirectory() as tmpdir:
            dl_dir = Path(tmpdir) / "Downloads"
            dl_dir.mkdir()

            f1 = dl_dir / "older_document.txt"
            f1.write_text("older")
            os.utime(f1, (time.time() - 3600, time.time() - 3600))

            f2 = dl_dir / "invoice.pdf"
            f2.write_text("newest pdf")
            os.utime(f2, (time.time(), time.time()))

            # Dot file and subdirectory should be ignored
            f_dot = dl_dir / ".unfinished_download"
            f_dot.write_text("dot")
            os.utime(f_dot, (time.time() + 100, time.time() + 100))
            (dl_dir / "SomeFolder").mkdir()

            c = pc.PCControl(
                starter=opened.append,
                runner=runner_calls.append,
                known_folders=lambda: {"downloads": dl_dir}
            )
            res = c.open_recent_downloads()

            self.assertTrue(res["ok"])
            self.assertEqual(res["path"], str(f2))
            self.assertEqual(res["message"], "Here's your latest download: invoice.pdf")
            self.assertEqual(opened, [], "Default behavior must NOT open file directly")
            self.assertEqual(runner_calls, [["explorer.exe", f"/select,{str(f2)}"]])

    def test_open_recent_downloads_exe_requires_confirmation(self):
        opened = []
        runner_calls = []
        with tempfile.TemporaryDirectory() as tmpdir:
            dl_dir = Path(tmpdir) / "Downloads"
            dl_dir.mkdir()

            installer = dl_dir / "setup.exe"
            installer.write_bytes(b"dummy exe")

            c = pc.PCControl(
                starter=opened.append,
                runner=runner_calls.append,
                known_folders=lambda: {"downloads": dl_dir}
            )

            # 1. Default: reveals in Explorer, never executes
            res = c.open_recent_downloads()
            self.assertTrue(res["ok"])
            self.assertEqual(opened, [], "setup.exe must not be executed by default")
            self.assertEqual(runner_calls, [["explorer.exe", f"/select,{str(installer)}"]])
            self.assertEqual(res["message"], "Here's your latest download: setup.exe")

            # 2. open_file=True without confirmation raises RuntimeError
            with self.assertRaises(RuntimeError) as cm:
                c.open_recent_downloads(open_file=True, confirm_dangerous=False)
            self.assertIn("cannot be opened without confirmation", str(cm.exception))
            self.assertEqual(opened, [])

            # 3. open_file=True with confirmation allows launch
            res_confirmed = c.open_recent_downloads(open_file=True, confirm_dangerous=True)
            self.assertTrue(res_confirmed["ok"])
            self.assertEqual(opened, [str(installer)])
            self.assertIn("Opened setup.exe", res_confirmed["message"])

    def test_open_recent_downloads_direct_open_safe_file(self):
        opened = []
        with tempfile.TemporaryDirectory() as tmpdir:
            dl_dir = Path(tmpdir) / "Downloads"
            dl_dir.mkdir()
            doc = dl_dir / "report.pdf"
            doc.write_text("safe pdf")

            c = pc.PCControl(starter=opened.append, known_folders=lambda: {"downloads": dl_dir})
            res = c.open_recent_downloads(open_file=True)
            self.assertTrue(res["ok"])
            self.assertEqual(opened, [str(doc)])
            self.assertEqual(res["message"], "Opened report.pdf.")

    def test_quick_command_recent_downloads_phrasings(self):
        phrasings = [
            "open recent downloads",
            "recent downloads",
            "latest downloads",
            "show recent downloads",
            "my recent downloads",
            "recent files",
            "aakhri download",
        ]
        for phrase in phrasings:
            steps = pc.quick_command(phrase)
            self.assertIsNotNone(steps, f"Failed for: {phrase}")
            self.assertEqual(steps[0]["tool"], "open_recent_downloads", f"Tool mismatch for: {phrase}")


if __name__ == "__main__":
    unittest.main()
