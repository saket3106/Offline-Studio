"""Writes tests/fixtures/image_briefs.jsonl (B4 golden image briefs).

Expectations are written by hand from what the request means, never copied from parser output. Re-run after editing
this list: python -B tools/gen_image_brief_fixtures.py
"""
import json
import os

C = []


def add(text, subject, aspect='1:1', tier='fast', intent='generate', chips=None, template=None, **kw):
    d = {'text': text, 'chips': {'aspect': '1:1', 'tier': 'fast'} if chips is None else chips,
         'expect': {'subject': subject, 'aspect': aspect, 'tier': tier, 'intent': intent, **{('text' if k == 'texts' else k): v for k, v in kw.items()}}}
    if template:
        d['template'] = template
    C.append(d)


# Resolution keywords: the text beats an untouched chip.
for t, s in [("generate a forest image in 4k", "a forest"), ("4k image of a snowy mountain", "a snowy mountain"),
             ("create a 4K picture of a lion", "a lion"), ("make an ultra hd photo of a waterfall", "a waterfall"),
             ("draw a castle on a hill in 8k", "a castle on a hill"), ("a desert at dusk, 2160p", "a desert at dusk"),
             ("render a spaceship interior uhd", "a spaceship interior"), ("4k wallpaper of a galaxy", "a galaxy")]:
    add(t, s, aspect='16:9' if 'wallpaper' in t else '1:1', tier='ultra')
for t, s in [("generate a city skyline in 1080p", "a city skyline"), ("full hd image of a beach", "a beach"),
             ("2k picture of a red car", "a red car"), ("make a 1440p render of a robot", "a robot"),
             ("a cozy cabin interior in 2K", "a cozy cabin interior"), ("qhd image of autumn leaves", "autumn leaves")]:
    add(t, s, tier='quality')

# Explicit sizes beat everything, even chips changed this turn.
CHANGED = {'aspect': '1:1', 'aspect_changed': True, 'tier': 'fast', 'tier_changed': True}
add("draw 3 versions of a cat astronaut 1920x1080", "a cat astronaut", '16:9', 'quality', chips=CHANGED, count=3)
for t, s, a, tr in [("a sunset over the sea 1024x1024", "a sunset over the sea", '1:1', 'fast'),
                    ("generate a lighthouse at night 3840x2160", "a lighthouse at night", '16:9', 'ultra'),
                    ("create a tall tower 1080x1920 px", "a tall tower", '9:16', 'quality'),
                    ("an old map 2048 x 1536", "an old map", '4:3', 'quality'),
                    ("a panorama of hills 2560×1080", "a panorama of hills", '21:9', 'quality')]:
    add(t, s, a, tr, chips=CHANGED)

# Formats.
for t, s, a, tr in [("make me a phone wallpaper of a neon city", "a neon city", '9:16', 'quality'),
                    ("mobile wallpaper with a calm lake", "a calm lake", '9:16', 'quality'),
                    ("desktop wallpaper of a misty forest", "a misty forest", '16:9', 'ultra'),
                    ("create a youtube thumbnail of a gaming setup", "a gaming setup", '16:9', 'fast'),
                    ("instagram story image of a coffee cup", "a coffee cup", '9:16', 'quality'),
                    ("an instagram post of fresh strawberries", "fresh strawberries", '1:1', 'quality'),
                    ("ultrawide image of a mountain range", "a mountain range", '21:9', 'fast'),
                    ("widescreen shot of a race track", "a race track", '16:9', 'fast'),
                    ("a square image of a donut", "a donut", '1:1', 'fast'),
                    ("vertical image of a waterfall", "a waterfall", '3:4', 'fast'),
                    ("generate image of mountains in landscape mode high quality", "mountains", '16:9', 'fast'),
                    ("a city street in portrait orientation", "a city street", '3:4', 'fast'),
                    ("a temple in 16:9", "a temple", '16:9', 'fast'),
                    ("a tall cactus 9:16", "a tall cactus", '9:16', 'fast'),
                    ("draw a bookshelf, 4:3", "a bookshelf", '4:3', 'fast'),
                    ("a tree house 3:4 please", "a tree house", '3:4', 'fast'),
                    ("an a4 poster of a jazz night", "a jazz night", '5:7', 'ultra'),
                    ("make a horizontal image of a train", "a train", '16:9', 'fast')]:
    add(t, s, a, tr)

