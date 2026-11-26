"""B1 ImageBrief: a fast rule parser for image requests.

It extracts sizes, formats, counts, style, quoted text and negatives, strips meta-words ("generate", "image of",
"please", size words) from the subject, and applies one precedence order for size and shape:

    1. an explicit size in the text ("1920x1080")
    2. a chip the user changed during this turn
    3. size or format keywords in the text ("4k", "phone wallpaper", "landscape")
    4. the template default
    5. the global default

The subject keeps the user's meaning; only request scaffolding is removed. Every decision is recorded in
`source_spans` so the UI can show the interpretation and the user can change it.
"""
import math
import re

# Aspect name -> (w, h) ratio.
ASPECTS = {'1:1': (1, 1), '4:3': (4, 3), '3:4': (3, 4), '16:9': (16, 9), '9:16': (9, 16), '21:9': (21, 9),
           '3:2': (3, 2), '2:3': (2, 3), '5:7': (5, 7)}

# Native sweet spot per aspect for FLUX.2 Klein on this class of GPU (C1 study): about 1 MP, multiples of 64.
NATIVE = {'1:1': (1024, 1024), '4:3': (1152, 896), '3:4': (896, 1152), '16:9': (1344, 768), '9:16': (768, 1344),
          '21:9': (1536, 640), '3:2': (1216, 832), '2:3': (832, 1216), '5:7': (832, 1152)}

# C2 tiers. Old saved values map onto them (standard/detailed/high/extreme).
TIERS = ('fast', 'quality', 'ultra')
TIER_LABELS = {'fast': 'Fast · 1K', 'quality': 'Quality · 2K', 'ultra': 'Ultra · 4K'}
LEGACY_TIERS = {'standard': 'fast', 'detailed': 'quality', 'high': 'ultra', 'extreme': 'ultra', '1k': 'fast',
                '2k': 'quality', '4k': 'ultra'}


def normalize_tier(value):
    v = str(value or '').strip().lower()
    return v if v in TIERS else LEGACY_TIERS.get(v, 'fast')


def _round(v, m=16):
    return max(m, int(round(v / m)) * m)


def native_size(aspect):
    if aspect in NATIVE:
        return NATIVE[aspect]
    w, h = ASPECTS.get(aspect, (16, 9))
    scale = math.sqrt(1_000_000 / (w * h))
    return _round(w * scale, 64), _round(h * scale, 64)


def tier_size(aspect, tier):
    """Output size for a tier: Fast = native, Quality = 2x native, Ultra = 3840 on the long side."""
    nw, nh = native_size(aspect)
    tier = normalize_tier(tier)
    if tier == 'fast':
        return nw, nh
    if tier == 'quality':
        return nw * 2, nh * 2
    w, h = ASPECTS.get(aspect, (nw, nh))
    if w >= h:
        return 3840, _round(3840 * h / w)
    return _round(3840 * w / h), 3840


def aspect_of(w, h):
    """Closest named aspect for a size."""
    r = w / h
    return min(ASPECTS, key=lambda a: abs(math.log(r / (ASPECTS[a][0] / ASPECTS[a][1]))))


