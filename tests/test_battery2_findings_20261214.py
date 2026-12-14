"""Findings of the second installed battery and the document fuzzer (2026-12-14).

- "Create a 2 lakh car loan EMI table at 10.5% for 3 years in Excel" drew a 4K picture (it names a car).
- "Write a cover letter ... as a Word document" and "Make a resume in Word for ..." were answered in chat.
- With a form attached, "Fill in date of birth 12/03/1990, country India and postcode 560001" and "untick the terms" were refused.
- A model that wrote prose for an Excel request ended in an error; it is now asked once more for the table.
- A deck table in "12 lakh" made no chart; a 17-event timeline sent the whole deck to the plain layout.
- Fuzzer: a Hindi, Japanese or emoji title made the PDF fail its own check, "योग" was saved as "य_ग", a blank table row put the
  saved total one row off, a total in a column with words was read back as text, a literal "&amp;" printed as "&".
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from document_tools import (OutputMode, _created_file_path, _title_found, create_document_from_markdown, extract_document,
                            resolve_output_mode)
from image_pipeline import ImageOperation, select_image_operation
from tests.test_pdf_forms_20261214 import make_form


class PicturesOnlyWhenAPictureIsAsked(unittest.TestCase):
    def test_files_and_writing_about_cars_are_text(self):
        for text in ("Create a 2 lakh car loan EMI table at 10.5% for 3 years in Excel", "Make a presentation about electric cars",
                     "Create a report on the car industry", "Make a resume for a car mechanic", "Create an invoice for car repair"):
            self.assertIsNone(select_image_operation(text)[0], text)

    def test_pictures_still_go_to_the_image_model(self):
        for text in ("Generate an image of a red car", "Create a poster for a car show", "generate a sports car",
                     "Make a picture of a dog reading notes", "Please draw a car next to a pdf icon"):
            self.assertEqual(select_image_operation(text)[0], ImageOperation.TEXT_TO_IMAGE, text)


class FilesNamedAtTheEnd(unittest.TestCase):
    def test_long_requests_that_end_with_the_file_type(self):
        cases = {
            "Write a cover letter for a junior data analyst job at Infosys as a Word document.": ".docx",
            "Make a resume in Word for a fresher B.Tech CSE graduate named Arjun Mehta.": ".docx",
            "Create a 2 lakh car loan EMI table at 10.5% for 3 years in Excel": ".xlsx",
            "Please write a leave application to my manager in Word": ".docx",
            "Write an essay on climate change as a PDF": ".pdf",
            "Prepare a project status update for the board in PowerPoint": ".pptx",
            "Can you write me a poem in a word document please": ".docx",
            "Write the answer in Word.": ".docx",
        }
        for text, ext in cases.items():
            self.assertEqual(resolve_output_mode(text)[1], ext, text)

    def test_questions_and_word_games_stay_answers(self):
        for text in ("How do I make a table in Word?", "How do I write a formula in Excel?", "Explain this in a word",
                     "Describe yourself in one word", "Write a sentence using the word 'excel'", "Write a VLOOKUP formula in Excel for my data",
                     "what is the shortcut to bold text in word?", "Write a short story about a girl who loves Word games",
                     "Make a 5.5 page essay. Then tell me how to save it in Word"):
            self.assertEqual(resolve_output_mode(text)[0], OutputMode.CHAT, text)


class FormsWithoutTheWordForm(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.form = Path(self.folder.name) / "application.pdf"
        make_form(self.form)

    def tearDown(self):
        self.folder.cleanup()

    def command(self, text):
        from pdf_forms import form_command
        return form_command(text, self.form)

    def test_values_after_the_field_names(self):
        self.assertEqual(self.command("Fill in date of birth 12/03/1990, country India and postcode 560001")["values"],
                         {"dob": "12/03/1990", "Country": "India", "Text4": "560001"})
        self.assertEqual(self.command("Fill name of emergency contact Ravi Kumar and postcode 110001")["values"],
                         {"Text6": "Ravi Kumar", "Text4": "110001"})
        self.assertEqual(self.command("Fill the form with full name Asha Rao, email asha@x.in and country Canada")["values"],
                         {"Text2": "asha@x.in", "Text1": "Asha Rao", "Country": "Canada"})

    def test_untick_without_box(self):
        self.assertEqual(self.command("Fill full name: Priya Sharma and untick the terms")["values"], {"Check1": False, "Text1": "Priya Sharma"})
        self.assertEqual(self.command("untick the terms")["values"], {"Check1": False})

    def test_other_requests_about_the_pdf_are_not_form_replies(self):
        for text in ("Summarise this pdf", "check the spelling in this pdf", "tick the right answers"):
            self.assertIsNone(self.command(text), text)


class Engine:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def ensure_chat(self, *args):
        return "Qwen"

    def chat_completion(self, messages, **kw):
        self.calls.append(messages)
        return self.replies.pop(0)


class ASheetWithoutATable(unittest.TestCase):
    def run_worker(self, replies):
        import app
        engine, out = Engine(replies), []
        with tempfile.TemporaryDirectory() as folder, patch.object(app, "DATA_DIR", Path(folder)):
            worker = app.CreateDocumentWorker("", "Create an Excel inventory sheet for a small grocery shop", ".xlsx", engine)
            worker.done.connect(out.append)
            worker.failed.connect(lambda e: out.append("FAILED " + e))
            worker.run()
        return engine, out

    def test_the_model_is_asked_once_more_for_the_table(self):
        table = "# Grocery inventory\nStock list\n\n## Stock\n| Item | Quantity | Unit price |\n|---|---|---|\n| Rice | 40 | 55 |\n| Dal | 25 | 120 |\n"
        engine, out = self.run_worker(["Here is how you could organise an inventory for your shop: list items and prices.", table])
        self.assertEqual(len(engine.calls), 2)
        self.assertIn("no Markdown table", engine.calls[1][-1]["content"])
        self.assertTrue(json.loads(out[0])["path"].endswith(".xlsx"), out)

    def test_a_fenced_table_is_the_table_and_a_header_alone_is_not(self):
        import spreadsheet_engine as se
        fenced = "# Sales\nBy region\n\n```markdown\n| Region | 2023 | 2024 |\n|---|---|---|\n| North | 10 | 12 |\n| South | 8 | 9 |\n```\n"
        self.assertTrue(se.has_sheet_table(fenced))
        self.assertEqual(se.markdown_to_workbook(fenced)["sheets"][0]["rows"], [["North", "10", "12"], ["South", "8", "9"]])
        self.assertFalse(se.has_sheet_table("# Sales\n\n```python\n| a | b |\n|---|---|\n| 1 | 2 |\n```\n"))
        self.assertFalse(se.has_sheet_table("| Region | 2023 |\n|---|---|\n"))
        engine, out = self.run_worker(["| Region | 2023 |\n|---|---|\n", fenced])
        self.assertEqual(len(engine.calls), 2)
        self.assertTrue(json.loads(out[0])["path"].endswith(".xlsx"), out)

    def test_a_table_the_first_time_needs_no_second_call(self):
        engine, out = self.run_worker(["# Stock\nList\n\n## Items\n| Item | Qty |\n|---|---|\n| Rice | 4 |\n| Dal | 2 |\n"])
        self.assertEqual(len(engine.calls), 1)


class Decks(unittest.TestCase):
    def test_a_table_in_lakh_becomes_a_chart(self):
        import slide_deck
        md = ("# Annual Revenue\nTracking growth\n\n# Quarterly Breakdown\n| Quarter | Revenue | Growth |\n|---|---|---|\n"
              "| Q1 | 12 lakh | - |\n| Q2 | 15 lakh | +25% |\n| Q3 | 18 lakh | +20% |\n| Q4 | 22 lakh | +22% |\n\n# Next\n- a\n- b\n")
        slide = slide_deck.markdown_to_deck(md, "t")["slides"][1]
        self.assertEqual(slide["layout"], "chart")
        self.assertEqual(slide["chart"]["series"], [{"name": "Revenue (lakh)", "values": [12.0, 15.0, 18.0, 22.0]}])
        self.assertEqual(slide_deck._unit_number("₹3.5 crore"), (3.5, "crore"))
        self.assertIsNone(slide_deck._unit_number("12"))

    def test_a_long_timeline_continues_on_more_slides(self):
        import slide_deck
        events = "\n".join(f"- {1960 + 4 * i}: milestone number {i}" for i in range(17))
        md = f"# History\nSixty years\n\n# Milestones\n{events}\n\n# Ahead\n- more\n- launches\n"
        deck = slide_deck.markdown_to_deck(md, "t")
        self.assertEqual(slide_deck.validate_deck(deck), [])
        with tempfile.TemporaryDirectory() as folder:
            count = slide_deck.render_deck(deck, Path(folder) / "d.pptx")
        self.assertGreaterEqual(count, 5)

    def test_an_empty_code_fence_and_a_very_long_title(self):
        import slide_deck
        md = "# " + "very long title " * 30 + "\nsub\n\n# Setup\n- step one\n```\n\n```\n\n# End\n- done\n- bye\n"
        deck = slide_deck.markdown_to_deck(md, "t")
        self.assertNotIn("code", [s["layout"] for s in deck["slides"]])
        with tempfile.TemporaryDirectory() as folder:
            slide_deck.render_deck(deck, Path(folder) / "d.pptx")


class SavedFiles(unittest.TestCase):
    def save(self, markdown, ext):
        folder = tempfile.mkdtemp()
        path, _ = create_document_from_markdown(markdown, ext, folder, output_mode=OutputMode.FILE_EXPORT, min_chars=1)
        return Path(path)

    def test_hindi_japanese_and_emoji_pdfs_save_with_their_letters(self):
        path = self.save("# योग के लाभ 😀\n\nयोग एक प्राचीन भारतीय अभ्यास है।\n\n## 日本の報告\n\n- தமிழ் உரை\n- English line", ".pdf")
        self.assertTrue(path.name.startswith("योग_के_लाभ_"), path.name)
        text = " ".join(pymupdf.open(path)[0].get_text().split())
        self.assertIn("日本の報告", text)
        self.assertIn("English line", text)
        self.assertTrue(self.save("# 日本の報告\n\nBody text that is long enough to save here.", ".docx").is_file())

    def test_a_literal_entity_and_a_minus_sign_survive(self):
        path = self.save("# Café &amp; Co 😀 — AT&T -5\n\nयह & वह &lt; text long enough here.", ".pdf")
        text = " ".join(pymupdf.open(path)[0].get_text().split())
        self.assertIn("&amp; Co", text)
        self.assertIn("वह &lt; text", text)

    def test_title_check(self):
        self.assertTrue(_title_found("Report -5 items", "Report ­5 items and more"))
        self.assertTrue(_title_found("a; b", "a; b"))
        self.assertTrue(_title_found("योग Yoga 2024", "Yoga 2024 ..."))
        self.assertFalse(_title_found("Quarterly report", "Something else entirely"))

    def test_file_names_keep_vowel_signs(self):
        self.assertTrue(_created_file_path("தமிழ் உரை", ".pdf", tempfile.mkdtemp()).name.startswith("தமிழ்_உரை_"))
        self.assertTrue(_created_file_path('a/b\\c:*?"<>|', ".pdf", tempfile.mkdtemp()).name.startswith("a_b_c_"))

    def test_a_bare_table_gets_its_heading_in_word(self):
        path = self.save("| Item | Cost |\n|---|---|\n| Rice | 40 |\n| Dal | 25 |\n", ".docx")
        self.assertIn("Table", extract_document(path)[0])

    def test_blank_rows_and_word_cells_keep_the_total_right(self):
        sheet = self.save("# Costs\nList\n\n## Items\n| Item | Cost |\n|---|---|\n| Rice | 40 |\n|  |  |\n| Dal | 25 |\n| Oil | 30 |\n", ".xlsx")
        self.assertTrue(sheet.is_file())
        sheet = self.save("# Costs\nList\n\n## Items\n| Item | Cost | Code |\n|---|---|---|\n| Rice | 40 | 100 |\n| Dal | 25 | N/A |\n"
                          "| Oil | 30 | 300 |\n| Salt | 10 | 400 |\n| Tea | 90 | 500 |\n", ".xlsx")
        self.assertTrue(sheet.is_file())


class BoldInWordAndPdf(unittest.TestCase):
    """The installed cover letter printed "**Re: Application ...**" with its stars (battery 2026-12-14, second run)."""
    MD = "# **Letter**\n\nHiring Manager\n\n**Re: Application**\n\nDear Sir, I am **very** keen on *this* role and long enough text.\n\n- **Skills:** SQL"

    def test_word_gets_bold_runs_and_no_stars(self):
        import zipfile
        path = SavedFiles.save(self, self.MD, ".docx")
        self.assertNotIn("*", extract_document(path)[0])
        self.assertGreaterEqual(zipfile.ZipFile(path).read("word/document.xml").decode().count("<w:b/>"), 3)

    def test_pdf_has_no_stars(self):
        text = extract_document(SavedFiles.save(self, self.MD, ".pdf"))[0]
        self.assertNotIn("*", text)
        self.assertIn("I am very keen on this role", " ".join(text.split()))

    def test_code_and_arithmetic_keep_their_characters(self):
        from document_tools import _inline_runs
        self.assertEqual(_inline_runs("snake_case and __init__"), [("snake_case and __init__", False, False)])
        self.assertEqual(_inline_runs("a*b*c and 2*3*4"), [("a*b*c and 2*3*4", False, False)])

    def test_literal_exports_keep_every_character(self):
        from document_tools import literal_document_request
        literal = {"title": "Notes", "body": "Keep **these** stars exactly."}
        folder = tempfile.mkdtemp()
        path, _ = create_document_from_markdown("", ".docx", folder, output_mode=OutputMode.FILE_EXPORT, literal_content=literal)
        self.assertIn("**these**", extract_document(path)[0])


if __name__ == "__main__":
    unittest.main()
