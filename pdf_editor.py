"""Deterministic PDF editing past the text layer (PDF editor 2026-12-14).

- Scanned and image-only pages: a phrase is found with the offline OCR (pdf_ocr), its old pixels are painted over
  with the paper colour sampled around it, and the new text is written on the same baseline at the same size,
  weight and ink colour, fitted to the room before the next word.
- Pictures, photos, stamps and signatures go at a named place on a page ("bottom right of page 2"), into an empty
  bordered box found on the page ("inside the photo box"), or into a rectangle drawn in the PDF editor pane.
  A signature or stamp scanned on white paper is cut out so only its ink shows.
- Flat and scanned forms (no fields): labels such as "Full Name:" are found in the text layer or by OCR, and each
  value is written on the underline, in the box or in the blank space after its label; tick boxes get a tick.
- PdfEditor keeps every edit of a document as a numbered version in its own folder, so an edit can be undone or
  any earlier version restored; the original file is never written to.

No model guesses coordinates: every position comes from the page's text layer, its drawings or its pixels."""
from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import time
import unicodedata
import uuid
from pathlib import Path

import numpy as np

import pdf_ocr

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
_TOO_LONG = ("The new text is too long for the room on its line of this scanned page, even set smaller. "
             "Use a shorter replacement.")


# --------------------------------------------------------------------------------------------- shared helpers

def _wide(text: str) -> bool:
    return bool(re.search(r"[^\x00-\u024f\u2000-\u206f\u20a0-\u20cf]", text or ""))


def _font(bold: bool):
    import pymupdf
    return pymupdf.Font("hebo" if bold else "helv")


def text_width(text: str, size: float, bold: bool = False) -> float:
    if _wide(text):
        return _wide_font().text_length(text, size) if _wide_font() else len(text) * size * 0.6
    return _font(bold).text_length(text, size)


_WIDE_FONT = []


def _wide_font():
    """Nirmala UI (Devanagari, Bengali, Tamil and more ship with Windows) for measuring non-Latin text."""
    if not _WIDE_FONT:
        import pymupdf
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        found = None
        for name in ("Nirmala.ttc", "Nirmala.ttf", "arialuni.ttf"):
            if (fonts / name).is_file():
                try:
                    found = pymupdf.Font(fontfile=str(fonts / name))
                    break
                except Exception:
                    continue
        _WIDE_FONT.append(found)
    return _WIDE_FONT[0]


def draw_text(page, x: float, baseline: float, text: str, size: float, bold: bool = False, color=(0, 0, 0)) -> None:
    """Write one line with its baseline at (x, baseline) in unrotated page points. Latin text uses the built-in
    Helvetica; other scripts are laid out (shaped) with Nirmala UI through MuPDF's HTML engine."""
    if not _wide(text):
        page.insert_text((x, baseline), text, fontsize=size, fontname="hebo" if bold else "helv", color=color,
                         rotate=page.rotation)
        return
    import pymupdf
    from document_tools import _story_font_css
    css, archive = _story_font_css(text)
    width = text_width(text, size, bold) * 1.15 + size
    box = pymupdf.Rect(x, baseline - size * 1.05, x + width, baseline + size * 0.45)
    hex_color = "#%02x%02x%02x" % tuple(int(round(c * 255)) for c in color)
    html = (f'<p style="margin:0;padding:0;font-family:offline,sans-serif;font-size:{size:.2f}pt;line-height:1.2;'
            f'color:{hex_color};white-space:nowrap;font-weight:{"bold" if bold else "normal"}">'
            f'{text.replace("&", "&amp;").replace("<", "&lt;")}</p>')
    if page.rotation or not _shaped_outlines(page, box, html, css, archive):
        page.insert_htmlbox(box, html, css=css, archive=archive, rotate=page.rotation, scale_low=0)
        return
    # The shaped glyphs are drawn as outlines; the exact text sits invisibly on top, so copy and search give the
    # real words (shaped conjuncts such as प्र have no Unicode of their own in the font's glyph table).
    font = _wide_font()
    if font is not None:
        try:
            page.insert_font(fontname="OSwide", fontbuffer=font.buffer)
            span = max(1.0, font.text_length(text, size))
            page.insert_text((x, baseline), text, fontsize=size, fontname="OSwide", render_mode=3,
                             morph=(pymupdf.Point(x, baseline), pymupdf.Matrix(min(1.6, max(0.6, (width - size) / 1.15 / span)), 1)))
        except Exception:
            pass


def _shaped_outlines(page, box, html: str, css: str, archive) -> bool:
    """Lay the HTML out on a scratch page and stamp it here as vector outlines (no text objects)."""
    import pymupdf
    try:
        with pymupdf.open() as scratch:
            sp = scratch.new_page(width=box.width, height=box.height)
            sp.insert_htmlbox(sp.rect, html, css=css, archive=archive, scale_low=0)
            svg = sp.get_svg_image(text_as_path=True)
        with pymupdf.open("svg", svg.encode("utf-8")) as drawn, pymupdf.open("pdf", drawn.convert_to_pdf()) as vector:
            page.show_pdf_page(box, vector, 0)
        return True
    except Exception:
        return False


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", str(text or "")).casefold()


def scan_like(page) -> bool:
    """A page whose words are pixels: no text layer, or a picture covering most of it."""
    import pymupdf
    if not page.get_text("text").strip():
        return True
    area = abs(page.rect) or 1.0
    covered = 0.0
    for info in page.get_image_info():
        covered = max(covered, abs(pymupdf.Rect(info["bbox"]) & page.rect))
    return covered >= 0.6 * area and len(page.get_text("text").strip()) < 40


def _save(doc, path: Path) -> None:
    temp = path.with_name(path.stem + f".tmp{uuid.uuid4().hex[:6]}" + path.suffix)
    doc.save(temp, garbage=3, deflate=True)
    doc.close()  # Windows keeps the file locked while it is open
    os.replace(temp, path)
    doc.__init__(str(path))  # usable again, so a surrounding "with" can close it normally


# ----------------------------------------------------------------------------------------- scanned pages (OCR)

