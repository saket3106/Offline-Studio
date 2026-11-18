"""B1 prompt composer: ImageBrief + template style block -> one natural-language FLUX prompt.

FLUX.2 Klein follows descriptive sentences far better than keyword lists, so the composer writes sentences:
    subject sentence -> scene details -> style block (hand-written per template) -> composition/lighting -> text policy.
Text never goes into the diffusion prompt as glyphs to draw when a template uses a text layer (C7); the artwork asks
for clear space where the text will sit, and the text is composited afterwards.
"""
import re

GENERIC_STYLE = ('Rendered with natural, believable lighting, coherent perspective and fine, clean detail; '
                 'a balanced composition with one clear focal point.')
STYLE_SENTENCES = {
    '16-bit pixel art': 'Drawn as 16-bit pixel art with a limited palette and crisp, hard pixel edges.',
    'watercolour': 'Painted in loose watercolour with soft bleeding edges and visible paper texture.',
    'acrylic painting': 'Painted in bold acrylics with thick, confident brushstrokes.',
    'oil painting': 'Painted in rich oils with layered, textured brushwork.',
    'pencil sketch': 'Drawn as a graphite pencil sketch with cross-hatched shading on off-white paper.',
    'anime illustration': 'Drawn as a clean anime illustration with crisp line art and cel shading.',
    'low-poly 3D': 'Built as a low-poly 3D scene with faceted geometry and soft gradient light.',
    'photorealistic photograph': 'Shot as a photorealistic photograph with natural light and true-to-life texture.',
    '3D render': 'Rendered as a polished 3D scene with soft global illumination.',
    'claymation': 'Made as a handmade claymation scene with visible fingerprints in the clay.',
    'cyberpunk': 'Styled as cyberpunk, with neon light, wet reflective streets and dense signage-free city detail.',
    'impressionist painting': 'Painted in an impressionist manner with broken dabs of colour and shimmering light.',
    'comic panel': 'Inked as a single comic panel with bold black lines and halftone shading.',
    'flat vector illustration': 'Drawn as a flat vector illustration with clean shapes and a restrained palette.',
    'cinematic still': 'Framed as a cinematic film still with a moody colour grade and dramatic light.',
}
INTENT_LEAD = {'restyle': 'Redraw the provided image', 'edit': 'Edit the provided image', 'variation': 'A fresh variation of',
               'inpaint': 'In the masked area of the provided image', 'upscale': 'Upscale the provided image'}


def _sentence(s):
    s = re.sub(r'\s+', ' ', str(s or '')).strip()
    if not s:
        return ''
    s = s[0].upper() + s[1:]
    return s if s[-1] in '.!?' else s + '.'


def _with_article(subject):
    s = subject.strip()
    if not s:
        return s
    if re.match(r'^(?:a|an|the|my|our|his|her|their|this|that|these|those|some|two|three|four|five|\d+)\b', s, re.I):
        return s
    if re.match(r'^[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*$', s):  # a proper name
        return s
    if re.search(r's\b(?!.*\b(?:of|with|on|in)\b)', s.split(' ')[0]) and len(s.split()) <= 2:
        return s  # a short plural: "forests", "mountains"
    return ('an ' if s[0].lower() in 'aeiou' else 'a ') + s


def compose_prompt(brief, template=None):
    """Return (positive_prompt, negative_prompt)."""
    template = template or {}
    subject = brief.get('subject') or template.get('preview_subject') or 'a scene of your choice'
    parts = []
    intent = brief.get('intent', 'generate')
    style_block = template.get('style') or ''
    if intent in ('edit', 'inpaint', 'upscale'):
        parts.append(_sentence(f"{INTENT_LEAD[intent]}: {subject}"))
        parts.append('Keep everything that was not asked to change exactly as it is, with matching light and texture.')
    else:
        subj = _with_article(subject)
        if style_block and '{subject}' in style_block:
            parts.append(_sentence(style_block.replace('{subject}', subj)))
        else:
            lead = INTENT_LEAD['variation'] + ' ' + subj if intent == 'variation' else subj
            if intent == 'restyle':
                lead = f"{INTENT_LEAD['restyle']} as {subj}"
            parts.append(_sentence(lead))
            if style_block:
                parts.append(_sentence(style_block))
    for d in brief.get('scene_details') or []:
        parts.append(_sentence(d))
    if not style_block:
        style = brief.get('style') or ''
        parts.append(STYLE_SENTENCES.get(style) or (_sentence(f"In a {style} style") if style else GENERIC_STYLE))
    for key in ('composition', 'lighting', 'palette', 'mood'):
        if brief.get(key):
            parts.append(_sentence(brief[key]))
    texts = brief.get('text_elements') or []
    if template.get('text_layer') and texts:
        parts.append(_sentence(template.get('text_space') or 'Leave a calm, uncluttered area for a title; the artwork itself contains no lettering'))
    elif texts:
        quoted = ', '.join(f'"{t["text"]}"' for t in texts)
        parts.append(_sentence(f'The only legible text is {quoted}, spelled exactly, in clean bold lettering'))
    else:
        parts.append('No text, letters or watermarks anywhere in the image.')
    negative = [n for n in re.split(r'\s*,\s*', template.get('negative') or '') if n]
    for n in brief.get('negative') or []:
        if n not in negative:
            negative.append(n)
    if not texts or template.get('text_layer'):
        for n in ('text', 'letters', 'watermark'):
            if n not in negative:
                negative.append(n)
    return ' '.join(p for p in parts if p), ', '.join(negative)


def brief_chips(brief):
    """Interpretation chips for B3: [{'key','label','value','source'}]."""
    from .brief import TIER_LABELS
    spans = brief.get('source_spans') or {}
    w, h = (brief.get('target_resolution') or [0, 0])[:2]
    chips = [{'key': 'aspect', 'label': brief.get('aspect', ''), 'value': brief.get('aspect', ''), 'source': spans.get('aspect', '')},
             {'key': 'tier', 'label': f"{TIER_LABELS.get(brief.get('quality_tier'), '')} ({w}×{h})", 'value': brief.get('quality_tier', ''), 'source': spans.get('resolution', '')}]
    if brief.get('style'):
        chips.append({'key': 'style', 'label': brief['style'], 'value': brief['style'], 'source': spans.get('style', '')})
    if brief.get('count', 1) > 1:
        chips.append({'key': 'count', 'label': f"{brief['count']} images", 'value': brief['count'], 'source': spans.get('count', '')})
    if brief.get('intent') and brief['intent'] != 'generate':
        chips.append({'key': 'intent', 'label': brief['intent'].capitalize(), 'value': brief['intent'], 'source': 'text'})
    return chips
