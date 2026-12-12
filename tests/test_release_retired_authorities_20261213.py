"""Release prepare after the 2026-12-12 folder cleanup deleted 60 of 64 historical review receipts.
Owner decision 2026-12-13: the prior release's proof stands in for the deleted receipts, which are kept
as retiredAuthorities with their hashes; receipts still on disk stay live and the prior proof must too."""
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC / 'tools'))
import release_inplace as r  # noqa: E402


class RetiredAuthorities(unittest.TestCase):
    def test_missing_receipts_retire_with_their_hashes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); prior = d / 'NATIVE_PIN_REVIEW.json'; prior.write_text('{}'); env = d / 'BUILD_ENVIRONMENT.json'; env.write_text('{}')
            proof = {'authorityReceipts': [{'path': str(d / 'gone' / 'A.json'), 'sha256': 'aa'}, {'path': str(prior), 'sha256': 'pp'}, {'path': str(env), 'sha256': 'ee'}]}
            gone = r.retire_missing_authorities(proof, prior, 'InPlace-test')
            self.assertEqual([a['sha256'] for a in gone], ['aa'])
            self.assertEqual([a['sha256'] for a in proof['authorityReceipts']], ['pp', 'ee'])
            self.assertEqual(proof['retiredAuthorities'], [{'path': str(d / 'gone' / 'A.json'), 'sha256': 'aa', 'retiredAt': 'InPlace-test', 'boundBy': str(prior)}])

    def test_nothing_missing_changes_nothing_and_history_accumulates(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); prior = d / 'P.json'; prior.write_text('{}')
            proof = {'authorityReceipts': [{'path': str(prior), 'sha256': 'pp'}], 'retiredAuthorities': [{'path': 'old', 'sha256': 'oo'}]}
            self.assertEqual(r.retire_missing_authorities(proof, prior, 'n'), [])
            self.assertEqual(len(proof['authorityReceipts']), 1); self.assertEqual(proof['retiredAuthorities'], [{'path': 'old', 'sha256': 'oo'}])

    def test_the_prior_proof_must_stay_live(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); other = d / 'O.json'; other.write_text('{}')
            with self.assertRaises(AssertionError):
                r.retire_missing_authorities({'authorityReceipts': [{'path': str(other), 'sha256': 'o'}]}, d / 'missing.json', 'n')
            with self.assertRaises(AssertionError):
                r.retire_missing_authorities({'authorityReceipts': [{'path': str(other), 'sha256': 'o'}]}, other.with_name('P.json'), 'n')

    def test_prepare_uses_it_on_the_new_proof(self):
        source = (SRC / 'tools' / 'release_inplace.py').read_text(encoding='utf-8')
        self.assertIn("retired = retire_missing_authorities(proof, old_proof_path, name)", source)
        self.assertLess(source.index('retire_missing_authorities(proof, old_proof_path'), source.index("pin = write('NATIVE_PIN_REVIEW.json', proof)"))


if __name__ == '__main__':
    unittest.main()
