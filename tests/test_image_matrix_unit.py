"""F1/F2 unit tier: every registry template and every image-intent phrasing, without running the image model.

F1 (registry-driven, so new templates are covered automatically):
  * each template's brief maps to the exact native and tier sizes on the backend (the "exact dimensions" gate);
  * the composed prompt has no placeholders, quotes or dangling commas, with or without a subject;
  * text-bearing templates keep the headline verbatim in the brief and out of the diffusion prompt (C7 type layer).
F2: the image-intent router on 30 phrasings (generate / edit / not an image request), accuracy >= 95%.
The VL-judge and real-generation tiers need the local FLUX and Qwen3-VL models and are run separately.
"""
import json
import re
import subprocess
import unittest
from pathlib import Path

from app import parse_image_resolution_intent
from router import image_turn_intent

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = sorted((ROOT / 'frontend-source' / 'src' / 'data' / 'image_templates').glob('*.json'))
ASPECT_SIZE = {'1:1': (768, 768), '3:4': (768, 1024), '4:3': (1024, 768), '9:16': (576, 1024), '16:9': (1024, 576), '21:9': (1280, 544)}


def fill(template, slots):
    """Python mirror of images.jsx fillTemplate (kept in step by test_fill_matches_frontend)."""
    prompt = str(template.get('prompt') or '')
    for slot in template.get('slots') or []:
        value = re.sub(r'["{}]', '', str(slots.get(slot['key']) or '').strip())
        if value:
            prompt = prompt.replace('{' + slot['key'] + '}', value)
        elif slot['key'] == 'subject':
            prompt = prompt.replace('{subject}', 'a subject of your choice')
        else:
            prompt = re.sub(r',\s*[^,]*"\{' + slot['key'] + r'\}"[^,]*', '', prompt).replace('{' + slot['key'] + '}', '')
    return re.sub(r'\s{2,}', ' ', prompt).strip()


