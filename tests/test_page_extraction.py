"""Page extraction keeps table structure, schema.org data, spec lists and PDF tables (fixtures are synthetic)."""
import hashlib
import json
import unittest

from research_network import extract_page, jsonld_lines, table_lines


def page(body, kind='text/html; charset=utf-8', url='https://cars.example.test/ev/specs'):
    data = body.encode('utf-8') if isinstance(body, str) else body
    return {'url': url, 'headers': {'content-type': kind}, 'body': data, 'sha256': hashlib.sha256(data).hexdigest()}


SPEC_PAGE = """<html><head><title>Volta EV specifications</title>
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"WebPage","name":"ignored"},
 {"@type":"Car","name":"Volta EV Long Range","brand":{"@type":"Brand","name":"Volta"},"vehicleModelDate":"2025",
  "offers":{"@type":"Offer","price":"1749000","priceCurrency":"INR"},
  "additionalProperty":[{"@type":"PropertyValue","name":"Battery capacity","value":45,"unitText":"kWh"}]}]}</script>
<script>var ignore = "<td>99 kWh</td>";</script></head><body><nav>Home | Cars</nav>
<p>The Volta EV comes in two battery sizes.</p>
<table><caption>Battery and charging</caption>
<tr><th></th><th>Medium Range</th><th>Long Range 45</th></tr>
<tr><td>Battery capacity</td><td>30 kWh</td><td>45 kWh</td></tr>
<tr><td>DC fast charging (10-80%)</td><td>56 min</td><td>40 min</td></tr>
<tr><td>Safety rating</td><td colspan="2">5-star Bharat NCAP</td></tr>
</table>
<table><tr><td>Warranty</td><td><table><tr><td>Battery</td><td>8 years / 1,60,000 km</td></tr></table></td></tr></table>
<dl><dt>Boot space</dt><dd>350 litres</dd></dl>
</body></html>"""


class TitleTests(unittest.TestCase):
    def test_titles_of_drawings_do_not_join_the_page_title(self):
        result = extract_page(page('<html><head><title>Final result: Spain 1-0</title></head><body><svg><title>Search</title></svg><button><svg><title>Toggle Menu</title></svg></button>'
                                   '<p>Spain won the final after extra time; the substitute scored the only goal of the match in the second half of it.</p></body></html>'))
        self.assertEqual(result['title'], 'Final result: Spain 1-0')
        self.assertNotIn('Toggle Menu', result['text'])


class TableExtractionTests(unittest.TestCase):
    def setUp(self):
        self.result = extract_page(page(SPEC_PAGE))
        self.text = self.result['text']

    def test_each_value_keeps_its_row_and_column(self):
        self.assertIn('Battery capacity — Medium Range: 30 kWh; Long Range 45: 45 kWh', self.text)
        self.assertIn('DC fast charging (10-80%) — Medium Range: 56 min; Long Range 45: 40 min', self.text)
        self.assertIn('Table: Battery and charging', self.text)

    def test_spanning_cell_applies_to_each_column(self):
        self.assertIn('Safety rating — Medium Range: 5-star Bharat NCAP; Long Range 45: 5-star Bharat NCAP', self.text)

    def test_nested_table_stays_inside_its_cell(self):
        self.assertIn('Warranty: Battery: 8 years / 1,60,000 km', self.text)

    def test_definition_list_pairs(self):
        self.assertIn('Boot space\n: 350 litres'.replace('\n', ''), self.text.replace('\n', ''))

    def test_jsonld_product_facts_and_scripts_are_not_text(self):
        self.assertIn('Structured data for Volta EV Long Range:', self.text)
        self.assertIn('price: INR 1749000', self.text)
        self.assertIn('Battery capacity: 45 kWh', self.text)
        self.assertIn('vehicle model date: 2025', self.text)
        self.assertNotIn('99 kWh', self.text)
        self.assertNotIn('ignored', self.text)
        self.assertEqual(self.result['extraction'], {'method': 'html', 'tables': 2, 'structured': 1})

    def test_malformed_jsonld_is_ignored(self):
        self.assertEqual(jsonld_lines('{"@type":"Product", broken'), [])
        self.assertEqual(jsonld_lines('[1, "x", null]'), [])

    def test_two_column_and_headerless_tables(self):
        self.assertEqual(table_lines([['Range', '465 km'], ['Motor', '106 kW']]), ['Range: 465 km', 'Motor: 106 kW'])
        self.assertEqual(table_lines([['Range', '465 km', '489 km']]), ['Range — 465 km; 489 km'])


class PdfExtractionTests(unittest.TestCase):
    def test_pdf_text_and_table_rows_are_read_with_page_numbers(self):
        import pymupdf as fitz
        document = fitz.open()
        sheet = document.new_page()
        sheet.insert_text((72, 72), 'Volta EV brochure: technical data')
        rows = [('Specification', 'Medium Range', 'Long Range'), ('Battery', '30 kWh', '45 kWh'), ('Range (MIDC)', '325 km', '489 km')]
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                x, y = 72 + c * 150, 120 + r * 24
                sheet.draw_rect(fitz.Rect(x, y, x + 150, y + 24))
                sheet.insert_text((x + 4, y + 16), value)
        body = document.tobytes()
        result = extract_page(page(body, 'application/pdf', 'https://cars.example.test/brochure.pdf'))
        self.assertEqual(result['sourceType'], 'pdf')
        self.assertIn('[Page 1]', result['text'])
        self.assertIn('technical data', result['text'])
        self.assertIn('Battery — Medium Range: 30 kWh; Long Range: 45 kWh', result['text'])
        self.assertEqual(result['extraction']['method'], 'pdf')
        self.assertGreaterEqual(result['extraction']['tables'], 1)

    def test_broken_pdf_is_a_clear_error(self):
        from research_network import ResearchError
        with self.assertRaises(ResearchError):
            extract_page(page(b'%PDF-1.7 not really a pdf', 'application/pdf'))


if __name__ == '__main__':
    unittest.main()
