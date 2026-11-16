"""PDF text replacement that keeps the original's look on pages shown at any rotation (2026-11-17).

Real use 2026-11-17: "change name in this pdf to <name>" on a landscape course certificate (/Rotate 90, Roboto
subset fonts, the name alone on its line, no "Name:" label) failed twice with "The replacement is much wider than
the original text": widths and neighbouring lines were measured on the wrong axis, every left-aligned line counted
as the same row, and Roboto fell back to Times. These tests build their own PDFs; no real document is used.
"""
import os
import re
import tempfile
import unittest
from pathlib import Path

import pymupdf

from document_tools import (_infer_labeled_name, _pdf_base14_font, _pdf_fit, _pdf_font_family, _pdf_font_style,
                            _replace_pdf, apply_document_operations, extract_document, parse_direct_edit)

ARIAL = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")
SHOWN = (842.0, 595.0)  # landscape, as the page is shown


def new_page(doc, rotation=0):
    """A page shown at SHOWN size after the viewer turns it by `rotation`."""
    width, height = SHOWN if rotation in (0, 180) else SHOWN[::-1]
    page = doc.new_page(width=width, height=height)
    page.set_rotation(rotation)
    return page


def write(page, x, y, text, size=12.0, font="helv", fontfile=None, render_mode=0):
    """Write upright text at a baseline point given as the page is shown."""
    page.insert_text(pymupdf.Point(x, y) * page.derotation_matrix, text, fontsize=size, fontname=font,
                     fontfile=fontfile, rotate=page.rotation, render_mode=render_mode)


def measure(text, size, fontfile=None):
    font = pymupdf.Font(fontfile=fontfile) if fontfile else pymupdf.Font("helv")
    return font.text_length(text, fontsize=size)


def spans(path, number=0):
    """Every non-blank span with its box and baseline origin as the page is shown."""
    with pymupdf.open(path) as doc:
        page = doc[number]
        shown = page.rotation_matrix
        result = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    if span["text"].strip():
                        result.append({"text": " ".join(span["text"].replace("\xa0", " ").split()),
                                       "box": pymupdf.Rect(span["bbox"]) * shown,
                                       "origin": pymupdf.Point(span["origin"]) * shown, "size": span["size"],
                                       "font": span["font"], "alpha": span.get("alpha", 255),
                                       "dir": tuple(round(v, 2) for v in line["dir"])})
        return result


def span_with(path, text, number=0):
    found = [span for span in spans(path, number) if text in span["text"]]
    if not found:
        raise AssertionError(f"no span holds {text!r}: {[span['text'] for span in spans(path, number)]}")
    return found[0]


def page_text(path, number=0):
    with pymupdf.open(path) as doc:
        return doc[number].get_text()


def flat(text):
    return " ".join(text.replace("\xa0", " ").split())


def reading_lines(path):
    """The text lines the app reads from a PDF (extract_document), in order."""
    return [line.strip() for line in extract_document(path)[0].splitlines() if line.strip()]


LINES = (("Course Completion Certificate", 24.0, 150.0), ("Ann Lee", 20.0, 200.0),
         ("has successfully completed 100% of the self-paced training course", 12.0, 240.0),
         ("Data Basics Onramp", 14.0, 275.0))


def certificate(folder, rotation=0, align="left", fontfile=None, subset=False, name="certificate.pdf", extra=()):
    """A one-page landscape certificate whose lines are left-aligned, centred or right-aligned."""
    doc = pymupdf.open()
    page = new_page(doc, rotation)
    font = "F0" if fontfile else "helv"
    for text, size, y in tuple(LINES) + tuple(extra):
        width = measure(text, size, fontfile)
        x = 72.0 if align == "left" else (SHOWN[0] - width) / 2 if align == "center" else SHOWN[0] - 72.0 - width
        write(page, x, y, text, size, font=font, fontfile=fontfile)
    if subset:
        doc.subset_fonts()
    path = Path(folder) / name
    doc.save(path)
    doc.close()
    return path


class PdfReplaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def assertUntouched(self, before, after, skip):
        for old in before:
            if old["text"] in skip:
                continue
            same = [span for span in after if span["text"] == old["text"]]
            self.assertTrue(same, f"{old['text']!r} disappeared")
            box = same[0]["box"]
            self.assertLess(max(abs(box.x0 - old["box"].x0), abs(box.y0 - old["box"].y0),
                                abs(box.x1 - old["box"].x1), abs(box.y1 - old["box"].y1)), 0.5, old["text"])

    def test_name_alone_on_its_line_keeps_place_size_and_direction_at_every_rotation(self):
        for rotation in (0, 90, 180, 270):
            with self.subTest(rotation=rotation):
                path = certificate(self.dir, rotation, name=f"c{rotation}.pdf")
                before = spans(path)
                old = next(span for span in before if span["text"] == "Ann Lee")
                self.assertEqual(_replace_pdf(path, "Ann Lee", "Alexandria Montgomery-Wellington"), 1)
                new = span_with(path, "Alexandria Montgomery-Wellington")
                self.assertAlmostEqual(new["box"].x0, old["box"].x0, delta=1.0)
                self.assertAlmostEqual(new["origin"].y, old["origin"].y, delta=0.6)
                self.assertAlmostEqual(new["size"], 20.0, delta=0.05)
                self.assertEqual(new["dir"], old["dir"])  # upright like the rest of the page
                self.assertNotIn("Ann Lee", page_text(path))
                self.assertUntouched(before, spans(path), {"Ann Lee"})
                # The new name is drawn after everything else, but it is read back where it is shown.
                self.assertEqual(reading_lines(path), ["Course Completion Certificate", "Alexandria Montgomery-Wellington",
                                                       LINES[2][0], LINES[3][0]])

    def test_centred_and_right_aligned_names_keep_their_alignment(self):
        for rotation, align in ((90, "center"), (0, "center"), (270, "right"), (180, "right")):
            with self.subTest(rotation=rotation, align=align):
                path = certificate(self.dir, rotation, align=align, name=f"{align}{rotation}.pdf")
                before = spans(path)
                old = next(span for span in before if span["text"] == "Ann Lee")["box"]
                self.assertEqual(_replace_pdf(path, "Ann Lee", "Bartholomew Richardson"), 1)
                new = span_with(path, "Bartholomew Richardson")["box"]
                if align == "center":
                    self.assertAlmostEqual((new.x0 + new.x1) / 2, (old.x0 + old.x1) / 2, delta=1.5)
                else:
                    self.assertAlmostEqual(new.x1, old.x1, delta=1.5)
                self.assertUntouched(before, spans(path), {"Ann Lee"})

    def test_words_after_the_name_move_along_instead_of_being_overwritten(self):
        sentence = "Dear Ann Lee, thank you for joining the course."
        path = certificate(self.dir, 90, extra=((sentence, 12.0, 330.0),))
        self.assertEqual(_replace_pdf(path, "Ann Lee", "Alexandria Montgomery"), 2)
        self.assertEqual(reading_lines(path), ["Course Completion Certificate", "Alexandria Montgomery", LINES[2][0], LINES[3][0],
                                               "Dear Alexandria Montgomery, thank you for joining the course."])
        row = sorted((span for span in spans(path) if abs(span["origin"].y - 330.0) < 1.0), key=lambda span: span["box"].x0)
        self.assertGreater(len(row), 1)
        for left, right in zip(row, row[1:]):
            self.assertLessEqual(left["box"].x1, right["box"].x0 + 0.5, (left["text"], right["text"]))
        self.assertLess(row[-1]["box"].x1, SHOWN[0] - 30)

    def test_a_little_wider_inline_name_is_narrowed_so_the_rest_of_the_line_stays(self):
        path = certificate(self.dir, 90, extra=(("Dear Ann Lee, thank you for joining the course.", 12.0, 330.0),))
        before = spans(path)
        tail = next(span for span in before if span["text"].startswith("Dear"))["box"]
        self.assertLess(measure("Anni Lee", 12), measure("Ann Lee", 12) / 0.88)  # at most 12% wider
        self.assertEqual(_replace_pdf(path, "Ann Lee", "Anni Lee"), 2)
        self.assertIn("Dear Anni Lee, thank you for joining the course.", reading_lines(path))
        after = [span for span in spans(path) if abs(span["origin"].y - 330.0) < 1.0]
        self.assertAlmostEqual(max(span["box"].x1 for span in after), tail.x1, delta=0.6)

    def test_text_in_the_next_column_is_a_hard_limit(self):
        doc = pymupdf.open()
        page = new_page(doc, 90)
        write(page, 72, 120, "Name: Ann Lee", 12)
        write(page, 300, 120, "Roll No: 42", 12)
        write(page, 72, 140, "Course: Data Basics", 12)
        path = self.dir / "form.pdf"
        doc.save(path)
        doc.close()
        before = spans(path)
        self.assertEqual(_replace_pdf(path, "Ann Lee", "Alexandria Montgomery-Wellington"), 1)
        new = span_with(path, "Alexandria Montgomery-Wellington")["box"]
        roll = span_with(path, "Roll No: 42")["box"]
        self.assertLessEqual(new.x1, roll.x0 + 0.5)
        self.assertUntouched(before, spans(path), {"Name: Ann Lee"})
        self.assertEqual(reading_lines(path), ["Name: Alexandria Montgomery-Wellington", "Roll No: 42", "Course: Data Basics"])

    def test_name_split_across_two_font_runs(self):
        doc = pymupdf.open()
        page = new_page(doc, 90)
        write(page, 72, 150, "Course Completion Certificate", 24)
        write(page, 72, 200, "Ann", 20, font="hebo")
        write(page, 72 + measure("Ann", 20) + 1.0, 200, " Lee", 20)
        write(page, 72, 240, "has successfully completed the course", 12)
        path = self.dir / "split.pdf"
        doc.save(path)
        doc.close()
        output, summary = apply_document_operations(path, [{"type": "replace", "find": "Ann Lee", "replace": "Bob Ray"}],
                                                    output_dir=self.dir / "out")
        text = flat(page_text(output))
        self.assertIn("Bob Ray", text)
        self.assertNotIn("Ann", text)
        self.assertNotIn("Lee", text)
        self.assertTrue(summary.startswith("Changed"))

    @unittest.skipUnless(os.path.isfile(ARIAL), "needs the Windows Arial font")
    def test_subset_font_uses_the_installed_face_and_reads_back_cleanly(self):
        path = certificate(self.dir, 90, fontfile=ARIAL, subset=True)
        old = span_with(path, "Ann Lee")
        with pymupdf.open(path) as doc:  # a subset without a character map, like the real certificate's fonts
            self.assertTrue(all("+" in str(entry[3]) for entry in doc[0].get_fonts(full=True)))
        self.assertEqual(_replace_pdf(path, "Ann Lee", "Zoë Quixley-Ward"), 1)
        new = span_with(path, "Zoë Quixley-Ward")
        self.assertIn("arial", new["font"].lower())
        self.assertNotIn("times", new["font"].lower())
        self.assertAlmostEqual(new["size"], 20.0, delta=0.05)
        self.assertAlmostEqual(new["box"].x0, old["box"].x0, delta=1.0)
        self.assertIn("\nZoë Quixley-Ward\n", page_text(path))  # plain space and hyphen, not \xa0 and \xad

    @unittest.skipUnless(os.path.isfile(ARIAL), "needs the Windows Arial font")
    def test_a_font_only_the_name_uses_is_embedded_again_and_an_edited_copy_edits_again(self):
        # The name in a full embedded font of its own (other lines in Helvetica): the redaction drops that font from
        # the page, so writing must not refer to the old resource (it crashed the second edit of a copy).
        doc = pymupdf.open()
        page = new_page(doc, 90)
        write(page, 72, 150, "Course Completion Certificate", 24)
        write(page, 72, 200, "Ann Lee", 20, font="F0", fontfile=ARIAL)
        write(page, 72, 240, "has successfully completed the course", 12)
        path = self.dir / "own.pdf"
        doc.save(path)
        doc.close()
        size = path.stat().st_size
        first, _ = apply_document_operations(path, [{"type": "replace", "find": "Ann Lee", "replace": "Zoë Quixley"}],
                                             output_dir=self.dir / "one")
        self.assertIn("arial", span_with(first, "Zoë Quixley")["font"].lower())
        with pymupdf.open(first) as edited:  # written with the PDF's own font program (level 0), embedded again
            self.assertTrue(any(str(entry[4]).startswith("own") for entry in edited[0].get_fonts(full=True)))
        second, _ = apply_document_operations(first, [{"type": "replace", "find": "Zoë Quixley", "replace": "Bea Testperson"}],
                                              output_dir=self.dir / "two")
        new = span_with(second, "Bea Testperson")
        self.assertIn("arial", new["font"].lower())
        self.assertAlmostEqual(new["size"], 20.0, delta=0.05)
        self.assertEqual(reading_lines(second), ["Course Completion Certificate", "Bea Testperson", "has successfully completed the course"])
        self.assertLess(Path(second).stat().st_size, size + 150_000)  # fonts are subset, not embedded whole

    @unittest.skipUnless(os.path.isfile(ARIAL), "needs the Windows Arial font")
    def test_installed_font_is_subset_so_the_copy_stays_small(self):
        path = certificate(self.dir, 90, fontfile=ARIAL, subset=True)
        size = path.stat().st_size
        output, _ = apply_document_operations(path, [{"type": "replace", "find": "Ann Lee", "replace": "Zoë Quixley-Ward"}],
                                              output_dir=self.dir / "out")
        self.assertLess(Path(output).stat().st_size, size + 150_000)  # whole Arial is ~560 KB compressed

    def test_a_font_that_cannot_be_written_falls_back_to_the_next_level(self):
        import document_tools
        path = certificate(self.dir, 90)
        original = document_tools._pdf_write_run
        levels = []

        def failing(page, run):
            levels.append(run["fontname"])
            if run["fontname"] == "helv" and len(levels) == 1:
                raise RuntimeError("cannot embed")
            return original(page, run)

        document_tools._pdf_write_run = failing
        try:
            self.assertEqual(_replace_pdf(path, "Ann Lee", "Bob Ray"), 1)
        finally:
            document_tools._pdf_write_run = original
        self.assertEqual(len(levels), 2)  # failed once, written on the retry
        self.assertIn("Bob Ray", page_text(path))

    @unittest.skipUnless(os.path.isfile(ARIAL), "needs the Windows Arial font")
    def test_hyphenated_and_greek_names_pass_the_saved_copy_check(self):
        for index, name in enumerate(("Mary-Jane O'Neil", "Ελένη Παπαδοπούλου")):
            with self.subTest(name=name):
                path = certificate(self.dir, 90, fontfile=ARIAL, subset=True, name=f"g{index}.pdf")
                output, _ = apply_document_operations(path, [{"type": "replace", "find": "Ann Lee", "replace": name}],
                                                      output_dir=self.dir / f"out{index}")
                text, _ = extract_document(output)
                self.assertIn(name, flat(text.replace("\xad", "-")))
                self.assertNotIn("Ann Lee", text)

    def test_every_occurrence_is_replaced_and_case_is_ignored(self):
        path = certificate(self.dir, 270, extra=(("Signed on behalf of Ann Lee", 10.0, 540.0),))
        self.assertEqual(_replace_pdf(path, "ann lee", "Bob Ray"), 2)
        text = flat(page_text(path))
        self.assertEqual(text.count("Bob Ray"), 2)
        self.assertNotIn("Ann Lee", text)
        self.assertIn("Signed on behalf of Bob Ray", text)

    def test_long_name_on_a_full_line_is_narrowed_and_set_smaller(self):
        path = certificate(self.dir, 90)
        room = SHOWN[0] - 36 - 72
        words, name = ["Alexandria", "Montgomery", "Wellington", "Fitzgerald", "Harrington"], ""
        while measure(name, 20) < 1.25 * room:
            name = (name + " " + words[len(name.split()) % len(words)]).strip()
        self.assertLess(measure(name, 20), 1.5 * room)
        self.assertEqual(_replace_pdf(path, "Ann Lee", name), 1)
        new = span_with(path, "Alexandria Montgomery")
        self.assertLess(new["size"], 20.0)
        self.assertGreaterEqual(new["size"], 14.0)
        self.assertAlmostEqual(new["box"].x0, 72.0, delta=1.0)
        self.assertLessEqual(new["box"].x1, SHOWN[0] - 35)
        self.assertIn(name, flat(page_text(path)))

    def test_hopelessly_long_replacement_is_refused_and_nothing_is_left_behind(self):
        path = certificate(self.dir, 90)
        out = self.dir / "out"
        with self.assertRaisesRegex(ValueError, "too long to fit"):
            apply_document_operations(path, [{"type": "replace", "find": "Ann Lee", "replace": "Bartholomew " * 30}],
                                      output_dir=out)
        self.assertEqual(list(out.glob("*.pdf")) if out.exists() else [], [])
        self.assertIn("Ann Lee", page_text(path))

    def test_missing_text_reports_not_found(self):
        path = certificate(self.dir, 90)
        self.assertEqual(_replace_pdf(path, "Nobody Here", "Bob Ray"), 0)
        with self.assertRaisesRegex(ValueError, "Could not find this exact text"):
            apply_document_operations(path, [{"type": "replace", "find": "Nobody Here", "replace": "Bob Ray"}],
                                      output_dir=self.dir / "out")

    def test_scanned_page_paints_over_the_picture_and_writes_visible_text(self):
        source = pymupdf.open()
        page = source.new_page(width=SHOWN[0], height=SHOWN[1])
        for text, size, y in LINES:
            page.insert_text((72, y), text, fontsize=size)
        picture = page.get_pixmap(matrix=pymupdf.Matrix(2, 2)).tobytes("png")
        source.close()
        doc = pymupdf.open()
        scan = doc.new_page(width=SHOWN[0], height=SHOWN[1])
        scan.insert_image(scan.rect, stream=picture)
        for text, size, y in LINES:  # an OCR text layer: invisible text over the picture
            scan.insert_text((72, y), text, fontsize=size, render_mode=3)
        path = self.dir / "scan.pdf"
        doc.save(path)
        doc.close()
        region = pymupdf.Rect(70, 180, 220, 206)

        def pixels():
            with pymupdf.open(path) as opened:
                return opened[0].get_pixmap(clip=region, alpha=False).samples

        before = pixels()
        old = span_with(path, "Ann Lee")
        self.assertEqual(old["alpha"], 0)
        self.assertEqual(_replace_pdf(path, "Ann Lee", "Al Li"), 1)
        new = span_with(path, "Al Li")
        self.assertEqual(new["alpha"], 255)  # the new name is drawn, not only searchable
        self.assertNotIn("Ann Lee", page_text(path))
        self.assertNotEqual(pixels(), before)
        # The old letters' pixels are painted over: right of the shorter new name the picture is now blank.
        tail = pymupdf.Rect(new["box"].x1 + 3, old["box"].y0 + 2, old["box"].x1 - 1, old["box"].y1 - 2)
        self.assertGreater(tail.width, 10)
        with pymupdf.open(path) as opened:
            self.assertGreater(min(opened[0].get_pixmap(clip=tail, alpha=False).samples), 200)

    def test_insert_after_append_and_multiline_rewrite_read_upright_on_a_turned_page(self):
        extra = (("This course covers data import, cleaning", 12.0, 320.0), ("and plotting basics.", 12.0, 336.0))
        path = certificate(self.dir, 90, extra=extra)
        upright = span_with(path, "Course Completion Certificate")["dir"]
        anchor = span_with(path, "Data Basics Onramp")["box"]

        output, _ = apply_document_operations(path, [{"type": "insert_after", "anchor": "Data Basics Onramp",
                                                      "text": "Completed with distinction"}], output_dir=self.dir / "a")
        added = span_with(output, "Completed with distinction")
        self.assertEqual(added["dir"], upright)
        self.assertGreater(added["box"].y0, anchor.y1 - 1)
        self.assertLess(added["box"].y0, anchor.y1 + 25)
        self.assertAlmostEqual(added["box"].x0, anchor.x0, delta=1.0)

        output, _ = apply_document_operations(path, [{"type": "append", "text": "Issued in Pune."}], output_dir=self.dir / "b")
        added = span_with(output, "Issued in Pune.")
        self.assertEqual(added["dir"], upright)
        self.assertGreater(added["box"].y0, max(span["box"].y1 for span in spans(path)) - 1)

        output, _ = apply_document_operations(path, [{"type": "replace", "find": "This course covers data import, cleaning\nand plotting basics.",
                                                      "replace": "This course covers loading, tidying and charting data in short lessons."}],
                                              output_dir=self.dir / "c")
        text = flat(page_text(output))
        self.assertIn("This course covers loading, tidying and charting data in short lessons.", text)
        self.assertNotIn("plotting basics", text)
        rewritten = [span for span in spans(output) if "tidying" in span["text"] or "charting" in span["text"]]
        self.assertTrue(rewritten)
        self.assertTrue(all(span["dir"] == upright for span in rewritten))
        self.assertAlmostEqual(min(span["box"].x0 for span in rewritten), 72.0, delta=1.5)