# Size and format keywords: (pattern, aspect or None, tier or None, label).
FORMATS = [
    (r'\b(?:phone|mobile|iphone|android)\s+wall\s*paper\b', '9:16', 'quality', 'phone wallpaper'),
    (r'\b(?:desktop\s+|pc\s+|laptop\s+)?wall\s*paper\b', '16:9', 'ultra', 'wallpaper'),
    (r'\b(?:instagram|insta|ig)\s+(?:story|reel)s?\b', '9:16', 'quality', 'instagram story'),
    (r'\b(?:instagram|insta|ig)\s+post\b', '1:1', 'quality', 'instagram post'),
    (r'\b(?:youtube\s+)?thumbnail\b', '16:9', None, 'thumbnail'),
    (r'\ba4\b', '5:7', 'ultra', 'a4'),
    (r'\bultra\s*-?\s*wide\b|\b21\s*:\s*9\b', '21:9', None, 'ultrawide'),
    (r'\bwide\s*screen\b|\b16\s*:\s*9\b', '16:9', None, 'widescreen'),
    (r'\b9\s*:\s*16\b', '9:16', None, '9:16'),
    (r'\b4\s*:\s*3\b', '4:3', None, '4:3'),
    (r'\b3\s*:\s*4\b', '3:4', None, '3:4'),
    (r'\b1\s*:\s*1\b', '1:1', None, '1:1'),
    (r'\bsquare\b', '1:1', None, 'square'),
    (r'\b(?:vertical|portrait)\s+(?:orientation|format|mode)\b|\bvertical\b', '3:4', None, 'portrait'),
    (r'\blandscape\s+(?:orientation|format|mode)\b|\bhorizontal\b', '16:9', None, 'landscape'),
]
RESOLUTION = [
    (r'\b(?:8k|5k|4k|4\s*k|uhd|2160p|ultra\s+hd)\b', 'ultra', '4k'),
    (r'\b(?:2k|1440p|qhd|quad\s+hd)\b', 'quality', '2k'),
    (r'\b(?:1080p|fhd|full\s*hd)\b', 'quality', '1080p'),
    (r'\b(?:hd|720p)\b', 'fast', 'hd'),
]
# "portrait"/"landscape" as shape words only when they describe the frame, not the subject ("a portrait of a cat").
SHAPE_WORDS = [(r'\bin\s+landscape(?:\s+(?:orientation|format|mode))?\b|\blandscape\s+(?:orientation|format|mode|image|picture|photo|shot)\b', '16:9', 'landscape'),
               (r'\b(?:in\s+)?portrait\s+(?:orientation|format|mode)\b', '3:4', 'portrait')]

COUNT_WORDS = {'one': 1, 'a': 1, 'an': 1, 'two': 2, 'three': 3, 'four': 4, 'couple': 2, 'pair': 2, 'do': 2, 'teen': 3, 'char': 4}
STYLES = [
    (r'16\s*-?\s*bit\s+pixel\s*art|pixel\s*art|8\s*-?\s*bit', '16-bit pixel art'),
    (r'water\s*colou?r', 'watercolour'), (r'acrylic(?:\s+painting)?', 'acrylic painting'), (r'oil\s+painting', 'oil painting'),
    (r'pencil\s+sketch|graphite\s+sketch|sketch', 'pencil sketch'), (r'anime|manga', 'anime illustration'),
    (r'low\s*-?\s*poly', 'low-poly 3D'), (r'photo\s*-?\s*realistic|realistic\s+photo|hyper\s*-?\s*realistic|photograph', 'photorealistic photograph'),
    (r'3d\s+render|cgi', '3D render'), (r'claymation|clay\s+figure', 'claymation'), (r'cyberpunk', 'cyberpunk'),
    (r'impressionis[tm]', 'impressionist painting'), (r'comic(?:\s+book)?(?:\s+panel)?', 'comic panel'),
    (r'(?:flat\s+)?vector\s+(?:art|illustration)|flat\s+illustration', 'flat vector illustration'), (r'cinematic', 'cinematic still'),
]
STYLE_FRAME = r'(?:\s+style|\s+art|\s+painting|\s+drawing|\s+illustration|\s+render)?'

META_PREFIX = re.compile(r'''^(?:
    (?:hey|hi|ok|okay|so)\b[\s,]*|
    (?:please|pls|plz|kindly)\b[\s,]*|
    (?:can|could|would|will)\s+you\s+(?:please\s+)?|
    (?:i\s+(?:want|need|would\s+like)(?:\s+you)?(?:\s+to)?|i'?d\s+like(?:\s+you)?(?:\s+to)?|give\s+me|show\s+me|get\s+me|make\s+me|let'?s)\s+|
    (?:generate|genrate|genarate|gen|create|creat|make|draw|render|paint|design|produce|imagine|illustrate|visuali[sz]e)\b\s*(?:me\s+)?|
    (?:an?|one|the|some)\s+(?=(?:\w+\s+){0,3}(?:image|images|picture|pictures|photo|photos|pic|pics|imgae|imge|img|illustration|drawing|painting|artwork|render|wallpaper|shot)s?\s+(?:of|showing|with|depicting|about|for)\b)
)''', re.I | re.X)
MEDIA_OF = re.compile(r'^(?:(?:new|nice|beautiful|cool|high[\s-]?quality|hd|detailed|realistic|amazing|stunning)\s+)*(?:ai\s+)?(?:image|images|picture|pictures|photo|photos|pic|pics|imgae|imge|img|illustration|drawing|artwork|render|wallpaper|shot)s?\s+(?:of|showing|with|depicting|about|for)\s+', re.I)
META_SUFFIX = re.compile(r'''(?:[\s,]+(?:please|pls|plz|for\s+me|thanks?|thank\s+you|now|asap)\b\.?)+$''', re.I | re.X)
# Hinglish request scaffolding: "ek forest ki image banao", "jungle ka photo bana do".
HINGLISH = [(r'^\s*ek\s+', ''), (r'\s+(?:ki|ka|ke)\s+(?:image|photo|tasveer|tasvir|pic|picture|chitra)\b', ''),
            (r'\s+(?:bana\s*do|banado|banao|bnao|bana\s+dijiye|banaiye|dikhao|chahiye|bana)\s*$', ''),
            (r'^\s*(?:mujhe|mere\s+liye)\s+', '')]
