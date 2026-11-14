"""Comparison figures are read from each item's own pages and the finished table is checked (2026-11-14)."""
import unittest

from intelligence_engine import comparison_specs, correct_comparison_table, page_specs, source_item, spec_facts_text

PIXEL = "Pixel 9 tech specs\nDisplay 6.3-inch Actua display, 60-120 Hz\nBattery Typical 4700 mAh\nRear camera 50 MP main, 48 MP ultrawide\nFront 10.5 MP\nWeight 198 g\n12 GB RAM\nup to 27W fast charging"
IPHONE = "6.1-inch Super Retina XDR display. 3561 mAh battery. 48MP Fusion camera. 170 grams. 60Hz. 128 GB storage, 5G."
A, B, C = "K" + "a" * 16, "K" + "b" * 16, "K" + "c" * 16


def sources():
    return [{"id": A, "title": "Pixel 9 tech specs", "url": "https://store.example/pixel_9_specs", "specs": page_specs(PIXEL)},
            {"id": B, "title": "iPhone 16 - Technical Specifications", "url": "https://apple.example/iphone-16/specs", "specs": page_specs(IPHONE)},
            {"id": C, "title": "Pixel 9 Pro specs", "url": "https://x.example/p", "specs": page_specs("5060 mAh 6.3-inch")}]


class SpecTests(unittest.TestCase):
    def test_page_figures(self):
        self.assertEqual(page_specs(PIXEL), {"Battery": ("4700", "mAh"), "Display": ("6.3", "inches"), "Refresh rate": ("120", "Hz"),
                                             "Main camera": ("50", "MP"), "Weight": ("198", "g"), "Charging": ("27", "W"), "RAM": ("12", "GB")})
        self.assertNotIn("Weight", page_specs("supports 5G and 128 GB"))
        self.assertEqual(page_specs("Engine 349.34 cc, torque 27 Nm, mileage 36 kmpl")["Engine"], ("349.34", "cc"))

    def test_only_an_items_own_pages_count(self):
        items = ["iPhone 16", "Pixel 9"]
        self.assertEqual(source_item(items, sources()[0]), "Pixel 9")
        self.assertEqual(source_item(items, sources()[2]), "")  # a Pro page is not the base model
        specs = comparison_specs(items, sources())
        self.assertEqual(specs["Pixel 9"]["Battery"]["value"], "4700")
        self.assertEqual(specs["iPhone 16"]["Battery"]["sources"], [B])
        self.assertIn("Pixel 9: battery 4700 mAh", spec_facts_text(specs))

    def test_disagreement_is_reported_not_overwritten(self):
        rows = sources()[:2] + [{"id": C, "title": "Pixel 9 review", "url": "u", "specs": {"Battery": ("4800", "mAh")}}]
        specs = comparison_specs(["iPhone 16", "Pixel 9"], rows)
        self.assertIn("another source says 4800 mAh", spec_facts_text(specs))
        answer = "| Spec | iPhone 16 | Pixel 9 |\n|---|---|---|\n| Battery | 3561 mAh | 4800 mAh [%s] |" % C
        self.assertEqual(correct_comparison_table(answer, specs), (answer, []))

    def test_table_is_corrected(self):
        specs = comparison_specs(["iPhone 16", "Pixel 9"], sources())
        answer = ("Intro.\n\n| Aspect | iPhone 16 | Pixel 9 |\n|---|---|---|\n| Battery | 3561 mAh [%s] | 5060 mAh [%s] |\n"
                  "| Main camera | 48 MP | not in sources |\n| Ultrawide camera | 12 MP | 48 MP |\n| Weight | 170 g | 199 g |\n\nDone." % (B, C))
        fixed, notes = correct_comparison_table(answer, specs)
        self.assertIn("| Battery | 3561 mAh [%s] | 4700 mAh [%s] |" % (B, A), fixed)
        self.assertIn("| 50 MP [%s] |" % A, fixed)
        self.assertIn("| Ultrawide camera | 12 MP | 48 MP |", fixed)
        self.assertIn("198 g", fixed)
        self.assertEqual({n["spec"] for n in notes}, {"Battery", "Main camera", "Weight"})
        self.assertTrue(fixed.startswith("Intro.") and fixed.endswith("Done."))

    def test_no_specs_no_change(self):
        self.assertEqual(correct_comparison_table("| a | b |\n|---|---|\n| 1 | 2 |", {}), ("| a | b |\n|---|---|\n| 1 | 2 |", []))

    def test_body_size_and_panorama_are_not_specs(self):
        """Real app 20261114l: Apple's spec page gave Display 5.81 (the height) and camera 63 MP (panorama)."""
        from intelligence_engine import page_specs
        text = ("Size and Weight Width: 2.82 inches (71.6 mm) Height: 5.81 inches (147.6 mm) Depth: 0.31 inch (7.80 mm) "
                "Weight: 6.00 ounces (170 grams) Display Super Retina XDR display 6.1‑inch (diagonal) all-screen OLED. "
                "48MP Fusion camera. Panorama (up to 63MP)")
        specs = page_specs(text)
        self.assertEqual(specs["Display"], ("6.1", "inches"))
        self.assertEqual(specs["Main camera"], ("48", "MP"))
        self.assertEqual(specs["Weight"], ("170", "g"))


if __name__ == "__main__":
    unittest.main()
