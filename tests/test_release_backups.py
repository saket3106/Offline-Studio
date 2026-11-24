"""Exercise the artifact transaction and its rollback outside Application."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / 'tools' / 'release_inplace.py'
spec = importlib.util.spec_from_file_location('release_inplace', TOOL)
release = importlib.util.module_from_spec(spec); spec.loader.exec_module(release)


class UpdateBackupTests(unittest.TestCase):
    def test_wrong_hash_restores_the_previous_application(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            live, staged, retained = root / 'application', root / 'staged', root / 'retained'
            for path in (live / 'ui', staged / 'ui', retained):
                path.mkdir(parents=True)
            exe = 'Offline Studio.exe'
            (live / exe).write_bytes(b'working exe')
            (staged / exe).write_bytes(b'new exe')
            (live / 'ui/index.html').write_bytes(b'working ui')
            (staged / 'ui/index.html').write_bytes(b'new ui')
            user_data = root / 'user-data'
            user_data.write_bytes(b'newer conversation')
            with self.assertRaisesRegex(ValueError, 'do not match'):
                release.swap_artifacts(live, staged, retained, '0' * 64, release.artifact_hashes(staged / 'ui'))
            self.assertEqual((live / exe).read_bytes(), b'working exe')
            self.assertEqual((live / 'ui/index.html').read_bytes(), b'working ui')
            self.assertEqual(user_data.read_bytes(), b'newer conversation')

    def test_backups_live_outside_the_application_folder(self):
        self.assertNotEqual(release.UPDATE_BACKUPS.parent.parent, release.APP)
        self.assertFalse(release.UPDATE_BACKUPS.is_relative_to(release.APP))


if __name__ == '__main__':
    unittest.main()