QUALITY_WORDS = r'(?:high[\s-]?quality|hq|hd|ultra[\s-]?hd|uhd|4k|2k|8k|1080p|1440p|2160p|best\s+quality|masterpiece)'


def _norm(text):
    return re.sub(r'\s+', ' ', str(text or '').replace('×', 'x')).strip()


def strip_meta(text):
    """Request scaffolding out, subject in. Applied repeatedly so "please can you generate an image of" all goes."""
    s = _norm(text)
    s = re.sub(r'^[\'"“”]+|[\'"“”]+$', '', s)
    for pat, rep in HINGLISH:
        s = re.sub(pat, rep, s, flags=re.I)
    for _ in range(6):
        before = s
        s = META_PREFIX.sub('', s).strip()
        s = MEDIA_OF.sub('', s).strip()
        s = re.sub(r'^(?:of|for|showing|about|with)\s+', '', s, flags=re.I)
        s = re.sub(r'^(?:an?|the|one)\s+(?=(?:of|for|showing|about|with)\s)', '', s, flags=re.I)
        s = re.sub(r'^(?:of|for|showing|about|with)\s+', '', s, flags=re.I)
        s = re.sub(r'\s+(?:image|images|picture|pictures|photo|photos|pic|pics|img|imgae|imge)\s*$', '', s, flags=re.I) if len(s.split()) > 1 else s
        s = META_SUFFIX.sub('', s).strip(' ,.')
        if s == before:
            break
    return s


def _cut(text, span):
    return (text[:span[0]] + ' ' + text[span[1]:]).strip()


def _clean_subject(s):
    s = re.sub(r'\b(?:in|at|with)\s+(?:a\s+)?(?:resolution\s+of\s+)?(?=\s|$)', ' ', s)
    s = re.sub(r'(?:\s+(?:in|at|with|as|and|but))+\s*$', '', s, flags=re.I)
    s = re.sub(r'\b(an?)\s+(?=(\w))', lambda m: ('an ' if m.group(2).lower() in 'aeiou' else 'a ') if m.group(1).lower() in ('a', 'an') else m.group(0), s)
    s = re.sub(r'\s*,\s*,+', ',', s)
    s = re.sub(r'\s{2,}', ' ', s).strip(' ,.-:;')
    # "forest detailed" -> "detailed forest"; "forest, highly detailed" -> "highly detailed forest".
    m = re.match(r'^(.*?)[,\s]+((?:highly|very|ultra|extremely|super)?\s*detailed)$', s, re.I)
    if m and m.group(1):
        rest = m.group(1).strip(' ,')
        art = re.match(r'^(an?|the)\s+', rest, re.I)
        if art:
            rest = rest[art.end():]
            s = f"{'an' if m.group(2).strip()[0].lower() in 'aeiou' else 'a'} {m.group(2).strip()} {rest}" if art.group(1).lower() != 'the' else f"the {m.group(2).strip()} {rest}"
        else:
            s = m.group(2).strip() + ' ' + rest
    return s


