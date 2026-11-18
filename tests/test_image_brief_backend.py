"""B1/B2 backend: the bridge keeps a validated brief, and the image path plans size and prompt from it."""
import unittest

from app import studio_overrides, image_brief_request, image_brief_plan, image_text_layer


class BriefBridge(unittest.TestCase):
    def test_overrides_keep_a_validated_brief(self):
        out = studio_overrides({'seed': 7, 'brief': {'aspect': '9:16', 'aspect_changed': 1, 'tier': 'high',
                                                     'template': {'id': 'tarot-card', 'style': '{subject} as a card', 'aspect': '9:16', 'text_layer': 0},
                                                     'headline': '  Hello   world '}})
        self.assertEqual(out['flux_seed'], 7)
        b = out['image_brief']
        self.assertEqual((b['aspect'], b['aspect_changed'], b['tier'], b['headline']), ('9:16', True, 'ultra', 'Hello world'))
        self.assertEqual(b['template']['id'], 'tarot-card')
        self.assertFalse(b['template']['text_layer'])

    def test_bad_values_are_dropped(self):
        b = image_brief_request({'aspect': '7:5', 'template': {'id': '../../x', 'style': 'x'}})
        self.assertNotIn('aspect', b)
        self.assertNotIn('template', b)

    def test_no_brief_means_no_key(self):
        self.assertNotIn('image_brief', studio_overrides({'seed': 3}))


class BriefPlan(unittest.TestCase):
    CFG = {'flux_width': 1280, 'flux_height': 720, 'flux_detail_level': 'standard', 'flux_model': 'flux-2-klein-9b-Q4_K_M.gguf'}

    def test_frame1_typed_4k_wins_over_an_untouched_chip(self):
        brief, prompt, negative, plan = image_brief_plan('generate a forest image in 4k', {'aspect': '16:9', 'tier': 'fast'}, self.CFG)
        self.assertEqual(brief['subject'], 'a forest')
        self.assertEqual((plan['target_width'], plan['target_height']), (3840, 2160))
        self.assertEqual((plan['native_width'], plan['native_height']), (1344, 768))
        self.assertTrue(plan['upscale_needed'])
        self.assertTrue(prompt.startswith('A forest.'))
        self.assertNotIn('4k', prompt.lower())

    def test_fast_tier_generates_natively(self):
        _, _, _, plan = image_brief_plan('a red fox', {'aspect': '4:3', 'tier': 'fast'}, self.CFG)
        self.assertEqual((plan['target_width'], plan['target_height']), (1152, 896))
        self.assertFalse(plan['upscale_needed'])
        self.assertFalse(plan['detail_refine'])

    def test_template_style_and_negative(self):
        tpl = {'id': 'watercolour', 'style': '{subject} in loose watercolour', 'negative': 'blurry', 'aspect': '4:3'}
        brief, prompt, negative, plan = image_brief_plan('a fox', {'template': tpl, 'tier': 'quality'}, self.CFG)
        self.assertEqual(brief['aspect'], '4:3')
        self.assertTrue(prompt.startswith('A fox in loose watercolour.'))
        self.assertTrue(negative.startswith('blurry'))
        self.assertTrue(plan['detail_refine'])

    def test_headline_from_the_composer_becomes_a_text_element(self):
        tpl = {'id': 'poster-bold-type', 'style': '{subject} as a poster', 'text_layer': True}
        brief, prompt, _, _ = image_brief_plan('a jazz night', {'template': tpl, 'headline': 'BLUE NOTE'}, self.CFG)
        self.assertEqual(brief['text_elements'], [{'text': 'BLUE NOTE', 'role': 'headline'}])
        self.assertNotIn('BLUE NOTE', prompt)


if __name__ == '__main__':
    unittest.main()


class TextLayer(unittest.TestCase):
    def test_headline_is_drawn_in_the_requested_area_only(self):
        import os, tempfile
        from PIL import Image, ImageChops
        from app import image_text_layer
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'a.png')
            Image.new('RGB', (896, 1152), (30, 40, 70)).save(path)
            brief = {'text_elements': [{'text': 'The Quiet Sea', 'role': 'headline'}]}
            self.assertEqual(image_text_layer(path, brief, {'text_layer': True, 'text_place': 'top', 'text_face': 'serif'}), 'The Quiet Sea')
            with Image.open(path) as out:
                self.assertEqual(out.size, (896, 1152))
                diff = ImageChops.difference(out.convert('RGB'), Image.new('RGB', (896, 1152), (30, 40, 70)))
                box = diff.getbbox()
            self.assertIsNotNone(box)
            self.assertLess(box[3], 1152 * 0.32)  # only the top band changed
            # Light text on a dark background.
            with Image.open(path) as out:
                self.assertGreater(max(out.convert('L').getextrema()), 200)

    def test_no_layer_without_a_text_template(self):
        self.assertEqual(image_text_layer('x.png', {'text_elements': [{'text': 'HI'}]}, {'text_layer': False}), '')
        self.assertEqual(image_text_layer('x.png', {'text_elements': []}, {'text_layer': True}), '')
