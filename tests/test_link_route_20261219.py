"""A web address is a page to read, never a file in the user's folder (2026-12-19)."""
import unittest

from router import agent_route


class LinkRouteTests(unittest.TestCase):
    def test_a_link_stays_in_chat(self):
        for text in ("Read https://example.org/spec/rfc1.html and tell me what it says.", "Summarise https://example.com/docs/report.pdf",
                     "Compare https://example.com/a.csv with https://example.com/b.csv", "Read www.example.com/guide.html please", "Describe https://example.com/photo.png"):
            self.assertEqual(agent_route(text), "chat", text)

    def test_files_of_the_user_still_go_to_the_agent(self):
        for text in ("Read src/index.html and tell me what it does", "Read index.html and compare it with https://example.com/index.html",
                     "Save the text of https://example.com/a into notes.md"):
            self.assertEqual(agent_route(text), "agent", text)


if __name__ == "__main__":
    unittest.main()
