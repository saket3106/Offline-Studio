"""The in-place packaging check approves the reviewed runtime package (contracts/) the same way as root modules,
and nothing else under a folder."""
import unittest
from pathlib import Path

from in_place_packaging import runtime_modules


class RuntimePackages(unittest.TestCase):
    def test_contracts_package_modules_are_approved_with_dotted_names(self):
        entries = ['app.py', 'image_pipeline.py', 'in_place_packaging.py', 'contracts/__init__.py', 'contracts/bridge.py',
                   'contracts/validate.py', 'tools/qa/integrity.py', 'tests/test_x.py', 'frontend-source/src/a.js']
        mods = runtime_modules(Path('Source'), entries)
        self.assertEqual(set(mods), {'image_pipeline', 'contracts', 'contracts.bridge', 'contracts.validate'})
        self.assertEqual(mods['contracts'], Path('Source') / 'contracts/__init__.py')

    def test_a_package_without_init_or_not_reviewed_is_not_approved(self):
        self.assertEqual(set(runtime_modules(Path('Source'), ['contracts/bridge.py', 'tools/x.py'])), set())

    def test_every_contracts_module_in_the_manifest_is_approved(self):
        # Names only (the digests are resealed by the release prepare step).
        names = [line.split(None, 1)[1].strip().lstrip('*') for line in Path('SOURCE_MANIFEST.sha256').read_text(encoding='utf-8').splitlines() if line.strip()]
        mods = runtime_modules(Path('.'), names)
        for name in ('contracts', 'contracts.bridge', 'contracts.validate', 'contracts.jobs'):
            self.assertIn(name, mods)


if __name__ == '__main__':
    unittest.main()