class FontChoiceTests(unittest.TestCase):
    def test_family_comes_from_the_name_and_flags_only_decide_unknown_names(self):
        self.assertEqual(_pdf_font_family("ABCDEF+Roboto-Regular", 4)[0], "sans")  # the certificate's wrong serif flag
        self.assertEqual(_pdf_font_family("XYZABC+Roboto-Bold", 4 | 16)[0], "sans")
        self.assertEqual(_pdf_font_family("TimesNewRomanPSMT", 0)[0], "serif")
        self.assertEqual(_pdf_font_family("CourierNewPSMT", 0)[0], "mono")
        self.assertEqual(_pdf_font_family("GreatVibes-Regular", 0)[0], "script")
        self.assertEqual(_pdf_font_family("ArialNarrow-Bold", 0)[0], "sans")
        self.assertEqual(_pdf_font_family("SomeUnknownFace", 4)[0], "serif")
        self.assertEqual(_pdf_font_family("SomeUnknownFace", 0)[0], "sans")
        self.assertEqual(_pdf_base14_font("Roboto-Regular", 4), "helv")
        self.assertEqual(_pdf_base14_font("Roboto-BoldItalic", 0), "hebi")
        self.assertEqual(_pdf_font_style("Roboto-Black", 0), "black")
        self.assertEqual(_pdf_font_style("Lato-Italic", 0), "italic")

    def test_fit_narrows_then_sets_smaller_then_refuses(self):
        self.assertEqual(_pdf_fit(100, 120), (1.0, 1.0))
        scale, factor = _pdf_fit(110, 100)
        self.assertAlmostEqual(scale, 100 / 110, places=3)
        self.assertEqual(factor, 1.0)
        scale, factor = _pdf_fit(130, 100)
        self.assertEqual(scale, 0.85)
        self.assertAlmostEqual(factor, 100 / (130 * 0.85), places=3)
        with self.assertRaisesRegex(ValueError, "too long to fit"):
            _pdf_fit(200, 100)