def _ocr_style(line: dict, i: int, j: int) -> dict:
    """Size (pixels), weight and baseline (pixel row) of characters i..j-1 of an OCR line, read from its ink."""
    ink = line["ink"]
    rows = ink.sum(axis=1)
    x0, y0, _, _ = line["box"]
    if not rows.any():
        h = line["box"][3] - y0
        return {"size": h * 0.8, "bold": False, "baseline": y0 + h * 0.8}
    peak = rows.max()
    base = int(np.flatnonzero(rows >= 0.3 * peak)[-1]) + 1
    top = int(np.flatnonzero(rows > 0.04 * peak)[0])
    text = "".join(c[0] for c in line["chars"])
    tall = re.search(r"[A-Z0-9bdfhklt]|[^\x00-\x7f]", text)
    size = (base - top - 0.5) / (0.72 if tall else 0.53)  # less the anti-aliased edge row
    if _wide(text):
        size = (base - top) / 0.78
    sx0, sy0, sx1, sy1 = pdf_ocr.span_box(line, i, j)
    part = ink[:, int(sx0 - x0):max(int(sx1 - x0), int(sx0 - x0) + 1)]
    runs = []
    for row in part:
        edges = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        runs += (np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)).tolist()
    runs = [r for r in runs if r <= size * 0.3]
    stem = float(np.median(runs)) if runs else size * 0.09
    return {"size": size, "bold": stem / max(size, 1.0) > 0.118, "baseline": y0 + base}


def find_scanned(page, phrase: str, only=None) -> list[dict]:
    """Places where an OCR'd page shows the phrase: [{"line", "i", "j"}] (character range of the OCR line).
    Case, spacing and look-alike punctuation are ignored; when nothing matches exactly, one close reading
    (OCR noise such as "Sharrna") is accepted if it is the only one."""
    target = re.sub(r"\s+", "", _norm(phrase))
    if not target:
        return []
    lines = pdf_ocr.ocr_page(page)
    exact, near = [], []
    for line in lines:
        chars = line["chars"]
        keep = [n for n, c in enumerate(chars) if not c[0].isspace()]
        flat = "".join(_norm(chars[n][0]) for n in keep)
        if len(flat) != len(keep):  # a character that normalizes to several: map one-to-one instead
            flat = "".join((_norm(chars[n][0]) or "?")[0] for n in keep)
        start = flat.find(target)
        while start >= 0:
            exact.append({"line": line, "i": keep[start], "j": keep[start + len(target) - 1] + 1})
            start = flat.find(target, start + len(target))
        if not exact and len(target) >= 5:
            for size in {len(target) - 1, len(target), len(target) + 1}:
                for s in range(0, max(0, len(flat) - size) + 1):
                    ratio = difflib.SequenceMatcher(None, flat[s:s + size], target).ratio()
                    if ratio >= 0.84:
                        near.append((ratio, {"line": line, "i": keep[s], "j": keep[s + size - 1] + 1}))
    found = exact
    if not found and near:
        best = max(r for r, _ in near)
        tops = [m for r, m in near if r == best]
        found = [tops[0]] if len({id(m["line"]) for m in tops}) == 1 else []
    for match in found:
        line = match["line"]
        match["rect"] = line["to_pdf"](pdf_ocr.span_box(line, match["i"], match["j"]))
    if only is not None:
        found = [m for m in found if m["rect"].intersects(only)]
    return found


def _room(page, lines, match) -> float:
    """Right edge (PDF points) the new text may reach: the next word on its line, or the next ink to its right."""
    line, j = match["line"], match["j"]
    chars = line["chars"]
    after = [n for n in range(j, len(chars)) if not chars[n][0].isspace()]
    rect = match["rect"]
    if after:
        nxt = line["to_pdf"](pdf_ocr.span_box(line, after[0], len(chars)))
        return nxt.x0 - max(2.0, rect.height * 0.35)
    limit = page.rect.width - 24
    for other in lines:
        o = other["rect"]
        if other is not line and o.x0 > rect.x1 and o.y0 < rect.y1 and o.y1 > rect.y0:
            limit = min(limit, o.x0 - 6)
    return limit


def _scan_plan(page, match, lines, text) -> dict:
    from document_tools import _pdf_scan_colours
    line = match["line"]
    style = _ocr_style(line, match["i"], match["j"])
    to_pdf = line["to_pdf"]
    size = to_pdf((0, 0, style["size"], style["size"])).width  # pixels to points; a square stays a square
    baseline = to_pdf((0, style["baseline"], 1, style["baseline"] + 1)).y0
    rect = match["rect"]
    background, ink = _pdf_scan_colours(page, rect)
    pad_x, pad_y = max(1.0, size * 0.1), max(1.0, size * 0.14)
    mask = rect + (-pad_x, -pad_y, pad_x, pad_y)
    room = _room(page, lines, match) - rect.x0
    width = text_width(text, size, style["bold"]) if text else 0.0
    if text and width > room:
        if width * 0.72 > room:
            raise ValueError(_TOO_LONG)
        size *= room / width
    centred = abs((rect.x0 + rect.x1) / 2 - page.rect.width / 2) < page.rect.width * 0.03 and \
        all(c[0].isspace() for n, c in enumerate(line["chars"]) if n < match["i"] or n >= match["j"])
    x = rect.x0
    if centred and text:
        x = (rect.x0 + rect.x1) / 2 - text_width(text, size, style["bold"]) / 2
    return {"mask": mask, "background": background, "ink": ink, "size": size, "bold": style["bold"],
            "x": x, "baseline": baseline}


def edit_scanned(path: Path, find: str, replace: str | None, mode: str = "replace", only=None) -> int:
    """Replace (or delete / redact / highlight) a phrase on the scanned pages of a PDF copy, in place.
    only: (page index, pymupdf.Rect) to change just one occurrence. Returns the number of places changed."""
    import pymupdf
    if not pdf_ocr.available():
        raise ValueError(pdf_ocr.MISSING)
    doc = pymupdf.open(path)
    count = 0
    try:
        for page in doc:
            if only is not None and page.number != only[0]:
                continue
            if only is None and not scan_like(page):
                continue
            matches = find_scanned(page, find, only[1] if only is not None else None)
            if not matches:
                continue
            lines = pdf_ocr.ocr_page(page)
            plans = [_scan_plan(page, m, lines, replace if mode == "replace" else "") for m in matches]
            for plan in plans:
                if mode == "highlight":
                    page.draw_rect(plan["mask"], color=None, fill=(1, 0.92, 0.23), fill_opacity=0.4, overlay=True)
                    continue
                fill = (0, 0, 0) if mode == "redact" else plan["background"]
                page.draw_rect(plan["mask"], color=None, fill=fill, overlay=True)
                if mode == "replace" and replace:
                    draw_text(page, plan["x"], plan["baseline"], replace, plan["size"], plan["bold"], plan["ink"])
            count += len(plans)
        if count:
            _save(doc, path)
            doc = None
    finally:
        if doc is not None:
            doc.close()
    return count


