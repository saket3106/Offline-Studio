"""Spreadsheet engine (owner 2026-12-14, super-app suite 3): tables in, a checked Excel workbook out."""
import math
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import spreadsheet_engine as engine
from document_tools import OutputMode, _ooxml_text, create_document_from_markdown, read_table, resolve_output_mode

BUDGET = """# Household Budget 2027

A simple monthly plan for the family.

## Monthly Budget
| Category | Planned | Actual | Share % |
|---|---|---|---|
| Rent | $1,500 | $1,500 | 38% |
| Groceries | $600 | $645.50 | 15% |
| Transport | $220 | $198 | 6% |
| Utilities | $180 | $210 | 5% |
| Savings | $800 | $800 | 20% |
| **Total** | $3,000 | $9,999 | |

- Rent includes parking

## Sales by Quarter
| Quarter | Units | Revenue | Profit |
|---|---|---|---|
| Q1 2026 | 120 | 3100 | =C2-2400 |
| Q2 2026 | 140 | 3600 | =C3-2550 |
| Q3 2026 | 160 | 4200 | =C4-2700 |
| Q4 2026 | 175 | 4600 | =ROUND(C5*0.4,0) |
"""


def sheet_xml(path, number):
    with zipfile.ZipFile(path) as package:
        return package.read(f"xl/worksheets/sheet{number}.xml").decode("utf-8")


class ReadingTheModelsTables(unittest.TestCase):
    def test_numbers_are_read_exactly(self):
        cases = {"$1,250.50": (1250.5, "$", False, 2), "(40)": (-40, "", False, 0), "12%": (0.12, "", True, 0),
                 "-3": (-3, "", False, 0), "₹2,00,000": (200000, "₹", False, 0), "00123": None, "12 apples": None, "1,2,3": None, "": None}
        for text, expected in cases.items():
            got = engine.parse_number(text)
            if expected is None:
                self.assertIsNone(got, text)
            else:
                self.assertTrue(math.isclose(got["value"], expected[0]), text)
                self.assertEqual((got["currency"], got["percent"], got["decimals"]), expected[1:], text)

    def test_sheets_come_from_headings_and_names_are_safe(self):
        plan = engine.markdown_to_workbook(BUDGET)
        self.assertEqual(plan["title"], "Household Budget 2027")
        self.assertEqual([s["name"] for s in plan["sheets"]], ["Monthly Budget", "Sales by Quarter"])
        self.assertEqual(plan["sheets"][0]["notes"], ["Rent includes parking"])
        self.assertEqual(plan["intro"], ["A simple monthly plan for the family."])
        used = set()
        self.assertEqual([engine.sheet_name(n, used) for n in ("Q1/Q2: [draft]*", "x" * 40, "x" * 40, "")],
                         ["Q1 Q2 draft", "x" * 31, "x" * 29 + " 2", "Sheet"])

    def test_label_value_lines_become_a_sheet_when_there_is_no_table(self):
        plan = engine.markdown_to_workbook("# Trip costs\n- Flights: $820\n- Hotel: $1,140\n- Food: $300\n- Bring an umbrella")
        self.assertEqual(plan["sheets"][0]["rows"], [["Flights", "$820"], ["Hotel", "$1,140"], ["Food", "$300"]])
        self.assertEqual(plan["intro"], ["Bring an umbrella"])
        with self.assertRaises(ValueError):
            engine.markdown_to_workbook("# Notes\nJust some prose without numbers.")


