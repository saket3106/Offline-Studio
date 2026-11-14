"""Structured comparison facts: labelled values tied to one item, the app-built table and the gap searches.

Products and figures are synthetic ("Volta EV", "Zeta EV"); nothing here is tuned to a real comparison."""
import unittest

import intelligence_engine as ie

ITEMS = ['Volta EV', 'Zeta EV']


def source(ident, title, facts, url=None):
    return {'id': ident, 'title': title, 'url': url or f'https://{ident.lower()}.test/page', 'excerpt': title, 'facts': facts, 'fetchStatus': 'FETCHED'}


class FactExtractionTests(unittest.TestCase):
    def test_table_row_values_keep_item_and_variant(self):
        text = ('Battery capacity — Medium Range: 30 kWh; Long Range: 45 kWh\n'
                'Ex-showroom price — Medium Range: Rs 12.49 lakh; Long Range: Rs 17.19 lakh\nMax power: 143 PS\nNote: test drive soon')
        facts = {(f['attribute'], f['value'], f['variant']) for f in ie.page_facts(text, ITEMS, 'Volta EV')}
        self.assertIn(('Battery', '30 kWh', 'Medium Range'), facts)
        self.assertIn(('Price', '₹17.19 lakh', 'Long Range'), facts)
        self.assertIn(('Power', '143 PS', ''), facts)  # "Max" in a label is not a Max model
        self.assertEqual(len(facts), 5)

    def test_columns_naming_items_assign_values_and_sibling_models_are_skipped(self):
        text = 'Battery — Zeta EV: 50.3 kWh; Zeta EV Pro: 60 kWh; Volta EV: 45 kWh\nDisplay — Volta EV+: 12 inch'
        facts = {(f['item'], f['value']) for f in ie.page_facts(text, ITEMS, '')}
        self.assertEqual(facts, {('Zeta EV', '50.3 kWh'), ('Volta EV', '45 kWh')})

    def test_unowned_values_on_a_comparison_page_are_not_guessed(self):
        self.assertEqual(ie.page_facts('Range: 461 km', ITEMS, ''), [])

    def test_structured_data_prices_are_shown_in_rupees(self):
        facts = ie.page_facts('Structured data for Volta EV: price: INR 1749000; battery capacity: 45 kWh', ITEMS, '')
        self.assertEqual({(f['attribute'], f['value']) for f in facts}, {('Price', '₹17,49,000'), ('Battery', '45 kWh')})

    def test_attribute_needs_its_kind_of_figure(self):
        self.assertEqual(ie.fact_attribute('Battery', '45 kWh'), 'Battery')
        self.assertEqual(ie.fact_attribute('Battery', 'Lithium-ion'), '')
        self.assertEqual(ie.fact_attribute('DC fast charging (10-80%)', '56 min'), 'DC fast charging')
        self.assertEqual(ie.fact_attribute('Charging time (AC 7.2 kW)', '6 hours'), 'AC charging')
        self.assertEqual(ie.fact_attribute('Charging', '25W wired'), 'Charging power')
        self.assertEqual(ie.fact_attribute('Range', '465 km'), 'Range')