# ------------------------------------------------------------------------------- lines, boxes and tick squares

def _segments(dark: np.ndarray, minimum: int, axis: int) -> list[tuple[int, int, int]]:
    """Straight dark runs of at least `minimum` pixels: (position across, start, end) along rows (axis 1) or
    columns (axis 0), with neighbouring rows of one thick line merged."""
    grid = dark if axis == 1 else dark.T
    found = []
    for y in range(grid.shape[0]):
        row = grid[y]
        if row.sum() < minimum:
            continue
        edges = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        for s, e in zip(np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist()):
            if e - s >= minimum:
                found.append([y, y, s, e])
    merged = []
    for y, _, s, e in found:
        for m in merged:
            if y - m[1] <= 1 and abs(m[2] - s) <= 3 and abs(m[3] - e) <= 3:
                m[1], m[2], m[3] = y, min(m[2], s), max(m[3], e)
                break
        else:
            merged.append([y, y, s, e])
    return [((a + b) / 2, s, e) for a, b, s, e in merged]


def page_lines(page, dpi: int = 150) -> dict:
    """Horizontal and vertical rules of a page in unrotated PDF points: {"h": [(y, x0, x1)], "v": [(x, y0, y1)]},
    from its vector drawings and from its pixels (so scanned forms count)."""
    import pymupdf
    h, v = [], []
    for path in page.get_drawings():
        for item in path["items"]:
            if item[0] == "l":
                a, b = item[1], item[2]
                if abs(a.y - b.y) < 0.8 and abs(a.x - b.x) > 6:
                    h.append(((a.y + b.y) / 2, min(a.x, b.x), max(a.x, b.x)))
                elif abs(a.x - b.x) < 0.8 and abs(a.y - b.y) > 6:
                    v.append(((a.x + b.x) / 2, min(a.y, b.y), max(a.y, b.y)))
            elif item[0] == "re":
                r = item[1]
                if r.width > 6 and r.height < 1.6:
                    h.append(((r.y0 + r.y1) / 2, r.x0, r.x1))
                elif r.height > 6 and r.width < 1.6:
                    v.append(((r.x0 + r.x1) / 2, r.y0, r.y1))
                elif r.width > 4 and r.height > 4:
                    h += [(r.y0, r.x0, r.x1), (r.y1, r.x0, r.x1)]
                    v += [(r.x0, r.y0, r.y1), (r.x1, r.y0, r.y1)]
            elif item[0] == "qu":
                r = item[1].rect
                if r.width > 4 and r.height > 4:
                    h += [(r.y0, r.x0, r.x1), (r.y1, r.x0, r.x1)]
                    v += [(r.x0, r.y0, r.y1), (r.x1, r.y0, r.y1)]
    if page.get_images():
        image, zoom = pdf_ocr.page_image(page, dpi)
        gray = image.mean(axis=2)
        dark = gray < min(200.0, float(np.percentile(gray, 50)) - 55)  # thin rules scan light grey
        back = pymupdf.Matrix(1 / zoom, 1 / zoom) * page.derotation_matrix
        minimum = max(9, int(dpi * 0.065))
        for y, s, e in _segments(dark, minimum, 1):
            r = pymupdf.Rect(s, y, e, y + 0.01) * back
            (h if r.width >= r.height else v).append(((r.y0 + r.y1) / 2, r.x0, r.x1) if r.width >= r.height
                                                       else ((r.x0 + r.x1) / 2, r.y0, r.y1))
        for x, s, e in _segments(dark, minimum, 0):
            r = pymupdf.Rect(x, s, x + 0.01, e) * back
            (v if r.height >= r.width else h).append(((r.x0 + r.x1) / 2, r.y0, r.y1) if r.height >= r.width
                                                     else ((r.y0 + r.y1) / 2, r.x0, r.x1))
    return {"h": h, "v": v}


def find_boxes(page, lines: dict | None = None, smallest: float = 24.0, largest: float = 10_000.0) -> list:
    """Closed rectangles on a page (drawn or scanned), as pymupdf.Rect, inner boxes first."""
    import pymupdf
    lines = lines or page_lines(page)
    tol = 3.0
    hs = sorted(lines["h"])
    vs = lines["v"]
    boxes = []
    for a in range(len(hs)):
        top = hs[a]
        for b in range(a + 1, len(hs)):
            bottom = hs[b]
            height = bottom[0] - top[0]
            if height < smallest:
                continue
            if height > largest:
                break
            x0, x1 = max(top[1], bottom[1]), min(top[2], bottom[2])
            if x1 - x0 < smallest or x1 - x0 > largest:
                continue

            def side(x_target):
                return any(abs(x - x_target) <= tol and y0 <= top[0] + tol and y1 >= bottom[0] - tol for x, y0, y1 in vs)

            # the box's own corners: a side near each end of the shared span
            lefts = [x for x, y0, y1 in vs if abs(x - top[1]) <= tol or abs(x - bottom[1]) <= tol or abs(x - x0) <= tol]
            rights = [x for x, y0, y1 in vs if abs(x - top[2]) <= tol or abs(x - bottom[2]) <= tol or abs(x - x1) <= tol]
            left = next((x for x in lefts if side(x)), None)
            right = next((x for x in rights if side(x)), None)
            if left is None or right is None or right - left < smallest:
                continue
            rect = pymupdf.Rect(left, top[0], right, bottom[0])
            if not any(abs(rect.x0 - r.x0) <= tol and abs(rect.y0 - r.y0) <= tol and abs(rect.x1 - r.x1) <= tol
                       and abs(rect.y1 - r.y1) <= tol for r in boxes):
                boxes.append(rect)
    # A box split by an inner rule is two boxes, not one big one with a line through it.
    inner = [r for r in boxes if not any(o != r and r.contains(o) and abs(o) < abs(r) * 0.9 for o in boxes)]
    return sorted(inner, key=lambda r: abs(r))


def _ink_share(page, rect, dpi: int = 72) -> float:
    import pymupdf
    clip = rect + (rect.width * 0.1, rect.height * 0.1, -rect.width * 0.1, -rect.height * 0.1)
    if clip.is_empty:
        return 0.0
    pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), clip=clip, alpha=False, colorspace=pymupdf.csGRAY)
    gray = np.frombuffer(pix.samples, dtype=np.uint8)
    return float((gray < 140).mean()) if gray.size else 0.0