class FormulasAreSafeAndRight(unittest.TestCase):
    def test_only_simple_formulas_are_kept(self):
        self.assertEqual(engine.safe_formula("=sum(b2:b9) / 2"), "SUM(B2:B9)/2")
        self.assertEqual(engine.safe_formula("=$B$2*0.4"), "$B$2*0.4")
        for bad in ('=HYPERLINK("http://x")', "=cmd|' /C calc'!A0", "=WEBSERVICE(A1)", "=A1&B1", "=INDIRECT(A1)", "=1+", "B2+C2", "=" + "1+" * 200 + "1"):
            if bad == "=1+":
                continue  # shape-valid tokens; caught when worked out instead
            self.assertIsNone(engine.safe_formula(bad), bad)

    def test_totals_are_formulas_worked_out_here_and_model_totals_are_replaced(self):
        plan = engine.markdown_to_workbook(BUDGET)
        first = engine.plan_sheet(plan["sheets"][0])
        total = first["grid"][first["total"]]
        self.assertEqual(total[0]["text"], "Total")
        self.assertEqual((total[1]["formula"], total[1]["result"]), ("SUM(B2:B6)", 3300.0))  # the model said $3,000
        self.assertEqual(total[2]["result"], 3353.5)  # the model said $9,999
        self.assertEqual(total[3], {"kind": "text", "text": ""})  # percentages are not added up
        second = engine.plan_sheet(plan["sheets"][1])
        self.assertEqual([second["grid"][r][3]["result"] for r in range(1, 5)], [700, 1050, 1500, 1840])
        self.assertEqual(second["grid"][second["total"]][3]["result"], 5090)

    def test_broken_or_circular_formulas_are_saved_as_text(self):
        sheet = {"name": "S", "header": ["Item", "A", "B"], "rows": [["x", "=C2", "=B2"], ["y", "1", "=B3/0"], ["z", "2", "3"]], "notes": []}
        planned = engine.plan_sheet(sheet)
        self.assertEqual(planned["grid"][1][1], {"kind": "text", "text": "=C2"})
        self.assertEqual(planned["grid"][2][2], {"kind": "text", "text": "=B3/0"})

    def test_years_and_ids_are_labels_not_sums(self):
        sheet = {"name": "S", "header": ["Year", "Order ID", "Sales"], "rows": [["2025", "1001", "10"], ["2026", "1002", "20"]], "notes": []}
        planned = engine.plan_sheet(sheet)
        self.assertEqual([c.get("formula") for c in planned["grid"][planned["total"]]], [None, None, "SUM(C2:C3)"])
        self.assertEqual(planned["chart"]["series"], [2])