class TemplateMatrixUnit(unittest.TestCase):
    def setUp(self):
        self.templates = [json.loads(p.read_text(encoding='utf-8')) for p in TEMPLATES]

    def test_registry_is_not_empty(self):
        self.assertGreaterEqual(len(self.templates), 30)

    CFG = {'flux_width': 1344, 'flux_height': 768, 'flux_detail_level': 'standard', 'flux_model': 'flux-2-klein-9b-Q4_K_M.gguf'}

    def test_every_template_maps_to_exact_backend_dimensions(self):
        # The template travels as a brief; its aspect gives the native ~1 MP size, and the tier the output size.
        from app import image_brief_plan
        from imaging import native_size, tier_size
        for t in self.templates:
            for tier in ('fast', 'quality', 'ultra'):
                with self.subTest(template=t['id'], tier=tier):
                    self.assertIn(t.get('aspect'), ASPECT_SIZE, 'aspect has no size chip')
                    brief, _, _, plan = image_brief_plan('a ceramic mug on a wooden table', {'template': t, 'tier': tier}, self.CFG)
                    self.assertEqual(brief['aspect'], t['aspect'])
                    self.assertEqual((plan['native_width'], plan['native_height']), native_size(t['aspect']))
                    self.assertEqual((plan['target_width'], plan['target_height']), tier_size(t['aspect'], tier))

    def test_slots_fill_cleanly_and_optional_clauses_drop(self):
        from app import image_brief_plan
        for t in self.templates:
            with self.subTest(template=t['id']):
                _, full, _, _ = image_brief_plan('a ceramic mug', {'template': t}, self.CFG)
                self.assertIn('a ceramic mug', full.lower())
                _, empty, _, _ = image_brief_plan('', {'template': t}, self.CFG)
                self.assertIn(t['preview_subject'].lower(), empty.lower())
                for text in (full, empty):
                    self.assertNotRegex(text, r'[{}]')
                    self.assertNotRegex(text, r',\s*,|,\s*$|^\s*,|""|\.\s*\.')

    def test_text_templates_keep_the_headline_verbatim(self):
        # C7: the headline is kept exactly in the brief and set as a type layer; it never enters the diffusion prompt.
        from app import image_brief_plan
        text_templates = [t for t in self.templates if t.get('text_layer')]
        self.assertGreaterEqual(len(text_templates), 7)
        for t in text_templates:
            with self.subTest(template=t['id']):
                brief, prompt, _, _ = image_brief_plan('a park', {'template': t, 'headline': 'SUMMER FAIR 2026'}, self.CFG)
                self.assertEqual(brief['text_elements'][0]['text'], 'SUMMER FAIR 2026')
                self.assertNotIn('SUMMER FAIR 2026', prompt)
                self.assertTrue(any(s['key'] == 'text' for s in t['slots']))

    def test_photo_templates_declare_a_reference_strength(self):
        for t in self.templates:
            if t.get('requires_photo'):
                with self.subTest(template=t['id']):
                    self.assertGreater(float(t.get('reference_strength') or 0), 0)

    def test_fill_matches_frontend(self):
        # The JS fillTemplate is the source of truth; run it on every template and compare with the mirror above.
        script = (
            "import fs from 'node:fs';"
            "const src=fs.readFileSync('frontend-source/src/images.jsx','utf8');"
            "const body=src.slice(src.indexOf('export function fillTemplate'),src.indexOf('/** B1/B2'));"
            "const fillTemplate=new Function(body.replace('export function fillTemplate','return function')+'')();"
            "const out={};for(const f of fs.readdirSync('frontend-source/src/data/image_templates').filter(n=>n.endsWith('.json'))){"
            "const t=JSON.parse(fs.readFileSync('frontend-source/src/data/image_templates/'+f,'utf8'));"
            "out[t.id]=[fillTemplate(t,{subject:'a red fox',text:'HELLO'}),fillTemplate(t,{})];}"
            "console.log(JSON.stringify(out));")
        res = subprocess.run(['node', '--input-type=module', '-e', script], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(res.returncode, 0, res.stderr)
        js = json.loads(res.stdout)
        for t in self.templates:
            with self.subTest(template=t['id']):
                self.assertEqual(js[t['id']], [fill(t, {'subject': 'a red fox', 'text': 'HELLO'}), fill(t, {})])


# (text, attached image?, expected) — expected 'none' means normal chat routing (not an image request).
PHRASINGS = [
    ('draw a watercolour fox', False, 'generate'),
    ('make me a picture of a lighthouse at dusk', False, 'generate'),
    ('generate an image of a red bicycle', False, 'generate'),
    ('create a logo for a coffee shop called Bean There', False, 'generate'),
    ('paint a mountain lake in oil', False, 'generate'),
    ('can you sketch a cat sleeping on a laptop', False, 'generate'),
    ('I need a poster for a school science fair', False, 'generate'),
    ('render a futuristic city skyline at night', False, 'generate'),
    ('illustrate a dragon reading a book', False, 'generate'),
    ('show me an image of a cozy cabin in snow', False, 'generate'),
    ('make a wallpaper with neon waves', False, 'generate'),
    ('design an app icon shaped like a leaf', False, 'generate'),
    ('make the sky purple', True, 'edit'),
    ('remove the person in the background', True, 'edit'),
    ('change the mug to blue', True, 'edit'),
    ('make it look like a winter evening', True, 'edit'),
    ('add a hat to the dog', True, 'edit'),
    ('turn this photo into a pencil sketch', True, 'edit'),
    ('explain how watercolour works', False, 'none'),
    ('what is the history of oil painting', False, 'none'),
    ('write a poem about a fox', False, 'none'),
    ('how do I draw better hands? give me tips', False, 'none'),
    ('summarize this article about image compression', False, 'none'),
    ('what does a picture element mean in HTML', False, 'none'),
    ('translate "good morning" into French', False, 'none'),
    ('what is the capital of Japan', False, 'none'),
    ('help me debug this Python function', False, 'none'),
    ('recommend some famous painters', False, 'none'),
    ('describe this image', True, 'describe'),
    ('what is in this photo', True, 'describe'),
]


class ImageIntentAccuracy(unittest.TestCase):
    def test_thirty_phrasings_at_least_95_percent(self):
        wrong = []
        for text, attached, expected in PHRASINGS:
            got = image_turn_intent(text, attached=attached)
            ok = got == expected or (expected == 'none' and got in ('none', 'chat'))
            if not ok:
                wrong.append((text, expected, got))
        accuracy = 1 - len(wrong) / len(PHRASINGS)
        self.assertEqual(len(PHRASINGS), 30)
        self.assertGreaterEqual(accuracy, 0.95, f'accuracy {accuracy:.0%}; misrouted: {wrong}')


if __name__ == '__main__':
    unittest.main()
