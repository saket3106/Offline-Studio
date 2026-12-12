"""2026-12-12 audit: "Save as PDF" on a short answer ("Mercury Venus Earth") was refused with
"The local chat model did not produce enough document content". The 40-character floor is for
documents the model writes; an answer the user chose to save only has to be non-empty."""
import tempfile
import unittest
from pathlib import Path

from document_tools import OutputMode, create_document_from_markdown


class ShortAnswerPdf(unittest.TestCase):
    def test_user_export_saves_a_short_answer(self):
        with tempfile.TemporaryDirectory() as out:
            path, _ = create_document_from_markdown("Mercury\nVenus\nEarth", ".pdf", out, output_mode=OutputMode.PDF_EXPORT, min_chars=1)
            self.assertTrue(Path(path).is_file() and path.lower().endswith(".pdf"))

    def test_model_documents_keep_the_floor_and_empty_stays_refused(self):
        with tempfile.TemporaryDirectory() as out:
            with self.assertRaises(ValueError):
                create_document_from_markdown("Mercury Venus Earth", ".pdf", out)
            with self.assertRaises(ValueError):
                create_document_from_markdown("   ", ".pdf", out, min_chars=1)

    def test_the_app_export_passes_the_low_floor(self):
        source = Path(__file__).resolve().parents[1].joinpath("app.py").read_text(encoding="utf-8")
        self.assertIn("output_mode=OutputMode.PDF_EXPORT, min_chars=1)", source)


if __name__ == "__main__":
    unittest.main()
