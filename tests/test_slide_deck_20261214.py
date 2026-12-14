"""Slide engine (owner 2026-12-14, super-app suite 2): layouts by content, themes, text that fits, real charts."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pptx import Presentation
from pptx.oxml.ns import qn
from pptx.util import Emu

import slide_deck
from slide_deck import THEMES, choose_theme, markdown_to_deck, number_value, render_deck, text_height_in, validate_deck

DECK = """# Q3 Business Review
Prepared for the leadership team, October 2026

# Executive Summary
- Revenue grew 18% year over year, ahead of plan
- Customer churn fell to its lowest level in two years
- Two new markets launched on schedule

# Key Metrics
- Revenue: $4.2M (up 18%)
- Active users: 128,400
- Churn: 2.1%
- NPS: 61

# Revenue by Quarter
| Quarter | Revenue ($k) | Costs ($k) |
|---|---|---|
| Q1 2026 | 3100 | 2400 |
| Q2 2026 | 3600 | 2550 |
| Q3 2026 | 4200 | 2700 |
| Q4 2026 | 4600 | 2800 |
- Revenue is rising faster than costs

# Build vs Buy
- Full control of the roadmap
- Higher upfront engineering cost
- Faster time to market
- Recurring licence fees

# Roadmap
- Q4 2026: Launch the self-serve plan
- Q1 2027: Enter the German market
- Q2 2027: Release the mobile app

# Our Options
### Option A: Expand sales team
- Hire 12 account executives
- Focus on enterprise deals
### Option B: Product-led growth
- Free tier with upgrade prompts
- Invest in onboarding
Notes: Recommend option B.