def parse_brief(text, chips=None, template=None, defaults=None):
    """Rule-parse an image request into an ImageBrief dict.

    chips: {'aspect': '16:9', 'aspect_changed': bool, 'tier': 'fast|quality|ultra', 'tier_changed': bool,
            'count': int, 'style': str, 'intent': str, 'has_image': bool, 'has_mask': bool}
    template: {'id', 'title', 'aspect', 'style', 'text_roles'}; defaults: {'aspect', 'tier'}
    """
    chips = dict(chips or {})
    template = template or {}
    defaults = defaults or {}
    original = _norm(text)
    work = original
    spans = {}
    brief = {'intent': 'generate', 'subject': '', 'scene_details': [], 'style': '', 'medium': '', 'composition': '',
             'lighting': '', 'palette': '', 'mood': '', 'aspect': '', 'target_resolution': None, 'quality_tier': '',
             'count': 1, 'text_elements': [], 'negative': [], 'source_spans': spans, 'original_text': original}

    # Quoted text becomes a text element; the role comes from the words just before it.
    for m in list(re.finditer(r'["“]([^"”]{1,80})["”]', work)):
        before = work[max(0, m.start() - 32):m.start()].lower()
        role = 'headline' if re.search(r'headline|title|titled|heading|reading|reads|says|saying|text|caption|name|named|called', before) else 'text'
        brief['text_elements'].append({'text': m.group(1).strip(), 'role': role})
    if brief['text_elements']:
        work = re.sub(r'\s*(?:with\s+)?(?:the\s+)?(?:headline|title|text|caption|words?|name)?\s*(?:titled|reading|that\s+(?:says|reads)|saying|called|named)?\s*["“][^"”]{1,80}["”]', ' ', work, flags=re.I)
        spans['text'] = 'quoted'

    # Negatives: "without X", "no X" (up to the next comma or "and").
    for m in list(re.finditer(r'\b(?:without|no)\s+(?!more\b|longer\b)([a-z][a-z\s-]{1,30}?)(?=,|\.|$|\s+and\s+|\s+but\s+|\s+with\s+)', work, re.I)):
        brief['negative'].append(m.group(1).strip())
    if brief['negative']:
        work = re.sub(r',?\s*\b(?:without|no)\s+(?!more\b|longer\b)[a-z][a-z\s-]{1,30}?(?=,|\.|$|\s+and\s+|\s+but\s+|\s+with\s+)', ' ', work, flags=re.I)

    # Count: "3 versions", "two images", "4 variations", "do photo".
    m = re.search(r'\b(\d{1,2}|one|two|three|four|couple|pair)\s+(?:of\s+)?(?:different\s+)?(?:versions?|variations?|images?|pictures?|options?|photos?|pics?|takes?)\b', work, re.I)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else COUNT_WORDS[m.group(1).lower()]
        brief['count'] = max(1, min(4, n))
        spans['count'] = f"text:'{m.group(0)}'"
        work = _cut(work, m.span())
    elif chips.get('count'):
        brief['count'] = max(1, min(4, int(chips['count'])))
        spans['count'] = 'chip'

    # 1. Explicit size.
    explicit = re.search(r'(?<!\d)(\d{3,5})\s*[x*]\s*(\d{3,5})(?!\d)(?:\s*(?:px|pixels))?', work, re.I)
    text_aspect = text_tier = None
    if explicit:
        w, h = int(explicit.group(1)), int(explicit.group(2))
        if 256 <= w <= 8192 and 256 <= h <= 8192:
            brief['target_resolution'] = [w, h]
            brief['aspect'] = aspect_of(w, h)
            spans['aspect'] = spans['resolution'] = f"text:'{explicit.group(0)}'"
            brief['quality_tier'] = 'ultra' if max(w, h) >= 3000 else 'quality' if max(w, h) > 1600 else 'fast'
            work = _cut(work, explicit.span())  # an out-of-range "100x100 grid" stays in the subject text
    # 3. Keywords (recorded; applied after chips by precedence).
    for pat, tier, label in RESOLUTION:
        m = re.search(r'(?:\b(?:in|at)\s+)?' + pat + r'(?:\s+(?:resolution|quality|res))?', work, re.I)
        if m:
            text_tier = (tier, label)
            work = _cut(work, m.span())
            break
    for pat, aspect, tier, label in FORMATS:
        m = re.search(r'(?:\b(?:as\s+an?|as\s+a|in\s+an?|in|for\s+an?|for)\s+)?' + pat + r'(?:\s+(?:format|size|orientation|aspect(?:\s+ratio)?|ratio))?', work, re.I)
        if m:
            text_aspect = (aspect, label)
            if tier and not text_tier:
                text_tier = (tier, label)
            # A thumbnail or wallpaper is also what the user wants drawn; only the format word goes.
            work = _cut(work, m.span())
            break
    if not text_aspect:
        for pat, aspect, label in SHAPE_WORDS:
            m = re.search(pat, work, re.I)
            if m and not re.search(r'\bportrait\s+of\b', work[m.start():m.start() + 14], re.I):
                text_aspect = (aspect, label)
                work = _cut(work, m.span())
                break

    if not brief['aspect']:
        if chips.get('aspect') and chips.get('aspect_changed'):
            brief['aspect'] = chips['aspect']; spans['aspect'] = 'chip'
        elif text_aspect:
            brief['aspect'] = text_aspect[0]; spans['aspect'] = f"text:'{text_aspect[1]}'"
        elif template.get('aspect'):
            brief['aspect'] = template['aspect']; spans['aspect'] = 'template'
        elif chips.get('aspect'):
            brief['aspect'] = chips['aspect']; spans['aspect'] = 'chip'
        else:
            brief['aspect'] = defaults.get('aspect', '16:9'); spans['aspect'] = 'default'
    if not brief['quality_tier']:
        if chips.get('tier') and chips.get('tier_changed'):
            brief['quality_tier'] = normalize_tier(chips['tier']); spans['resolution'] = 'chip'
        elif text_tier:
            brief['quality_tier'] = text_tier[0]; spans['resolution'] = f"text:'{text_tier[1]}'"
        elif chips.get('tier'):
            brief['quality_tier'] = normalize_tier(chips['tier']); spans['resolution'] = 'chip'
        elif template.get('tier'):
            brief['quality_tier'] = normalize_tier(template['tier']); spans['resolution'] = 'template'
        else:
            brief['quality_tier'] = normalize_tier(defaults.get('tier')); spans['resolution'] = 'default'
    if not brief['target_resolution']:
        brief['target_resolution'] = list(tier_size(brief['aspect'], brief['quality_tier']))

    # Intent.
    low = original.lower()
    has_image = bool(chips.get('has_image'))
    if chips.get('intent'):
        brief['intent'] = chips['intent']
    elif chips.get('has_mask'):
        brief['intent'] = 'inpaint'
    elif has_image and re.search(r'\b(?:upscale|upscal\w*|enhance|sharpen|increase\s+(?:the\s+)?resolution|make\s+it\s+(?:sharper|clearer|hd|4k|bigger))\b', low):
        brief['intent'] = 'upscale'
    elif re.search(r'\b(?:variations?|another\s+version|more\s+like\s+this|similar\s+(?:one|image)s?)\b', low) and (has_image or re.search(r'\b(?:this|it|that)\b', low)):
        brief['intent'] = 'variation'
    elif has_image and re.search(r'\b(?:turn|convert|transform|restyle|redraw|make)\s+(?:this|it|the\s+(?:photo|image|picture))\s+(?:in)?to\b|\bin\s+the\s+style\s+of\b|\bas\s+an?\s+\w+\s+(?:painting|sketch|style)\b', low):
        brief['intent'] = 'restyle'
    elif has_image and re.search(r'\b(?:edit|change|remove|replace|add|erase|fix|recolou?r|make\s+(?:it|the|her|him))\b', low):
        brief['intent'] = 'edit'

    # Style: template style wins; otherwise a style phrase in the text is lifted out of the subject.
    if template.get('style'):
        brief['style'] = template.get('title') or template.get('id', '')
        spans['style'] = 'template'
    if chips.get('style') and not brief['style']:
        brief['style'] = chips['style']; spans['style'] = 'chip'
    for pat, name in STYLES:
        m = re.search(r'(?:[,\s]+(?:as|in|like)\s+(?:an?\s+)?(?:the\s+)?(?:style\s+of\s+(?:an?\s+)?)?|[,\s]+)?(?:bold\s+|loose\s+|soft\s+|vibrant\s+)?(?:' + pat + r')' + STYLE_FRAME + r'(?:\s+style)?\b', work, re.I)
        if m:
            if not brief['style']:
                brief['style'] = name; spans['style'] = f"text:'{m.group(0).strip(' ,')}'"
            work = _cut(work, m.span())
            break

    subject = strip_meta(work)
    subject = re.sub(r'(?:^|\s)' + QUALITY_WORDS + r'(?=\s|,|$)', ' ', subject, flags=re.I)
    subject = strip_meta(_clean_subject(subject))
    subject = _clean_subject(subject)
    if brief['intent'] in ('edit', 'inpaint', 'restyle', 'upscale', 'variation'):
        brief['subject'] = subject or original
    else:
        brief['subject'] = subject or (template.get('preview_subject') or 'a scene of your choice')
    return brief