class FactCleaningTests(unittest.TestCase):
    def test_slow_charge_under_a_fast_label_is_ac(self):
        self.assertEqual(ie.fact_attribute('DC fast charging', '0-100%: 6 hrs, 7.2 kW charger'), 'AC charging')
        self.assertEqual(ie.fact_attribute('Fast charging', '10-80% in 40 minutes'), 'DC fast charging')

    def test_fast_charge_under_a_home_charging_label_is_dc(self):
        self.assertEqual(ie.fact_attribute('Charging time (AC)', '60 Min 50 kW (0-80%)'), 'DC fast charging')
        self.assertEqual(ie.fact_attribute('Charging time (AC 7.2 kW)', '6 hours'), 'AC charging')

    def test_implausible_figures_are_not_facts(self):
        self.assertEqual(ie.fact_attribute('Display', '2.9 inches'), '')
        self.assertEqual(ie.fact_attribute('Price', '₹0'), '')
        self.assertEqual(ie.fact_attribute('Battery', '9 mAh'), '')

    def test_head_to_head_running_cost_and_payload_values_are_skipped(self):
        self.assertEqual(ie.fact_attribute('Display', '6.1 inches vs 6.3 inches'), '')
        self.assertEqual(ie.fact_attribute('Price', '₹1.10/km'), '')
        self.assertEqual(ie.fact_attribute('Gross vehicle weight', '380 kg'), '')
        self.assertEqual(ie.fact_attribute('Kerb weight', '190 kg'), 'Weight')

    def test_section_heading_columns_are_not_variants(self):
        facts = ie.page_facts('Price — Basic Information: ₹20,00,000', ITEMS, 'Volta EV')
        self.assertEqual([(f['value'], f['variant']) for f in facts], [('₹20,00,000', '')])

    def test_values_lose_shop_text_repeats_and_long_detail(self):
        self.assertEqual(ie._fact_value('₹ 1,20,000 Get Offers', 'Price'), '₹ 1,20,000')
        self.assertEqual(ie._fact_value('Volta Volta X1 chip', 'Processor'), 'Volta X1 chip')
        self.assertEqual(ie._fact_value('50 MP, f/1.8, 24mm (wide), 1/1.56", PDAF, OIS', 'Main camera'), '50 MP')
        self.assertEqual(ie._fact_value('₹12.49 Lakh - ₹17.89 Lakh (ex-showroom price)', 'Price'), '₹12.49 Lakh - ₹17.89 Lakh (ex-showroom price)')


class WantedAttributeTests(unittest.TestCase):
    def test_named_aspects_only(self):
        self.assertEqual(ie.wanted_attributes('Compare the battery and price of Volta EV vs Zeta EV'), ['Battery', 'Price'])

    def test_phone_price_range_is_not_a_vehicle_range(self):
        self.assertNotIn('Range', ie.wanted_attributes('Galaxy A55 vs Pixel 8a phone price range and camera'))

    def test_domain_defaults(self):
        self.assertIn('DC fast charging', ie.wanted_attributes('Volta EV vs Zeta EV electric SUV'))
        self.assertIn('Processor', ie.wanted_attributes('Compare Pixel 9 vs Galaxy S25 phones'))


class FactTableTests(unittest.TestCase):
    def fact(self, item, attribute, value, variant=''):
        return {'item': item, 'attribute': attribute, 'value': value, 'variant': variant, 'evidence': f'{attribute}: {value}'}

    def test_cells_cite_sources_conflicts_are_shown_and_gaps_marked(self):
        sources = [source('Ka', 'Volta EV specifications', [self.fact('Volta EV', 'Range', '489 km', 'Long Range'), self.fact('Volta EV', 'Range', '325 km', 'Medium Range')]),
                   source('Kb', 'Zeta EV specifications', [self.fact('Zeta EV', 'Range', '461 km')]),
                   source('Kc', 'Zeta EV review', [self.fact('Zeta EV', 'Range', '470 km')]),
                   source('Kd', 'Volta EV review', [self.fact('Volta EV', 'Range', '489 km')])]
        table = ie.build_fact_table(ITEMS, sources, ['Range', 'Warranty'])
        volta = table['Volta EV']['Range']
        self.assertEqual(volta['status'], 'ok')
        self.assertEqual(next(v for v in volta['values'] if v['variant'] == 'Long Range')['sources'], ['Ka', 'Kd'])
        self.assertEqual(table['Zeta EV']['Range']['status'], 'conflict')
        markdown = ie.render_fact_table(ITEMS, table, ['Range', 'Warranty'])
        self.assertIn('461 km [Kb] / 470 km [Kc] (sources differ)', markdown)
        self.assertIn('| Warranty | Not found in sources | Not found in sources |', markdown)
        self.assertEqual(ie.missing_cells(ITEMS, table, ['Range', 'Warranty']), [('Volta EV', 'Warranty'), ('Zeta EV', 'Warranty')])

    def test_one_page_listing_two_versions_is_not_a_disagreement(self):
        sources = [source('Ka', 'Volta EV specifications', [self.fact('Volta EV', 'Battery', '30 kWh'), self.fact('Volta EV', 'Battery', '45 kWh')])]
        cell = ie.build_fact_table(ITEMS, sources, ['Battery'])['Volta EV']['Battery']
        self.assertEqual(cell['status'], 'ok')
        self.assertEqual(sorted(v['value'] for v in cell['values']), ['30 kWh', '45 kWh'])

    def test_same_price_in_lakh_and_rupees_agrees(self):
        sources = [source('Ka', 'Volta EV price', [self.fact('Volta EV', 'Price', '₹12.49 lakh')]),
                   source('Kb', 'Volta EV on sale', [self.fact('Volta EV', 'Price', '₹12,49,000')])]
        cell = ie.build_fact_table(ITEMS, sources, ['Price'])['Volta EV']['Price']
        self.assertEqual((cell['status'], cell['values'][0]['sources']), ('ok', ['Ka', 'Kb']))

    def test_older_generation_page_only_fills_a_gap(self):
        sources = [source('Kold', 'Volta EV 2019-2022 specifications', [self.fact('Volta EV', 'Battery', '40 kWh')], url='https://x.test/volta-ev-2019-2022'),
                   source('Knew', 'Volta EV specifications', [self.fact('Volta EV', 'Battery', '45 kWh')])]
        cell = ie.build_fact_table(ITEMS, sources, ['Battery'])['Volta EV']['Battery']
        self.assertEqual([v['value'] for v in cell['values']], ['45 kWh'])

    def test_gap_queries_one_search_per_item(self):
        gaps = [('Volta EV', 'Warranty'), ('Volta EV', 'DC fast charging'), ('Zeta EV', 'Price')]
        self.assertEqual(ie.gap_queries(ITEMS, gaps, 'compare in India'),
                         ['Volta EV battery warranty DC fast charging time India', 'Zeta EV price in India'])


