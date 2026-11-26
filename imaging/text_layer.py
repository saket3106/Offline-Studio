"""C7: text as a real type layer over text-free artwork.

Diffusion models draw letters as near-text gibberish, so templates that carry words (posters, covers, flyers,
thumbnails, logos, hero sections) render the artwork with an empty area and this module sets the words in a real
font. The result reads exactly, and OCR returns the same string.

Fonts come from Windows (no font is bundled or downloaded). Placement follows the template: 'top', 'left', 'right'
or 'bottom'. Colour is chosen from the pixels underneath for contrast, with a soft shadow for busy backgrounds.
"""
import os

FONT_DIR = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
FACES = {
    'serif': ['georgiab.ttf', 'cambriab.ttf', 'constanb.ttf', 'arialbd.ttf'],
    'sans': ['segoeuib.ttf', 'seguisb.ttf', 'arialbd.ttf'],
    'display': ['impact.ttf', 'bahnschrift.ttf', 'arialbd.ttf'],
}


def font_path(face):
    for name in FACES.get(face or 'sans', FACES['sans']) + FACES['sans']:
        p = os.path.join(FONT_DIR, name)
        if os.path.isfile(p):
            return p
    return None


def _luminance(img, box):
    # Mean and standard deviation from the histogram (PIL.ImageStat is not a reviewed frozen dependency).
    hist = img.crop(box).convert('L').histogram()
    n = sum(hist) or 1
    mean = sum(i * c for i, c in enumerate(hist)) / n
    var = sum(c * (i - mean) ** 2 for i, c in enumerate(hist)) / n
    return mean, var ** 0.5


def _wrap(draw, text, font, max_w):
    words, lines, line = text.split(), [], ''
    for w in words:
        trial = (line + ' ' + w).strip()
        if draw.textlength(trial, font=font) <= max_w or not line:
            line = trial
        else:
            lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines


def render_text_layer(image, text, place='top', face='sans', role='headline'):
    """Return a new RGB PIL image with `text` set on it. `image` is a PIL image."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    text = ' '.join(str(text or '').split())
    base = image.convert('RGB')
    if not text:
        return base
    W, H = base.size
    path = font_path(face)
    # Area the text may use, as fractions of the canvas.
    areas = {'top': (0.08, 0.05, 0.92, 0.30), 'bottom': (0.08, 0.70, 0.92, 0.95),
             'left': (0.06, 0.18, 0.50, 0.82), 'right': (0.54, 0.30, 0.94, 0.70)}
    ax0, ay0, ax1, ay1 = areas.get(place, areas['top'])
    box_w, box_h = max(1, int((ax1 - ax0) * W)), max(1, int((ay1 - ay0) * H))
    draw = ImageDraw.Draw(base)
    size = max(12, int(min(box_h * 0.62, W * 0.16)))
    upper = face == 'display' and len(text) <= 24
    shown = text.upper() if upper else text
    while True:
        font = ImageFont.truetype(path, size) if path else ImageFont.load_default()
        lines = _wrap(draw, shown, font, box_w)
        line_h = int(size * 1.12)
        widest = max(draw.textlength(l, font=font) for l in lines)
        if (widest <= box_w and line_h * len(lines) <= box_h and len(lines) <= 3) or size <= 12 or not path:
            break
        size = int(size * 0.92)
    total_h = line_h * len(lines)
    x0 = max(0, min(W - 1, int(ax0 * W)))
    y0 = max(0, min(H - 1, int(ay0 * H) + (box_h - total_h) // 2))
    mean, spread = _luminance(base, (x0, y0, min(W, x0 + box_w), min(H, max(y0 + 1, y0 + total_h))))
    light = mean < 140
    fill = (250, 248, 244) if light else (22, 22, 24)
    shadow_col = (0, 0, 0, 150) if light else (255, 255, 255, 120)
    centred = place in ('top', 'bottom')
    overlay = Image.new('RGBA', base.size, (0, 0, 0, 0))
    shadow = Image.new('RGBA', base.size, (0, 0, 0, 0))
    od, sd = ImageDraw.Draw(overlay), ImageDraw.Draw(shadow)
    for i, l in enumerate(lines):
        lw = draw.textlength(l, font=font)
        x = x0 + (box_w - lw) / 2 if centred else x0
        y = y0 + i * line_h
        od.text((x, y), l, font=font, fill=fill + (255,))
        sd.text((x + max(1, size // 28), y + max(1, size // 22)), l, font=font, fill=shadow_col)
    if spread > 28:
        shadow = shadow.filter(ImageFilter.GaussianBlur(max(1, size // 18)))
        base = Image.alpha_composite(base.convert('RGBA'), shadow)
    out = Image.alpha_composite(base.convert('RGBA'), overlay).convert('RGB')
    return out


def apply_text_layer(path, text, place='top', face='sans'):
    """Set `text` on the image file at `path`, in place (atomic replace). Returns True when written."""
    import uuid
    from PIL import Image, ImageOps
    path = os.fspath(path)
    if not text or not str(text).strip():
        return False
    with Image.open(path) as im:
        out = render_text_layer(ImageOps.exif_transpose(im), text, place=place, face=face)
    ext = os.path.splitext(path)[1]
    tmp = f'{path}.{uuid.uuid4().hex}.text.tmp{ext}'
    fmt = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG', '.webp': 'WEBP'}.get(ext.lower(), 'PNG')
    try:
        out.save(tmp, fmt, **({'quality': 95} if fmt in ('JPEG', 'WEBP') else {}))
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    return True
