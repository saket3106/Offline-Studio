"""Spreadsheet analysis (2026-12-01, "code interpreter"): an attached CSV/XLSX is loaded as a table and the chat's
calculator computes over every row with bounded native helpers. No model, no network; files are temporary."""
import tempfile
import unittest
import zipfile
from pathlib import Path

from code_engine import run_calculation
from document_tools import is_table, read_table, table_prompt, table_question
from tool_registry import CalculatorTool, ToolRegistry

SOURCE = Path(__file__).resolve().parents[1]

WORKBOOK = ('<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Orders" sheetId="1" r:id="rId1"/></sheets></workbook>')
RELS = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
STRINGS = ('<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
           '<si><t>City</t></si><si><t>Units</t></si><si><t>Note</t></si><si><t>Pune</t></si><si><t>Delhi</t></si></sst>')
# Row 3 has no B cell: its Note must stay in column C (the text extractor shifts it left).
SHEET = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
         '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
         '<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2"><v>12</v></c></row>'
         '<row r="3"><c r="A3" t="s"><v>4</v></c><c r="C3" t="inlineStr"><is><t>late</t></is></c></row>'
         '<row r="4"><c r="A4" t="s"><v>3</v></c><c r="B4"><v>8.5</v></c></row>'
         '</sheetData></worksheet>')


class TableAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def csv(self, text, name='sales.csv'):
        path = self.dir / name
        path.write_text(text, encoding='utf-8')
        return path

    def test_csv_numbers_currency_and_blank_rows(self):
        path = self.csv('Region,Product,Sales\nWest,Pens,"1,200.50"\nEast,Pens,300\n,,\nWest,Ink,$50\nEast,Paper,(20)\n')
        table = read_table(path)
        self.assertEqual(table['columns'], ['Region', 'Product', 'Sales'])
        self.assertEqual(table['numeric'], ['Sales'])
        self.assertEqual(len(table['rows']), 4)
        self.assertEqual([r['Sales'] for r in table['rows']], [1200.5, 300, 50, -20])
        self.assertTrue(is_table(path))

    def test_semicolon_csv_and_duplicate_headers(self):
        table = read_table(self.csv('a;a;\n1;2;x\n3;4;y\n'))
        self.assertEqual(table['columns'], ['a', 'a 2', 'Column 3'])
        self.assertEqual(table['numeric'], ['a', 'a 2'])

    def test_xlsx_keeps_cells_in_their_own_columns(self):
        path = self.dir / 'orders.xlsx'
        with zipfile.ZipFile(path, 'w') as package:
            package.writestr('xl/workbook.xml', WORKBOOK)
            package.writestr('xl/_rels/workbook.xml.rels', RELS)
            package.writestr('xl/sharedStrings.xml', STRINGS)
            package.writestr('xl/worksheets/sheet1.xml', SHEET)
        table = read_table(path)
        self.assertEqual(table['sheet'], 'Orders')
        self.assertEqual(table['rows'][1], {'City': 'Delhi', 'Units': None, 'Note': 'late'})
        run = run_calculation("sum_by('city', 'Units')", table=table)
        self.assertTrue(run.success, run.error_message)
        self.assertEqual(run.stdout.strip(), "{'Pune': 20.5}")

    def test_helpers_answer_exactly_over_large_sheets(self):
        table = {'name': 'big.csv', 'columns': ['k', 'v'], 'numeric': ['v'],
                 'rows': [{'k': f'g{i % 3}', 'v': i} for i in range(100000)]}
        cases = {"total('v')": str(float(sum(range(100000)))),
                 "count(where=('k', '==', 'G1'))": '33333',
                 "count(where=[('k', '==', 'g1'), ('v', '>=', 99990)])": '3',
                 "row_count": '100000',
                 "top('v', 1)[0]['v']": '99999',
                 "x = average('v')\nprint(f'{x:.1f}')": '49999.5'}
        for code, expected in cases.items():
            with self.subTest(code=code):
                run = run_calculation(code, table=table)
                self.assertTrue(run.success, run.error_message)
                self.assertEqual(run.stdout.strip(), expected)
        bad = run_calculation("total('missing')", table=table)
        self.assertFalse(bad.success)
        self.assertIn('Columns: k, v', bad.error_message)
        self.assertFalse(run_calculation("count(where=('k', 'like', 'x'))", table=table).success)
        self.assertFalse(run_calculation("open('x')", table=table).success)  # still no files or imports

    def test_the_chat_calculator_uses_the_attached_table(self):
        table = read_table(self.csv('Team,Points\nA,3\nB,5\nA,4\n'))
        tool = ToolRegistry(table=table).get_tool('calculator')
        self.assertIn('Table helpers', tool.description)
        self.assertIn('Team, Points', tool.description)
        self.assertEqual(tool.execute(expression="sum_by('Team', 'Points')"), "Output:\n{'A': 7.0, 'B': 5.0}")
        self.assertNotIn('Table helpers', CalculatorTool().description)  # no sheet: the usual calculator
        self.assertEqual(CalculatorTool().execute(expression='2+3'), 'Result: 5')

    def test_questions_and_prompt(self):
        for text in ('What is the total revenue?', 'How many orders came from Pune?', 'Which city sold the most?',
                     'average units per region'):
            self.assertTrue(table_question(text), text)
        for text in ('Summarize this sheet', 'Who wrote this?', 'Translate the headers to Hindi',
                     'Explain each column', 'Written by whom?'):
            self.assertFalse(table_question(text), text)
        prompt = table_prompt(read_table(self.csv('Team,Points\nA,3\n')))
        self.assertIn('Team (text), Points (number)', prompt)
        self.assertIn('call the calculator', prompt)

    def test_document_answers_are_wired_to_the_table(self):
        text = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn("table=getattr(self,'table',None))", text)
        self.assertIn("if table is not None:chat_worker.table=table", text)
        self.assertIn("if table_question(self.text):analysis['calculator_first']=True", text)
        self.assertIn("relevant_tools=list(dict.fromkeys((relevant_tools or [])+['calculator']))", text)


if __name__ == '__main__':
    unittest.main()
