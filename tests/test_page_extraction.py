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


def read(body, wiki=False, url='https://stones.example.test/page'):
    head = '<title>Stones</title>' + ('<meta name="generator" content="MediaWiki 1.47.0">' if wiki else '')
    return extract_page(page(f'<html><head>{head}</head><body><p>{"A long first paragraph about stones and the people who collect them. " * 2}</p>{body}</body></html>'.encode(), 'text/html', url))['text']


class TableShapeTests(unittest.TestCase):
    """Tables as they are on real pages (2026-12-05): cells over several rows, heads in two lines, group names, footnote marks."""

    def test_a_cell_over_several_rows_belongs_to_each_of_them(self):
        text = read('<table><tr><th>Year</th><th>Town</th><th>Winner</th><th>Score</th></tr>'
                    '<tr><th rowspan="2">2022</th><td>Alder</td><td rowspan="2">Norland</td><td>3-1</td></tr><tr><td>Birch</td><td>2-0</td></tr>'
                    '<tr><td>2026</td><td>Cedar</td><td>Sudria</td><td>1-0</td></tr></table>')
        for line in ('2022 — Town: Alder; Winner: Norland; Score: 3-1', '2022 — Town: Birch; Winner: Norland; Score: 2-0', '2026 — Town: Cedar; Winner: Sudria; Score: 1-0'):
            self.assertIn(line, text)

    def test_a_head_in_two_lines_names_each_column(self):
        text = read('<table><tr><th rowspan="2">Name</th><th colspan="2">Term of office</th><th rowspan="2">Party</th></tr><tr><th>Took office</th><th>Left office</th></tr>'
                    '<tr><td>Ada Stone</td><td>1 May 2019</td><td>2 June 2024</td><td>Green</td></tr></table>')
        self.assertIn('Ada Stone — Term of office Took office: 1 May 2019; Term of office Left office: 2 June 2024; Party: Green', text)

    def test_group_names_and_totals(self):
        text = read('<table><tr><th colspan="2">Model</th><th>Volta S</th><th>Volta L</th></tr><tr><th rowspan="2">Battery</th><td>Capacity</td><td>30 kWh</td><td>45 kWh</td></tr>'
                    '<tr><td>Charging</td><td>50 kW</td><td>70 kW</td></tr></table>'
                    '<table><tr><th>Film</th><th>Year</th><th>Director</th><th>Budget</th></tr><tr><td>Basalt</td><td>2021</td><td>A. Stone</td><td>30</td></tr><tr><td colspan="3">All films</td><td>90</td></tr>'
                    '<tr><th colspan="4">Planned</th></tr><tr><td>Granite</td><td>2027</td><td>B. Stone</td><td></td></tr></table>')
        self.assertIn('Battery – Capacity — Volta S: 30 kWh; Volta L: 45 kWh', text); self.assertIn('Battery – Charging — Volta S: 50 kW; Volta L: 70 kW', text)
        self.assertIn('All films — Budget: 90', text); self.assertIn('\nPlanned\n', text); self.assertIn('Granite — Year: 2027; Director: B. Stone', text)

    def test_a_group_name_without_a_head_row_stays_out_of_the_rows(self):
        text = read('<table><tr><th rowspan="3">Network</th><td>Technology</td><td>GSM / LTE</td></tr><tr><td>2G bands</td><td>GSM 850</td></tr><tr><td>Speed</td><td>HSPA</td></tr></table>')
        self.assertIn('Network — Technology; GSM / LTE\n2G bands — GSM 850\nSpeed — HSPA', text)

    def test_text_between_tags_reads_as_shown(self):
        text = read('<p>It lies in <a>Alder</a>, <a>Norland</a> (<i>NOR</i>). <span>Weight</span><span>30 kg</span> <span>₹</span><span>899</span></p>'
                    '<p>H<sub>2</sub>O, CO<sub>2</sub> and 6.02×10<sup>23</sup>; 5 m<sup>2</sup>; the 21<sup>st</sup> one; a word<sup>1</sup></p>')
        for part in ('It lies in Alder, Norland (NOR).', 'Weight 30 kg ₹899', 'H2O, CO2 and 6.02×10^23; 5 m^2; the 21st one; a word 1'):
            self.assertIn(part, text)

    def test_formulas_are_read_as_tex(self):
        source = ('<p>The radius is <math><mrow><msub><mi>r</mi><mtext>s</mtext></msub><mo>=</mo><mfrac><mrow><mn>2</mn><mi>G</mi><mi>M</mi></mrow><msup><mi>c</mi><mn>2</mn></msup></mfrac><mo>,</mo></mrow></math> where c is fast.</p>'
                  '<p>As TeX: <math><semantics><mrow><mi>E</mi></mrow><annotation encoding="application/x-tex">{\\displaystyle E=mc^{2}}</annotation></semantics></math> and <math alttext="a^2+b^2"><mi>a</mi></math>.</p>'
                  '<p><math><msqrt><mi>x</mi></msqrt><mo>+</mo><munderover><mo>∑</mo><mn>1</mn><mi>n</mi></munderover></math></p>')
        text = read(source)
        for part in (r'The radius is $r_{s} = \frac{2 G M}{c^{2}}$, where c is fast.', 'As TeX: $E=mc^{2}$ and $a^2+b^2$ .', r'$\sqrt{x} + ∑_{1}^{n}$'):
            self.assertIn(part, text)

    def test_encyclopedia_footnotes_and_navigation_are_not_text(self):
        body = ('<div id="toc" class="toc">Contents list</div><p>Alder has 900 people.<sup class="reference" id="r"><a>[12]</a></sup> It is old.<span class="mw-editsection">[edit]</span><span style="display:none">sortvalue</span></p>'
                '<ol class="references"><li>A. Author, Some Book</li></ol><table class="navbox"><tr><td>Other towns</td></tr></table><p>After the box.</p>')
        text = read(body, wiki=True)
        self.assertIn('Alder has 900 people. It is old.', text); self.assertIn('After the box.', text)
        for gone in ('[12]', 'edit', 'sortvalue', 'Some Book', 'Other towns', 'Contents list'):
            self.assertNotIn(gone, text)
        self.assertIn('Some Book', read(body))  # on other sites such names may hold the text itself

    def test_a_match_box_names_both_sides(self):
        found = read(
            "<h2>Final</h2><table><tr><th>Norlund</th><th>2–2 (a.e.t.)</th><th>Esterra</th></tr><tr><td>Vik 12' Dahl 80'</td><td>Report</td><td>Ruiz 45'</td></tr>"
            "<tr><th colspan='3'>Penalties</th></tr><tr><td>Vik Dahl Moe</td><th>3–1</th><td>Ruiz</td></tr></table><p>" + "Played at Lake Stadium. " * 6 + "</p>")
        self.assertIn("Norlund 2–2 (a.e.t.) Esterra (3–1 on penalties)\nNorlund: Vik 12' Dahl 80'; Esterra: Ruiz 45'\nPenalties: Norlund: Vik Dahl Moe; Esterra: Ruiz", found)

    def test_a_bracket_is_read_round_by_round(self):
        # Each side spans two rows, the next round stands beside them, and one cell lies over another: the reader looped for ever (2026-12-05).
        rows = ["<td colspan='2'>Semi-finals</td><td></td><td colspan='2'>Final</td>", "<td rowspan='2'>Norlund</td><td rowspan='2'>3</td><td rowspan='3'></td><td colspan='2' rowspan='2'></td>", "",
                "<td rowspan='2'>Esterra</td><td rowspan='2'>1</td><td rowspan='2'>Norlund</td><td rowspan='2'>0</td>", "", "<td rowspan='2'>Galmora</td><td rowspan='2'>0 (4)</td><td></td><td rowspan='2'>Varnia</td><td rowspan='2'>2</td>", "",
                "<td rowspan='2'>Varnia</td><td rowspan='2'>0 (5)</td><td colspan='3'></td>", ""]
        found = read("<h2>Bracket</h2><table>" + "".join(f"<tr><td></td>{row}</tr>" for row in rows) + "</table><p>" + "The cup was played in summer. " * 6 + "</p>")
        self.assertIn("Semi-finals: Norlund 3 v Esterra 1\nSemi-finals: Galmora 0 (4) v Varnia 0 (5)\nFinal: Norlund 0 v Varnia 2", found)
        draw = read("<table><tr><td colspan='3'>First round</td><td colspan='3'>Second round</td><td colspan='3'>Final</td></tr>" + "".join(
            f"<tr><td>{a}</td><td>6</td><td>{n}</td>{second}</tr>" for n, (a, second) in enumerate([("Aro", ""), ("Bek", "<td>Aro</td><td>6</td><td>6</td>"), ("Cid", "<td>Cid</td><td>2</td><td>3</td><td>Aro</td><td>7</td><td>6</td>"),
                                                                                                  ("Dov", ""), ("Eli", ""), ("Fin", "")])) + "</table><p>" + "A draw of eight players. " * 6 + "</p>")
        self.assertIn("First round: Aro 6 0 v Bek 6 1\nFirst round: Cid 6 2 v Dov 6 3\nFirst round: Eli 6 4 v Fin 6 5\nSecond round: Aro 6 6 v Cid 2 3", draw)

    def test_no_table_can_keep_the_reader_busy(self):
        import random
        import time
        dice = random.Random(5)
        for _ in range(150):
            rows = "".join("<tr>" + "".join(f"<td{dice.choice(['', ' rowspan=%d' % dice.randint(0, 9)])}{dice.choice(['', ' colspan=%d' % dice.randint(0, 20)])}>c{dice.randint(0, 9)}</td>" for _ in range(dice.randint(0, 6))) + dice.choice(["</tr>", "", "</tr></tbody><tbody>"])
                           for _ in range(dice.randint(1, 12)))
            started = time.perf_counter()
            self.assertIn("Closing words", read(f"<table>{rows}</table><p>" + "Closing words of the page. " * 5 + "</p>"))
            self.assertLess(time.perf_counter() - started, 1)

    def test_a_giant_table_does_not_push_the_rest_off_the_page(self):
        rows = "".join(f"<tr><td>Combination {n}</td><td>Group {n % 12} winner meets the runner-up of group {n % 7}, and so on for this row</td><td>{n}</td></tr>" for n in range(390))
        found = extract_page(page(f"<title>Cup</title><table><tr><th>Case</th><th>Pairs</th><th>No</th></tr>{rows}</table><p>The final ended 1–0 at Lake Stadium.</p>"), 20_000)["text"]
        self.assertIn("The final ended 1–0", found)
        self.assertRegex(found, r"\n\[\d+ rows of this table are left out\]\n")
        self.assertIn("Combination 0", found)
        self.assertIn("Combination 389", found)
        self.assertIn("\nWidth: 4 m\n", read("<table><tr><td colspan='100'>Sizes</td></tr><tr><td>Width</td><td>4 m</td></tr><tr><td>Height</td><td>2 m</td></tr></table><p>" + "About the shed. " * 9 + "</p>"))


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