# "Portrait of" and "landscape painting" are subjects, not shapes.
for t, s in [("a portrait of an old fisherman", "a portrait of an old fisherman"),
             ("generate a portrait of a woman with red hair", "a portrait of a woman with red hair"),
             ("paint a landscape painting of rolling hills", "a landscape painting of rolling hills")]:
    add(t, s)

# Meta-word stripping, typos, politeness.
for t, s in [("Please can you create an image of a red fox in the snow", "a red fox in the snow"),
             ("can you please generate a picture of a dragon", "a dragon"),
             ("I want an image of a cherry blossom tree", "a cherry blossom tree"),
             ("give me a photo of a golden retriever puppy", "a golden retriever puppy"),
             ("show me an image of the northern lights", "the northern lights"),
             ("genrate a imgae of a ship in a storm", "a ship in a storm"),
             ("creat image of a futuristic car", "a futuristic car"),
             ("hey, make a picture of a bowl of ramen please", "a bowl of ramen"),
             ("could you draw a samurai under a cherry tree for me", "a samurai under a cherry tree"),
             ("I'd like a beautiful image of a lavender field", "a lavender field"),
             ("generate an image of a steampunk owl thanks", "a steampunk owl"),
             ("make me an illustration of a tiny dragon", "a tiny dragon"),
             ("let's create a picture of a floating island", "a floating island"),
             ("imagine a city made of glass", "a city made of glass"),
             ("visualize a quiet library at night", "a quiet library at night"),
             ("please draw a cat", "a cat"), ("a dog surfing a wave", "a dog surfing a wave"),
             ("render a cyber samurai", "a cyber samurai"),
             ("produce an image showing a busy market in Marrakech", "a busy market in Marrakech"),
             ("Generate: a lone tree in a field", "a lone tree in a field"),
             ("ok so make an image of a pirate ship", "a pirate ship"),
             ("can you make a pic of a rainy window", "a rainy window"),
             ("I need a picture of a mountain lake for me", "a mountain lake"),
             ("would you paint a bouquet of sunflowers", "a bouquet of sunflowers")]:
    add(t, s)

# Hinglish.
for t, s in [("ek jungle ki image banao", "jungle"), ("ek sunset ki photo bana do", "sunset"),
             ("mujhe ek tiger ki image chahiye", "tiger"), ("pahadon ki tasveer banao", "pahadon"),
             ("ek car ka photo banao", "car")]:
    add(t, s)

# Styles are lifted out of the subject.
for t, s, st in [("a red fox in the snow, watercolor style", "a red fox in the snow", 'watercolour'),
                 ("pixel art of a knight", "a knight", '16-bit pixel art'),
                 ("a castle as a pencil sketch", "a castle", 'pencil sketch'),
                 ("anime style girl with a sword", "girl with a sword", 'anime illustration'),
                 ("an oil painting of a harbor", "a harbor", 'oil painting'),
                 ("low poly fox", "fox", 'low-poly 3D'),
                 ("photorealistic image of a tiger", "a tiger", 'photorealistic photograph'),
                 ("a cyberpunk street at night", "a street at night", 'cyberpunk'),
                 ("a robot in 3D render style", "a robot", '3D render'),
                 ("comic book panel of a superhero landing", "a superhero landing", 'comic panel'),
                 ("an impressionist garden", "a garden", 'impressionist painting'),
                 ("generate a cinematic shot of a desert road", "a desert road", 'cinematic still'),
                 ("a mountain village in watercolour", "a mountain village", 'watercolour'),
                 ("8-bit image of a spaceship", "a spaceship", '16-bit pixel art'),
                 ("acrylic painting of poppies", "poppies", 'acrylic painting'),
                 ("flat vector illustration of a bicycle", "a bicycle", 'flat vector illustration')]:
    add(t, s, style=st)

# Counts.
for t, s, n in [("generate 4 images of a lighthouse", "a lighthouse", 4),
                ("two variations of a logo for a bakery", "a logo for a bakery", 2),
                ("make 3 options of a cozy bedroom", "a cozy bedroom", 3),
                ("one image of a red apple", "a red apple", 1),
                ("give me 2 pictures of a koala", "a koala", 2)]:
    add(t, s, count=n)

# Quoted text and negatives.
add('poster with the headline "SUMMER JAM" for a beach party, no people', 'poster for a beach party',
    texts=['SUMMER JAM'], negative=['people'])
