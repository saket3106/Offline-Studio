"""B4: golden image briefs. Targets: aspect, resolution tier and intent >= 95% each; meta-word stripping 100%."""
import json
import os
import re
import unittest

from imaging import parse_brief, compose_prompt, brief_chips, tier_size

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures', 'image_briefs.jsonl')
META = re.compile(r'\b(?:generate|genrate|create|creat|please|pls|can you|could you|i want|give me|show me|4k|8k|1080p|'
                  r'2160p|uhd|wallpaper|thumbnail|landscape mode|portrait orientation|16:9|9:16|4:3|3:4|banao|bana do|'
                  r'chahiye|for me|thanks)\b', re.I)


def load():
    with open(FIXTURES, encoding='utf-8') as f:
        return [json.loads(line) for line in f if line.strip()]


class GoldenBriefs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load()
        cls.results = [(c, parse_brief(c['text'], chips=c.get('chips'), template=c.get('template'))) for c in cls.cases]

    def test_fixture_size(self):
        self.assertGreaterEqual(len(self.cases), 120)

    def _rate(self, key, field):
        rows = [(c, b) for c, b in self.results if key in c['expect']]
        bad = [(c['text'], c['expect'][key], b[field]) for c, b in rows if b[field] != c['expect'][key]]
        return 1 - len(bad) / len(rows), bad

    def test_aspect(self):
        rate, bad = self._rate('aspect', 'aspect')
        self.assertGreaterEqual(rate, 0.95, bad)

    def test_tier(self):
        rate, bad = self._rate('tier', 'quality_tier')
        self.assertGreaterEqual(rate, 0.95, bad)

    def test_intent(self):
        rate, bad = self._rate('intent', 'intent')
        self.assertGreaterEqual(rate, 0.95, bad)

    def test_subject(self):
        rate, bad = self._rate('subject', 'subject')
        self.assertGreaterEqual(rate, 0.95, bad)

    def test_meta_words_always_stripped(self):
        bad = [(c['text'], b['subject']) for c, b in self.results
               if c['expect'].get('intent', 'generate') == 'generate' and META.search(b['subject'])
               and not META.search(c['expect'].get('subject', ''))]
        self.assertEqual(bad, [])

    def test_counts_styles_text_negatives(self):
        for c, b in self.results:
            e = c['expect']
            if 'count' in e:
                self.assertEqual(b['count'], e['count'], c['text'])
            if 'style' in e:
                self.assertEqual(b['style'], e['style'], c['text'])
            if 'text' in e:
                self.assertEqual([t['text'] for t in b['text_elements']], e['text'], c['text'])
            if 'negative' in e:
                self.assertEqual(b['negative'], e['negative'], c['text'])

    def test_explicit_size_kept_exactly(self):
        b = parse_brief('a sunset 1920x1080', chips={'aspect': '1:1', 'aspect_changed': True})
        self.assertEqual(b['target_resolution'], [1920, 1080])


class Composer(unittest.TestCase):
    def test_bubble_text_untouched_and_prompt_is_sentences(self):
        b = parse_brief('generate a forest image in 4k')
        self.assertEqual(b['original_text'], 'generate a forest image in 4k')
        pos, neg = compose_prompt(b)
        self.assertTrue(pos.startswith('A forest.'), pos)
        self.assertNotIn('4k', pos.lower())
        self.assertIn('watermark', neg)

    def test_template_style_block(self):
        t = {'id': 'watercolour', 'title': 'Watercolour', 'style': '{subject}, painted in loose watercolour',
             'negative': 'blurry'}
        pos, neg = compose_prompt(parse_brief('a red fox', template=t), t)
        self.assertTrue(pos.startswith('A red fox, painted in loose watercolour.'), pos)
        self.assertEqual(neg.split(', ')[0], 'blurry')

    def test_text_layer_keeps_glyphs_out_of_prompt(self):
        t = {'id': 'poster', 'style': '{subject} as a bold poster', 'text_layer': True}
        pos, _ = compose_prompt(parse_brief('a jazz night titled "BLUE NOTE"', template=t), t)
        self.assertNotIn('BLUE NOTE', pos)
        pos2, _ = compose_prompt(parse_brief('a jazz night titled "BLUE NOTE"'))
        self.assertIn('"BLUE NOTE"', pos2)

    def test_chips(self):
        chips = {c['key']: c for c in brief_chips(parse_brief('3 versions of a cat 1920x1080'))}
        self.assertEqual(chips['aspect']['value'], '16:9')
        self.assertIn('1920×1080', chips['tier']['label'])
        self.assertEqual(chips['count']['value'], 3)

    def test_tier_sizes(self):
        self.assertEqual(tier_size('16:9', 'fast'), (1344, 768))
        self.assertEqual(tier_size('16:9', 'quality'), (2688, 1536))
        self.assertEqual(tier_size('16:9', 'ultra')[0], 3840)
        self.assertEqual(tier_size('9:16', 'ultra')[1], 3840)


if __name__ == '__main__':
    unittest.main()
