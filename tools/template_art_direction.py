"""D2/D3/D7: per-template art direction. Applies `style`, `preview_subject`, `preview_text`, `text_layer` and
`text_space` to frontend-source/src/data/image_templates/*.json. `prompt` mirrors `style` for older callers.

Style blocks are natural sentences with {subject}. Text templates draw no glyphs: they leave space and the text is
composited as a layer (C7), so the artwork never contains gibberish lettering.
Run: python -B tools/template_art_direction.py
"""
import json
import os

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'frontend-source', 'src', 'data', 'image_templates')

D = {
    'acrylic-painting': ('a fishing boat moored in a turquoise harbour at noon',
        '{subject}, painted in bold acrylics on stretched canvas with thick, confident brushstrokes, saturated colour and visible canvas weave.'),
    'aerial-view': ('terraced rice fields curving around a green hillside',
        'A high drone photograph looking down on {subject}, with long late-afternoon shadows, rich landscape detail and a clean, level horizon.'),
    'app-mockup': ('a calm meditation timer app',
        'A clean product shot of a modern phone on a soft neutral backdrop, its screen showing {subject}: rounded cards, one large circular control and simple icons, with soft grey placeholder bars instead of any words.'),
    'avatar-3d': ('a cheerful young woman with curly hair and round glasses',
        'A stylised 3D character portrait of {subject}: one person, head and shoulders, soft rounded shapes, matte materials, warm studio light and a pastel gradient background.'),
    'book-cover': ('a lone sailboat on a dark, moonlit sea',
        'A book cover illustration of {subject}, atmospheric and painterly, with one strong central image low in the frame and open, quiet sky filling the upper third.'),
    'caricature': ('a jolly baker holding a fresh loaf',
        'A playful caricature of {subject}: one person with friendly, gently exaggerated features, clean ink lines and a light watercolour wash on a white background.'),
    'childhood-memory': ('a child blowing out candles on a birthday cake',
        'A nostalgic family-album snapshot of {subject}, one child in focus, soft afternoon window light, slightly faded film colours and gently overexposed edges.'),
    'cinematic-still': ('a rain-soaked night street with one red umbrella crossing',
        'A widescreen cinematic film still of {subject}, anamorphic framing, a moody teal-and-amber grade, dramatic practical lighting and shallow depth of field.'),
    'claymation-figure': ('a friendly gardener holding a watering can',
        '{subject} as a handmade clay figure on a miniature set, one character, visible fingerprints in the clay, warm practical lighting and a shallow stop-motion depth of field.'),
    'felted-miniature': ('a sleepy hedgehog curled on a mossy stone',
        '{subject} as a needle-felted wool miniature, fuzzy fibres, tiny stitched details, soft daylight and a close macro view with a creamy background.'),
    'flyer': ('a summer jazz evening in the park',
        'An event flyer illustration for {subject}, a bold graphic scene in a warm limited palette, the subject in the lower half and plain open background above it.'),
    'icon-set': ('weather and the seasons',
        'A set of nine consistent line icons about {subject}, even stroke weight, rounded corners, arranged on a tidy three-by-three grid on a white background.'),
    'impressionist': ('a poppy field with a red-roofed farmhouse',
        '{subject} painted in an impressionist manner, broken dabs of colour, shimmering outdoor light and soft edges.'),
    'infographic': ('how coffee goes from bean to cup',
        'A clean vertical infographic illustration about {subject}: a few simple flat icons linked by a gentle path from top to bottom, a calm palette and plenty of white space, with plain white space at the top and soft grey bars where labels would go.'),
    'ink-comic-panel': ('a detective on a fire escape at night',
        '{subject} as a single comic panel, bold black ink, halftone shading, a dynamic low angle and no speech bubbles.'),
    'interior-design': ('a sunlit Scandinavian reading nook with a wool armchair',
        'An architectural interior photograph of {subject}, natural oak and linen, soft daylight from a large window and carefully styled furniture.'),
    'low-poly': ('a fox resting beside a mountain lake',
        '{subject} as a low-poly 3D scene, faceted geometry, soft gradient lighting and a clean, minimal palette.'),
    'marble-statue': ('a sleeping lion',
        '{subject} carved as a white marble statue with a polished surface, lit by a single museum spotlight on a dark plinth.'),
    'miniature-diorama': ('a busy fruit market street',
        '{subject} as a tiny handcrafted tilt-shift diorama, bright daylight, shallow focus and charming miniature details.'),
    'minimal-logo': ('a mountain coffee roastery',
        'A minimal logo symbol for {subject}: one simple geometric mark in a single colour, placed in the left half of a plain white background, with nothing else in the picture.'),
    'packaging': ('a premium dark chocolate bar',
        'A product packaging design for {subject}, the box shown at a three-quarter angle with a tasteful graphic pattern, soft studio light and a plain backdrop.'),
    'paper-cut-out': ('a coral reef with tropical fish',
        '{subject} built from layered paper cut-outs with gentle drop shadows between layers, flat colour and a handmade feel.'),
    'pencil-sketch': ('an old bicycle leaning against a stone wall',
        'A graphite pencil sketch of {subject}, confident construction lines and cross-hatched shading on off-white sketchbook paper.'),
    'photo-booth-strip': ('a laughing young man in a knit beanie',
        'A single instant photo-booth frame of {subject}: one person, a playful candid expression, flash-lit against a plain curtain, with instant-film colours and a white border.'),
    'pixel-art': ('a knight walking through a mushroom forest',
        '{subject} as 16-bit pixel art, a limited palette, crisp pixel edges and a side-on game scene.'),
    'poster-bold-type': ('a vintage cycling race',
        'A bold graphic poster illustration of {subject}, flat colour blocks and print texture, the subject in the lower two thirds and plain flat colour above it.'),
    'product-photo': ('a pair of wireless earbuds in a white case',
        'A clean commercial product photograph of {subject} on a seamless backdrop with soft reflections and studio lighting.'),
    'retro-film-portrait': ('a woman with freckles in a denim jacket',
        'A portrait of {subject} on warm 1970s film stock: one person, a candid pose, gentle grain, faded colours and soft window light.'),
    'sticker-sheet': ('houseplants in tiny pots',
        'A sheet of cute die-cut stickers of {subject}, thick white borders, a glossy finish and a flat-lay view.'),
    'studio-headshot': ('a middle-aged man with a short grey beard in a navy blazer',
        'A professional studio headshot of {subject}: one person, soft key light, a neutral grey backdrop, shallow depth of field and crisp focus on the eyes.'),
    'tarot-card': ('a wolf howling at a crescent moon',
        'An ornate tarot-style card illustrating {subject}, a symmetrical decorative border, gold line work and deep, rich colours, with no lettering on the card.'),
    'tshirt-mockup': ('a retro sunset over palm trees',
        'A plain t-shirt laid flat in natural light, printed with a graphic of {subject}, with soft fabric folds.'),
    'underwater': ('a sea turtle gliding over a kelp forest',
        '{subject} underwater, light rays from the surface, floating particles and a deep blue gradient.'),
    'video-thumbnail': ('a home espresso tutorial',
        'A high-contrast video thumbnail scene of {subject}, one expressive focal point on the right third and a soft, plain, uncluttered background on the left.'),
    'hand-painted-anime': ('a girl with a straw hat on a grassy hill above a seaside town',
        '{subject} as a frame from a hand-painted animated film, soft gouache backgrounds, clean thin outlines, gentle flat shading, large expressive eyes, warm daylight and lush painted scenery.'),
    'watercolour': ('a red fox in a snowy birch forest',
        '{subject} in loose watercolour, soft bleeding edges, visible paper texture and light washes with a few crisp details.'),
    'website-hero': ('a cloud backup service for photographers',
        'A website hero illustration for {subject}, a calm supporting illustration on the right half and a soft plain background on the left half.'),
}
TEXT = {
    'book-cover': ('The Quiet Sea', 'top', 'serif'),
    'flyer': ('Jazz in the Park', 'top', 'sans'),
    'infographic': ('Bean to Cup', 'top', 'sans'),
    'minimal-logo': ('Ridge', 'right', 'sans'),
    'poster-bold-type': ('Grand Tour', 'top', 'display'),
    'video-thumbnail': ('Perfect Espresso', 'left', 'display'),
    'website-hero': ('Your photos, safe', 'left', 'sans'),
}


