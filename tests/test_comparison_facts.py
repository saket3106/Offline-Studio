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


class RivalAndGuessTests(unittest.TestCase):
    """Shapes seen on real pages (real app 20261115g); products and figures here are synthetic."""
    def facts(self, text, page_item='Volta EV', items=ITEMS):
        return {(f['attribute'], f['value']) for f in ie.page_facts(text, items, page_item)}

    def test_a_similar_models_strip_gives_no_figures(self):
        text = 'Range: 461 km\nRange 461 km — 332 - 449 km; 390 - 510 km; 275 - 489 km\nBattery Capacity 50.3 kWh — 38 - 52.9 kWh; 30 - 45 kWh'
        self.assertEqual(self.facts(text), {('Range', '461 km')})

    def test_one_label_with_many_figures_is_a_list_of_other_models(self):
        text = 'Battery: 50.3 kWh\nBattery options: 42 kWh\nBattery options: 38 kWh\nBattery options: 55 kWh'
        self.assertEqual(self.facts(text), {('Battery', '50.3 kWh')})

    def test_two_figures_for_one_label_are_kept(self):
        self.assertEqual(self.facts('Battery: 59 kWh\nBattery: 79 kWh'), {('Battery', '59 kWh'), ('Battery', '79 kWh')})

    def test_expected_figures_give_way_to_stated_ones(self):
        sources = [source('Ka', 'Volta EV price', ie.page_facts('Expected Range: 230 km', ITEMS, 'Volta EV')),
                   source('Kb', 'Volta EV specifications', ie.page_facts('Range: 489 km', ITEMS, 'Volta EV'))]
        cell = ie.build_fact_table(ITEMS, sources, ['Range'])['Volta EV']['Range']
        self.assertEqual([value['value'] for value in cell['values']], ['489 km'])
        alone = ie.build_fact_table(ITEMS, sources[:1], ['Range'])['Volta EV']['Range']
        self.assertEqual([value['value'] for value in alone['values']], ['230 km'])  # a guess is better than nothing

    def test_on_road_price_gives_way_to_ex_showroom(self):
        sources = [source('Ka', 'Volta EV vs Zeta EV', ie.page_facts('On Road Price — Volta EV: Rs. 28,52,415; Zeta EV: Rs. 26,53,011', ITEMS, '')),
                   source('Kb', 'Volta EV price', ie.page_facts('Ex-showroom price: Rs 19.45 lakh', ITEMS, 'Volta EV'))]
        table = ie.build_fact_table(ITEMS, sources, ['Price'])
        self.assertEqual([value['value'] for value in table['Volta EV']['Price']['values']], ['₹19.45 lakh'])
        self.assertEqual(table['Volta EV']['Price']['others'], [])
        self.assertEqual([value['value'] for value in table['Zeta EV']['Price']['values']], ['₹26,53,011'])  # nothing else known

    def test_one_price_style_per_cell(self):
        table = {'Volta EV': {'Price': {'status': 'ok', 'values': [{'value': '₹19,45,000', 'variant': '', 'sources': ['Ka']},
                                                                     {'value': '₹26.95 Lakh', 'variant': 'Top', 'sources': ['Kb']}], 'others': []}}}
        row = ie.render_fact_table(['Volta EV'], table, ['Price']).splitlines()[-1]
        self.assertIn('₹19.45 lakh [Ka] / ₹26.95 lakh (Top) [Kb]', row)