def _page_words(page) -> list[dict]:
    """Words with rect, baseline and size: from the text layer, or by OCR on a scanned page."""
    import pymupdf
    words = []
    if not scan_like(page):
        raw = page.get_text("rawdict")
        for block in raw["blocks"]:
            for n, line in enumerate(block.get("lines", [])):
                for span in line["spans"]:
                    current = []
                    for ch in span["chars"] + [{"c": " "}]:
                        if ch["c"].isspace():
                            if current:
                                rect = pymupdf.Rect(current[0]["bbox"])
                                for c in current[1:]:
                                    rect |= pymupdf.Rect(c["bbox"])
                                words.append({"text": "".join(c["c"] for c in current), "rect": rect,
                                              "baseline": current[0]["origin"][1], "size": span["size"],
                                              "line": (block["number"], n), "bold": bool(span["flags"] & 16)})
                            current = []
                        else:
                            current.append(ch)
        return words
    if not pdf_ocr.available():
        raise ValueError(pdf_ocr.MISSING)
    for index, line in enumerate(pdf_ocr.ocr_page(page)):
        style = _ocr_style(line, 0, len(line["chars"]))
        size = line["to_pdf"]((0, 0, style["size"], style["size"])).width
        baseline = line["to_pdf"]((0, style["baseline"], 1, style["baseline"] + 1)).y0
        n = 0
        for piece in line["text"].split(" "):
            if piece:
                words.append({"text": piece, "rect": line["to_pdf"](pdf_ocr.span_box(line, n, n + len(piece))),
                              "baseline": baseline, "size": size, "line": ("ocr", index), "bold": style["bold"]})
            n += len(piece) + 1
    return words


# --------------------------------------------------------------------------------- pictures, stamps, signatures

_KIND_WORDS = {
    "photo": r"photo\w*|picture|pic|passport|image|affix",
    "signature": r"sign\w*|autograph",
    "stamp": r"stamp|seal",
    "logo": r"logo",
}
_DEFAULT_SIZE = {"photo": (100, 128), "signature": (150, 60), "stamp": (100, 100), "logo": (110, 60), "image": (180, 180)}
_POSITION = re.compile(r"\b(top|upper|bottom|lower|middle|centre|center)?[\s-]*(left|right|centre|center|middle)?"
                       r"(?:\s+(?:corner|side|edge|of))?", re.I)


def _image_kind(text: str, image: Path) -> str:
    probe = f"{text} {image.stem}".lower()
    for kind in ("signature", "stamp", "logo", "photo"):
        if re.search(rf"\b(?:{_KIND_WORDS[kind]})\b", probe):
            return kind
    return "image"


def _image_bytes(image: Path, cut_out: bool) -> tuple[bytes, float]:
    """PNG bytes (EXIF-rotated, at most 1600 px) and width/height ratio. cut_out: a signature or stamp on paper
    keeps only its ink (the paper becomes transparent)."""
    import io
    from PIL import Image, ImageOps
    with Image.open(image) as opened:
        picture = ImageOps.exif_transpose(opened)
        picture.load()
    if max(picture.size) > 1600:
        picture.thumbnail((1600, 1600))
    has_alpha = picture.mode in ("RGBA", "LA", "PA") and picture.getchannel("A").getextrema()[0] < 250
    if cut_out and not has_alpha:
        rgb = picture.convert("RGB")
        gray = np.asarray(rgb.convert("L"), dtype=np.float32)
        border = np.concatenate([gray[0], gray[-1], gray[:, 0], gray[:, -1]])
        paper = float(np.median(border))
        if paper > 170:
            ink = min(float(np.percentile(gray, 2)), paper - 40)
            alpha = np.clip((paper - 12 - gray) / max(1.0, paper - 12 - ink), 0, 1) * 255
            picture = rgb.copy()
            picture.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    elif picture.mode not in ("RGB", "RGBA"):
        picture = picture.convert("RGBA" if has_alpha else "RGB")
    out = io.BytesIO()
    picture.save(out, format="PNG", optimize=True)
    return out.getvalue(), picture.width / max(1, picture.height)


