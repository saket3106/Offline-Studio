"""Professional PDF/Word tools: page operations, structural edits and conversions (2026-11-14).

Measured on Route-20261114e: "add a line under the total", "extract page 2", "add a Next Steps section",
"rewrite the Summary section" and "convert to PDF" all failed with "I cannot" answers or planner errors.
"""
import tempfile
import unittest
from pathlib import Path

import pymupdf
from docx import Document

from document_tools import (apply_document_operations, convert_document, extract_document, parse_document_command,
                            parse_page_list, run_document_command)


def make_pdf(folder: Path, name="invoice.pdf", pages=3) -> Path:
    pdf = pymupdf.open()
    page = pdf.new_page()
    y = 72
    for line in ["INVOICE 114", "Bill to: Anita Desai", "Email: anita@example.com", "Phone: +91 98765 43210",
                 "Total ........ 60,000 INR", "", "", "Payment is due within 15 days. Thank you for your buisness."]:
        page.insert_text((72, y), line, fontsize=11, fontname="helv")
        y += 21
    for number in range(2, pages + 1):
        pdf.new_page().insert_text((72, 72), f"Page body {number}", fontsize=11, fontname="helv")
    path = folder / name
    pdf.save(path)
    return path


def make_docx(folder: Path) -> Path:
    doc = Document()
    doc.add_heading("Quarterly Report", 0)
    doc.add_paragraph("Prepared by: Rahul Mehta")
    doc.add_heading("Summary", 1)
    doc.add_paragraph("The team recieved 1,240 tickets.")
    doc.add_paragraph("the move costed more then expected.")
    doc.add_heading("Budget", 1)
    table = doc.add_table(rows=2, cols=2)
    for r, row in enumerate([("Item", "Actual"), ("Staff", "42,500")]):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    doc.add_heading("Risks", 1)
    doc.add_paragraph("Supplier delays may affect the launch.")
    path = folder / "report.docx"
    doc.save(path)
    return path


class CommandParsingTests(unittest.TestCase):
    def test_page_lists(self):
        self.assertEqual(parse_page_list("extract page 2", 5), [2])
        self.assertEqual(parse_page_list("keep pages 1-3 and 5", 5), [1, 2, 3, 5])
        self.assertEqual(parse_page_list("delete the last page", 4), [4])
        self.assertEqual(parse_page_list("remove the first two pages", 4), [1, 2])
        with self.assertRaises(ValueError):
            parse_page_list("extract page 9", 3)

    def test_commands(self):
        pdf = "x.pdf"
        cases = {
            "Extract page 2 of this PDF as a separate PDF.": {"command": "extract_pages", "pages": [2]},
            "Delete pages 2 and 3": {"command": "delete_pages", "pages": [2, 3]},
            "Rotate page 1 to the left": {"command": "rotate", "pages": [1], "degrees": 270},
            "Move the last page to the front": {"command": "move_page", "source": 3, "destination": 1},
            "Split this PDF after page 1": {"command": "split", "groups": [[1], [2, 3]]},
            "Add page numbers": {"command": "page_numbers"},
            "Add a CONFIDENTIAL watermark": {"command": "watermark", "text": "CONFIDENTIAL"},
            "add a watermark saying Draft copy": {"command": "watermark", "text": "Draft copy"},
            "Convert this to Word": {"command": "convert", "target": ".docx"},
            "compress this pdf": {"command": "compress"},
            "Redact all email addresses": {"command": "redact_patterns", "kinds": ["email"]},
        }
        for text, expected in cases.items():
            self.assertEqual(parse_document_command(text, pdf, 3), expected, text)

    def test_not_commands(self):
        for text in ("Change the date to 15 October 2026.", "change the title to PDF guide", "Summarize this document",
                     "How do I rotate a page in a PDF?", "What is on page 2?", "Remove the text on page 2 that mentions fees",
                     "extract the text of page 2"):
            self.assertIsNone(parse_document_command(text, "x.pdf", 3), text)
        self.assertEqual(parse_document_command("Can you rotate page 2?", "x.pdf", 3)["command"], "rotate")

    def test_honest_refusals(self):
        with self.assertRaisesRegex(ValueError, "already a PDF"):
            parse_document_command("convert this to pdf", "x.pdf", 2)
        with self.assertRaisesRegex(ValueError, "every page"):
            parse_document_command("delete pages 1-2", "x.pdf", 2)
        with self.assertRaisesRegex(ValueError, "watermark should read"):
            parse_document_command("add a watermark", "x.pdf", 2)

    def test_merge_needs_two_pdfs(self):
        self.assertEqual(parse_document_command("merge these", "a.pdf", 1, ["b.pdf"])["command"], "merge")
        self.assertIsNone(parse_document_command("merge these", "a.pdf", 1, []))


class PageOperationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.pdf = make_pdf(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def run_command(self, text, extra=()):
        command = parse_document_command(text, self.pdf, 3, extra)
        return run_document_command(command, self.pdf, self.dir / "out")

    def pages(self, path):
        with pymupdf.open(path) as doc:
            return [page.get_text().strip().splitlines()[0] if page.get_text().strip() else "" for page in doc]

    def test_extract_delete_move_rotate(self):
        path, summary = self.run_command("extract pages 2-3")
        self.assertEqual(self.pages(path), ["Page body 2", "Page body 3"])
        self.assertIn("pages 2–3", summary)
        path, _ = self.run_command("delete page 1")
        self.assertEqual(len(self.pages(path)), 2)
        path, _ = self.run_command("move page 3 to the front")
        self.assertEqual(self.pages(path)[0], "Page body 3")
        path, _ = self.run_command("rotate all pages 180")
        with pymupdf.open(path) as doc:
            self.assertEqual({page.rotation for page in doc}, {180})
        self.assertEqual(len(self.pages(self.pdf)), 3)  # the original is untouched

    def test_merge_split_numbers_watermark(self):
        other = make_pdf(self.dir, "second.pdf", pages=1)
        path, summary = self.run_command("merge these PDFs", [str(other)])
        self.assertEqual(len(self.pages(path)), 4)
        self.assertIn("4 pages", summary)
        path, summary = self.run_command("split into separate pages")
        self.assertEqual(len(list(Path(path).parent.glob("*.pdf"))), 3)
        path, _ = self.run_command("add page numbers")
        with pymupdf.open(path) as doc:
            self.assertIn("Page 3 of 3", doc[2].get_text())
        path, _ = self.run_command('add a "DRAFT" watermark')
        with pymupdf.open(path) as doc:
            self.assertIn("DRAFT", doc[0].get_text())

    def test_redact_contact_details_removes_the_text(self):
        command = parse_document_command("redact the email and phone numbers", self.pdf, 3)
        path, _ = run_document_command(command, self.pdf, self.dir / "out")
        text, _ = extract_document(path)
        self.assertNotIn("anita@example.com", text)
        self.assertNotIn("98765", text)
        self.assertIn("Anita Desai", text)


class TextEditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.pdf, self.docx = make_pdf(self.dir), make_docx(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def edit(self, path, operations):
        output, summary = apply_document_operations(path, operations, output_dir=self.dir / "out")
        return extract_document(output)[0], summary, output

    def test_pdf_insert_in_free_space_and_refuse_overlap(self):
        text, summary, _ = self.edit(self.pdf, [{"type": "insert_after", "anchor": "Total ........ 60,000 INR", "text": "GST (18%) ... 10,800 INR"}])
        self.assertIn("GST (18%)", text)
        self.assertLess(text.index("Total"), text.index("GST"))
        with self.assertRaisesRegex(ValueError, "no empty space"):
            self.edit(self.pdf, [{"type": "insert_after", "anchor": "Bill to: Anita Desai", "text": "A long line that has no room"}])

    def test_pdf_append_delete_highlight_and_multiline_rewrite(self):
        text, _, _ = self.edit(self.pdf, [{"type": "append", "text": "Bank details on request."}])
        self.assertIn("Bank details on request.", text)
        text, _, _ = self.edit(self.pdf, [{"type": "delete", "find": "Email: anita@example.com"}])
        self.assertNotIn("anita@example.com", text)
        _, _, output = self.edit(self.pdf, [{"type": "highlight", "find": "Payment is due within 15 days."}])
        with pymupdf.open(output) as doc:
            self.assertEqual(len(list(doc[0].annots())), 1)
        text, summary, _ = self.edit(self.pdf, [{"type": "replace", "find": "Payment is due within 15 days. Thank you for your buisness.",
                                                 "replace": "Payment is due within 30 days. Thank you for your business."}])
        self.assertIn("30 days", text)
        self.assertTrue(summary.startswith("Changed"))

    def test_docx_sections(self):
        text, _, _ = self.edit(self.docx, [{"type": "append", "text": "## Next Steps\n- Confirm dates\n- Review spend"}])
        self.assertTrue(text.rstrip().endswith("Review spend"))
        _, _, output = self.edit(self.docx, [{"type": "append", "text": "## Next Steps\n- Confirm dates"}])
        styles = [p.style.name for p in Document(output).paragraphs if p.text in {"Next Steps", "Confirm dates"}]
        self.assertEqual(styles, ["Heading 2", "List Bullet"])
        text, _, _ = self.edit(self.docx, [{"type": "insert_after", "anchor": "Summary", "text": "Satisfaction rose to 92 percent."}])
        self.assertLess(text.index("the move costed"), text.index("Satisfaction rose"))
        self.assertLess(text.index("Satisfaction rose"), text.index("Budget"))
        text, summary, _ = self.edit(self.docx, [{"type": "rewrite_section", "heading": "Summary",
                                                   "text": "The team received 1,240 tickets.\nThe move cost more than expected."}])
        self.assertNotIn("recieved", text)
        self.assertIn("The move cost more than expected.", text)
        self.assertIn("Supplier delays", text)
        self.assertIn("Rewrote the “Summary” section", summary)

    def test_docx_multi_paragraph_replace_delete_redact(self):
        text, _, _ = self.edit(self.docx, [{"type": "replace", "find": "The team recieved 1,240 tickets.\nthe move costed more then expected.",
                                            "replace": "One clean paragraph."}])
        self.assertIn("One clean paragraph.", text)
        self.assertNotIn("costed", text)
        text, _, _ = self.edit(self.docx, [{"type": "delete", "find": "Supplier delays may affect the launch."}])
        self.assertNotIn("Supplier", text)
        text, _, _ = self.edit(self.docx, [{"type": "redact", "find": "Rahul Mehta"}])
        self.assertNotIn("Rahul", text)
        self.assertIn("Prepared by:", text)

    def test_docx_extraction_keeps_tables_in_reading_order(self):
        text, meta = extract_document(self.docx)
        self.assertLess(text.index("Budget"), text.index("Staff\t42,500"))
        self.assertLess(text.index("Staff\t42,500"), text.index("Risks"))
        self.assertEqual(meta["headings"], ["Quarterly Report", "Summary", "Budget", "Risks"])


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trips_keep_the_words(self):
        docx = make_docx(self.dir)
        pdf, summary = convert_document(docx, ".pdf", self.dir / "out")
        self.assertIn("Converted report.docx to PDF (1 page)", summary)
        text, _ = extract_document(pdf)
        for word in ("Quarterly Report", "Staff", "42,500", "Supplier delays"):
            self.assertIn(word, text)
        back, summary = convert_document(pdf, ".docx", self.dir / "out")
        self.assertIn("editable Word document", summary)
        self.assertIn("42,500", extract_document(back)[0])
        markdown, _ = convert_document(docx, ".md", self.dir / "out")
        content = Path(markdown).read_text(encoding="utf-8")
        self.assertIn("## Summary", content)
        self.assertIn("| Staff | 42,500 |", content)
        page, _ = convert_document(docx, ".html", self.dir / "out")
        self.assertIn("<table>", Path(page).read_text(encoding="utf-8"))

    def test_non_latin_text_survives_pdf_conversion(self):
        source = self.dir / "hindi.md"
        source.write_text("# नमस्ते\n\nयह एक परीक्षण दस्तावेज़ है। Invoice 2026\n", encoding="utf-8")
        pdf, _ = convert_document(source, ".pdf", self.dir / "out")
        text = extract_document(pdf)[0]
        self.assertIn("है", text)  # laid out with an installed Indic font, not missing-glyph boxes
        self.assertIn("Invoice", text)


class RealAppRegressionTests(unittest.TestCase):
    """Failures measured on the installed 20261114f battery."""

    def test_heading_and_paragraph_deleted_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_docx(Path(tmp))
            from document_tools import apply_text_operation
            count, summary = apply_text_operation(path, {"type": "delete", "find": "Risks Supplier delays may affect the launch."})
            self.assertEqual(count, 1)
            texts = [p.text for p in Document(path).paragraphs]
            self.assertNotIn("Risks", texts)
            self.assertNotIn("Supplier delays may affect the launch.", texts)
            self.assertIn("Budget", texts)

    def test_page_tool_results_keep_their_file(self):
        from document_tools import assistant_document_attachment_allowed as allowed
        for text in ("Add page numbers to this PDF.", "Add a DRAFT watermark to every page.", "Rotate page 1 by 90 degrees.",
                     "Extract page 2 of this PDF as a separate PDF.", "Highlight the total amount.", "Merge these PDFs."):
            self.assertTrue(allowed(text, "invoice.pdf"), text)
        self.assertFalse(allowed("Can you add up the totals?", "invoice.pdf"))

    def test_plan_json_with_line_breaks_in_strings(self):
        import app
        # Real line breaks inside the JSON string, a trailing comma and a code fence, as the model wrote them.
        raw = '```json\n{"operations":[{"type":"append","text":"## Next Steps\n- One\n- Two\n- Three"},],}\n```'
        plan = app._model_json(raw)
        self.assertEqual(plan["operations"][0]["type"], "append")
        self.assertIn("- Three", plan["operations"][0]["text"])


if __name__ == "__main__":
    unittest.main()
