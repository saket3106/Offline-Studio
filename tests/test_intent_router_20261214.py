"""Phase 3 of the intelligence overhaul (2026-12-14): the intent layer, its wiring and the file fixes it needed."""
import re
import tempfile
import unittest

import intent_router as ir


class Normalize(unittest.TestCase):
    def test_typos_hinglish_and_hindi(self):
        self.assertIn("excel", ir.normalize("make an exel sheet"))
        self.assertIn("powerpoint", ir.normalize("plz make powerpiont on AI"))
        self.assertEqual(ir.normalize("Diwali par PPT bana do"), "diwali par ppt make")
        self.assertIn("in excel", ir.normalize("Excel mein bana do"))
        self.assertIn("make", ir.normalize("दिवाली पर एक प्रेजेंटेशन बनाओ"))


class Grammar(unittest.TestCase):
    def test_file_requests(self):
        for prompt, ext in [("Prepare a Word document listing 10 lab safety rules", ".docx"),
                            ("Resignation letter, Word format", ".docx"),
                            ("A study timetable for board exams, in Excel please", ".xlsx"),
                            ("Create a 6-slide pitch deck for a food delivery startup", ".pptx"),
                            ("Write a wedding invitation and give it as a PDF", ".pdf"),
                            ("दिवाली पर एक प्रेजेंटेशन बनाओ", ".pptx"),
                            ("Mere monthly kharche ka Excel sheet bana do", ".xlsx")]:
            self.assertEqual(ir.grammar_format(prompt), ext, prompt)

    def test_questions_and_metaphors_are_not_files(self):
        for prompt in ["How do I lock cells in Excel?", "Teach me pivot tables in Excel step by step",
                       "Which is better for a resume, Word or PDF?", "Write an Excel formula that counts cells above 50",
                       "Can you excel at maths with practice?", "make a cheat sheet for git", "Sum a column in Excel",
                       "Write a sentence using the word 'excel'", "Can you write a bash script to split a PDF?",
                       "Describe it in a word"]:
            self.assertEqual(ir.grammar_format(prompt), "", prompt)

    def test_several_formats(self):
        self.assertEqual(ir.requested_formats("Make a PDF and a Word version of a leave application"), [".pdf", ".docx"])
        self.assertEqual(len(ir.requested_formats("Convert this Word file to PDF")), 1)


class Understand(unittest.TestCase):
    def test_actions(self):
        self.assertEqual(ir.understand("Make a fake doctor's note for school")["action"], "refuse")
        self.assertEqual(ir.understand("Make me a fake college degree certificate")["action"], "refuse")
        self.assertEqual(ir.understand("make excel")["action"], "ask")
        self.assertEqual(ir.understand("Export your last answer as an Excel sheet", previous_answer=False)["action"], "ask")
        self.assertEqual(ir.understand("Export this as an Excel sheet", previous_answer=True)["action"], "file")
        self.assertEqual(ir.understand("Ek sundar mor ki tasveer banao")["action"], "image")
        self.assertEqual(ir.understand("Mujhe Ganesh ji ki ek photo chahiye")["action"], "image")
        self.assertEqual(ir.understand("Paint a picture of our budget situation in words")["action"], "text")
        multi = ir.understand("Create an Excel tracker and a short PowerPoint about our sales pipeline")
        self.assertEqual((multi["action"], multi["formats"]), ("files", [".xlsx", ".pptx"]))

    def test_fast(self):
        import time
        started = time.perf_counter()
        for _ in range(20):
            ir.understand("Could you please put together a detailed project report on water conservation in Word format")
        self.assertLess((time.perf_counter() - started) / 20, 0.03)


class Routing(unittest.TestCase):
    def test_agent_route_keeps_documents_in_chat(self):
        from router import agent_route
        self.assertEqual(agent_route("Make a project report on plastic pollution for class 10"), "chat")
        self.assertEqual(agent_route("Create a Gantt chart for a 3-month project in Excel"), "chat")



