"""Photo restyle (owner request 2026-11-27): a style template, or words like "make this anime", applied to an attached
photo. FLUX.2 Klein redraws the photo directly; the vision model is never loaded for it (it rarely fits in memory)."""
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import app
from imaging.compose import photo_restyle_prompt, photo_restyle_strength, photo_restyle_text, RESTYLE_DEFAULT_STRENGTH

TEMPLATES = Path(__file__).resolve().parents[1] / 'frontend-source' / 'src' / 'data' / 'image_templates'
CLAY = json.loads((TEMPLATES / 'claymation-figure.json').read_text(encoding='utf-8'))


class PromptTests(unittest.TestCase):
    def test_template_style_is_applied_to_the_photo_subject(self):
        prompt = photo_restyle_prompt({'title': CLAY['title'], 'style': CLAY['style']}, 'Restyle this photo as Claymation figure')
        self.assertTrue(prompt.startswith('Restyle the reference photo: the main subject of the reference photo as a handmade clay figure'))
        self.assertNotIn('{subject}', prompt)
        self.assertNotIn('The user adds', prompt)  # the default words add nothing
        self.assertIn('keep their face', prompt)
        self.assertNotIn('one character', prompt)  # the photo decides who is in it

    def test_template_head_counts_are_dropped(self):
        prompt = photo_restyle_prompt({'style': 'A playful caricature of {subject}: one person with friendly, gently exaggerated features.'})
        self.assertIn('the reference photo: friendly, gently exaggerated features', prompt)

    def test_the_users_own_note_is_kept(self):
        prompt = photo_restyle_prompt({'title': 'Watercolour', 'style': '{subject} in loose watercolour.'}, 'make the sky pink')
        self.assertIn('The user adds: make the sky pink.', prompt)

    def test_words_only_restyle(self):
        self.assertIn('make this anime style', photo_restyle_prompt(None, 'make this anime style'))

    def test_strength_comes_from_the_template_and_is_bounded(self):
        self.assertEqual(photo_restyle_strength({'photo_strength': 0.92}), 0.92)
        self.assertEqual(photo_restyle_strength({'photo_strength': 3}), 0.95)
        self.assertEqual(photo_restyle_strength({'photo_strength': 0.1}), 0.5)
        self.assertEqual(photo_restyle_strength({}), RESTYLE_DEFAULT_STRENGTH)
        self.assertEqual(photo_restyle_strength({'photo_strength': 'x'}), RESTYLE_DEFAULT_STRENGTH)

    def test_restyle_words_versus_content_edits(self):
        for text in ('make this anime style', 'turn this photo into a watercolour painting', 'in Ghibli style',
                     'convert it to pixel art', 'make me a 3D avatar', 'as an oil painting'):
            self.assertTrue(photo_restyle_text(text), text)
        for text in ('make the car red', 'remove the background', 'add a hat to the dog', 'brighten it'):
            self.assertFalse(photo_restyle_text(text), text)

    def test_every_template_restyles_a_photo_with_a_strength(self):
        for f in TEMPLATES.glob('*.json'):
            t = json.loads(f.read_text(encoding='utf-8'))
            self.assertTrue(0.5 <= float(t['reference_strength']) <= 0.95, f.name)


class BriefTests(unittest.TestCase):
    def test_template_photo_strength_survives_validation(self):
        brief = app.image_brief_request({'template': {'id': 'claymation-figure', 'title': 'Claymation figure', 'style': CLAY['style'],
                                                      'photo_strength': 0.92}})
        self.assertEqual(brief['template']['photo_strength'], 0.92)
        brief = app.image_brief_request({'template': {'id': 'x', 'photo_strength': 'bad'}})
        self.assertNotIn('photo_strength', brief['template'])


def backend(**extra):
    edits = []
    b = SimpleNamespace(edits=edits, variation_overrides={}, _forced_image_action=None,
                        _flux_photo_edit=lambda text, att, prompt, strength: edits.append((text, att, prompt, strength)),
                        image=lambda *a, **k: edits.append(('generate',) + a),
                        analyze=lambda *a, **k: edits.append(('vision',) + a), **extra)
    return b


class RouteTests(unittest.TestCase):
    def test_photo_with_template_goes_straight_to_flux(self):
        b = backend()
        b.variation_overrides = {'image_brief': {'template': {'id': 'claymation-figure', 'title': 'Claymation figure',
                                                              'style': CLAY['style'], 'photo_strength': 0.92}}}
        app.App.route(b, 'Restyle this photo as Claymation figure', 'car.jpg')
        self.assertEqual(len(b.edits), 1)
        text, att, prompt, strength = b.edits[0]
        self.assertEqual((att, strength), ('car.jpg', 0.92))
        self.assertIn('handmade clay figure', prompt)

    def test_attached_photo_edit_skips_the_vision_model(self):
        b = backend()
        app.App.route(b, 'add a red scarf to the dog', 'dog.png', image_intent='edit')
        self.assertEqual(b.edits[0][1:], ('dog.png', 'add a red scarf to the dog. Keep everything else in the image the same.', 0.72))
        b = backend()
        app.App.route(b, 'make this anime style', 'me.jpg', image_intent='edit')
        self.assertEqual(b.edits[0][3], RESTYLE_DEFAULT_STRENGTH)
        self.assertFalse(any(e[0] == 'vision' for e in b.edits))


class BridgeTests(unittest.TestCase):
    def test_sendStudioPrompt_carries_one_attached_photo(self):
        sent = []
        bridge = SimpleNamespace(backend=SimpleNamespace(busy=False, send=lambda text, paths: sent.append((text, json.loads(paths)))))
        options = {'brief': {'template': {'id': 'watercolour', 'title': 'Watercolour', 'style': 'x', 'photo_strength': 0.85}},
                   'photo': True, 'attachments': ['C:/p/one.jpg', 'C:/p/two.jpg', 5]}
        result = json.loads(app.DesktopBridge.sendStudioPrompt(bridge, 'Restyle this photo as Watercolour', json.dumps(options)))
        self.assertTrue(result['ok'])
        self.assertEqual(sent, [('Restyle this photo as Watercolour', ['C:/p/one.jpg'])])
        self.assertEqual(bridge.backend.studio_overrides['image_brief']['template']['photo_strength'], 0.85)
        app.DesktopBridge.sendStudioPrompt(bridge, 'a fox', json.dumps({'brief': {}}))
        self.assertEqual(sent[-1], ('a fox', []))


if __name__ == '__main__':
    unittest.main()