add('a coffee shop sign that says "OPEN LATE"', 'a coffee shop sign', texts=['OPEN LATE'])
add('a birthday card reading "Happy 30th"', 'a birthday card', texts=['Happy 30th'])
add('a forest without fog', 'a forest', negative=['fog'])
add('a beach with no people and no boats', 'a beach', negative=['people', 'boats'])
add('a book cover titled "The Quiet Sea"', 'a book cover', texts=['The Quiet Sea'])

# Precedence: a chip changed this turn beats keywords; an untouched chip loses to keywords and to the template.
add("a forest in 4k", "a forest", '9:16', 'fast', chips={'aspect': '9:16', 'aspect_changed': True, 'tier': 'fast', 'tier_changed': True})
add("a forest in landscape", "a forest", '3:4', chips={'aspect': '3:4', 'aspect_changed': True, 'tier': 'fast'})
add("a forest in landscape", "a forest", '16:9', chips={'aspect': '3:4', 'tier': 'fast'})
add("a forest", "a forest", '21:9', 'quality', chips={'aspect': '21:9', 'aspect_changed': True, 'tier': 'quality', 'tier_changed': True})
add("a forest", "a forest", '9:16', chips={'aspect': '1:1', 'tier': 'fast'}, template={'id': 'tarot-card', 'aspect': '9:16'})
add("a forest", "a forest", '1:1', chips={'aspect': '1:1', 'aspect_changed': True, 'tier': 'fast'}, template={'id': 'tarot-card', 'aspect': '9:16'})
add("a forest 16:9", "a forest", '16:9', chips={'aspect': '1:1', 'tier': 'fast'}, template={'id': 'tarot-card', 'aspect': '9:16'})
add("a quiet lake", "a quiet lake", '16:9', 'fast', chips={})
add("a quiet lake", "a quiet lake", '4:3', 'ultra', chips={'aspect': '4:3', 'tier': 'ultra'})
add("a quiet lake in 4k", "a quiet lake", '1:1', 'ultra', chips={'aspect': '1:1', 'tier': 'quality', 'tier_changed': False})
add("a quiet lake in hd", "a quiet lake", '1:1', 'fast', chips={'aspect': '1:1', 'tier': 'ultra'})
add("a quiet lake in 1080p", "a quiet lake", '1:1', 'ultra', chips={'aspect': '1:1', 'tier': 'ultra', 'tier_changed': True})
add("a quiet lake", "a quiet lake", '1:1', 'quality', chips={'aspect': '1:1', 'tier': 'detailed'})
add("a quiet lake", "a quiet lake", '1:1', 'ultra', chips={'aspect': '1:1', 'tier': 'extreme'})

# Intents with an attached image (the subject is the instruction, kept whole).
for t, i in [("upscale this", 'upscale'), ("make it sharper", 'upscale'), ("enhance this photo", 'upscale'),
             ("turn this into a watercolour painting", 'restyle'), ("make this a pencil sketch", 'restyle'),
             ("remove the person on the left", 'edit'), ("change the sky to sunset", 'edit'),
             ("add a hat to the dog", 'edit'), ("make more like this", 'variation'),
             ("give me variations of this", 'variation')]:
    C.append({'text': t, 'chips': {'aspect': '1:1', 'tier': 'fast', 'has_image': True},
              'expect': {'intent': i, 'aspect': '1:1', 'tier': 'fast'}})
C.append({'text': 'replace the background with a beach',
          'chips': {'aspect': '1:1', 'tier': 'fast', 'has_image': True, 'has_mask': True},
          'expect': {'intent': 'inpaint', 'aspect': '1:1', 'tier': 'fast'}})

# Without an image, edit-like words stay "generate".
for t in ("add a rainbow over a waterfall", "a dog removing its collar"):
    add(t, t)

# Subjects that keep words which look like meta-words.
for t, s in [("generate a photo booth in a mall", "a photo booth in a mall"),
             ("a picture frame on a wall", "a picture frame on a wall"),
             ("an image consultant at work", "an image consultant at work"),
             ("a highly detailed dragon", "a highly detailed dragon"),
             ("dragon, highly detailed", "highly detailed dragon"),
             ("a crisp autumn morning", "a crisp autumn morning"),
             ("a sharp knife on a cutting board", "a sharp knife on a cutting board"),
             ("create a forest detailed", "a detailed forest"),
             ("a hd tv on a stand", "a tv on a stand")]:
    add(t, s)

if __name__ == '__main__':
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tests', 'fixtures', 'image_briefs.jsonl')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        for c in C:
            f.write(json.dumps(c, ensure_ascii=False) + '\n')
    print(len(C), 'cases ->', out)