def _fit(box, ratio: float, pad: float = 0.0):
    import pymupdf
    inner = box + (pad, pad, -pad, -pad)
    w, h = inner.width, inner.height
    if w / max(h, 1e-6) > ratio:
        w = h * ratio
    else:
        h = w / ratio
    cx, cy = (inner.x0 + inner.x1) / 2, (inner.y0 + inner.y1) / 2
    return pymupdf.Rect(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _label_near(words, rect, pattern: str) -> bool:
    import pymupdf
    zone = rect + (-6, -40, 6, 40)
    return any(re.search(rf"\b(?:{pattern})", _norm(w["text"])) and pymupdf.Rect(w["rect"]).intersects(zone) for w in words)


def choose_box(page, kind: str):
    """The empty box a picture of this kind belongs in: one labelled for it ("Photo", "Signature", "Stamp"), else the
    emptiest box shaped for it. None when the page has no box."""
    boxes = [b for b in find_boxes(page) if b.width < page.rect.width * 0.9 and b.height < page.rect.height * 0.6]
    if not boxes:
        return None
    try:
        words = _page_words(page)
    except ValueError:
        words = []
    pattern = _KIND_WORDS.get(kind, _KIND_WORDS["photo"])

    def score(box):
        ink = _ink_share(page, box)
        ratio = box.width / max(box.height, 1)
        shape = {"photo": -abs(ratio - 0.78), "signature": -abs(ratio - 3) / 3, "stamp": -abs(ratio - 1)}.get(kind, 0)
        return (_label_near(words, box, pattern) * 10 + (ink < 0.12) * 4 - ink * 10 + shape)

    best = max(boxes, key=score)
    if score(best) < 0:
        return None
    return best


def place_image(path: Path, image: Path, page_number: int | None = None, where: str = "", kind: str = "",
                rect=None, scale: float = 1.0) -> tuple[int, str, list]:
    """Put a picture on a page of a PDF copy, in place. where: "box", or a position such as "bottom right";
    rect: an exact [x0, y0, x1, y1] in page points (the editor pane). Returns (1, description, placed rect)."""
    import pymupdf
    image = Path(image)
    if image.suffix.lower() not in IMAGE_SUFFIXES or not image.is_file():
        raise ValueError("Attach the picture to place (PNG, JPG, WEBP, BMP, GIF or TIFF).")
    kind = kind or _image_kind(where, image)
    data, ratio = _image_bytes(image, kind in ("signature", "stamp"))
    doc = pymupdf.open(path)
    try:
        count = len(doc)
        number = page_number or (count if kind == "signature" and not rect else 1)
        if not 1 <= number <= count:
            raise ValueError(f"Page {number} is outside this PDF. It has {count} page{'s' if count != 1 else ''}.")
        page = doc[number - 1]
        area = page.rect
        how = ""
        if rect is not None:
            target = _fit(pymupdf.Rect(rect), ratio)
            how = "where you drew it"
        else:
            box = choose_box(page, kind) if (where == "box" or (kind == "photo" and not where)) else None
            if where == "box" and box is None:
                raise ValueError(f"I couldn't find an empty box on page {number} to put the {kind} in. "
                                 "Say where it should go instead, for example “at the top right of page 1”.")
            if box is not None:
                target = _fit(box, ratio, pad=min(box.width, box.height) * 0.04)
                how = "inside the box"
            else:
                w, h = _DEFAULT_SIZE.get(kind, _DEFAULT_SIZE["image"])
                w, h = w * scale, h * scale
                target = _fit(pymupdf.Rect(0, 0, w, h), ratio)
                w, h = target.width, target.height
                place = (where or {"signature": "bottom right", "stamp": "bottom left", "logo": "top left"}.get(kind, "top right")).lower()
                margin = 36
                x = {"left": margin, "right": area.width - margin - w}.get(
                    "left" if "left" in place else "right" if "right" in place else "", (area.width - w) / 2)
                y = margin if re.search(r"top|upper", place) else area.height - margin - h if re.search(r"bottom|lower", place) \
                    else (area.height - h) / 2
                target = pymupdf.Rect(x, y, x + w, y + h)
                how = "at the " + re.sub(r"\s+", " ", place).strip()
            # Positions above are as the page is shown; a rotated page stores them turned.
            target = target * page.derotation_matrix if page.rotation and rect is None else target
        page.insert_image(target, stream=data, keep_proportion=True, overlay=True)
        placed = [round(v, 2) for v in target]
        _save(doc, path)
        doc = None
    finally:
        if doc is not None:
            doc.close()
    noun = {"image": "picture"}.get(kind, kind)
    return 1, f"Placed the {noun} {how} on page {number}", placed


def place_command(prompt: str, extra_paths, page_count: int) -> dict | None:
    """"Add signature.png at the bottom right of page 2", "place the photo inside the photo box", "stamp it on the
    last page" with a picture attached beside the PDF."""
    text = " ".join(str(prompt or "").split())
    low = text.lower()
    images = [Path(str(p)) for p in extra_paths or () if Path(str(p)).suffix.lower() in IMAGE_SUFFIXES]
    if not images or not re.search(r"\b(?:add|place|put|insert|paste|stamp|affix|attach|sign|drop|stick)\b", low):
        return None
    if re.search(r"\b(?:replace|swap|change)\b", low) and re.search(r"\bimage\s*\d|\bembedded\b", low):
        return None  # "replace image 2 with this one" is the embedded-image swap
    image = next((p for p in images if p.stem.lower() in low or p.name.lower() in low), images[0])
    kind = _image_kind(low, image)
    page = None
    number = re.search(r"\bpage\s+(?:no\.?\s*)?(\d+)\b|\b(\d+)(?:st|nd|rd|th)\s+page\b", low)
    if number:
        page = int(number.group(1) or number.group(2))
    elif re.search(r"\b(?:last|final)\s+page\b", low):
        page = page_count or None
    elif re.search(r"\bfirst\s+page\b", low):
        page = 1
    where = ""
    if re.search(r"\b(?:box|frame|placeholder|square|rectangle|space|slot|field|column)\b", low):
        where = "box"
    else:
        vertical = re.search(r"\b(top|upper|bottom|lower|middle|centre|center)\b", low)
        horizontal = re.search(r"\b(left|right)\b", low)
        if vertical or horizontal:
            where = " ".join(m.group(1) for m in (vertical, horizontal) if m).replace("upper", "top").replace("lower", "bottom")
    scale = 0.7 if re.search(r"\b(?:small|smaller|tiny)\b", low) else 1.4 if re.search(r"\b(?:big|bigger|large|larger)\b", low) else 1.0
    return {"command": "place_image", "image": str(image), "page": page, "where": where, "kind": kind, "scale": scale}


# --------------------------------------------------------------------------------------------- flat forms

_LABEL_END = re.compile(r"[:：]$")
_TICK_WORDS = re.compile(r"^(?:yes|y|true|tick|ticked|check|checked|agree|agreed|\u2713|\u2714|x|selected)$", re.I)


def flat_labels(page, words=None, lines=None) -> list[dict]:
    """Printed labels of a form without fields: words up to a colon ("Full Name:"), a word or two before a rule
    ("Signature ____"), and the text beside a tick square. [{"text", "rect", "baseline", "size", "kind", "box"}]"""
    import pymupdf
    words = _page_words(page) if words is None else words
    lines = page_lines(page) if lines is None else lines
    squares = [b for b in find_boxes(page, lines, smallest=5, largest=26) if 0.7 <= b.width / max(b.height, 1) <= 1.4]
    rows: dict = {}
    for w in words:
        rows.setdefault(w["line"], []).append(w)
    labels = []
    for row in rows.values():
        row.sort(key=lambda w: w["rect"].x0)
        start = 0
        for n, w in enumerate(row):
            if _LABEL_END.search(w["text"]) and len(w["text"]) > 1 or (w["text"] in (":", "：") and n > start):
                part = row[start:n + 1]
                rect = pymupdf.Rect(part[0]["rect"])
                for p in part[1:]:
                    rect |= p["rect"]
                text = " ".join(p["text"] for p in part).rstrip(":： ")
                if text and len(text) <= 48:
                    labels.append({"text": text, "rect": rect, "baseline": w["baseline"], "size": w["size"], "kind": "text"})
                start = n + 1
        if start == 0 and row:
            last = row[-1]
            rule = next((h for h in lines["h"] if h[1] >= last["rect"].x1 - 2 and h[1] - last["rect"].x1 < 30
                         and abs(h[0] - last["baseline"]) < last["size"] * 0.8 and h[2] - h[1] > 30), None)
            if rule is not None and len(row) <= 5:
                rect = pymupdf.Rect(row[0]["rect"])
                for p in row[1:]:
                    rect |= p["rect"]
                labels.append({"text": " ".join(p["text"] for p in row), "rect": rect, "baseline": last["baseline"],
                               "size": last["size"], "kind": "text"})
    for square in squares:
        beside = [w for w in words if abs((w["rect"].y0 + w["rect"].y1) / 2 - (square.y0 + square.y1) / 2) < square.height
                  and 0 <= w["rect"].x0 - square.x1 < 40]
        if beside:
            first = min(beside, key=lambda w: w["rect"].x0)
            same = sorted((w for w in words if w["line"] == first["line"] and w["rect"].x0 >= first["rect"].x0),
                          key=lambda w: w["rect"].x0)
            text = []
            for w in same:
                if text and w["rect"].x0 - prev > w["size"] * 1.5:
                    break
                text.append(w["text"])
                prev = w["rect"].x1
            labels.append({"text": re.sub(r"^[\[\]|()\u2610\u25a1\s]+", "", " ".join(text))[:60], "rect": first["rect"], "baseline": first["baseline"],
                           "size": first["size"], "kind": "tick", "box": square})
    # "[ ] I agree" typed as brackets
    for row in rows.values():
        for n, w in enumerate(row):
            if re.fullmatch(r"\[\s*\]|[\u2610\u25a1\u25a2]", w["text"]) and n + 1 < len(row):
                if not any(l.get("box") is not None and l["box"].intersects(w["rect"]) for l in labels):
                    labels.append({"text": " ".join(x["text"] for x in row[n + 1:n + 6])[:60], "rect": row[n + 1]["rect"],
                                   "baseline": row[n + 1]["baseline"], "size": w["size"], "kind": "tick", "box": w["rect"]})
    return labels


def _label_score(key: str, label: str) -> float:
    a = re.sub(r"[^\w\s]", " ", _norm(key)).split()
    b = re.sub(r"[^\w\s]", " ", _norm(label)).split()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    joined = difflib.SequenceMatcher(None, " ".join(a), " ".join(b)).ratio()
    common = len(set(a) & set(b)) / max(len(set(a)), 1)
    abbreviations = {"dob": {"date", "birth"}, "mobile": {"phone"}, "phone": {"mobile"}, "name": {"full", "name"}}
    for word in a:
        if abbreviations.get(word, set()) & set(b):
            common = max(common, 0.8)
    return max(joined, common * 0.95)


def _write_area(page, label, labels, words, lines) -> tuple[float, float, float]:
    """(x, baseline, right edge) where a label's value is written."""
    size = label["size"]
    rect = label["rect"]
    # A rule starting near the label's end, on its baseline: write on it.
    rules = [h for h in lines["h"] if h[2] > rect.x1 + 12 and h[1] < rect.x1 + size * 4
             and -size * 0.5 <= h[0] - label["baseline"] <= size * 0.9]
    nxt = [w["rect"].x0 for w in words if w["rect"].x0 > rect.x1 + 2
           and abs((w["rect"].y0 + w["rect"].y1) / 2 - (rect.y0 + rect.y1) / 2) < size * 0.6]
    other = [l["rect"].x0 for l in labels if l is not label and l["rect"].x0 > rect.x1
             and abs((l["rect"].y0 + l["rect"].y1) / 2 - (rect.y0 + rect.y1) / 2) < size * 0.6]
    stop = min(nxt + other + [page.rect.width - 30])
    if rules:
        y, x0, x1 = min(rules, key=lambda h: abs(h[0] - label["baseline"]))
        return max(x0, rect.x1) + size * 0.35, y - max(1.5, size * 0.18), min(x1, stop) - 2
    boxes = [b for b in find_boxes(page, lines, smallest=size * 1.1) if b.x0 >= rect.x1 - 2 and b.x0 - rect.x1 < size * 4
             and b.y0 - size * 0.4 <= (rect.y0 + rect.y1) / 2 <= b.y1 + size * 0.4]
    if boxes:
        b = min(boxes, key=lambda b: b.x0)
        return b.x0 + size * 0.4, (b.y0 + b.y1) / 2 + size * 0.35, b.x1 - size * 0.3
    if stop - rect.x1 > size * 4:
        return rect.x1 + size * 0.5, label["baseline"], stop - size * 0.5
    # Nothing beside it: the rule or box under the label.
    below = [h for h in lines["h"] if 0 < h[0] - rect.y1 < size * 3 and h[1] < rect.x1 and h[2] > rect.x0 + 20]
    if below:
        y, x0, x1 = min(below, key=lambda h: h[0])
        return max(x0, rect.x0) + 2, y - max(1.5, size * 0.18), x1 - 2
    return rect.x0, rect.y1 + size * 1.25, page.rect.width - 30


def _tick(page, box) -> None:
    s = min(box.width, box.height)
    pts = [(box.x0 + s * 0.18, box.y0 + s * 0.55), (box.x0 + s * 0.42, box.y0 + s * 0.8), (box.x0 + s * 0.85, box.y0 + s * 0.2)]
    page.draw_polyline(pts, color=(0, 0, 0), width=max(1.0, s * 0.13), overlay=True, closePath=False)


def flat_form_labels(path) -> list[str]:
    import pymupdf
    with pymupdf.open(path) as doc:
        return [l["text"] for page in doc for l in flat_labels(page)]


def fill_flat(path: Path, pairs: list[tuple[str, object]]) -> tuple[int, list[str], list[str]]:
    """Write values next to the printed labels of a form copy, in place. Returns (count, filled, not found)."""
    import pymupdf
    doc = pymupdf.open(path)
    filled, missing = [], []
    try:
        read = {}
        for page in doc:  # read every page before anything is written on it
            words, lines = _page_words(page), page_lines(page)
            read[page.number] = (words, lines, flat_labels(page, words, lines))
        pages = [(page, read[page.number][2]) for page in doc]
        used = set()
        for key, value in pairs:
            best, best_score = None, 0.0
            for page, labels in pages:
                for n, label in enumerate(labels):
                    if (page.number, n) in used:
                        continue
                    score = _label_score(key, label["text"])
                    if label["kind"] == "tick" and not (isinstance(value, bool) or _TICK_WORDS.match(str(value))):
                        score -= 0.3
                    if score > best_score:
                        best, best_score = (page, n, label, labels), score
            if best is None or best_score < 0.6:
                missing.append(key)
                continue
            page, n, label, labels = best
            used.add((page.number, n))
            if label["kind"] == "tick":
                if value is False or str(value).lower() in ("no", "false", "untick", "uncheck"):
                    filled.append(f"{label['text']}: left unticked")
                    continue
                _tick(page, label["box"])
                filled.append(f"{label['text']}: ticked")
                continue
            words, lines, _ = read[page.number]
            x, baseline, right = _write_area(page, label, labels, words, lines)
            value = str(value)
            size = max(7.0, min(13.0, label["size"]))
            width = text_width(value, size)
            if width > right - x:
                size = max(5.5, size * (right - x) / width)
            draw_text(page, x, baseline, value, size, False, (0, 0, 0))
            filled.append(f"{label['text']}: {value}")
        if filled:
            _save(doc, path)
            doc = None
    finally:
        if doc is not None:
            doc.close()
    return len(filled), filled, missing


def flat_form_command(prompt: str, path) -> dict | None:
    """A fill request for a PDF without fields: values matched to the labels printed on its pages."""
    import pdf_forms
    try:
        labels = flat_form_labels(path)
    except Exception:
        return None
    if not labels:
        return None
    pairs = pdf_forms.parse_fill_values(prompt, labels)
    filler = {"and", "or", "the", "a", "an", "of", "to", "in", "on", "with", "for", "numbers", "number", "details", "fields", "it", "this", "that"}
    good = [(k, v) for k, v in pairs if max((_label_score(k, l) for l in labels), default=0) >= 0.6
            and (isinstance(v, bool) or not set(re.findall(r"\w+", str(v).lower())) <= filler)]
    return {"command": "fill_flat", "pairs": good} if good else None


# ---------------------------------------------------------------------------------- the editor pane's sessions

class PdfEditor:
    """Versions of the PDFs open in the editor pane: <root>/<id>/v0.pdf is a copy of the original, every edit
    writes the next version, undo drops the last one. The original file is never written to."""

    def __init__(self, root: Path):
        self.root = Path(root)

    def _folder(self, sid: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{12}", sid or ""):
            raise ValueError("Unknown editor session.")
        folder = self.root / sid
        if not (folder / "history.json").is_file():
            raise ValueError("This editor session has ended. Open the PDF again.")
        return folder

    def _history(self, sid: str) -> dict:
        return json.loads((self._folder(sid) / "history.json").read_text(encoding="utf-8"))

    def _write(self, sid: str, history: dict) -> None:
        (self.root / sid / "history.json").write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")

    def current(self, sid: str) -> Path:
        history = self._history(sid)
        return self._folder(sid) / history["versions"][history["at"]]["file"]

    def open(self, path) -> dict:
        import pymupdf
        source = Path(path)
        if source.suffix.lower() != ".pdf" or not source.is_file():
            raise ValueError("Open a PDF file to edit it.")
        with pymupdf.open(source) as doc:
            if doc.needs_pass:
                raise ValueError("This PDF is password-protected. Unlock it first.")
        sid = uuid.uuid4().hex[:12]
        folder = self.root / sid
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, folder / "v0.pdf")
        self._write(sid, {"source": str(source), "at": 0, "versions": [{"file": "v0.pdf", "label": "Original", "time": time.time()}]})
        self._prune(keep=sid)
        return self.state(sid)

    def _prune(self, keep: str, limit: int = 12) -> None:
        folders = sorted((p for p in self.root.iterdir() if p.is_dir() and p.name != keep), key=lambda p: p.stat().st_mtime)
        for old in folders[:-limit] if len(folders) > limit else []:
            shutil.rmtree(old, ignore_errors=True)

    def state(self, sid: str) -> dict:
        import pymupdf
        history = self._history(sid)
        with pymupdf.open(self.current(sid)) as doc:
            pages = [{"n": p.number + 1, "width": round(p.rect.width, 2), "height": round(p.rect.height, 2),
                      "rotation": p.rotation, "scanned": scan_like(p)} for p in doc]
        return {"id": sid, "name": Path(history["source"]).name, "source": history["source"], "at": history["at"],
                "versions": [{"n": n, "label": v["label"], "time": v["time"]} for n, v in enumerate(history["versions"])],
                "pages": pages, "file": str(self.current(sid))}

    def page(self, sid: str, number: int, dpi: int = 110) -> dict:
        """A page picture for the pane and the text on it, as boxes in page points."""
        import pymupdf
        file = self.current(sid)
        with pymupdf.open(file) as doc:
            if not 1 <= number <= len(doc):
                raise ValueError("That page is not in this PDF.")
            page = doc[number - 1]
            folder = self._folder(sid) / "pages"
            folder.mkdir(exist_ok=True)
            image = folder / f"{file.stem}_p{number}_{dpi}.png"  # every version file has its own name
            if not image.is_file():
                page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), alpha=False).save(image)
            shown = page.rect if page.rotation in (0, 180) else pymupdf.Rect(0, 0, page.rect.height, page.rect.width)
            spans = []
            to_shown = page.rotation_matrix
            if not scan_like(page):
                for block in page.get_text("dict")["blocks"]:
                    for line in block.get("lines", []):
                        for span in line["spans"]:
                            if span["text"].strip():
                                r = pymupdf.Rect(span["bbox"]) * to_shown
                                spans.append({"text": span["text"], "rect": [round(v, 2) for v in r], "size": round(span["size"], 2),
                                              "bold": bool(span["flags"] & 16), "color": "#%06x" % span["color"], "kind": "text"})
            elif pdf_ocr.available():
                for line in pdf_ocr.ocr_page(page):
                    n = 0
                    for word in line["words"]:
                        r = pymupdf.Rect(word["rect"]) * to_shown
                        spans.append({"text": word["text"], "rect": [round(v, 2) for v in r], "kind": "ocr",
                                      "conf": round(word["conf"], 3)})
            return {"n": number, "image": str(image), "width": round(shown.width, 2), "height": round(shown.height, 2),
                    "rotation": page.rotation, "spans": spans}

    def apply(self, sid: str, op: dict) -> dict:
        """One edit as a new version. op["type"]: edit_text, delete_text, add_text, place_image, rotate, delete_pages,
        move_page, merge. Rects from the pane are in shown (rotated) page points."""
        import pymupdf
        import document_tools as dt
        history = self._history(sid)
        folder = self._folder(sid)
        source = self.current(sid)
        target = folder / f"v{len(history['versions'])}_{uuid.uuid4().hex[:4]}.pdf"
        shutil.copy2(source, target)
        kind = str(op.get("type", ""))
        number = int(op.get("page", 1) or 1)
        label = ""
        try:
            with pymupdf.open(target) as doc:
                page_count = len(doc)
                if not 1 <= number <= page_count and kind not in ("merge",):
                    raise ValueError("That page is not in this PDF.")
                stored = None
                if op.get("rect"):
                    stored = pymupdf.Rect(op["rect"]) * doc[number - 1].derotation_matrix
            if kind == "edit_text":
                old, new = str(op.get("old", "")), str(op.get("new", ""))
                if not old.strip():
                    raise ValueError("Pick the text to change.")
                if "\n" in new.strip():
                    raise ValueError("Write the new text on one line.")
                changed = 0
                if op.get("kind") != "ocr":
                    try:
                        changed = dt._replace_pdf(target, old, new, only=(number - 1, stored))
                    except ValueError as error:
                        if "splits the selected text" not in str(error):
                            raise
                if not changed:
                    changed = edit_scanned(target, old, new, "replace", only=(number - 1, stored))
                if not changed:
                    raise ValueError("That text could not be found at the place you clicked any more.")
                label = f"Changed “{old.strip()[:40]}” to “{new.strip()[:40]}”"
            elif kind == "delete_text":
                old, mode = str(op.get("old", "")), ("redact" if op.get("mode") == "redact" else "delete")
                with pymupdf.open(target) as doc:
                    page = doc[number - 1]
                    if op.get("kind") != "ocr" and not scan_like(page):
                        page.add_redact_annot(stored, fill=(0, 0, 0) if mode == "redact" else None, cross_out=False)
                        page.apply_redactions(images=0, graphics=0)
                        _save(doc, target)
                        changed = 1
                    else:
                        changed = 0
                if not changed:
                    changed = edit_scanned(target, old, None, mode, only=(number - 1, stored))
                if not changed:
                    raise ValueError("That text could not be found at the place you clicked any more.")
                label = ("Blacked out" if mode == "redact" else "Removed") + f" “{old.strip()[:40]}”"
            elif kind == "add_text":
                text = " ".join(str(op.get("text", "")).split())
                if not text:
                    raise ValueError("Type the text to add.")
                with pymupdf.open(target) as doc:
                    page = doc[number - 1]
                    point = pymupdf.Point(float(op.get("x", 72)), float(op.get("y", 72))) * page.derotation_matrix
                    draw_text(page, point.x, point.y, text, float(op.get("size", 11) or 11), bool(op.get("bold")))
                    _save(doc, target)
                label = f"Added “{text[:40]}”"
            elif kind == "place_image":
                _, label, _ = place_image(target, Path(str(op.get("image", ""))), number, str(op.get("where", "")),
                                          str(op.get("kind", "")), rect=list(stored) if stored is not None else None)
            elif kind in ("rotate", "delete_pages", "move_page"):
                with pymupdf.open(target) as doc:
                    pages = [int(p) for p in op.get("pages") or [number]]
                    if any(not 1 <= p <= len(doc) for p in pages):
                        raise ValueError("That page is not in this PDF.")
                    if kind == "rotate":
                        degrees = int(op.get("degrees", 90)) % 360
                        for p in pages:
                            doc[p - 1].set_rotation((doc[p - 1].rotation + degrees) % 360)
                        label = f"Rotated page{'s' if len(pages) > 1 else ''} {', '.join(map(str, pages))}"
                    elif kind == "delete_pages":
                        if len(set(pages)) >= len(doc):
                            raise ValueError("A PDF needs at least one page. Keep one or more pages.")
                        doc.delete_pages(sorted({p - 1 for p in pages}))
                        label = f"Deleted page{'s' if len(pages) > 1 else ''} {', '.join(map(str, sorted(set(pages))))}"
                    else:
                        to = int(op.get("to", 1))
                        if not 1 <= to <= len(doc):
                            raise ValueError("That page is not in this PDF.")
                        order = list(range(len(doc)))
                        order.insert(to - 1, order.pop(pages[0] - 1))
                        doc.select(order)
                        label = f"Moved page {pages[0]} to position {to}"
                    _save(doc, target)
            elif kind == "merge":
                paths = [Path(str(p)) for p in op.get("paths") or []]
                if not paths or any(p.suffix.lower() != ".pdf" or not p.is_file() for p in paths):
                    raise ValueError("Choose PDF files to add.")
                with pymupdf.open(target) as doc:
                    for p in paths:
                        with pymupdf.open(p) as part:
                            doc.insert_pdf(part)
                    _save(doc, target)
                label = "Added " + ", ".join(p.name for p in paths)
            else:
                raise ValueError("Unknown edit.")
            with pymupdf.open(target) as check:
                if len(check) < 1:
                    raise ValueError("The edit left no pages. The previous version is unchanged.")
        except Exception:
            target.unlink(missing_ok=True)
            raise
        history["versions"] = history["versions"][:history["at"] + 1] + [{"file": target.name, "label": label, "time": time.time()}]
        history["at"] = len(history["versions"]) - 1
        self._write(sid, history)
        return self.state(sid)

    def undo(self, sid: str) -> dict:
        history = self._history(sid)
        if history["at"] == 0:
            raise ValueError("Nothing to undo: this is the original.")
        history["at"] -= 1
        self._write(sid, history)
        return self.state(sid)

    def redo(self, sid: str) -> dict:
        history = self._history(sid)
        if history["at"] >= len(history["versions"]) - 1:
            raise ValueError("Nothing to redo.")
        history["at"] += 1
        self._write(sid, history)
        return self.state(sid)

    def restore(self, sid: str, version: int) -> dict:
        history = self._history(sid)
        if not 0 <= int(version) < len(history["versions"]):
            raise ValueError("That version is not in the history.")
        history["at"] = int(version)
        self._write(sid, history)
        return self.state(sid)

    def save(self, sid: str, output_dir, pages: list[int] | None = None) -> str:
        """Copy the current version (or only some pages: extract) to a new file next to the app's other edits."""
        import pymupdf
        history = self._history(sid)
        source = Path(history["source"])
        folder = Path(output_dir)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        label = "pages" if pages else "edited"
        out = folder / f"{source.stem}_{label}_{stamp}_{uuid.uuid4().hex[:6]}.pdf"
        if pages:
            with pymupdf.open(self.current(sid)) as doc:
                if any(not 1 <= p <= len(doc) for p in pages):
                    raise ValueError("That page is not in this PDF.")
                part = pymupdf.open()
                for p in pages:
                    part.insert_pdf(doc, from_page=p - 1, to_page=p - 1)
                part.save(out, garbage=3, deflate=True)
                part.close()
        else:
            shutil.copy2(self.current(sid), out)
        return str(out)