class NameRequestTests(unittest.TestCase):
    TEXT = ("Course Completion Certificate\nAnn Lee\nhas successfully completed 100% of the self-paced training course\n"
            "Data Basics Onramp\n")

    def test_certificate_recipient_line_is_found_without_a_label(self):
        self.assertEqual(_infer_labeled_name(self.TEXT), "Ann Lee")
        expected = [{"type": "replace", "find": "Ann Lee", "replace": "Bob Ray"}]
        self.assertEqual(parse_direct_edit("change name in this pdf to Bob Ray", document_text=self.TEXT), expected)
        self.assertEqual(parse_direct_edit("change name in this pdf from Ann Lee to Bob Ray", document_text=self.TEXT), expected)
        self.assertEqual(_infer_labeled_name("This is to certify that\nAnn Lee\nhas participated in the workshop."), "Ann Lee")
        self.assertEqual(_infer_labeled_name("Certificate of Achievement\nPriya Sharma Kulkarni\nfor outstanding work in 2026"),
                         "Priya Sharma Kulkarni")

    def test_documents_without_a_clear_recipient_are_left_to_the_planner(self):
        self.assertIsNone(parse_direct_edit("change the name in this pdf to Bob Ray",
                                            document_text="Quarterly Report\nRevenue grew 12 percent.\n"))
        with self.assertRaisesRegex(ValueError, "more than one possible name"):
            _infer_labeled_name("Ann Lee\nhas successfully completed the course\nBob Ray\nhas successfully completed the course\n")

    def test_name_request_end_to_end_on_a_turned_certificate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = certificate(folder, 90)
            text, _ = extract_document(path)
            operations = parse_direct_edit("change name in this pdf to Bob Ray", document_text=text)
            self.assertEqual(operations, [{"type": "replace", "find": "Ann Lee", "replace": "Bob Ray"}])
            output, summary = apply_document_operations(path, operations, output_dir=Path(folder) / "out")
            self.assertEqual(summary, "Changed “Ann Lee” to “Bob Ray”")
            result = flat(page_text(output))
            self.assertIn("Bob Ray", result)
            self.assertNotIn("Ann Lee", result)
            # The edited copy can be edited again the same way: its recipient line still reads in place.
            text, _ = extract_document(output)
            operations = parse_direct_edit("change the name in this pdf to Carla Pereira-Gomes", document_text=text)
            self.assertEqual(operations, [{"type": "replace", "find": "Bob Ray", "replace": "Carla Pereira-Gomes"}])
            second, _ = apply_document_operations(output, operations, output_dir=Path(folder) / "out2")
            self.assertEqual(reading_lines(second), ["Course Completion Certificate", "Carla Pereira-Gomes", LINES[2][0], LINES[3][0]])
            with pymupdf.open(second) as doc:  # only the second edit's line is recorded as written by the app
                kind, value = doc.xref_get_key(doc[0].xref, "PieceInfo/OfflineStudio/Private/TextOrigins")
            self.assertEqual(kind, "array")
            self.assertEqual(len(value.strip("[]").split()), 2)

    def test_pages_the_app_never_edited_read_exactly_as_before(self):
        with tempfile.TemporaryDirectory() as folder:
            path = certificate(folder, 90, extra=(("Dear Ann Lee, thank you for joining the course.", 12.0, 330.0),))
            with pymupdf.open(path) as doc:
                self.assertEqual(extract_document(path)[0], doc[0].get_text("text"))


if __name__ == "__main__":
    unittest.main()
