"""Passages ranked by words and meaning together (passage_ranker.py)."""
import threading
import unittest

from intelligence_engine import fitting_passages
from passage_ranker import MOST, PassageRanker, candidates, fuse, readable, word_order

BLOCKS = ['The committee met in the spring to talk about the garden and its paths.',
          'After 5,730 years half of the atoms are gone; the rest keep decaying at the same pace.',
          'The half-life page is a list of links to other pages about half-life questions.',
          'Visitors can buy tickets at the gate.']


class Encoder:
    """Vectors by topic, as a real encoder would place them: decay together, everything else apart."""
    def __init__(self): self.calls = []
    def encode_batch(self, texts, size=8):
        self.calls.append(list(texts))
        return [[1.0, 0.0] if 'decay' in text or 'half-life' in text and '?' in text else [.6, .8] if 'half-life' in text else [0.0, 1.0] for text in texts]


class PassageRankerTests(unittest.TestCase):
    def test_the_passage_in_other_words_comes_up(self):
        words = {'half', 'life', 'carbon'}
        order = PassageRanker(Encoder()).order(['What is the half-life of carbon-14?'], BLOCKS, words)
        self.assertEqual(sorted(order), [0, 1, 2, 3])
        self.assertIn(1, order[:2])

    def test_words_alone_without_encoder_or_for_a_script_it_cannot_read(self):
        encoder = Encoder()
        self.assertIsNone(PassageRanker().order(['half-life?'], BLOCKS, {'half'}))
        self.assertIsNone(PassageRanker(encoder).order(['कार्बन की अर्ध आयु कितनी है?'], BLOCKS, {'half'}))
        self.assertEqual(encoder.calls, [])
        self.assertTrue(readable('Où est né Molière ?')); self.assertFalse(readable('कार्बन की आयु'))

    def test_time_used_up_or_a_fault_ends_meaning_not_the_research(self):
        spent = PassageRanker(Encoder(), seconds=0)
        self.assertIsNone(spent.order(['half-life?'], BLOCKS, {'half'}))
        class Broken:
            def encode_batch(self, texts, size=8): raise RuntimeError('no session')
        broken = PassageRanker(Broken())
        self.assertIsNone(broken.order(['half-life?'], BLOCKS, {'half'})); self.assertEqual(broken.error, 'no session')

    def test_cancel_is_passed_on(self):
        class Cancelled:
            def encode_batch(self, texts, size=8): raise InterruptedError('Embedding cancelled.')
        with self.assertRaises(InterruptedError): PassageRanker(Cancelled()).order(['half-life?'], BLOCKS, {'half'})

    def test_a_long_page_is_sampled_not_read_whole(self):
        blocks = [f'Paragraph {i} about something.' for i in range(500)]; blocks[321] = 'The half-life is named here.'
        by, score = word_order(blocks, {'half', 'life'}); picked = candidates(blocks, by, score)
        self.assertLessEqual(len(picked), MOST); self.assertIn(321, picked); self.assertGreater(max(picked), 400)

    def test_joined_order_and_the_page_order_of_what_is_chosen(self):
        self.assertEqual(fuse([1, 2, 3], [2, 1, 3])[2], 3)
        long = [block + ' ' + 'More about it. ' * 15 for block in BLOCKS]  # a short one would bring the passage after it along
        self.assertEqual(fitting_passages(long, {'half'}, 700, 2, order=[2, 0, 1, 3]), [long[0], long[2]])

    def test_the_question_is_encoded_once_for_all_pages(self):
        encoder = Encoder(); ranker = PassageRanker(encoder)
        for _ in range(3): ranker.order(['What is the half-life?'], BLOCKS, {'half'})
        self.assertEqual(sum('What is the half-life?' in call for call in encoder.calls), 1)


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


if __name__ == '__main__': unittest.main()
