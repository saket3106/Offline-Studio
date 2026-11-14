"""Wikipedia evidence includes the article infobox, where product figures live (2026-11-14)."""
import unittest

from research_network import infobox_text

WIKITEXT = """{{Short description|2024 smartphone by Apple}}
{{infobox mobile phone
| name = iPhone 16<br />iPhone 16 Plus
| logo = {{Multiple image
 | image1 = IPhone 16 (logo).svg
 }}
| developer = [[Apple Inc.|Apple]]
| released = {{Start date and age|2024|09|20}}
| weight = {{ubl
 |'''16:''' {{convert|170|g|oz|abbr=on}}
 |'''16 Plus:''' {{convert|199|g|oz|abbr=on}}
 }}
| memory = 8&nbsp;GB [[LPDDR5X]]<ref>{{cite web |url=https://x.example |title=Chip ID}}</ref>
| battery = {{ubl
 |'''16:''' {{nowrap|13.84 Wh}} ({{nowrap|3561 mAh}}) [[Lithium-ion battery|Li-ion]]
 |'''16 Plus:''' {{nowrap|18.11 Wh}} ({{nowrap|4674 mAh}}) Li-ion
 }}
| display = Super Retina XDR [[OLED]] {{ubl| '''16:''' {{convert|6.1|in|mm|0|abbr=on}} {{resx|2556|1179}} resolution}}
}}
The '''iPhone 16''' is a smartphone."""


class InfoboxTests(unittest.TestCase):
    def test_figures_survive(self):
        text = infobox_text(WIKITEXT)
        self.assertIn("Weight: 16: 170 g; 16 Plus: 199 g.", text)
        self.assertIn("3561 mAh", text)
        self.assertIn("16: 6.1 inches 2556x1179 resolution", text)
        self.assertIn("Developer: Apple.", text)
        self.assertIn("Released: 2024-09-20.", text)
        self.assertIn("Memory: 8 GB LPDDR5X.", text)
        self.assertNotIn("cite", text)
        self.assertNotIn("Logo", text)
        self.assertNotIn("Name:", text)

    def test_specs_are_read_from_it(self):
        from intelligence_engine import page_specs
        specs = page_specs(infobox_text(WIKITEXT))
        self.assertEqual(specs["Battery"], ("3561", "mAh"))
        self.assertEqual(specs["Weight"], ("170", "g"))
        self.assertEqual(specs["Display"], ("6.1", "inches"))

    def test_other_variants_figures_are_skipped(self):
        """Wikipedia's Pixel 9 article covers 9, 9 Pro and 9 Pro XL in one infobox."""
        from intelligence_engine import page_specs
        text = ("Battery: Pixel 9 and 9 Pro: 4700 mAh; Pixel 9 Pro XL: 5060 mAh.\n"
                "Charging: Pixel 9:; 27 W fast charging; 15 W Qi wireless charging; Pixel 9 Pro XL:; 37 W fast charging.")
        specs = page_specs(text, ["iPhone 16", "Google Pixel 9"])
        self.assertEqual(specs["Battery"], ("4700", "mAh"))
        self.assertEqual(specs["Charging"], ("27", "W"))
        self.assertEqual(page_specs(text, ["iPhone 16 Pro", "Pixel 9 Pro XL"])["Charging"], ("37", "W"))

    def test_article_wording(self):
        """Real Pixel 9 article: 'Tensor G4"' is a chip, '6.3 in (160 mm)' is the screen, 10.5 MP is the front camera."""
        from intelligence_engine import page_specs
        text = ('marketed as "Google Tensor G4", and the Titan M2. The Pixel 9 has a 6.3 in (160 mm) screen size; '
                'the Pro models include a 42-megapixel ultrawide front camera compared to 10.5 megapixels on the base model.')
        specs = page_specs(text, ["iPhone 16", "Google Pixel 9"])
        self.assertEqual(specs["Display"], ("6.3", "inches"))
        self.assertNotIn("Main camera", specs)

    def test_no_infobox(self):
        self.assertEqual(infobox_text("Plain article text."), "")
        self.assertEqual(infobox_text("{{Infobox broken | a = b"), "")


if __name__ == "__main__":
    unittest.main()
