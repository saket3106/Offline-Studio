"""The find/replace texts of an edit request never include the request's own wording (real app 2026-11-17)."""
import unittest

from document_tools import parse_direct_edit


class EditWordingTests(unittest.TestCase):
    def pair(self, prompt):
        plan = parse_direct_edit(prompt)
        self.assertTrue(plan, prompt)
        return plan[0]["find"], plan[0]["replace"]

    def test_where_the_edit_happens_is_not_part_of_the_new_text(self):
        for prompt in ["replace Ann Lee with Zoe Quixley-Montgomery in this pdf",
                       "change Ann Lee to Zoe Quixley-Montgomery in the attached certificate please",
                       "Replace Ann Lee with Zoe Quixley-Montgomery everywhere.",
                       "replace the name Ann Lee with Zoe Quixley-Montgomery in this document and save it as pdf",
                       "update Ann Lee to Zoe Quixley-Montgomery in my resume"]:
            self.assertEqual(self.pair(prompt), ("Ann Lee", "Zoe Quixley-Montgomery"), prompt)

    def test_quoted_text_is_kept_exactly(self):
        self.assertEqual(self.pair('replace "Ann Lee" with "Lee in this pdf"'), ("Ann Lee", "Lee in this pdf"))

    def test_plain_requests_are_unchanged(self):
        self.assertEqual(self.pair("change John Doe to Jane Doe"), ("John Doe", "Jane Doe"))
        self.assertEqual(self.pair("replace Q3 report with Q4 report"), ("Q3 report", "Q4 report"))
        self.assertEqual(self.pair("replace Bank of India with State Bank of India"), ("Bank of India", "State Bank of India"))


if __name__ == "__main__":
    unittest.main()
