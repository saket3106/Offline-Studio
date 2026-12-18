"""Attached documents found by meaning where the question uses other words (evidence_engine.py)."""
import unittest


class DocumentMeaningTests(unittest.TestCase):
    """Attached documents: meaning weighs as much as the question's words are unknown to the document."""
    def setUp(self):
        import evidence_engine
        self.engine = evidence_engine
        pages = ['1. Taxi fares\n\nKavita Shah approves every trip. ' + 'Receipts are kept for a year. ' * 12, '2. Rail tickets\n\nOmar Aziz approves every trip. ' + 'Seats are booked early. ' * 12,
                 '3. Meals\n\nPetra Novak approves every bill. ' + 'Lunch is paid on the road. ' * 12]
        self.passages = evidence_engine.Passages(evidence_engine.split_plain('\n\n'.join(pages), 'policy.txt'))
        class Topics:
            calls = 0
            def encode_batch(self, texts, size=8):
                Topics.calls += 1
                return [[1.0, 0.0] if any(word in text.casefold() for word in ('cab', 'taxi')) else [0.0, 1.0] for text in texts]
        self.topics = Topics()

    def test_other_words_find_the_section(self):
        self.assertEqual(self.passages.unknown_share('cab rides'), 1.0)
        chosen = self.engine.choose(self.passages, ['Who signs off cab rides?'], 500, self.topics)
        self.assertIn('Kavita Shah', ' '.join(chunk.text for chunk, _ in chosen))

    def test_the_documents_own_words_do_not_need_the_encoder(self):
        self.assertEqual(self.engine.choose(self.passages, ['rail tickets'], 500, self.topics), self.engine.choose(self.passages, ['rail tickets'], 500))
        self.assertEqual(self.topics.calls, 0)

    def test_vectors_stay_with_the_document(self):
        self.engine.choose(self.passages, ['cab rides'], 500, self.topics); first = self.topics.calls
        self.engine.choose(self.passages, ['cab drivers'], 500, self.topics)
        self.assertEqual(self.topics.calls, first + 1)  # only the new question

    def test_a_question_in_another_script_stays_with_the_words(self):
        self.assertFalse(self.engine.readable("टैक्सी का किराया कितना है?"))
        self.engine.choose(self.passages, ["टैक्सी का किराया"], 500, self.topics)
        self.assertEqual(self.topics.calls, 0)


if __name__ == '__main__': unittest.main()
