"""A follow-up about the second attached document is about the chat's documents too."""
import tempfile
import unittest
from pathlib import Path

import app


class SecondDocument(unittest.TestCase):
    def ask(self, text, files):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name, content in files:
                path = Path(folder) / name
                if content is not None: path.write_text(content, encoding='utf-8')
                paths.append(str(path))
            worker, said = app.DocumentTurnWorker(text, paths, [('user', 'What are these?', paths[0]), ('assistant', 'Two lists.', '')]), []
            worker.result.connect(said.append); worker.run()
            return said

    FILES = [('plants.txt', 'Roses need water twice a week.'), ('tools.txt', 'The ladder is stored with Priya in the cellar.')]

    def test_question_about_the_second_file(self):
        self.assertEqual(self.ask('Where is the ladder stored?', self.FILES), [True])

    def test_question_about_the_first_file(self):
        self.assertEqual(self.ask('How often do roses need water?', self.FILES), [True])

    def test_other_subject_stays_in_the_chat(self):
        self.assertEqual(self.ask('What is the capital of Norway?', self.FILES), [False])

    def test_an_unreadable_file_does_not_hide_the_other(self):
        self.assertEqual(self.ask('Where is the ladder stored?', [('gone.txt', None), self.FILES[1]]), [True])


if __name__ == '__main__':
    unittest.main()
