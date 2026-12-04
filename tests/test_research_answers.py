"""Web answers: verified launch prices, the asked format and subject, intact citations (battery 2026-11-14)."""
import unittest

from intelligence_engine import answer_shape, comparison_specs, correct_comparison_table, finalize_citations, page_prices, source_item, spec_facts_text
from research_network import infobox_text

ITEMS = ["iPhone 16", "Google Pixel 9"]


class PriceTests(unittest.TestCase):
    def test_each_price_belongs_to_the_model_named_before_it(self):
        text = "The iPhone 16 has a starting price of US$799 (equivalent to $820.02 in 2025), while the iPhone 16 Plus starts at US$899."
        self.assertEqual(page_prices(text, ITEMS, "iPhone 16"), {"iPhone 16": {"USD": "799"}})
        self.assertEqual(page_prices("The Google Pixel 9 is priced at Rs 79,999 in India and $799 in the US.", ITEMS),
                         {"Google Pixel 9": {"INR": "79,999", "USD": "799"}})

    def test_deals_guesses_conversions_and_other_models_are_skipped(self):
        for text in ("iPhone 16 is listed at Rs 76,999 on Amazon India, down from its launch price of Rs 79,900.",
                     "The iPhone 16 will cost $799 (around ₹67,000) in the US.",
                     "The iPhone 17 has a starting price of Rs 82,900.",
                     "Pixel 9 Pro XL starts at $1,099."):
            self.assertEqual(page_prices(text, ITEMS, "iPhone 16"), {}, text)

    def test_lakh_and_indian_grouping(self):
        self.assertEqual(page_prices("The iPhone 16 Pro launched at ₹1.2 lakh.", ["iPhone 16 Pro", "Pixel 9 Pro"]),
                         {"iPhone 16 Pro": {"INR": "1,20,000"}})

    def test_prices_reach_the_model_and_fill_empty_cells(self):
        sources = [{"id": "K" + "a" * 16, "title": "IPhone 16", "url": "https://en.wikipedia.org/wiki/IPhone_16", "specs": {},
                    "prices": {"iPhone 16": {"USD": "799"}}},
                   {"id": "K" + "b" * 16, "title": "iPhone 16 launched in India", "url": "u", "specs": {},
                    "prices": {"iPhone 16": {"INR": "79,900"}}}]
        specs = comparison_specs(ITEMS, sources)
        self.assertIn("launch price US$799", spec_facts_text(specs))
        self.assertIn("launch price ₹79,900", spec_facts_text(specs))
        answer = "| Feature | iPhone 16 | Google Pixel 9 |\n|---|---|---|\n| Launch Price | Not specified in sources [K%s] | — |" % ("a" * 16)
        fixed, notes = correct_comparison_table(answer, specs)
        self.assertIn("| US$799 [K%s] / ₹79,900 [K%s] |" % ("a" * 16, "b" * 16), fixed)
        self.assertTrue(fixed.endswith("| — |"))
        self.assertEqual(len(notes), 1)

    def test_brandless_titles_are_the_item(self):
        self.assertEqual(source_item(ITEMS, {"title": "Pixel 9", "url": "https://en.wikipedia.org/wiki/Pixel_9"}), "Google Pixel 9")
        self.assertEqual(source_item(ITEMS, {"title": "Google Pixel 10 vs Google Pixel 9", "url": "u"}), "")


class ShapeTests(unittest.TestCase):
    def test_requested_formats(self):
        self.assertIn("bulleted list", answer_shape("list the main new features of Windows 11 24H2 in bullet points"))
        self.assertIn("one sentence", answer_shape("who won the 2024 Nobel Prize in Physics? Answer in one line."))
        self.assertIn("numbered steps", answer_shape("how do I apply for an Indian passport renewal online?"))
        self.assertIn("brief", answer_shape("give me a brief summary of what JWST has discovered"))
        self.assertNotIn("brief", answer_shape("give me complete, detailed information about Chandrayaan-3"))
        self.assertIn("never answer a different question", answer_shape("anything"))


class CitationTests(unittest.TestCase):
    def packet(self):
        ident = "K446ddf7a92f2464f"
        return ident, {"sources": [{"id": ident, "url": "https://x.example/a", "title": "Award | News"}], "contextSourceIds": [ident]}

    def test_a_dropped_digit_still_cites_and_raw_ids_never_show(self):
        ident, packet = self.packet()
        text, check = finalize_citations("The mission won an award [K446ddf7a92f2464]. Also [K999999999999].", packet)
        self.assertEqual(check["citedSourceIds"], [ident])
        self.assertEqual(text, "The mission won an award [1]. Also.")
        self.assertNotIn("K446ddf7a92f2464]", text)
        self.assertNotIn("K999999999999", text)
        self.assertNotIn("|", text)


class InfoboxDisplayTests(unittest.TestCase):
    def test_mm_diagonal_gains_inches(self):
        text = infobox_text("{{Infobox mobile phone\n| display = Pixel 9: 160 mm FHD+ OLED; 2424x1080 px\n| dimensions = 152.8 mm x 72 mm\n}}")
        self.assertIn("6.3 in (160 mm)", text)
        self.assertIn("152.8 mm x 72 mm", text)


if __name__ == "__main__":
    unittest.main()