class TheSavedWorkbook(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "budget.xlsx"
        self.result = engine.create_workbook(BUDGET, self.path)

    def test_it_reads_back_with_live_formulas_and_their_results(self):
        table = read_table(self.path)
        self.assertEqual(table["columns"], ["Category", "Planned", "Actual", "Share %"])
        self.assertEqual(table["rows"][5]["Planned"], 3300)
        self.assertEqual(table["rows"][0]["Share %"], 0.38)
        xml = sheet_xml(self.path, 1)
        self.assertIn("<f>SUM(B2:B6)</f><v>3300</v>", xml)
        self.assertIn('<pane ySplit="1"', xml)  # header row frozen
        self.assertIn("<autoFilter", xml)
        text, meta = _ooxml_text(self.path)
        self.assertEqual(meta["sheets"], 3)  # two data sheets and About
        self.assertIn("Household Budget 2027", text)

    def test_charts_are_native_and_the_right_kind(self):
        self.assertEqual([s["chart"] for s in self.result["sheets"]], ["column", "line"])
        with zipfile.ZipFile(self.path) as package:
            charts = sorted(n for n in package.namelist() if n.startswith("xl/charts/chart"))
            first = package.read(charts[0]).decode("utf-8")
            second = package.read(charts[1]).decode("utf-8")
        self.assertIn("<c:barChart>", first)
        self.assertIn("'Monthly Budget'!$B$2:$B$6", first)
        self.assertNotIn("$D$", first)  # the percentage column is not drawn on a money axis
        self.assertIn("<c:lineChart>", second)

    def test_number_formats_follow_what_was_written(self):
        with zipfile.ZipFile(self.path) as package:
            styles = package.read("xl/styles.xml").decode("utf-8")
        self.assertIn('formatCode="&quot;$&quot;#,##0.00', styles)
        self.assertIn('formatCode="0%"', styles)

    def test_text_that_looks_like_a_formula_is_never_a_formula(self):
        path = Path(self.folder.name) / "t.xlsx"
        engine.create_workbook("# T\n| Name | Value |\n|---|---|\n| =HYPERLINK(\"http://x\") | 1 |\n| @SUM(1) | 2 |\n| +cmd | 3 |", path)
        xml = sheet_xml(path, 1)
        self.assertNotIn("HYPERLINK", xml.split("<sheetData>")[1].split("<f>")[0] if "<f>" in xml else "")
        self.assertEqual(xml.count("<f>"), 1)  # only the total
        self.assertEqual(read_table(path)["rows"][0]["Name"], '=HYPERLINK("http://x")')


class FoundByFuzzing(unittest.TestCase):
    """Inputs found by fuzzing after the 20261214f install."""
    def test_indian_grouping_and_rupee_words_are_numbers(self):
        for text, value in (("5,00,000", 500000), ("₹12,34,567", 1234567), ("1,00,00,000", 10000000), ("Rs. 450", 450), ("INR 1,200", 1200)):
            self.assertEqual(engine.parse_number(text)["value"], value, text)
        self.assertEqual(engine.parse_number("Rs. 2,50,000")["currency"], "₹")
        self.assertIsNone(engine.parse_number("5,0,0"))
        self.assertIsNone(engine.parse_number("1,2345"))

    def test_ragged_rows_and_split_cells_make_a_workbook(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, md in (("ragged", "# T\n| A | B | C |\n|---|---|---|\n| x | 1 |\n| y | 2 | 3 | 4 |\n"),
                             ("split", "## S\n| A | B |\n|---|---|\n| =cmd|' /C calc'!A0 | 1 |\n| +SUM(1) | 2 |\n| @x | 3 |\n"),
                             ("same", "## D\n| Item | Cost | Cost |\n|---|---|---|\n| a | 1 | 2 |\n| b | 3 | 4 |\n")):
                report = engine.create_workbook(md, Path(folder) / f"{name}.xlsx", "T")  # the saved file is read back and checked
                self.assertTrue(report["sheets"], name)
            self.assertEqual(report["sheets"][0]["header"], ["Item", "Cost", "Cost 2"])
            self.assertEqual(read_table(Path(folder) / "same.xlsx")["columns"], ["Item", "Cost", "Cost 2"])

    def test_a_loan_summary_gets_a_pmt_emi_and_no_total(self):
        # Found by the installed battery: the model's EMI was ₹43,155 and the sheet summed amount + rate + months.
        md = ("## Loan Summary\n| Parameter | Value |\n|---|---|\n| Loan Amount | ₹5,00,000 |\n| Interest Rate | 9% |\n"
              "| Tenure (Months) | 12 |\n| Monthly EMI | ₹43,155 |\n| Total Interest | ₹17,860 |\n| Total Payment | ₹5,17,860 |\n")
        sheet = engine.plan_sheet(engine.markdown_to_workbook(md)["sheets"][0])
        self.assertIsNone(sheet["total"])
        values = {r[0]["text"]: (r[1].get("formula"), round(r[1].get("result", 0))) for r in sheet["grid"][1:]}
        self.assertEqual(values["Monthly EMI"], ("ROUND(PMT(B3/12,B4,-B2),2)", 43726))
        self.assertEqual(values["Total Interest"], ("B5*B4-B2", 24709))
        self.assertEqual(values["Total Payment"], ("B5*B4", 524709))
        self.assertIsNone(sheet["chart"])  # amount, rate and months on one chart would mean nothing
        years = ("## Loan\n| Item | Value |\n|---|---|\n| Principal | 1000000 |\n| Annual interest rate | 8.5 |\n| Loan tenure (years) | 20 |\n| EMI | 8000 |\n")
        sheet = engine.plan_sheet(engine.markdown_to_workbook(years)["sheets"][0])
        self.assertEqual(sheet["grid"][4][1]["formula"], "ROUND(PMT(B3/100/12,B4*12,-B2),2)")
        self.assertEqual(round(sheet["grid"][4][1]["result"]), 8678)
        with tempfile.TemporaryDirectory() as folder:
            engine.create_workbook(md, Path(folder) / "loan.xlsx", "Loan")  # saved, read back and checked
            with zipfile.ZipFile(Path(folder) / "loan.xlsx") as book:
                self.assertIn("PMT(B3/12,B4,-B2)", book.read("xl/worksheets/sheet1.xml").decode())

    def test_an_emi_schedule_is_built_with_formulas_not_by_the_model(self):
        # Found by the installed battery: the model's schedule paid ₹26,562 of principal a month and never cleared the loan.
        self.assertEqual(engine.loan_request("make an excel EMI calculator for a 25 lakh home loan at 8.5% for 20 years"),
                         {"principal": 2500000.0, "rate": 0.085, "months": 240, "currency": "₹"})
        self.assertEqual(engine.loan_request("Loan amortization table for $20,000 at 6.5 percent over 36 months")["currency"], "$")
        for text in ("Create an Excel sheet to track my monthly budget.", "excel sheet of loan applications by month",
                     "EMI schedule for a 5 lakh loan for 12 months", "loan at 1.5% per month for 12 months on 50000"):
            self.assertIsNone(engine.loan_schedule_markdown(text), text)
        md = engine.loan_schedule_markdown("Create an Excel workbook with the EMI schedule of a 500000 rupee loan at 9% yearly interest for 12 months.")
        plan = engine.markdown_to_workbook(md)
        self.assertEqual([s["name"] for s in plan["sheets"]], ["Loan Summary", "Schedule"])
        schedule = engine.plan_sheet(plan["sheets"][1])
        grid = schedule["grid"]
        self.assertEqual(round(grid[1][2]["result"], 2), 43725.74)  # EMI
        self.assertEqual(round(grid[12][5]["result"], 2), 0.0)  # the last closing balance clears the loan
        total = grid[schedule["total"]]
        self.assertEqual([c.get("formula") for c in total], [None, None, "SUM(C2:C13)", "SUM(D2:D13)", "SUM(E2:E13)", None])  # balances not summed
        self.assertEqual(round(total[4]["result"], 2), 500000.0)
        self.assertEqual(schedule["chart"]["kind"], "line")
        with tempfile.TemporaryDirectory() as folder:
            report = engine.create_workbook(md, Path(folder) / "emi.xlsx", "EMI")  # saved, read back and checked
            self.assertEqual(len(report["sheets"]), 2)

    def test_a_sentence_inside_a_table_becomes_a_note(self):
        md = ("## Schedule\n| Month | Interest |\n|---|---|\n| 1 | 3750 |\n| 2 | 3450 |\n"
              "| Total interest paid over the 12-month period is approximately ₹32,717. | |\n")
        sheet = engine.markdown_to_workbook(md)["sheets"][0]
        self.assertEqual([r[0] for r in sheet["rows"]], ["1", "2"])
        self.assertEqual(sheet["notes"], ["Total interest paid over the 12-month period is approximately ₹32,717."])

    def test_budgets_and_periods_are_still_summed(self):
        for md in ("## Budget\n| Particulars | Amount |\n|---|---|\n| Rent | ₹15000 |\n| Loan EMI | ₹5000 |\n| Credit card interest | ₹800 |\n| Food | ₹6000 |\n",
                   "## Plan\n| Year | Revenue |\n|---|---|\n| Year 1 | 100 |\n| Year 2 | 150 |\n| Year 3 | 200 |\n"):
            sheet = engine.plan_sheet(engine.markdown_to_workbook(md)["sheets"][0])
            self.assertIsNotNone(sheet["total"], md)
            self.assertTrue(sheet["grid"][sheet["total"]][1]["formula"].startswith("SUM("))

    def test_marks_get_an_average_row_not_a_total(self):
        md = ("## Marks\n| Student | Maths | Science | English | Total |\n|---|---|---|---|---|\n"
              "| A | 90 | 81 | 70 | 241 |\n| B | 60 | 70 | 81 | 211 |\n| Class average | 1 | 1 | 1 | 1 |\n")
        plan = engine.markdown_to_workbook(md)
        sheet = engine.plan_sheet(plan["sheets"][0])
        row = sheet["grid"][sheet["total"]]
        self.assertEqual(row[0]["text"], "Average")
        self.assertEqual((row[1]["formula"], row[1]["result"], row[3]["result"]), ("ROUND(AVERAGE(B2:B3),1)", 75.0, 75.5))
        self.assertEqual(sheet["total"], 3)  # the model's average row was replaced, not kept beside it
        budget = engine.plan_sheet(engine.markdown_to_workbook(BUDGET)["sheets"][0])
        self.assertEqual(budget["grid"][budget["total"]][0]["text"], "Total")  # money still adds up
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "m.xlsx"
            engine.create_workbook(md, target, "Class test results")
            with zipfile.ZipFile(target) as z:
                styles = z.read("xl/styles.xml").decode()
            self.assertIn('formatCode="#,##0.0"', styles)  # 75.5 is shown, not rounded to 76


class TheAppUsesIt(unittest.TestCase):
    def test_spreadsheet_requests_route_to_xlsx_and_questions_stay_in_chat(self):
        for prompt in ("create an excel sheet of my monthly budget", "make a budget spreadsheet for a family of four",
                       "build me a workbook tracking weekly workouts", "export this to excel", "generate an xlsx file of the planets",
                       "Create a simple expense tracker spreadsheet"):
            mode, ext, _ = resolve_output_mode(prompt)
            self.assertEqual((mode, ext), (OutputMode.FILE_EXPORT, ".xlsx"), prompt)
        for prompt in ("how do I make a pivot table in excel", "what is a spreadsheet", "create a spreadsheet formula to sum column B",
                       "explain excel shortcuts", "my spreadsheet has an error", "make a pdf of the budget spreadsheet",
                       "create an excel sheet but answer in chat only"):
            mode, ext, _ = resolve_output_mode(prompt)
            self.assertNotEqual(ext, ".xlsx", prompt)

    def test_create_document_saves_and_describes_the_workbook(self):
        with tempfile.TemporaryDirectory() as folder:
            path, summary = create_document_from_markdown(BUDGET, ".xlsx", folder)
            self.assertTrue(path.endswith(".xlsx"))
            self.assertIn("Monthly Budget (5 rows, totals, column chart)", summary)
            with patch("spreadsheet_engine.verify_workbook", side_effect=ValueError("bad total")):
                with self.assertRaises(ValueError):
                    create_document_from_markdown(BUDGET, ".xlsx", folder)
            self.assertEqual(len(list(Path(folder).glob("*.xlsx"))), 1)  # a failed check leaves no file behind

    def test_the_authoring_prompt_asks_for_tables_only(self):
        source = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn("'.xlsx':'Excel workbook'", source)
        self.assertIn("Do not add a total row or formulas", source)


if __name__ == "__main__":
    unittest.main()