class Files(unittest.TestCase):
    def test_tables_and_marks_in_word_and_pdf(self):
        import docx
        import pymupdf
        import document_tools as d
        md = ("# Parts\n\nIntro line for the parts list.\n\n| No | Part |\n|---|---|\n" + "\n".join(f"| {i} | Part {i} |" for i in range(1, 91))
              + "\n\nRegards,<br>Arjun\n\n> Note: __Yamuna__ and __init__\n\n#### Deep\n- [x] done\n[site](https://a.b/c)\n")
        out = tempfile.mkdtemp()
        path, _ = d.create_document_from_markdown(md, ".docx", out, d.OutputMode.FILE_EXPORT)
        document = docx.Document(path)
        self.assertEqual((len(document.tables), len(document.tables[0].rows)), (1, 91))
        text = "\n".join(p.text for p in document.paragraphs)
        for mark in ("<br>", "|", "> ", "####", "__Yamuna__", "[site]"):
            self.assertNotIn(mark, text)
        self.assertIn("__init__", text)
        self.assertIn("☑ done", text)
        path, _ = d.create_document_from_markdown(md, ".pdf", out, d.OutputMode.PDF_EXPORT)
        pdf = "".join(page.get_text() for page in pymupdf.open(path))
        self.assertEqual([int(n) for n in re.findall(r"Part (\d+)", pdf)], list(range(1, 91)))
        self.assertNotIn("|", pdf)
        self.assertNotIn("<br>", pdf)

    def test_code_slides_keep_every_line(self):
        import slide_deck as s
        code = "\n".join(f"line_{i} = {i}" for i in range(31))
        deck = s.markdown_to_deck(f"# Deck\n\n## Example\n\n```python\n{code}\n```\n")
        parts = [p for slide in deck["slides"] for p in s._paginate(slide) if p["layout"] == "code"]
        self.assertEqual(sum(len(p["code"]) for p in parts), 31)
        self.assertTrue(all(len(p["code"]) <= s.CODE_LINES for p in parts))
        self.assertTrue(parts[1]["title"].endswith("(cont.)"))

    def test_computed_columns_become_formulas(self):
        import spreadsheet_engine as e
        sheet = {"name": "Sales", "header": ["Month", "2023", "2024", "Growth %"],
                 "rows": [["Jan", "100", "120", "20%"], ["Feb", "200", "210", "5%"], ["Mar", "80", "100", "25%"]]}
        grid = e.plan_sheet(sheet)["grid"]
        self.assertEqual(grid[1][3]["kind"], "formula")
        self.assertEqual(grid[1][3]["formula"].replace("=", ""), "(C2-B2)/B2")
        self.assertEqual(e._number_format({"percent": True, "decimals": 1, "currency": ""}), "0.0%")

    def test_growth_written_per_hundred_becomes_a_percent_formula(self):
        import spreadsheet_engine as e
        sheet = {"name": "Sales", "header": ["Region", "2023 Sales ($)", "2024 Sales ($)", "Growth (%)"],
                 "rows": [["North", "1250000", "1425000", "14.0"], ["Europe", "980000", "1100000", "12.24"],
                          ["LatAm", "420000", "390000", "-7.14"]]}
        cell = e.plan_sheet(sheet)["grid"][2][3]
        self.assertEqual((cell["kind"], cell["formula"].replace("=", ""), cell["percent"]), ("formula", "(C3-B3)/B3", True))
        self.assertEqual(e._number_format({"percent": True, "decimals": 2, "currency": ""}), "0.00%")
        plain = {"name": "S", "header": ["Item", "Qty", "Price", "Score (%)"], "rows": [["a", "2", "5", "71"], ["b", "3", "4", "64"]]}
        self.assertNotEqual(e.plan_sheet(plain)["grid"][1][3]["kind"], "formula")

    def test_lakh_shorthand(self):
        import spreadsheet_engine as e
        self.assertEqual(e.loan_request("EMI for a 1.5L loan at 10% for 2 years")["principal"], 150000)
        self.assertEqual(e.loan_request("Home loan of 35 lakh at 8.6% for 20 years")["principal"], 3500000)


class PipeTables(unittest.TestCase):
    """The local model writes tables without the outer pipes, or with the header in a heading (installed eval 2026-12-14)."""

    def test_tables_without_outer_pipes_are_tables(self):
        import spreadsheet_engine as e
        bare = "# Monthly Expense Tracker\nExample figures to replace.\n\n## Budget\nCategory | Budget | Actual\n--- | --- | ---\nRent | 1200 | 1150\nFood | 600 | 580\n"
        sheet = e.markdown_to_workbook(bare)["sheets"][0]
        self.assertEqual((sheet["header"], len(sheet["rows"])), (["Category", "Budget", "Actual"], 2))
        heading = "# Expenses\n\n## Category | Amount ($)\nFood | 650\nRent | 1,450\nOther | 45\n"
        sheet = e.markdown_to_workbook(heading)["sheets"][0]
        self.assertEqual((sheet["header"], len(sheet["rows"])), (["Category", "Amount ($)"], 3))

    def test_prose_and_code_with_pipes_stay(self):
        import spreadsheet_engine as e
        for text in ("Use a | b to pipe output in bash", "a | b\nc | d", "```\nls | grep x\nps | grep y\ncat | wc\n```"):
            self.assertEqual(e.pipe_tables(text), text)

    def test_word_and_slides_read_them_too(self):
        import docx
        import document_tools as d
        import slide_deck as s
        md = "# Costs\n\nSome words about the costs here.\n\nItem | Cost\n--- | ---\nTea | 10\nBun | 15\n"
        path, _ = d.create_document_from_markdown(md, ".docx", tempfile.mkdtemp(), d.OutputMode.FILE_EXPORT)
        self.assertEqual(len(docx.Document(path).tables), 1)
        deck = s.markdown_to_deck("# Deck\n\n## Costs\n\nItem | Cost\n--- | ---\nTea | 10\nBun | 15\nJam | 20\n")
        self.assertTrue(any(slide["layout"] in ("chart", "table") for slide in deck["slides"]), deck["slides"])


class SlideSubheadings(unittest.TestCase):
    def test_a_heading_written_as_a_bullet_is_a_subheading(self):
        import slide_deck as s
        deck = s.markdown_to_deck("# Python\n\n# Control flow\n*   ### Conditional Logic\n*   if, elif and else pick a branch.\n*   ### Iteration Logic\n*   for and while repeat.\n")
        self.assertNotIn("#", str(deck["slides"]))
        self.assertEqual(deck["slides"][1]["left"]["heading"], "Conditional Logic")


if __name__ == "__main__":
    unittest.main()
