"""Decks and workbooks asked for in everyday words reach the file makers; questions about Excel or slides stay in chat.
Found by the 2026-12-14 installed battery: "Create a 10 slide pitch deck for a startup" was answered in chat."""
import unittest

from document_tools import OutputMode, resolve_output_mode

FILES = {
    ".pptx": ["Create a 10 slide pitch deck for a startup selling solar water purifiers in rural India.",
              "Make a presentation on climate change for my class", "I need slides about the French Revolution",
              "Give me a 5-slide deck on our Q3 results", "prepare a sales deck for a coffee brand", "build a powerpoint about volcanoes",
              "Could I get a short slide show on healthy eating?", "turn this into a presentation", "design an investor deck for a fintech app"],
    ".xlsx": ["Create an Excel sheet to track my monthly budget.", "make a spreadsheet of student marks for 5 subjects",
              "I want an excel file with an EMI schedule for a 5 lakh loan", "export this table to excel",
              "put these numbers in a spreadsheet", "Generate a workbook with sales by region", "make a table of planets in excel"],
}
CHAT = ["How do I make a pivot table in Excel?", "what is a vlookup formula in excel", "Excel shortcuts for beginners",
        "tips for giving a good presentation", "How many slides should a pitch deck have?", "explain how presentation skills help at work",
        "What is the difference between Excel and Google Sheets?", "write a vba macro that colours every other row",
        "How do I add a dropdown in excel?", "my presentation is tomorrow and I'm nervous", "what makes a good investor deck?",
        "summarise the French Revolution", "conditional formatting in excel for dates"]


class Requests(unittest.TestCase):
    def test_files_asked_for_in_everyday_words(self):
        for ext, prompts in FILES.items():
            for prompt in prompts:
                mode, got, reason = resolve_output_mode(prompt)
                self.assertEqual((mode, got), (OutputMode.FILE_EXPORT, ext), f"{prompt!r}: {reason}")

    def test_questions_about_the_tools_stay_in_chat(self):
        for prompt in CHAT:
            mode, got, reason = resolve_output_mode(prompt)
            self.assertEqual(mode, OutputMode.CHAT, f"{prompt!r} -> {got}: {reason}")


if __name__ == "__main__":
    unittest.main()
