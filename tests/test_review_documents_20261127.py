"""Review findings BUG-022 / BUG-047 (document_tools.py). Temp directories only; no real documents."""
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import pymupdf
from docx import Document

import document_tools as dt


def make_pptx(path: Path, text: str, bom: bool = False, extra: dict | None = None) -> None:
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
           'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><a:p><a:r><a:t>'
           f'{text}</a:t></a:r></a:p></p:sld>').encode("utf-8")
    if bom:
        xml = b"\xef\xbb\xbf" + xml
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("ppt/slides/slide1.xml", xml)
        for name, data in (extra or {}).items():
            package.writestr(name, data)


def make_pdf(path: Path, pages: int = 1, text: str = "Hello") -> None:
    doc = pymupdf.open()
    for number in range(pages):
        doc.new_page().insert_text((72, 100), f"{text} {number + 1}")
    doc.save(path)
    doc.close()


class ZipBudgetTests(unittest.TestCase):
    def test_entry_cap_rejects_oversized_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.zip"
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as package:
                package.writestr("big.xml", b"a" * 5000)
            with zipfile.ZipFile(path) as package:
                with self.assertRaises(ValueError):
                    dt.ZipReadBudget(entry_limit=1000, total_limit=10_000).read(package, "big.xml")
                self.assertEqual(len(dt.ZipReadBudget(entry_limit=1000).read(package, "big.xml", truncate=True)), 1000)

    def test_total_cap_rejects_cumulative_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.zip"
            with zipfile.ZipFile(path, "w") as package:
                package.writestr("a.xml", b"a" * 600)
                package.writestr("b.xml", b"b" * 600)
            with zipfile.ZipFile(path) as package:
                budget = dt.ZipReadBudget(entry_limit=1000, total_limit=1000)
                budget.read(package, "a.xml")
                with self.assertRaises(ValueError):
                    budget.read(package, "b.xml")

    def test_ooxml_text_and_replace_reject_bomb(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deck.pptx"
            make_pptx(path, "Hello")
            original = path.read_bytes()
            old = dt.OOXML_MAX_ENTRY_BYTES
            dt.OOXML_MAX_ENTRY_BYTES = 10
            try:
                with self.assertRaises(ValueError):
                    dt._ooxml_text(path)
                with self.assertRaises(ValueError):
                    dt._replace_ooxml_text(path, "Hello", "Bye")
            finally:
                dt.OOXML_MAX_ENTRY_BYTES = old
            self.assertEqual(path.read_bytes(), original)

    def test_normal_pptx_unchanged_and_bom_roundtrips(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deck.pptx"
            make_pptx(path, "Hello world", bom=True)
            self.assertEqual(dt._replace_ooxml_text(path, "world", "there"), 1)
            with zipfile.ZipFile(path) as package:
                data = package.read("ppt/slides/slide1.xml")
            self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
            self.assertIn(b"Hello there", data)
            self.assertIn("Hello there", dt._ooxml_text(path)[0])


class VerifyLimitTests(unittest.TestCase):
    def test_verify_checks_text_past_default_extract_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "s.txt", Path(tmp) / "o.txt"
            body = "filler " * 12000
            source.write_text(body + "TARGETWORD", encoding="utf-8")
            output.write_text(body + "REPLACED", encoding="utf-8")
            self.assertGreater(len(body), 70000)
            text, _ = dt.verify_document_output(source, output, [{"type": "replace", "find": "TARGETWORD", "replace": "REPLACED"}])
            self.assertTrue(text.endswith("REPLACED"))

    def test_apply_document_operations_edits_past_70k(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "long.txt"
            source.write_text("filler " * 12000 + "TARGETWORD", encoding="utf-8")
            out, _ = dt.apply_document_operations(source, [{"type": "replace", "find": "TARGETWORD", "replace": "REPLACED"}], output_dir=tmp)
            self.assertTrue(Path(out).read_text(encoding="utf-8").endswith("REPLACED"))


class PageListTests(unittest.TestCase):
    def test_huge_range_rejected_without_expansion(self):
        with self.assertRaises(ValueError):
            dt.parse_page_list("pages 1-999999999", 5)
        with self.assertRaises(ValueError):
            dt.parse_page_list("pages 999999990-999999999", 5)
        with self.assertRaises(ValueError):
            dt.parse_page_list("pages 0-3", 5)

    def test_normal_ranges_unchanged(self):
        self.assertEqual(dt.parse_page_list("pages 1-3 and 5", 5), [1, 2, 3, 5])
        self.assertEqual(dt.parse_page_list("pages 3-1", 5), [1, 2, 3])
        self.assertEqual(dt.parse_page_list("page 2, 4", 5), [2, 4])


class HandleTests(unittest.TestCase):
    def test_pdf_handles_released_on_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "a.pdf"
            make_pdf(pdf)
            for call in (lambda: dt._pdf_insert_after(pdf, "Nowhere", "x"),
                         lambda: dt._pdf_rewrite_span(pdf, "Nowhere", "x"),
                         lambda: dt._pdf_mark(pdf, "Nowhere", "highlight")):
                try:
                    call()
                except ValueError:
                    pass
                pdf.rename(pdf.with_name("moved.pdf"))  # fails on Windows while a handle is open
                pdf.with_name("moved.pdf").rename(pdf)

    def test_merge_closes_output_when_part_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "a.pdf"
            make_pdf(pdf)
            with self.assertRaises(Exception):
                dt.run_document_command({"command": "merge", "paths": [str(pdf), str(Path(tmp) / "missing.pdf")]}, pdf, tmp)

    def test_edits_still_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "a.pdf"
            make_pdf(pdf, 1, "Alpha line")
            self.assertEqual(dt._pdf_mark(pdf, "Alpha", "highlight"), 1)
            self.assertEqual(dt._pdf_append(pdf, "Tail text"), 1)
            with pymupdf.open(pdf) as doc:
                self.assertIn("Tail text", doc[-1].get_text())
            target = Path(tmp) / "created.pdf"
            dt._create_pdf(target, [("title", "Hi"), ("paragraph", "Body text")])
            with pymupdf.open(target) as doc:
                self.assertIn("Body", doc[0].get_text())


def make_docx(path: Path, paragraphs: list[tuple[str, str]]) -> None:
    doc = Document()
    for style, text in paragraphs:
        if style.startswith("Heading"):
            doc.add_heading(text, level=int(style[-1]))
        else:
            doc.add_paragraph(text)
    doc.save(path)


class DocxTests(unittest.TestCase):
    def test_rewrite_section_with_empty_text_keeps_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.docx"
            make_docx(path, [("Heading 1", "Budget"), ("Normal", "Keep this body"), ("Heading 1", "Other"), ("Normal", "x")])
            before = path.read_bytes()
            for empty in ("", "  \n \n"):
                with self.assertRaises(ValueError):
                    dt._docx_rewrite_section(path, "Budget", empty)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(dt._docx_rewrite_section(path, "Budget", "New body"), 1)
            texts = [p.text for p in Document(path).paragraphs]
            self.assertEqual(texts[:3], ["Budget", "New body", "Other"])

    def test_replace_first_paragraph_adds_no_blank_paragraph(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.docx"
            make_docx(path, [("Normal", "First line of text"), ("Normal", "Second")])
            self.assertEqual(dt._docx_replace_paragraphs(path, "First line of text", "Changed line"), 1)
            texts = [p.text for p in Document(path).paragraphs]
            self.assertEqual(texts, ["Changed line", "Second"])

    def test_replace_first_paragraph_multiline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.docx"
            make_docx(path, [("Normal", "Alpha one"), ("Normal", "Beta two"), ("Normal", "Tail")])
            self.assertEqual(dt._docx_replace_paragraphs(path, "Alpha one\nBeta two", "Only line\nSecond line"), 1)
            self.assertEqual([p.text for p in Document(path).paragraphs], ["Only line", "Second line", "Tail"])


class RedactTests(unittest.TestCase):
    def test_overlapping_emails_redact_longest_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "a.pdf"
            doc = pymupdf.open()
            page = doc.new_page()
            page.insert_text((72, 100), "Contact alice@x.com today")
            page.insert_text((72, 140), "Also sub.alice@x.com here")
            doc.save(pdf)
            doc.close()
            out, _ = dt.run_document_command({"command": "redact_patterns", "kinds": ["email"]}, pdf, tmp)
            text, _ = dt.extract_document(out)
            self.assertNotIn("alice@x.com", text)

    def test_order_is_longest_first(self):
        calls = []
        real = dt.apply_document_operations
        dt.apply_document_operations = lambda source, ops, output_dir="": (calls.append([o["find"] for o in ops]) or ("o", "d"))
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "a.txt"
                path.write_text("alice@x.com and sub.alice@x.com", encoding="utf-8")
                dt.run_document_command({"command": "redact_patterns", "kinds": ["email"]}, path, tmp)
        finally:
            dt.apply_document_operations = real
        self.assertEqual(calls[0], ["sub.alice@x.com", "alice@x.com"])


if __name__ == "__main__":
    unittest.main()