# Next Steps
- Approve the German launch budget
- Start hiring for the mobile team
"""

LONG = "# Risks\n" + "\n".join(f"- Risk number {n}: hiring, currency, competition, support volume and data residency could all slow the launch by a quarter" for n in range(8))


def build(markdown, request=""):
    folder = tempfile.mkdtemp()
    target = Path(folder) / "deck.pptx"
    deck = slide_deck.create_deck(markdown, target, request)
    return deck, Presentation(str(target)), target


class LayoutsFollowTheContent(unittest.TestCase):
    def test_each_layout_is_chosen_from_what_the_model_wrote(self):
        deck = markdown_to_deck(DECK)
        self.assertEqual([s["layout"] for s in deck["slides"]],
                         ["title", "summary", "kpi", "chart", "two_column", "timeline", "two_column", "bullets"])
        self.assertEqual(validate_deck(deck), [])
        kpi = deck["slides"][2]["kpis"][0]
        self.assertEqual((kpi["label"], kpi["value"], kpi["note"]), ("Revenue", "$4.2M", "up 18%"))
        chart = deck["slides"][3]["chart"]
        self.assertEqual((chart["kind"], chart["categories"][0], chart["series"][0]["values"]), ("line", "Q1 2026", [3100, 3600, 4200, 4600]))
        self.assertEqual(deck["slides"][3]["insights"], ["Revenue is rising faster than costs"])
        compare = deck["slides"][4]
        self.assertEqual((compare["left"]["heading"], compare["right"]["heading"], len(compare["left"]["bullets"])), ("Build", "Buy", 2))
        self.assertEqual(deck["slides"][5]["events"][1], {"when": "Q1 2027", "text": "Enter the German market"})
        self.assertEqual(deck["slides"][6]["notes"], "Recommend option B.")

    def test_plain_lists_stay_bullets_and_numbered_decks_keep_their_slides(self):
        deck = markdown_to_deck("# Deck overview\n\n## Slide 1: Alpha\n- First detail\n- Second detail\n\n## Slide 2: Beta\n- Third detail\n\n## Slide 3: Gamma\n- Fourth detail")
        self.assertEqual([s["title"] for s in deck["slides"]], ["Alpha", "Beta", "Gamma"])
        self.assertEqual(deck["slides"][0]["kicker"], "Deck overview")
        deck = markdown_to_deck("# Plan\nA short subtitle\n## Goals\n- Ship v2\n- Hire two people\n## Budget\n- Keep costs flat\n- Review in March")
        self.assertEqual([s["layout"] for s in deck["slides"]], ["title", "bullets", "bullets"])
        # "Options" alone is not a comparison: an odd or ungrouped list is never split into columns.
        self.assertEqual(markdown_to_deck("# A\nsub\n# Options\n- one\n- two\n- three\n- four")["slides"][1]["layout"], "bullets")

    def test_numbers_are_read_not_recomputed(self):
        self.assertEqual([number_value(v) for v in ("$1,250", "12.5%", "3.4M", "-7", "2k", "abc", "")], [1250, 12.5, 3.4e6, -7, 2000, None, None])
        pie = markdown_to_deck("# t\nx\n# Market share\n| Vendor | Share % |\n|---|---|\n| A | 50 |\n| B | 30 |\n| C | 20 |")
        self.assertEqual(pie["slides"][1]["chart"]["kind"], "pie")


class ThemesAndDrawing(unittest.TestCase):
    def test_the_request_picks_the_theme(self):
        self.assertEqual([choose_theme(t) for t in ("a clean light deck", "board meeting, professional", "climate report",
                                                     "a vibrant marketing pitch", "", "make it dark")],
                         ["paper", "slate", "forest", "sunset", "midnight", "midnight"])

    def test_every_theme_draws_a_deck_powerpoint_can_open(self):
        for theme in THEMES:
            with self.subTest(theme=theme):
                deck = markdown_to_deck(DECK)
                deck["theme"] = theme
                with tempfile.TemporaryDirectory() as folder:
                    target = Path(folder) / "deck.pptx"
                    count = render_deck(deck, target)
                    pres = Presentation(str(target))
                    self.assertEqual(len(pres.slides), count)
                    for slide in pres.slides:
                        for shape in slide.shapes:
                            # One autofit choice per text body: two made PowerPoint call the file corrupt (found 2026-12-14).
                            if shape.has_text_frame:
                                body = shape.text_frame._txBody.find(qn("a:bodyPr"))
                                fits = [c for c in body if c.tag in (qn("a:noAutofit"), qn("a:normAutofit"), qn("a:spAutoFit"))]
                                self.assertLessEqual(len(fits), 1)
                            # Nothing is drawn off the slide.
                            self.assertGreaterEqual(shape.left, 0)
                            self.assertGreaterEqual(shape.top, 0)
                            self.assertLessEqual(shape.left + shape.width, pres.slide_width + Emu(10))
                            self.assertLessEqual(shape.top + shape.height, pres.slide_height + Emu(10))

    def test_text_fits_its_box(self):
        _, pres, _ = build(DECK + "\n" + LONG)
        for number, slide in enumerate(pres.slides, 1):
            for shape in slide.shapes:
                if not shape.has_text_frame or not shape.text_frame.text.strip():
                    continue
                paragraphs = shape.text_frame.paragraphs
                size = paragraphs[0].font.size.pt
                needed = text_height_in([p.text for p in paragraphs], shape.width / 914400, size, gap_pt=size * 0.45)
                self.assertLessEqual(needed, shape.height / 914400 + 0.05, f"slide {number}: {shape.text_frame.text[:40]!r}")
                self.assertGreaterEqual(size, 11)

    def test_long_slides_continue_evenly(self):
        deck, pres, _ = build("# Title\nsub\n" + LONG)
        titles = [s.shapes[0].text_frame.text for s in list(pres.slides)[1:] if s.shapes[0].has_text_frame]
        bodies = [[sh for sh in s.shapes if sh.has_text_frame and "Risk number" in sh.text_frame.text][0] for s in list(pres.slides)[1:]]
        counts = [len(b.text_frame.paragraphs) for b in bodies]
        self.assertEqual(sum(counts), 8)
        self.assertLessEqual(max(counts) - min(counts), 1)  # 4 + 4, never 7 + 1
        self.assertTrue(any("(cont.)" in t for t in titles))

    def test_charts_are_real_powerpoint_charts_and_notes_are_kept(self):
        _, pres, _ = build(DECK)
        charts = [sh.chart for s in pres.slides for sh in s.shapes if sh.has_chart]
        self.assertEqual(len(charts), 1)
        plot = charts[0].plots[0]
        self.assertEqual(list(plot.categories), ["Q1 2026", "Q2 2026", "Q3 2026", "Q4 2026"])
        self.assertEqual(list(plot.series[1].values), [2400, 2550, 2700, 2800])
        axis = charts[0].value_axis.tick_labels
        self.assertEqual((axis.number_format, axis.number_format_is_linked), ("#,##0", False))  # 2,400 not 2400 (installed check 20261214f)
        notes = [s.notes_slide.notes_text_frame.text for s in pres.slides if s.has_notes_slide]
        self.assertIn("Recommend option B.", notes)

    def test_a_bad_plan_is_refused_before_drawing(self):
        self.assertTrue(validate_deck({"theme": "neon", "slides": []}))
        bad = {"theme": "paper", "slides": [{"layout": "chart", "title": "x", "chart": {"kind": "column", "categories": ["a", "b"], "series": [{"name": "s", "values": [1]}]}},
                                            {"layout": "spiral", "title": "y"}, {"layout": "two_column", "title": "z", "left": {"bullets": ["a"]}, "right": {"bullets": []}}]}
        problems = validate_deck(bad)
        self.assertEqual(len(problems), 3, problems)
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(ValueError):
            render_deck(bad, Path(folder) / "x.pptx")


class WhatTheRealModelWrote(unittest.TestCase):
    """Shapes from the 2026-12-14 installed battery (Qwen3.5-9B): no slide may say it has no details."""
    def layouts(self, md):
        return [(s["layout"], s["title"], s.get("subtitle", ""), s.get("left", {}).get("heading", "")) for s in markdown_to_deck(md)["slides"]]

    def test_a_subtitle_written_as_a_heading_stays_on_the_title_slide(self):
        md = "# The Water Cycle\n## An Interactive Guide for 8th Grade Science\n\n# What is it?\n* Water moves\n* States change\n"
        self.assertEqual(self.layouts(md)[0], ("title", "The Water Cycle", "An Interactive Guide for 8th Grade Science", ""))

    def test_sections_written_as_top_headings_become_columns_or_section_slides(self):
        md = ("# Python vs JavaScript\nChoose wisely\n\n# Syntax\n# Python\n* Indentation\n* Dynamic\n\n# JavaScript\n* Braces\n* let/const\n\n"
              "# Jobs\n# Python Roles\n* Data\n# JavaScript Roles\n* Frontend\n# Salary\n* Good\n")
        got = self.layouts(md)
        self.assertEqual(got[1], ("two_column", "Syntax", "", "Python"))
        self.assertEqual(got[2][:2], ("title", "Jobs"))  # three sections follow: a section title slide
        self.assertEqual(len(got), 6)
        with tempfile.TemporaryDirectory() as folder:
            render_deck(markdown_to_deck(md), Path(folder) / "d.pptx")
            text = " ".join(sh.text_frame.text for sl in Presentation(Path(folder) / "d.pptx").slides for sh in sl.shapes if sh.has_text_frame)
        self.assertNotIn("no details", text)

    def test_a_title_slide_of_label_lines_is_named_after_the_startup(self):
        md = ("## Slide 1: Title Slide\n**Startup Name:** SuryaPure\n**Tagline:** Clean Water, Powered by the Sun.\n**Presenter:** [Your Name]\n"
              "**Date:** December 14, 2026\n\n## Slide 2: The Problem\nRural India lacks safe water.\n")
        self.assertEqual(self.layouts(md)[0], ("title", "SuryaPure", "Clean Water, Powered by the Sun.", ""))


    def test_a_table_of_words_is_a_real_table_continued_when_long(self):
        md = ("# L\n\n## Python vs JavaScript\n| Aspect | Python | JavaScript |\n|---|---|---|\n| Syntax | Indentation | Braces |\n| Speed | Slower | Faster |\n"
              "- Both are free\n\n## Long\n| A | B |\n|---|---|\n" + "".join(f"| r{i} | v{i} |\n" for i in range(12)) +
              "\n## Wide\n| " + " | ".join(f"H{i}" for i in range(8)) + " |\n|" + "---|" * 8 + "\n" + "".join("| " + " | ".join("x" for _ in range(8)) + " |\n" for _ in range(3)))
        slides = markdown_to_deck(md)["slides"]
        self.assertEqual([s["layout"] for s in slides], ["title", "table", "table", "bullets"])  # 8 columns do not fit a slide
        self.assertEqual((slides[1]["header"], slides[1]["insights"]), (["Aspect", "Python", "JavaScript"], ["Both are free"]))
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(render_deck(markdown_to_deck(md), Path(folder) / "t.pptx"), 5)  # 12 rows: 6 + 6 on two slides
            tables = [sh.table for sl in Presentation(Path(folder) / "t.pptx").slides for sh in sl.shapes if sh.has_table]
        self.assertEqual([len(t.rows) for t in tables], [3, 7, 7])
        self.assertEqual(tables[0].cell(0, 1).text, "Python")


    def test_code_is_drawn_as_code_and_one_section_is_its_own_slide(self):
        md = '# Python basics\n\n## Hello world\nPrint a line:\n```python\nfor i in range(3):\n    print(i)\n```\n- Runs anywhere\n'
        slides = markdown_to_deck(md)["slides"]
        self.assertEqual([(s["layout"], s["title"]) for s in slides], [("title", "Python basics"), ("code", "Hello world")])
        self.assertEqual(slides[1]["code"], ["for i in range(3):", "    print(i)"])
        self.assertEqual(slides[1]["bullets"], ["Print a line", "Runs anywhere"])
        with tempfile.TemporaryDirectory() as folder:
            render_deck(markdown_to_deck(md), Path(folder) / "c.pptx")
            fonts = {p.font.name for sl in Presentation(Path(folder) / "c.pptx").slides for sh in sl.shapes if sh.has_text_frame
                     for p in sh.text_frame.paragraphs if p.text.strip().startswith("print")}
        self.assertEqual(fonts, {"Consolas"})
        self.assertEqual([(s["title"], s.get("subtitle")) for s in markdown_to_deck("# Title\n## A guide\n")["slides"]], [("Title", "A guide")])


class TheAppUsesIt(unittest.TestCase):
    def test_new_decks_use_the_layouts_and_keep_a_plain_fallback(self):
        from document_tools import create_document_from_markdown
        with tempfile.TemporaryDirectory() as folder:
            path, summary = create_document_from_markdown(DECK, ".pptx", folder, request="a light deck please")
            pres = Presentation(path)
            self.assertTrue(any(sh.has_chart for s in pres.slides for sh in s.shapes))
            self.assertEqual(pres.slides[0].background.fill.fore_color.rgb, (255, 255, 255))  # paper theme
            self.assertIn("slides", summary)
            with patch.object(slide_deck, "render_deck", side_effect=RuntimeError("boom")):
                path, _ = create_document_from_markdown(DECK, ".pptx", folder)
            pres = Presentation(path)
            self.assertFalse(any(sh.has_chart for s in pres.slides for sh in s.shapes))
            self.assertGreater(len(pres.slides), 3)

    def test_the_authoring_prompt_asks_for_layout_friendly_markdown(self):
        source = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn('"Label: value" bullets', source)
        self.assertIn("request=self.text", source)


if __name__ == "__main__":
    unittest.main()
