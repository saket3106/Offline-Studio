"""PDF form filling (owner 2026-12-14, super-app suite 1): fields matched by their printed labels, a checked new copy."""
import tempfile
import unittest
from pathlib import Path

import pymupdf

import pdf_forms
from document_tools import parse_document_command, run_document_command
from pdf_forms import FormAnswer, fill_form, list_fields, match_values, parse_fill_values


def make_form(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 60), "Application form", fontsize=16)

    def add(kind, name, label, y, **extra):
        page.insert_text((50, y + 14), label, fontsize=11)
        widget = pymupdf.Widget()
        widget.field_type = kind
        widget.field_name = name
        widget.rect = pymupdf.Rect(200, y, 200 + extra.pop("width", 250), y + 20)
        for key, value in extra.items():
            setattr(widget, key, value)
        page.add_widget(widget)

    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "Text1", "Full name:", 100)
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "Text2", "Email address:", 140)
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "dob", "Date of birth:", 180, field_label="Date of birth (DD/MM/YYYY)")
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "Text4", "Postcode:", 220, text_maxlen=8)
    add(pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "Check1", "I agree to the terms", 260, width=20)
    add(pymupdf.PDF_WIDGET_TYPE_COMBOBOX, "Country", "Country:", 300, choice_values=["India", "United Kingdom", "Canada"])
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "Text6", "Name of emergency contact:", 340)
    doc.save(path)
    doc.close()


class FormFilling(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.form = Path(self.folder.name) / "application.pdf"
        make_form(self.form)
        self.before = self.form.read_bytes()

    def test_fields_are_listed_with_the_words_printed_beside_them(self):
        fields = {f["name"]: f for f in list_fields(self.form)}
        self.assertEqual(fields["Text1"]["printed"], "Full name")
        self.assertEqual(fields["Check1"]["type"], "checkbox")
        self.assertEqual(fields["Country"]["options"], ["India", "United Kingdom", "Canada"])
        self.assertEqual(fields["dob"]["label"], "Date of birth (DD/MM/YYYY)")
        self.assertEqual(fields["Text4"]["maxlen"], 8)
        with self.assertRaises(FormAnswer) as listed:
            parse_document_command("what fields are in this form?", self.form, 1)
        self.assertIn("This form has 7 fields", str(listed.exception))
        self.assertIn("Full name: text", str(listed.exception))

    def test_values_are_read_from_the_request_without_a_model(self):
        self.assertEqual(parse_fill_values("Fill the form with Full name: Jane Doe; Email: jane@example.com, Country: Canada and check I agree to the terms."),
                         [("I agree to the terms", True), ("Full name", "Jane Doe"), ("Email", "jane@example.com"), ("Country", "Canada")])
        self.assertEqual(parse_fill_values("fill in name as Jane Doe and postcode as SW1A 1AA"), [("name", "Jane Doe"), ("postcode", "SW1A 1AA")])
        self.assertEqual(parse_fill_values("Please fill out this form:\nFull name: J. R. Smith\nDate of birth: 01/02/1990\n"),
                         [("Full name", "J. R. Smith"), ("Date of birth", "01/02/1990")])
        self.assertEqual(parse_fill_values("uncheck the terms box"), [("terms", False)])

    def test_a_fill_request_makes_a_checked_copy_and_leaves_the_original(self):
        command = parse_document_command("Fill the form with Full name: Jane Doe; Email address: jane@example.com; Date of birth: 01/02/1990; "
                                         "Country: united kingdom; check I agree to the terms", self.form, 1)
        self.assertEqual(command["command"], "fill_form")
        self.assertEqual(command["values"]["Text1"], "Jane Doe")  # "Full name" did not go to "Name of emergency contact"
        output, summary = run_document_command(command, self.form, self.folder.name)
        self.assertEqual(self.form.read_bytes(), self.before)
        saved = {f["name"]: f["value"] for f in list_fields(output)}
        self.assertEqual((saved["Text1"], saved["Text2"], saved["dob"], saved["Country"]), ("Jane Doe", "jane@example.com", "01/02/1990", "United Kingdom"))
        self.assertNotIn(saved["Check1"], ("", "Off"))
        self.assertIn("Filled 5 fields on a new copy", summary)
        self.assertIn("Still empty: Postcode, Name of emergency contact.", summary)
        with pymupdf.open(output) as doc:  # the values are drawn, so any viewer shows them
            self.assertIn("Jane Doe", doc[0].get_text("text") + "".join(w.field_value or "" for w in doc[0].widgets()))

    def test_unclear_or_impossible_values_fill_nothing(self):
        fields = list_fields(self.form)
        with self.assertRaises(FormAnswer) as unknown:
            match_values(fields, [("Passport number", "X123")])
        self.assertIn("no field matches “Passport number”", str(unknown.exception))
        self.assertEqual(match_values(fields, [("name", "Jane")]), {"Text1": "Jane"})  # "Full name", not the emergency contact
        # Values whose shape is plain need no "as" or ":", and do not run on into the value before them.
        for text, pairs in (("fill name as Ravi and email ravi@x.org", [("email", "ravi@x.org"), ("name", "Ravi")]),
                            ("Fill: name: Ravi, phone 98765 43210", [("phone", "98765 43210"), ("name", "Ravi")]),
                            ("date of birth 12/03/1990 and email a@b.co", [("date of birth", "12/03/1990"), ("email", "a@b.co")])):
            self.assertEqual(parse_fill_values(text), pairs, text)
        # Found by the installed battery: "tick the terms box" for the checkbox "I agree to the terms".
        self.assertEqual(match_values(fields, parse_fill_values("Please fill in name as Ravi Kumar, email ravi@example.com and tick the terms box.")),
                         {"Text1": "Ravi Kumar", "Text2": "ravi@example.com", "Check1": True})
        phones = [{"name": n, "printed": p, "label": "", "type": "text", "options": [], "value": ""} for n, p in (("a", "Home phone"), ("b", "Work phone"))]
        with self.assertRaises(FormAnswer) as ambiguous:
            match_values(phones, [("phone", "123")])
        self.assertIn("“phone” could be Home phone or Work phone", str(ambiguous.exception))
        for values, message in (({"Country": "France"}, "not one of them"), ({"Text4": "123456789"}, "at most 8 characters"),
                                ({"Check1": "maybe"}, "say yes or no")):
            with self.assertRaises(FormAnswer) as refused:
                fill_form(self.form, values, self.folder.name)
            self.assertIn(message, str(refused.exception))
        self.assertEqual(sorted(p.name for p in Path(self.folder.name).iterdir()), ["application.pdf"])

    def test_other_requests_are_left_to_the_other_routes(self):
        self.assertIsNone(pdf_forms.form_command("complete the summary of this pdf", self.form))
        plain = Path(self.folder.name) / "plain.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((50, 60), "No fields here")
        doc.save(plain)
        doc.close()
        self.assertIsNone(pdf_forms.form_command("complete the summary of this pdf", plain))
        self.assertEqual(parse_document_command("rotate page 1", plain, 1)["command"], "rotate")
        with self.assertRaises(FormAnswer) as flat:
            parse_document_command("fill this form with Name: Jane", plain, 1)
        self.assertIn("no fillable form fields", str(flat.exception))


if __name__ == "__main__":
    unittest.main()