class CameraAndChipTests(unittest.TestCase):
    ITEMS = ['Nova Phone 5', 'Orbit Phone 2']

    def facts(self, text):
        return {(f['attribute'], f['value']) for f in ie.page_facts(text, self.ITEMS, 'Nova Phone 5')}

    def test_secondary_lens_rows_are_not_the_main_camera(self):
        text = ('Camera — MP; Focal Length Primary — 50 MP; Wide Angle; f/1.8\n'
                'Camera — MP; Focal Length Primary — 12 MP; Ultra-Wide Angle; f/2.2\nUltra wide camera: 12 MP')
        self.assertEqual({v for a, v in self.facts(text) if a == 'Main camera'}, {'50 MP'})

    def test_main_lens_listed_before_the_ultrawide_stays(self):
        text = 'Main Camera — Dual; 50 MP, f/1.8, 24mm (wide), OIS 12 MP, f/2.2, 120˚ (ultrawide)'
        self.assertEqual({v for a, v in self.facts(text) if a == 'Main camera'}, {'50 MP'})

    def test_an_obsolete_laptop_chip_is_used_only_when_nothing_else_is_known(self):
        items = ['Aero Book 14', 'Zen Slate 13']
        old = ie.page_facts('Processor options: 4th Generation Intel Core i5-4200U processor (3M Cache, up to 2.6 GHz)', items, 'Aero Book 14')
        self.assertTrue(old[0]['value'].startswith('4th Generation'))
        sources = [source('Ka', 'Aero Book 14 brochure', old),
                   source('Kb', 'Aero Book 14 review', ie.page_facts('Processor: Intel Core Ultra 7 258V', items, 'Aero Book 14'))]
        cell = ie.build_fact_table(items, sources, ['Processor'])['Aero Book 14']['Processor']
        self.assertEqual([value['value'] for value in cell['values']], ['Intel Core Ultra 7 258V'])

    def test_rival_makers_columns_and_labels_are_not_the_compared_item(self):
        items = ['Kestrel Rider 200', 'Falcon Street 220']
        text = ('Price — Rider 200 STD: ₹1.48 lakh; Yamaha MT 15 Version 2.0: ₹1.66 lakh\n'
                'Maruti Suzuki Baleno price: ₹6.70 lakh\nEngine: 197.75 cc')
        facts = {(f['attribute'], f['value'], f['variant']) for f in ie.page_facts(text, items, 'Kestrel Rider 200')}
        self.assertEqual(facts, {('Price', '₹1.48 lakh', ''), ('Engine', '197.75 cc', '')})

    def test_a_maker_named_by_a_compared_item_is_not_a_rival(self):
        items = ['Google Pixel 9a', 'Apple iPhone 16e']
        facts = ie.page_facts('Price — Google Pixel 9a: ₹49,999; Apple iPhone 16e: ₹59,900', items, '')
        self.assertEqual({(f['item'], f['value']) for f in facts}, {('Google Pixel 9a', '₹49,999'), ('Apple iPhone 16e', '₹59,900')})

    def test_other_markets_prices_and_core_layouts_give_way(self):
        facts = ie.page_facts('Price: ₹ 31,999 / $ 299.00 / £ 221.66\nProcessor: Octa-core (1x2.9 GHz Cortex-A720)\nChipset: Exynos 1580',
                              self.ITEMS, 'Nova Phone 5')
        self.assertIn(('Price', '₹ 31,999'), {(f['attribute'], f['value']) for f in facts})
        sources = [source('Ka', 'Nova Phone 5 specs', facts),
                   source('Kb', 'Nova Phone 5 global', ie.page_facts('Price: $ 337.99', self.ITEMS, 'Nova Phone 5'))]
        table = ie.build_fact_table(self.ITEMS, sources, ['Price', 'Processor'])['Nova Phone 5']
        self.assertEqual([v['value'] for v in table['Price']['values'] + table['Price']['others']], ['₹ 31,999'])
        self.assertEqual([v['value'] for v in table['Processor']['values']], ['Exynos 1580'])

    def test_figure_cells_show_the_figure(self):
        items = ['Volta EV', 'Zeta EV']
        text = ('Safety rating: The platform boasts an exemplary 5-star\nBattery: a 42 kWh\nRange: 404 Km\n'
                'Battery capacity: 60.48 kWh, Voltage : 403 V\nEngine: Gets a tried and tested 200cc\n'
                'DC fast charging time: 10-80 % in 39 mins\n'
                'Price: Volta EV price for its variant - Base starts at ₹1,37,640. The top model costs more\n'
                'Ex-showroom price: ₹12.49 lakh - ₹17.89 lakh (ex-showroom)')
        values = {(f['attribute'], f['value']) for f in ie.page_facts(text, items, 'Volta EV')}
        self.assertTrue({('Safety rating', '5-star'), ('Battery', '42 kWh'), ('Battery', '60.48 kWh'), ('Engine', '200cc'),
                         ('DC fast charging', '10-80 % in 39 mins'), ('Price', '₹1,37,640'), ('Price', '₹12.49 lakh - ₹17.89 lakh (ex-showroom)')} <= values, values)

    def test_a_value_naming_a_rival_model_is_not_kept(self):
        items = ['Volta EV', 'Citroen eC3']
        facts = ie.page_facts('Safety rating: 4-Star (Tata Tiago EV)\nProcessor: Apple A18', items, 'Citroen eC3')
        self.assertEqual([(f['attribute'], f['value']) for f in facts], [('Processor', 'Apple A18')])

    def test_the_same_makers_other_model_is_a_rival(self):
        # a real maker with synthetic models
        text = 'Engine — Ronin Base: 225.9 cc; TVS Raider: 124.8 cc\nSafety rating: 4-Star (TVS Tiago EV)\nEngine: 226 cc'
        own = {(f['attribute'], f['value']) for f in ie.page_facts(text, ['TVS Ronin', 'Falcon Street 220'], 'TVS Ronin')}
        self.assertEqual(own, {('Engine', '225.9 cc'), ('Engine', '226 cc')})

    def test_a_spelling_variant_of_the_item_is_not_a_rival(self):
        facts = ie.page_facts('Price — Citroen e-C3 X: ₹14,06,527', ['Tata Punch EV', 'Citroen eC3'], 'Citroen eC3')
        self.assertEqual([f['value'] for f in facts], ['₹14,06,527'])

    def test_fuel_price_security_chip_and_shop_text_are_not_specs(self):
        facts = {(f['attribute'], f['value']) for f in ie.page_facts(
            'Petrol price: ₹106/L\nSecurity chip: Titan M2\nChipset: Tensor G4\nRange: 320 km & Offers\nPrice: ₹1912734 to 2662993',
            self.ITEMS, 'Nova Phone 5')}
        self.assertEqual(facts, {('Processor', 'Tensor G4'), ('Range', '320 km'), ('Price', '₹19,12,734 to 26,62,993')})

    def test_figures_within_one_percent_agree(self):
        sources = [source('Ka', 'Nova Phone 5 specs', [{'item': 'Nova Phone 5', 'attribute': 'Weight', 'value': '181.4 g', 'variant': '', 'evidence': ''}]),
                   source('Kb', 'Nova Phone 5 review', [{'item': 'Nova Phone 5', 'attribute': 'Weight', 'value': '181 g', 'variant': '', 'evidence': ''}]),
                   source('Kc', 'Orbit Phone 2 specs', [{'item': 'Orbit Phone 2', 'attribute': 'Weight', 'value': '190 g', 'variant': '', 'evidence': ''}]),
                   source('Kd', 'Orbit Phone 2 review', [{'item': 'Orbit Phone 2', 'attribute': 'Weight', 'value': '199 g', 'variant': '', 'evidence': ''}])]
        table = ie.build_fact_table(self.ITEMS, sources, ['Weight'])
        self.assertEqual(table['Nova Phone 5']['Weight']['status'], 'ok')
        self.assertEqual(table['Nova Phone 5']['Weight']['values'][0]['sources'], ['Ka', 'Kb'])
        self.assertEqual(table['Orbit Phone 2']['Weight']['status'], 'conflict')

    def test_rupee_figures_are_grouped_and_footnotes_dropped(self):
        self.assertEqual(ie._fact_value('₹1912734.00 to 2662993.50', 'Price'), '₹19,12,734 to 26,62,994')
        self.assertEqual(ie._fact_value('₹39999 to 44999', 'Price'), '₹39,999 to 44,999')
        self.assertEqual(ie._fact_value('2.7 pounds (1.24 kg) 7', 'Weight'), '2.7 pounds (1.24 kg)')

    def test_a_cut_bracket_is_not_shown(self):
        value = ie._fact_value('Qualcomm SM7635 Snapdragon 7s Gen 3 (4 nm) Octa-core (1x2.5 GHz Cortex-A720 & 3x2.4 GHz', 'Processor')
        self.assertEqual(value.count('('), value.count(')'), value)

    def test_a_camera_list_keeps_the_main_sensor(self):
        self.assertEqual({v for a, v in self.facts('Rear camera: 50 MP + 8 MP + 2 MP') if a == 'Main camera'}, {'50 MP'})

    def test_old_chips_written_other_ways_and_power_to_weight(self):
        for chip in ['Intel Core i5 6th Gen 6200U', 'Intel Core i7-7500U', '4th Generation Intel Core i3']:
            self.assertTrue(ie._fact('Aero Book 14', 'Processor', chip, '', '', 'Processor')['weak'], chip)
        for chip in ['Intel Core Ultra 7 258V', 'Intel Core i7-1360P', 'AMD Ryzen 5 7530U', 'Intel Core i5 13th Gen 1335U']:
            self.assertFalse(ie._fact('Aero Book 14', 'Processor', chip, '', '', 'Processor')['weak'], chip)
        self.assertEqual(ie.fact_attribute('Power', '127.5hp/tonne'), '')
        self.assertEqual(ie.fact_attribute('Power', '20.4 PS 7750 rpm'), 'Power')

    def test_a_page_whose_newest_year_is_old_is_stale(self):
        self.assertTrue(ie.stale_page('Copyright 2013. Launched in 2012.', year=2026))
        self.assertFalse(ie.stale_page('Updated 2026. First sold in 2019.', year=2026))
        self.assertFalse(ie.stale_page('No dates here; 4500 mAh, 1,999 units.', year=2026))
        self.assertTrue(ie.older_model({'title': 'Aero Book 14 brochure', 'url': 'https://a.test/b.pdf', 'stale': True}))