def main():
    names = sorted(f for f in os.listdir(ROOT) if f.endswith('.json'))
    assert {n[:-5] for n in names} == set(D), set(D) ^ {n[:-5] for n in names}
    subjects = [v[0] for v in D.values()]
    assert len(set(subjects)) == len(subjects) >= 30 and not any('lighthouse' in s for s in subjects)
    for n in names:
        path = os.path.join(ROOT, n)
        with open(path, encoding='utf-8') as f:
            t = json.load(f)
        subject, style = D[t['id']]
        t['preview_subject'] = subject
        t['style'] = style
        t['prompt'] = style
        if t['id'] in TEXT:
            text, place, face = TEXT[t['id']]
            t['text_layer'] = True
            t['preview_text'] = text
            t['text_place'] = place
            t['text_face'] = face
        else:
            t['text_layer'] = False
            t['slots'] = [s for s in t['slots'] if s['key'] != 'text']
            for k in ('preview_text', 'text_place', 'text_face'):
                t.pop(k, None)
        if t['id'] == 'photo-booth-strip':
            t['title'] = 'Photo booth'
            t['aspect'] = '3:4'
        if t.get('category') == 'people':
            neg = [x for x in (t.get('negative') or '').split(', ') if x]
            for x in ('extra faces', 'duplicate person', 'deformed hands'):
                if x not in neg:
                    neg.append(x)
            t['negative'] = ', '.join(neg)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(t, f, ensure_ascii=False, indent=2)
            f.write('\n')
    print(len(names), 'templates updated')


if __name__ == '__main__':
    main()