class AnswerTableTests(unittest.TestCase):
    def packet(self):
        sources = [source('Ka1234567890abcde', 'Volta EV specifications', [{'item': 'Volta EV', 'attribute': 'Battery', 'value': '45 kWh', 'variant': '', 'evidence': 'Battery capacity: 45 kWh'}]),
                   source('Kb1234567890abcde', 'Zeta EV specifications', [{'item': 'Zeta EV', 'attribute': 'Battery', 'value': '50.3 kWh', 'variant': '', 'evidence': 'Battery: 50.3 kWh'}])]
        packet = {'query': 'Compare the battery of Volta EV vs Zeta EV', 'sources': sources, 'contextSourceIds': ['Ka1234567890abcde'], 'counts': {}}
        packet['context'] = 'evidence' + ie.fact_table_context(packet, packet['query'])
        return packet

    def test_model_is_told_not_to_retype_the_table(self):
        packet = {'query': 'Compare the battery of Volta EV vs Zeta EV', 'sources': self.packet()['sources'], 'contextSourceIds': [], 'counts': {}}
        packet['context'] = 'evidence' + ie.comparison_instruction(packet['query'])
        table = ie.fact_table_context(packet, packet['query'])
        packet['context'] += table
        self.assertNotIn(ie.comparison_instruction(packet['query']), packet['context'])
        self.assertIn('Do NOT write a table', packet['context'])

    def test_context_adds_the_table_and_its_sources(self):
        packet = self.packet()
        self.assertIn('| Battery | 45 kWh [Ka1234567890abcde] | 50.3 kWh [Kb1234567890abcde] |', packet['context'])
        self.assertIn('Kb1234567890abcde', packet['contextSourceIds'])
        self.assertEqual(packet['factTable']['filled'], 2)

    def test_model_table_is_replaced_and_prose_kept(self):
        packet = self.packet()

        class Stub:
            class knowledge:
                save_run = staticmethod(lambda _: None)
        model = 'The Zeta EV has the larger pack.\n\n| Spec | Volta EV | Zeta EV |\n|---|---|---|\n| Battery | 40 kWh | 60 kWh |\n\n### Key differences\n- More battery in the Zeta EV.'
        answer, _ = ie.IntelligenceEngine.complete(Stub(), packet, model)
        self.assertNotIn('60 kWh', answer)
        self.assertIn('50.3 kWh', answer)
        self.assertIn('The Zeta EV has the larger pack.', answer)
        self.assertIn('### Key differences', answer)

    def test_table_is_inserted_after_the_opening_when_the_model_wrote_none(self):
        placed = ie.place_fact_table('Opening line.\n\nMore text.', {'items': ITEMS, 'markdown': '| a | b |\n|---|---|'})
        self.assertEqual(placed, 'Opening line.\n\n| a | b |\n|---|---|\n\nMore text.')


if __name__ == '__main__':
    unittest.main()