class AnswerTableTests(unittest.TestCase):
    def packet(self):
        sources = [source('Ka1234567890abcde', 'Volta EV specifications', [{'item': 'Volta EV', 'attribute': 'Battery', 'value': '45 kWh', 'variant': '', 'evidence': 'Battery capacity: 45 kWh'}]),
                   source('Kb1234567890abcde', 'Zeta EV specifications', [{'item': 'Zeta EV', 'attribute': 'Battery', 'value': '50.3 kWh', 'variant': '', 'evidence': 'Battery: 50.3 kWh'}])]
        packet = {'query': 'Compare the battery of Volta EV vs Zeta EV in a table', 'sources': sources, 'contextSourceIds': ['Ka1234567890abcde'], 'counts': {}}
        packet['context'] = 'evidence' + ie.fact_table_context(packet, packet['query'])
        return packet

    def test_model_is_told_not_to_retype_the_table(self):
        packet = {'query': 'Compare the battery of Volta EV vs Zeta EV in a table', 'sources': self.packet()['sources'], 'contextSourceIds': [], 'counts': {}}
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



class ProseComparisonTests(unittest.TestCase):
    """A comparison is answered in prose unless the user asks for a table (owner 2026-11-15)."""
    QUERY = 'Compare the battery of Volta EV vs Zeta EV'

    class Stub:
        class knowledge:
            save_run = staticmethod(lambda _: None)

    def packet(self, query):
        sources = AnswerTableTests().packet()['sources']
        packet = {'query': query, 'sources': sources, 'contextSourceIds': ['Ka1234567890abcde'], 'counts': {}}
        packet['context'] = 'evidence' + ie.comparison_instruction(query)
        packet['context'] += ie.fact_table_context(packet, query)
        return packet

    def test_table_words_are_detected(self):
        # Owner 2026-12-02: comparisons are tables by default; prose only when tables are ruled out or the answer is brief.
        for query in ('Compare A and B in a table', 'A vs B in tabular form', 'Tabulate the specs of A and B', 'Give a comparison chart of A vs B',
                      'Show A and B side by side', 'Compare A and B', 'A vs B detailed comparison', 'Which is better, A or B?'):
            self.assertTrue(ie.table_requested(query), query)
        for query in ('Compare A and B briefly', 'Compare A and B without a table', 'Compare A and B, no table', 'Compare A and B in plain text',
                      'Explain the tablet market'):
            self.assertFalse(ie.table_requested(query), query)

    def test_format_words_are_not_part_of_item_names(self):
        self.assertEqual(ie.comparison_items('Compare Volta EV and Zeta EV in tabular form'), ['Volta EV', 'Zeta EV'])
        self.assertEqual(ie.comparison_items('Volta EV vs Zeta EV detailed comparison'), ['Volta EV', 'Zeta EV'])
        self.assertEqual(ie.comparison_items('Compare Volta EV and Zeta EV briefly'), ['Volta EV', 'Zeta EV'])
        self.assertEqual(ie.comparison_items('Give a comparison table of Volta EV vs Zeta EV'), ['Volta EV', 'Zeta EV'])
        self.assertEqual(ie.comparison_items('Tabulate the specs of Volta EV and Zeta EV'), ['Volta EV', 'Zeta EV'])

    def test_prose_request_gets_the_figures_as_lines_and_no_table(self):
        packet = self.packet(self.QUERY + ' without a table')
        self.assertIn('- Battery: Volta EV 45 kWh [Ka1234567890abcde]; Zeta EV 50.3 kWh [Kb1234567890abcde]', packet['context'])
        self.assertNotIn('| Battery |', packet['context'])
        self.assertIn('do NOT write a table', packet['context'])
        self.assertFalse(packet['factTable']['placed'])

    def test_prose_answer_keeps_no_table_even_if_the_model_wrote_one(self):
        packet = self.packet(self.QUERY + ' without a table')
        model = '\n'.join(['The Zeta EV has the bigger pack [Kb1234567890abcde].', '', '| Spec | Volta EV | Zeta EV |', '|---|---|---|',
                           '| Battery | 45 kWh [Ka1234567890abcde] | 50.3 kWh [Kb1234567890abcde] |', '', '### Which to choose',
                           'Pick the Zeta EV for range.'])
        answer, _ = ie.IntelligenceEngine.complete(self.Stub(), packet, model)
        self.assertNotIn('|', answer)
        self.assertIn('- **Battery:** Volta EV: 45 kWh', answer)
        self.assertIn('### Which to choose', answer)

    def test_table_request_still_gets_the_app_table(self):
        packet = self.packet(self.QUERY + ' in a table')
        answer, _ = ie.IntelligenceEngine.complete(self.Stub(), packet, '\n'.join(['The Zeta EV has the bigger pack.', '', '### Key differences', '- More range.']))
        self.assertIn('| Battery | 45 kWh', answer)

    def test_a_run_without_sources_keeps_the_model_table(self):
        # Real app 20261115j: local-only run (notes header, no sources) turned every figure into "—".
        packet = {'query': 'Compare Volta EV and Zeta EV in a table', 'context': '[Verified Search Context] saved notes header',
                  'sources': [], 'specFacts': {}, 'specCorrections': [], 'counts': {}, 'errors': []}
        model = '\n'.join(['| Spec | Volta EV | Zeta EV |', '|---|---|---|', '| Battery | 45 kWh | 50.3 kWh |'])
        answer, _ = ie.IntelligenceEngine.complete(self.Stub(), packet, model)
        self.assertIn('| Battery | 45 kWh | 50.3 kWh |', answer)

    def test_unknown_aspect_comparison_is_dropped_in_prose_too(self):
        table = '\n'.join(['| Specification | Volta EV | Zeta EV |', '|---|---|---|', '| Price | ' + ie.MISSING_TEXT + ' | ₹12 lakh [K1] |'])
        text = ie.drop_unbacked_comparisons('The Volta EV is cheaper than the Zeta EV. Both are hatchbacks.', table)
        self.assertNotIn('cheaper', text)
        self.assertIn('Both are hatchbacks.', text)

