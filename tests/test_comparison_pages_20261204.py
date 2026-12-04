"""Comparison tables and event dates from real pages of the live test of 2026-12-04 (the page texts here are synthetic)."""
import datetime
import unittest

import intelligence_engine as ie

ITEMS = ['Nova Phone 5', 'Orbit Galaxy S9']
TITLE = 'Compare Nova Phone 5 vs. Orbit Galaxy S9 - SpecsArena'


def source(ident, title, facts=(), specs=None):
    return {'id': ident, 'title': title, 'url': 'https://example.test/' + ident, 'facts': list(facts), 'specs': specs or {}, 'prices': {}}


class ColumnsWithoutHeaderTests(unittest.TestCase):
    ROWS = ('Weight — 177 g (6.24 oz); 167 g (5.89 oz)\nSize — 6.3 inches, 96.4 cm 2; 6.1 inches, 96.5 cm 2\nChipset — Nova A19 (3 nm); Exynos 2600 (2 nm)\n'
            'Battery — Type; Li-Ion 3692 mAh; Li-Ion 4300 mAh\nBody — Dimensions; 149.6 x 71.5 x 8 mm (5.89 x 2.81 x 0.31 in); 149.6 x 71.7 x 7.2 mm (5.89 x 2.82 x 0.28 in)')

    def facts(self, title, text=None):
        return {(f['item'], f['attribute']): f['value'] for f in ie.page_facts(text or self.ROWS, ITEMS, '', title)}

    def test_columns_follow_the_title(self):
        found = self.facts(TITLE)
        self.assertEqual(found[('Nova Phone 5', 'Battery')], '3692 mAh')
        self.assertEqual(found[('Orbit Galaxy S9', 'Battery')], '4300 mAh')
        self.assertIn('A19', found[('Nova Phone 5', 'Processor')])
        self.assertEqual(found[('Orbit Galaxy S9', 'Display')], '6.1 inches')
        turned = self.facts('Orbit Galaxy S9 vs Nova Phone 5')
        self.assertEqual(turned[('Orbit Galaxy S9', 'Battery')], '3692 mAh')

    def test_no_guess_without_such_a_title(self):
        self.assertEqual(self.facts('Nova Phone 5 specifications'), {})
        self.assertEqual(self.facts('Nova Phone 5 vs Orbit Galaxy S9 vs Third Phone 2'), {})  # three columns, two cells

    def test_another_models_column_is_nobodys(self):
        found = self.facts('Nova Phone 5 vs Orbit Galaxy S9 Ultra')
        self.assertIn(('Nova Phone 5', 'Battery'), found)
        self.assertFalse([key for key in found if key[0] == 'Orbit Galaxy S9'])

    def test_specs_listed_on_one_line(self):
        text = 'Nova Phone 5 specs: Processor: Nova A19 | Display size: 6.3 inches with 120Hz refresh rate | Storage options: 256GB, 512GB | Battery: 3692 mAh'
        self.assertEqual(self.facts('The best phones', text)[('Nova Phone 5', 'Battery')], '3692 mAh')
        self.assertEqual(self.facts('The best phones', text.replace('Phone 5', 'Phone 5 Pro')), {})


class OwnPageTests(unittest.TestCase):
    def test_a_roundup_is_no_products_own_page(self):
        for title in ('The best 5G phones in 2026: Is the Nova Phone 5 worth it?', 'Top 10 phones: Nova Phone 5', 'Nova Phone 5 price list in India'):
            self.assertEqual(ie.source_item(ITEMS, {'title': title, 'url': 'https://example.test/a'}), '', title)
        self.assertEqual(ie.source_item(ITEMS, {'title': 'Nova Phone 5 review: the top camera', 'url': 'https://example.test/a'}), 'Nova Phone 5')

    def test_a_year_before_a_comma_counts(self):
        self.assertFalse(ie.stale_page('Bands 1900 / 2000. Released 2026, March 06', 2026))
        self.assertFalse(ie.stale_page('Updated on 4 May 2026.', 2026))
        self.assertTrue(ie.stale_page('Released 2013, March 06', 2026))
        self.assertTrue(ie.stale_page('Released 2013. Weighs 2026,5 g', 2026))

    def test_many_pages_outweigh_one(self):
        pages = [source(f'K{i}', 'Nova Phone 5', specs={'Display': ('6.3', 'inches')}) for i in range(3)] + [source('K9', 'Buy Nova Phone 5', specs={'Display': ('5.4', 'inches')})]
        cell = ie.build_fact_table(ITEMS, pages, ['Display'])['Nova Phone 5']['Display']
        self.assertEqual((cell['status'], [v['value'] for v in cell['values']], cell['others']), ('ok', ['6.3 inches'], []))
        cell = ie.build_fact_table(ITEMS, pages[2:], ['Display'])['Nova Phone 5']['Display']
        self.assertEqual(cell['status'], 'conflict')  # one against one is still shown as a disagreement


class EventDateTests(unittest.TestCase):
    DAY = datetime.date(2026, 12, 4)

    def test_spans_are_compared_with_today(self):
        for text, note in (('It will take place from November 9 to 20, 2026', 'over'), ('9–20 November 2026', 'over'), ('10 to 21 Nov 2025', 'over'), ('28 November - 9 December 2026', 'going on now'),
                           ('December 10 to 14, 2026', 'still to come'), ('8 until 19 November 2027', 'still to come'), ('28 December 2026 to 3 January 2027', None), ('1-3 July 2021', None), ('versions 9 to 20 of 2026', None)):
            marked = ie.mark_events(text, self.DAY)
            self.assertEqual(marked, text + (f' [{note}]' if note else ''))
            self.assertEqual(ie._DATE_NOTES.sub('', marked), text)

    def test_a_planned_day_in_this_month_or_the_last(self):
        note = '[planned; that date has passed]'
        self.assertIn(note, ie.mark_passed_plans('It will open on 2 December 2026.', self.DAY))
        self.assertIn(note, ie.mark_passed_plans('It will open on December 2, 2026.', self.DAY))
        self.assertNotIn(note, ie.mark_passed_plans('It will open on 9 December 2026.', self.DAY))
        self.assertNotIn(note, ie.mark_passed_plans('It will open in December 2026.', self.DAY))

    def test_lists_in_code_are_kept(self):
        self.assertEqual(ie._DATE_NOTES.sub('', 'steps = [over]'), 'steps = [over]')


if __name__ == '__main__':
    unittest.main()