class VersionAndBriefTests(unittest.TestCase):
    """Real app 15k (2026-11-15): one mileage cell listed a hybrid's and a petrol's figures as rivals, and a "briefly
    compare" answer ran to nine headed aspects."""

    @staticmethod
    def value(text, source, variant=''):
        return {'value': text, 'sources': [source], 'variant': variant}

    def test_unlabelled_versions_become_a_cited_range(self):
        cell = {'status': 'ok', 'values': [self.value('26.5 kmpl', 'S1'), self.value('17.2 kmpl, 18.1 kmpl', 'S2')], 'others': [self.value('17.9 kmpl', 'S3')]}
        table = {'Arto': {'Mileage': cell}, 'Belo': {'Mileage': {'status': 'ok', 'values': [self.value('17.4 kmpl', 'S4')], 'others': []}}}
        text = ie.render_fact_table(['Arto', 'Belo'], table, ['Mileage'])
        self.assertIn('17.2 kmpl [S2] to 26.5 kmpl [S1] (varies by version)', text)
        self.assertIn('17.4 kmpl [S4]', text)

    def test_rupee_prices_range_in_lakh_without_rounding_up(self):
        values = [self.value('₹11,99,900', 'S1'), self.value('₹14,01,764 to 24,98,127', 'S2')]
        self.assertEqual(ie._version_range('Price', values), '₹11.99 lakh [S1] to ₹24.98 lakh [S2] (varies by version)')

    def test_close_figures_labelled_versions_and_fixed_specs_stay_as_they_are(self):
        self.assertEqual(ie._version_range('Mileage', [self.value('17.4 km/l', 'S1'), self.value('18.6 km/l', 'S2')]), '')
        self.assertEqual(ie._version_range('Engine', [self.value('1497 cc', 'S1'), self.value('1197 cc', 'S2')]), '')
        self.assertEqual(ie._version_range('Battery', [self.value('30 kWh', 'S1', 'Medium Range'), self.value('45 kWh', 'S2', 'Long Range')]), '')
        self.assertEqual(ie._version_range('Price', [self.value('$799', 'S1'), self.value('$999', 'S2')]), '')

    def test_a_brief_comparison_is_short_and_a_detailed_one_is_not(self):
        brief = ie.comparison_instruction('Briefly compare the Arto 5 and the Belo 7')
        self.assertIn('under about 120 words', brief)
        self.assertNotIn('### How they compare', brief)
        self.assertNotIn('Format: brief', ie.answer_shape('Briefly compare the Arto 5 and the Belo 7'))
        detailed = ie.comparison_instruction('Give a detailed comparison of the Arto 5 and the Belo 7 without a table')
        self.assertIn('### How they compare', detailed)
        self.assertIn('Markdown table with one column per item', ie.comparison_instruction('Give a detailed comparison of the Arto 5 and the Belo 7'))
        self.assertIn('Format: brief', ie.answer_shape('Give me a brief summary of the Arto 5 launch'))

    def test_every_comparison_keeps_figures_to_one_version(self):
        for query in ('Briefly compare the Arto 5 and the Belo 7', 'Compare the Arto 5 and the Belo 7',
                      'Compare the Arto 5 and the Belo 7 in a table'):
            self.assertIn('never give a larger sibling model', ie.comparison_instruction(query))


class ProseFactLineTests(unittest.TestCase):
    def test_missing_figures_are_left_out_of_prose_context(self):
        lines = ie.fact_lines('| Aspect | Arto 5 | Belo 7 |\n|---|---|---|\n| Price | ₹10,000 [a] | ' + ie.MISSING_TEXT + ' |\n'
                              '| Range | ' + ie.MISSING_TEXT + ' | ' + ie.MISSING_TEXT + ' |')
        self.assertEqual(lines, '- Price: Arto 5 ₹10,000 [a]')

    def test_three_close_unlabelled_figures_become_one_range(self):
        values = [{'value': '20.6 kmpl', 'variant': '', 'sources': ['a']}, {'value': '19.6 kmpl', 'variant': '', 'sources': ['b']},
                  {'value': '18.6 kmpl', 'variant': '', 'sources': ['c']}]
        self.assertEqual(ie._version_range('Mileage', values), '18.6 kmpl [c] to 20.6 kmpl [a] (varies by version)')
        self.assertEqual(ie._version_range('Mileage', values[:2]), '')


if __name__ == '__main__':
    unittest.main()
