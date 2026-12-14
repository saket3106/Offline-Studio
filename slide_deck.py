"""Slide engine: Markdown from a small local model -> validated slide AST -> styled .pptx.

Owner 2026-12-14 (super-app brief, suite 2): structured layouts, modern themes, text that never runs off a
slide. A 7B-14B model writes plain Markdown reliably but not layout code, so the model only writes Markdown
(slide titles, bullets, tables) and everything about layout is decided here, deterministically:

    markdown_to_deck(markdown, request) -> deck dict (the slide AST)
    validate_deck(deck) -> list of problems (empty when the deck can be drawn)
    render_deck(deck, target) -> number of slides written

Layouts: title, summary, bullets, two_column, kpi, chart, timeline. Themes: midnight (default), paper, slate,
forest, sunset. Text is sized from its measured length; what cannot fit at the smallest size continues on
a new slide, so nothing is drawn outside its box.
"""
from __future__ import annotations

import math
import re

LAYOUTS = ("title", "summary", "bullets", "two_column", "kpi", "chart", "timeline", "table", "code")
TABLE_MAX_COLUMNS = 6

# (r, g, b) per role. Dark themes follow the app's own black-and-navy look; paper/sunset are light for print.
THEMES = {
    "midnight": {"bg": (10, 17, 29), "surface": (22, 32, 50), "title": (245, 248, 252), "text": (222, 232, 246),
                 "muted": (148, 163, 189), "accent": (96, 165, 250), "accent2": (52, 211, 153), "accent3": (251, 191, 36)},
    "paper": {"bg": (255, 255, 255), "surface": (243, 245, 248), "title": (17, 24, 39), "text": (55, 65, 81),
              "muted": (107, 114, 128), "accent": (37, 99, 235), "accent2": (16, 185, 129), "accent3": (217, 119, 6)},
    "slate": {"bg": (30, 41, 59), "surface": (51, 65, 85), "title": (248, 250, 252), "text": (226, 232, 240),
              "muted": (148, 163, 184), "accent": (56, 189, 248), "accent2": (167, 139, 250), "accent3": (251, 146, 60)},
    "forest": {"bg": (12, 28, 22), "surface": (22, 48, 38), "title": (236, 253, 245), "text": (209, 250, 229),
               "muted": (134, 179, 158), "accent": (74, 222, 128), "accent2": (250, 204, 21), "accent3": (56, 189, 248)},
    "sunset": {"bg": (255, 251, 245), "surface": (255, 237, 213), "title": (67, 20, 7), "text": (87, 46, 22),
               "muted": (146, 100, 70), "accent": (234, 88, 12), "accent2": (190, 18, 60), "accent3": (13, 148, 136)},
}
_THEME_WORDS = (
    ("paper", r"\b(light|white|bright|clean|minimal(?:ist)?|print(?:able)?|paper)\b"),
    ("slate", r"\b(corporate|business|professional|executive|board|investor|formal)\b"),
    ("forest", r"\b(green|nature|eco|environment\w*|sustainab\w*|climate|forest)\b"),
    ("sunset", r"\b(warm|orange|sunset|creative|marketing|vibrant|colou?rful)\b"),
    ("midnight", r"\b(dark|night|midnight|black)\b"),
)

WIDTH_IN, HEIGHT_IN = 13.333, 7.5
MAX_SLIDES = 40
CODE_LINES = 18  # lines of code on one slide at a readable size
MIN_PT = 14
_NUMBER = re.compile(r"^[-+]?[$€£₹¥]?\s*[-+]?\d[\d,]*(?:\.\d+)?\s*(?:%|[kKmMbB]n?|x|×)?$")
_KPI = re.compile(r"^(?P<label>[^:–—]{2,48}?)\s*(?::|–|—|-)\s+(?P<value>[-+]?[$€£₹¥]?\s*[-+]?\d[\d,]*(?:\.\d+)?\s*(?:%|[kKmMbB]n?|x|×|pts?)?)"
                  r"(?:\s*(?P<note>.{0,60}))?$")
_WHEN = re.compile(r"^(?P<when>(?:\d{4}(?:\s*[-–]\s*\d{2,4})?|Q[1-4](?:\s+\d{4})?|H[12](?:\s+\d{4})?|(?:Phase|Step|Stage|Week|Day|Month|Year|Sprint|Milestone)\s+\d+"
                   r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?(?:\s+\d{4})?|Today|Now|Next|Later))\s*(?::|–|—|-)\s+(?P<text>.+)$", re.I)
_SUMMARY = re.compile(r"\b(executive\s+summary|summary|key\s+takeaways?|takeaways?|tl;?dr|at\s+a\s+glance|conclusions?|recap|bottom\s+line)\b", re.I)
_COMPARE = re.compile(r"\b(vs\.?|versus)\b", re.I)


def choose_theme(request: str = "") -> str:
    text = str(request or "")
    for name, pattern in _THEME_WORDS:
        if re.search(pattern, text, re.I):
            return name
    return "midnight"


def clean_inline(text: str) -> str:
    """Markdown emphasis, code and links become plain slide text."""
    value = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", str(text or ""))
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"(\*\*|__)(.+?)\1", r"\2", value)
    value = re.sub(r"(?<![\w*])([*_])(?!\s)(.+?)(?<!\s)\1(?![\w*])", r"\2", value)
    value = value.replace("`", "")
    return " ".join(value.split())


def _table_row(line: str) -> list[str] | None:
    line = line.strip()
    if not (line.startswith("|") and line.endswith("|") and line.count("|") >= 3):
        return None
    return [clean_inline(cell) for cell in line.strip("|").split("|")]


def _is_divider(cells: list[str]) -> bool:
    return all(re.fullmatch(r":?-{2,}:?", cell.replace(" ", "")) for cell in cells if cell) and any(cells)


def number_value(text: str):
    """'$1,250', '12.5%', '3.4M' -> float; anything else -> None. The model's numbers are read, never recomputed."""
    raw = str(text or "").strip().replace(" ", "")
    if not raw or not _NUMBER.match(raw):
        return None
    scale = 1.0
    match = re.search(r"([kKmMbB])n?$", raw)
    if match:
        scale = {"k": 1e3, "m": 1e6, "b": 1e9}[match.group(1).lower()]
    digits = re.sub(r"[^\d.\-+]", "", raw.replace(",", ""))
    try:
        return float(digits) * scale
    except ValueError:
        return None


_WORD_UNIT = re.compile(r"^(?:rs\.?|inr|usd)?\s*[$€£₹¥]?\s*([-+]?\d[\d,]*(?:\.\d+)?)\s*"
                        r"(lakhs?|lacs?|crores?|cr|thousand|million|mn|billion|bn|trillion)\.?(?:\s*(?:rs|inr|usd|rupees|dollars))?$", re.I)
_UNIT_NAME = {"lakh": "lakh", "lac": "lakh", "crore": "crore", "cr": "crore", "thousand": "thousand", "million": "million", "mn": "million",
              "billion": "billion", "bn": "billion", "trillion": "trillion"}


def _unit_number(text: str):
    """'12 lakh', '₹3.5 crore', '$1.2 million' -> (12.0, 'lakh'); the value stays as written and the unit goes in the label."""
    match = _WORD_UNIT.match(str(text or "").strip())
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "")), _UNIT_NAME[re.sub(r"s$", "", match.group(2).lower())]
    except (ValueError, KeyError):
        return None


# ---------------------------------------------------------------- Markdown -> raw slides
def _raw_slides(markdown: str) -> tuple[str, list[dict]]:
    lines = str(markdown or "").replace("\r\n", "\n").split("\n")
    headings = [(len(m.group(1)), m.group(2).strip()) for m in (re.match(r"^\s*(#{1,3})\s+(.+?)\s*#*\s*$", l) for l in lines) if m]
    h1 = sum(1 for level, _ in headings if level == 1)
    h2 = sum(1 for level, _ in headings if level == 2)
    explicit = any(re.match(r"^slide\s+\d+\b", text, re.I) for level, text in headings if level == 2)
    # A slide starts at '#'. One '#' over several '##' is a deck title over its slides; '## Slide N' is always a slide.
    # One '#' over a single '##' is a title slide and one slide, not one slide with a sub-heading.
    slide_level = 2 if (h1 <= 1 and h2 >= 2) or (h1 == 1 and h2 == 1 and headings[0][0] == 1) or explicit else 1
    deck_title, slides, current, in_code = "", [], None, False
    for raw in lines:
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:  # code keeps its lines and indentation; it is drawn as code, never as bullets
            if current is None:
                current = {"title": "", "items": []}
                slides.append(current)
            current["items"].append(("code", raw.rstrip()))
            continue
        heading = re.match(r"^(#{1,3})\s+(.+?)\s*#*$", line)
        level = len(heading.group(1)) if heading else 0
        if heading and (level == slide_level or (level == 1 and slide_level == 2)):
            text = clean_inline(heading.group(2))
            if level == 1 and slide_level == 2:
                deck_title = deck_title or text
                current = {"title": text, "deck": True, "items": []}
                slides.append(current)
                continue
            text = re.sub(r"^slide\s+\d+\s*[:.\-–—]\s*", "", text, flags=re.I) or text
            current = {"title": text, "items": []}
            slides.append(current)
            continue
        if current is None:
            if not line:
                continue
            current = {"title": "", "items": []}
            slides.append(current)
        if not line:
            continue
        if re.fullmatch(r"[-_*]{3,}", line):
            continue
        if heading:
            current["items"].append(("sub", clean_inline(heading.group(2))))
            continue
        row = _table_row(line)
        if row is not None:
            current["items"].append(("row", row))
            continue
        notes = re.match(r"^(?:>\s*)?(?:speaker\s+)?notes?\s*:\s*(.+)$", line, re.I)
        if notes:
            current["items"].append(("note", clean_inline(notes.group(1))))
            continue
        bullet = re.match(r"^(?:[-*•+]|\d+[.)])\s+(.+)$", line)
        if bullet and re.match(r"#{1,6}\s+\S", bullet.group(1)):
            # "*   ### Conditional Logic": a sub-heading the model wrote as a bullet (installed eval 2026-12-14 showed "### ").
            current["items"].append(("sub", clean_inline(re.sub(r"^#{1,6}\s+|\s+#+$", "", bullet.group(1)))))
            continue
        if bullet:
            depth = (len(raw) - len(raw.lstrip(" \t"))) // 2
            current["items"].append(("bullet" if depth == 0 else "sub_bullet", clean_inline(bullet.group(1))))
            continue
        bold_heading = re.fullmatch(r"\*\*(.+?)\*\*:?", line)
        if bold_heading or (line.endswith(":") and len(line) <= 48):
            current["items"].append(("sub", clean_inline((bold_heading.group(1) if bold_heading else line).rstrip(":"))))
            continue
        current["items"].append(("body", clean_inline(line.lstrip("> "))))
    # The deck title slide of a '#'-over-'##' deck: kept as its own title slide when it has its own text or when
    # the slides are not explicitly numbered; numbered decks carry it as a kicker on slide 1 (older layout kept).
    if slides and slides[0].get("deck"):
        first = slides[0]
        if explicit and not first["items"] and len(slides) > 1:
            slides[1]["kicker"] = first["title"]
            slides.pop(0)
        else:
            first["layout_hint"] = "title"
            if not first["items"] and len(slides) > 1 and not slides[1]["items"] and not explicit:
                first["items"].append(("body", slides.pop(1)["title"]))  # '# Title' then '## subtitle' alone
    slides = [s for s in slides if s["title"] or s["items"]]
    return deck_title, _merge_empty_sections(_cover_slide(slides))


_COVER_TITLE = re.compile(r"^(?:title|cover|opening|intro(?:duction)?)(?:\s+slide)?$", re.I)
_COVER_NAME = re.compile(r"^(?:(?:startup|company|product|project|brand|deck|presentation)\s+)?(?:name|title)$|^(?:startup|company|product|project|brand)$", re.I)
_COVER_LINE = re.compile(r"^(?:tag\s?line|subtitle|slogan|theme|mission|one[-\s]liner)$", re.I)


def _cover_slide(slides: list[dict]) -> list[dict]:
    """'## Slide 1: Title Slide' with 'Startup Name: X' / 'Tagline: Y' lines becomes a real title slide called X."""
    if not slides or not _COVER_TITLE.match(slides[0]["title"] or ""):
        return slides
    first, name, line, rest = slides[0], "", "", []
    for kind, value in first["items"]:
        pair = re.match(r"^([^:]{2,30}):\s*(.+)$", value) if kind in ("bullet", "body") else None
        if pair and re.search(r"\[[^\]]*\]", pair.group(2)):
            continue  # "[Your Name]" placeholders are left out
        if pair and _COVER_NAME.match(pair.group(1).strip()) and not name:
            name = pair.group(2).strip()
        elif pair and _COVER_LINE.match(pair.group(1).strip()) and not line:
            line = pair.group(2).strip()
        elif kind in ("bullet", "body", "sub") and not re.match(r"^(?:presenter|presented\s+by|date|author)\b", value, re.I):
            rest.append(value)
    if not name and not line and not re.search(r"\bslide\b", first["title"], re.I):
        return slides  # a deck simply called "Introduction" keeps its own text
    first.update(title=name or (rest.pop(0) if rest else first["title"]), items=[("body", line or " ".join(rest[:1]))] if (line or rest) else [],
                 layout_hint="title")
    return slides


def _merge_empty_sections(slides: list[dict]) -> list[dict]:
    """A heading with nothing under it, followed by headings that do have text (the model wrote '# Speed', '# Python',
    '# JavaScript' where '### Python' was asked for): two such sections become one two-column slide under the empty
    heading; one becomes that slide's text; more keep the empty heading as a section title slide."""
    out, i = [], 0
    while i < len(slides):
        slide = slides[i]
        if i == 0 or slide["items"] or slide.get("layout_hint"):
            out.append(slide)
            i += 1
            continue
        j = i + 1
        while j < len(slides) and slides[j]["items"] and not slides[j].get("layout_hint"):
            j += 1
        group = slides[i + 1:j]
        simple = all(len([k for k, _ in g["items"] if k in ("bullet", "sub_bullet", "body")]) <= 6 and
                     not any(k in ("row", "sub") for k, _ in g["items"]) for g in group)
        if len(group) == 2 and simple:
            items = []
            for g in group:
                items += [("sub", g["title"])] + [(k, v) for k, v in g["items"]]
            out.append({"title": slide["title"], "items": items})
            i = j
        elif len(group) == 1 and simple:
            out.append({"title": slide["title"], "items": group[0]["items"]})
            i = j
        else:
            out.append(dict(slide, layout_hint="title"))
            i += 1
    return out


def _table(rows: list[list[str]]) -> dict | None:
    rows = [r for r in rows if not _is_divider(r)]
    if len(rows) < 3:
        return None
    header, body = rows[0], rows[1:]
    width = len(header)
    body = [(r + [""] * width)[:width] for r in body]
    need = max(2, math.ceil(len(body) * 0.8))
    numeric, units = [], {}
    for c in range(1, width):
        if sum(number_value(r[c]) is not None for r in body) >= need:
            numeric.append(c)
            continue
        # "12 lakh", "15 lakh" (battery 2026-12-14: a revenue table in lakh made no chart): one shared word unit.
        found = [_unit_number(r[c]) for r in body]
        if sum(f is not None for f in found) >= need and len({f[1] for f in found if f}) == 1:
            numeric.append(c)
            units[c] = next(f[1] for f in found if f)
    if not numeric:
        return {"header": header, "rows": body, "chart": None}

    def value(c, cell):
        if c in units:
            found = _unit_number(cell)
            return found[0] if found else 0.0
        return number_value(cell) or 0.0

    def name(i, c):
        label = header[c] or f"Series {i + 1}"
        return f"{label} ({units[c]})" if c in units and units[c] not in label.lower() else label

    series = [{"name": name(i, c), "values": [value(c, r[c]) for r in body]} for i, c in enumerate(numeric[:4])]
    categories = [r[0] or f"Item {i + 1}" for i, r in enumerate(body)][:12]
    for s in series:
        s["values"] = s["values"][:12]
    time_like = sum(bool(re.match(r"^(?:\d{4}|Q[1-4]|H[12]|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)|week|month|day)", c, re.I)) for c in categories)
    kind = "line" if time_like >= max(3, len(categories) * 0.6) else "column"
    if len(series) == 1 and 2 <= len(categories) <= 6 and all(v >= 0 for v in series[0]["values"]) and \
            re.search(r"%|share|split|mix|breakdown", " ".join(header), re.I):
        kind = "pie"
    return {"header": header, "rows": body, "chart": {"kind": kind, "categories": categories, "series": series}}


def _slide_from_raw(raw: dict, index: int) -> dict:
    title, items = raw["title"] or ("Overview" if index else "Presentation"), raw["items"]
    notes = " ".join(v for k, v in items if k == "note")
    rows = [v for k, v in items if k == "row"]
    texts = [(k, v) for k, v in items if k in ("bullet", "sub_bullet", "body")]
    code = [v for k, v in items if k == "code"]
    subs = [i for i, (k, _) in enumerate(items) if k == "sub"]
    slide = {"title": title, "notes": notes}
    if raw.get("kicker"):
        slide["kicker"] = raw["kicker"]
    table = _table(rows) if rows else None
    if code and any(str(l).strip() for l in code):  # a slide with code: its text above, the code in a panel below (an empty fence is ignored)
        lines = list(code)
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        slide.update(layout="code", bullets=[v for k, v in items if k in ("bullet", "sub_bullet", "body", "sub")][:4], code=lines)
        return slide
    if raw.get("layout_hint") == "title" or (index == 0 and not rows and len(texts) <= 1 and len(subs) <= 1):
        # The first slide's '## subtitle' line is its subtitle, not a sub-heading.
        slide.update(layout="title", subtitle=" ".join(v for k, v in items if k in ("bullet", "sub_bullet", "body", "sub"))[:240])
        return slide
    if table and table["chart"]:
        slide.update(layout="chart", chart=table["chart"], insights=[v for _, v in texts][:5])
        return slide
    if len(subs) >= 2:
        columns = []
        for n, start in enumerate(subs[:2]):
            end = subs[n + 1] if n + 1 < len(subs) else len(items)
            columns.append({"heading": items[start][1], "bullets": [v for k, v in items[start + 1:end] if k in ("bullet", "sub_bullet", "body")]})
        if all(c["bullets"] for c in columns):
            slide.update(layout="two_column", left=columns[0], right=columns[1])
            return slide
    if table and 2 <= len(table["header"]) <= TABLE_MAX_COLUMNS:
        # A table of words (a comparison, a plan): a real table, its rows continued on the next slide when long.
        slide.update(layout="table", header=table["header"], rows=table["rows"], insights=[v for _, v in texts][:2])
        return slide
    bullets = [v for _, v in texts]
    if table:  # a table too wide for a slide: each row reads as one line
        bullets += [" — ".join(c for c in r if c) for r in table["rows"]]
    kpis = [m for m in (_KPI.match(b) for b in bullets) if m and len(m.group("value")) <= 18]
    if 2 <= len(kpis) <= 8 and len(kpis) >= math.ceil(len(bullets) * 0.6):
        slide.update(layout="kpi", kpis=[{"label": m.group("label").strip(), "value": m.group("value").strip(),
                                         "note": (m.group("note") or "").strip(" ()–—-,;")} for m in kpis],
                     insights=[b for b in bullets if not _KPI.match(b)][:2])
        return slide
    events = [m for m in (_WHEN.match(b) for b in bullets) if m]
    if len(events) >= 3 and len(events) >= math.ceil(len(bullets) * 0.6):
        slide.update(layout="timeline", events=[{"when": m.group("when").strip(), "text": m.group("text").strip()} for m in events])
        return slide
    names = re.split(r"\s+(?:vs\.?|versus)\s+", re.sub(r"^.*?:\s*", "", title), maxsplit=1, flags=re.I)
    if _COMPARE.search(title) and len(names) == 2 and all(n.strip() for n in names) and len(bullets) >= 4 and len(bullets) % 2 == 0 and not subs:
        # "A vs B" with an even list: the model wrote A's points, then B's (the authoring prompt asks for that order).
        half = len(bullets) // 2
        left, right = names
        slide.update(layout="two_column", left={"heading": left.strip(), "bullets": bullets[:half]},
                     right={"heading": right.strip(), "bullets": bullets[half:]})
        return slide
    if _SUMMARY.search(title) and 1 <= len(bullets) <= 6:
        slide.update(layout="summary", bullets=bullets)
        return slide
    if not bullets:  # a heading with nothing under it reads as a section title, never as an empty list
        slide.update(layout="title", subtitle=" ".join(v for k, v in items if k == "sub")[:240])
        return slide
    slide.update(layout="bullets", bullets=bullets,
                 levels=[1 if k == "sub_bullet" else 0 for k, _ in texts] + [0] * (len(bullets) - len(texts)))
    return slide


def markdown_to_deck(markdown: str, request: str = "") -> dict:
    from spreadsheet_engine import pipe_tables  # "Name | Value" tables without the outer pipes are tables too
    deck_title, raw = _raw_slides(pipe_tables(markdown))
    slides = [_slide_from_raw(r, i) for i, r in enumerate(raw)]
    title = deck_title or (slides[0]["title"] if slides else "Presentation")
    return {"title": title, "theme": choose_theme(request), "slides": slides}


# ---------------------------------------------------------------- fitting and validation
def text_height_in(texts, width_in: float, size_pt: float, spacing: float = 1.22, gap_pt: float = 6) -> float:
    """Measured height of wrapped paragraphs. Calibri averages 0.42 em a glyph on real slides (measured on
    PowerPoint exports); 0.48 leaves room for wide words and other fonts. Wide glyphs count wider still."""
    per_line = max(1, int(width_in * 72 / (size_pt * 0.48)))
    lines = 0
    for text in texts:
        value = str(text or "")
        wide = sum(1 for ch in value if ord(ch) > 0x2E80 or ch in "MWmw@%")
        lines += max(1, math.ceil((len(value) + wide * 0.6) / per_line))
    return (lines * size_pt * spacing + max(0, len(texts) - 1) * gap_pt) / 72


def fit_size(texts, width_in: float, height_in: float, largest: float, smallest: float = MIN_PT) -> float | None:
    size = largest
    while size >= smallest:
        if text_height_in(texts, width_in, size, gap_pt=size * 0.45) <= height_in:
            return size
        size -= 1
    return None


BULLET_BOX = (11.6, 4.9)  # width, height in inches for the bullet layouts


def _paginate(slide: dict) -> list[dict]:
    """Long slides continue on another slide instead of shrinking below the smallest readable size."""
    if slide["layout"] == "code":
        # Every line of code is kept (a 31-line example lost 13 lines when the panel stopped at 18, eval 2026-12-14):
        # at most 18 lines a slide, split evenly, the next part on "<title> (cont.)" without the text above the code.
        code = list(slide.get("code") or [])
        if len(code) <= CODE_LINES:
            return [slide]
        count = math.ceil(len(code) / CODE_LINES)
        per = math.ceil(len(code) / count)
        parts = [code[i:i + per] for i in range(0, len(code), per)]
        return [dict(slide, code=part, **({"title": f"{slide['title']} (cont.)", "bullets": []} if n else {}))
                for n, part in enumerate(parts)]
    key = {"bullets": "bullets", "summary": "bullets", "timeline": "events", "kpi": "kpis", "table": "rows"}.get(slide["layout"])
    if not key:
        return [slide]
    items = slide.get(key) or []
    limit = {"bullets": 7, "summary": 5, "timeline": 6, "kpi": 6, "table": 7}[slide["layout"]]
    pages, chunk = [], []
    for item in items:
        trial = chunk + [item]
        texts = [i if isinstance(i, str) else " ".join(map(str, i.values() if isinstance(i, dict) else i)) for i in trial]
        if chunk and (len(trial) > limit or (key == "bullets" and fit_size(texts, *BULLET_BOX, largest=24) is None)):
            pages.append(chunk)
            chunk = [item]
        else:
            chunk = trial
    pages.append(chunk)
    if len(pages) > 1:  # spread evenly (8 bullets -> 4 + 4, not 7 + 1) when every even part still fits
        per = math.ceil(len(items) / len(pages))
        even = [items[i:i + per] for i in range(0, len(items), per)]
        if len(even) == len(pages) and all(key != "bullets" or fit_size(part, *BULLET_BOX, largest=24) for part in even):
            pages = even
    result = []
    for n, part in enumerate(pages):
        copy = dict(slide, **{key: part})
        if "levels" in slide:
            start = sum(len(p) for p in pages[:n])
            copy["levels"] = slide["levels"][start:start + len(part)]
        if n:
            copy["title"] = f"{slide['title']} (cont.)"
            copy.pop("kicker", None)
        result.append(copy)
    return result


def validate_deck(deck) -> list[str]:
    problems = []
    if not isinstance(deck, dict):
        return ["The deck must be an object."]
    if deck.get("theme") not in THEMES:
        problems.append(f"Unknown theme {deck.get('theme')!r}.")
    slides = deck.get("slides")
    if not isinstance(slides, list) or not slides:
        return problems + ["The deck has no slides."]
    if len(slides) > MAX_SLIDES:
        problems.append(f"The deck has {len(slides)} slides; at most {MAX_SLIDES}.")
    for n, s in enumerate(slides, 1):
        if not isinstance(s, dict) or s.get("layout") not in LAYOUTS:
            problems.append(f"Slide {n}: unknown layout.")
            continue
        if not str(s.get("title") or "").strip():
            problems.append(f"Slide {n}: no title.")
        layout = s["layout"]
        if layout in ("bullets", "summary") and not s.get("bullets"):
            problems.append(f"Slide {n}: no bullets.")
        if layout == "two_column" and not all(isinstance(s.get(k), dict) and s[k].get("bullets") for k in ("left", "right")):
            problems.append(f"Slide {n}: a comparison needs two filled columns.")
        if layout == "kpi" and not (1 <= len(s.get("kpis") or []) <= 8):
            problems.append(f"Slide {n}: KPI cards need 1 to 8 values.")
        # A long timeline continues on further slides (_paginate), so only too few events is a problem: 17 ISRO milestones
        # made the whole deck fall back to the plain layout (battery 2026-12-14).
        if layout == "timeline" and len(s.get("events") or []) < 2:
            problems.append(f"Slide {n}: a timeline needs at least 2 events.")
        if layout == "code" and not [l for l in s.get("code") or [] if str(l).strip()]:
            problems.append(f"Slide {n}: a code slide needs code.")
        if layout == "table":
            header, rows = s.get("header") or [], s.get("rows") or []
            if not (2 <= len(header) <= TABLE_MAX_COLUMNS) or not rows or any(len(r) != len(header) for r in rows):
                problems.append(f"Slide {n}: a table needs a header of 2 to {TABLE_MAX_COLUMNS} columns and rows of the same width.")
        if layout == "chart":
            chart = s.get("chart") or {}
            cats, series = chart.get("categories") or [], chart.get("series") or []
            if chart.get("kind") not in ("column", "line", "pie") or not cats or not series:
                problems.append(f"Slide {n}: the chart needs a kind, categories and series.")
            elif any(len(x.get("values") or []) != len(cats) or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in x["values"]) for x in series):
                problems.append(f"Slide {n}: every chart series needs one number per category.")
    return problems


# ---------------------------------------------------------------- drawing
def render_deck(deck: dict, target) -> int:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
    from pptx.util import Emu, Inches, Pt

    problems = validate_deck(deck)
    if problems:
        raise ValueError("The slide plan is not valid: " + " ".join(problems[:4]))
    theme = THEMES[deck["theme"]]
    rgb = lambda role: RGBColor(*theme[role])  # noqa: E731
    pres = Presentation()
    pres.slide_width, pres.slide_height = Inches(WIDTH_IN), Inches(HEIGHT_IN)
    pres.core_properties.title = (str(deck.get("title") or "").strip() or "Presentation")[:250]  # the file format allows 255
    blank = pres.slide_layouts[6]
    slides = [page for s in deck["slides"] for page in _paginate(s)][:MAX_SLIDES]

    def box(slide, x, y, w, h, texts, size, color="text", bold=False, align=None, anchor=None, levels=None, bullet=False, gap=None):
        frame = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        frame.word_wrap = True
        for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(frame, side, Emu(0))
        if anchor:
            frame.vertical_anchor = anchor
        # Sizes are measured here; PowerPoint's own shrink-to-fit would shrink them again (found on export).
        frame.auto_size = MSO_AUTO_SIZE.NONE
        for n, text in enumerate(texts):
            para = frame.paragraphs[0] if n == 0 else frame.add_paragraph()
            level = (levels or [0] * len(texts))[n] if levels else 0
            para.text = (("•  " if level == 0 else "–  ") if bullet else "") + str(text)
            para.font.size = Pt(size - (2 if level else 0))
            para.font.bold = bold
            para.font.color.rgb = rgb(color if not level else "muted")
            para.space_after = Pt(gap if gap is not None else size * 0.45)
            if level:
                para.level = 1
            if align:
                para.alignment = align
        return frame

    def panel(slide, x, y, w, h, role="surface", radius=True):
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                       Inches(x), Inches(y), Inches(w), Inches(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = rgb(role)
        shape.line.fill.background()
        shape.shadow.inherit = False
        if radius:
            shape.adjustments[0] = 0.08
        return shape

    def heading(slide, s, number):
        top = 0.55
        if s.get("kicker"):
            box(slide, 0.8, 0.32, 11.7, 0.35, [s["kicker"]], 14, "accent", bold=True)
            top = 0.7
        size = fit_size([s["title"]], 11.7, 0.95, 32, 20) or 20
        box(slide, 0.8, top, 11.7, 0.95, [s["title"]], size, "title", bold=True, anchor=MSO_ANCHOR.BOTTOM)
        accent = panel(slide, 0.8, top + 1.05, 0.9, 0.06, "accent", radius=False)
        accent.name = "Accent rule"
        if number:
            box(slide, 11.9, 7.0, 0.9, 0.3, [str(number)], 11, "muted", align=PP_ALIGN.RIGHT)
        return top + 1.35

    for number, s in enumerate(slides, 1):
        slide = pres.slides.add_slide(blank)
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = rgb("bg")
        layout = s["layout"]
        if s.get("notes"):
            slide.notes_slide.notes_text_frame.text = s["notes"]
        if layout == "title":
            panel(slide, 0, 0, 0.35, HEIGHT_IN, "accent", radius=False)
            if s.get("kicker"):
                box(slide, 1.1, 1.3, 11.2, 0.45, [s["kicker"]], 16, "accent", bold=True)
            size = fit_size([s["title"]], 11.2, 2.2, 48, 28) or 28
            box(slide, 1.1, 1.9, 11.2, 2.2, [s["title"]], size, "title", bold=True, anchor=MSO_ANCHOR.BOTTOM)
            panel(slide, 1.1, 4.3, 1.4, 0.08, "accent", radius=False)
            if s.get("subtitle"):
                sub = fit_size([s["subtitle"]], 10.5, 1.6, 22, MIN_PT) or MIN_PT
                box(slide, 1.1, 4.6, 10.5, 1.6, [s["subtitle"]], sub, "muted")
            continue
        top = heading(slide, s, number)
        room = HEIGHT_IN - top - 0.65
        if layout in ("bullets", "summary"):
            bullets = s["bullets"]
            if layout == "summary":
                numbered = [f"{n}.  {b}" for n, b in enumerate(bullets, 1)]
                size = fit_size(numbered, 10.6, room - 0.6, 26) or MIN_PT
                height = min(room, max(2.2, text_height_in(numbered, 10.6, size, gap_pt=size * 0.45) + 0.8))
                panel(slide, 0.8, top, 11.7, height, "surface")
                panel(slide, 0.8, top, 0.12, height, "accent", radius=False)
                box(slide, 1.3, top + 0.3, 10.6, height - 0.6, numbered, size, anchor=MSO_ANCHOR.MIDDLE)
            else:
                size = fit_size(bullets, BULLET_BOX[0], min(room, BULLET_BOX[1]), 24) or MIN_PT
                box(slide, 0.95, top, BULLET_BOX[0], room, bullets, size, levels=s.get("levels"), bullet=True)
        elif layout == "two_column":
            sizes = [fit_size(s[k]["bullets"], 5.05, room - 1.1, 22) or MIN_PT for k in ("left", "right")]
            size = min(sizes)  # both columns at one size, so neither looks more important
            height = min(room, max(2.6, 1.15 + max(text_height_in(s[k]["bullets"], 5.05, size, gap_pt=size * 0.45) for k in ("left", "right"))))
            for side, x in (("left", 0.8), ("right", 6.85)):
                col = s[side]
                panel(slide, x, top, 5.65, height, "surface")
                inner = top + 0.25
                if col.get("heading"):
                    box(slide, x + 0.3, inner, 5.05, 0.5, [col["heading"]], 20, "accent" if side == "left" else "accent2", bold=True)
                    inner += 0.65
                box(slide, x + 0.3, inner, 5.05, top + height - inner - 0.2, col["bullets"], size, bullet=True)
        elif layout == "kpi":
            kpis = s["kpis"]
            per_row = 3 if len(kpis) in (3, 5, 6) else min(4, len(kpis))
            rows = math.ceil(len(kpis) / per_row)
            insight_room = 0.9 if s.get("insights") else 0
            card_h = min(2.4, (room - insight_room - 0.3 * (rows - 1)) / rows)
            card_w = (11.7 - 0.3 * (per_row - 1)) / per_row
            block = rows * card_h + 0.3 * (rows - 1)
            first = top + max(0.0, (room - insight_room - block) / 2)  # the cards sit in the middle of their room
            for n, k in enumerate(kpis):
                x = 0.8 + (n % per_row) * (card_w + 0.3)
                y = first + (n // per_row) * (card_h + 0.3)
                panel(slide, x, y, card_w, card_h, "surface")
                value_size = fit_size([k["value"]], card_w - 0.5, card_h * 0.45, 44, 22) or 22
                box(slide, x + 0.25, y + 0.2, card_w - 0.5, card_h * 0.45, [k["value"]], value_size, ("accent", "accent2", "accent3")[n % 3], bold=True, anchor=MSO_ANCHOR.BOTTOM)
                label = [k["label"]] + ([k["note"]] if k.get("note") else [])
                label_size = fit_size(label, card_w - 0.5, card_h * 0.42, 18, 11) or 11
                box(slide, x + 0.25, y + 0.25 + card_h * 0.45, card_w - 0.5, card_h * 0.42, label, label_size, "muted")
            if insight_room:
                size = fit_size(s["insights"], 11.7, insight_room, 18) or MIN_PT
                box(slide, 0.8, HEIGHT_IN - 0.65 - insight_room, 11.7, insight_room, s["insights"], size)
        elif layout == "timeline":
            events = s["events"]
            line_y = top + max(1.25, (room - 2.0) / 2)
            panel(slide, 0.8, line_y, 11.7, 0.06, "muted", radius=False)
            step = 11.7 / len(events)
            for n, e in enumerate(events):
                cx = 0.8 + step * n + step / 2
                dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(cx - 0.14), Inches(line_y - 0.11), Inches(0.28), Inches(0.28))
                dot.fill.solid()
                dot.fill.fore_color.rgb = rgb(("accent", "accent2", "accent3")[n % 3])
                dot.line.fill.background()
                w = step - 0.2
                when = fit_size([e["when"]], w, 0.8, 20, 12) or 12
                box(slide, cx - w / 2, line_y - 1.05, w, 0.8, [e["when"]], when, "title", bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.BOTTOM)
                text_room = HEIGHT_IN - 0.65 - (line_y + 0.4)
                size = fit_size([e["text"]], w, text_room, 18, 11) or 11
                box(slide, cx - w / 2, line_y + 0.4, w, text_room, [e["text"]], size, align=PP_ALIGN.CENTER)
        elif layout == "code":
            bullets, code = s.get("bullets") or [], s["code"]
            used = 0.0
            if bullets:
                size = fit_size(bullets, 11.6, 1.6, 22) or MIN_PT
                used = min(1.6, text_height_in(bullets, 11.6, size, gap_pt=size * 0.45) + 0.15)
                box(slide, 0.95, top, 11.6, used, bullets, size, bullet=True)
            panel_h = room - used - 0.1
            mono = 18
            while mono > 10 and (len(code) * mono * 1.25 / 72 > panel_h - 0.4 or max(len(l) for l in code) * mono * 0.6 / 72 > 11.1):
                mono -= 1  # monospace: 0.6 em per character
            panel_h = min(panel_h, len(code) * mono * 1.25 / 72 + 0.5)
            panel(slide, 0.8, top + used + 0.1, 11.7, panel_h, "surface")
            frame = box(slide, 1.1, top + used + 0.35, 11.1, panel_h - 0.5, code, mono, gap=0)
            for para in frame.paragraphs:
                para.font.name = "Consolas"
        elif layout == "table":
            header, rows = s["header"], s["rows"]
            insights = s.get("insights") or []
            table_room = room - (0.6 if insights else 0)
            weights = [max(4, min(40, max(len(str(r[c])) for r in [header] + rows))) for c in range(len(header))]
            widths = [max(1.3, 11.7 * w / sum(weights)) for w in weights]
            widths = [w * 11.7 / sum(widths) for w in widths]
            row_h = min(0.62, table_room / (len(rows) + 1))
            size = min([fit_size([str(text)], widths[c] - 0.2, row_h * 1.9 - 0.08, 18, MIN_PT) or MIN_PT
                        for row in [header] + rows for c, text in enumerate(row)])
            lines = max(1, max(math.ceil(text_height_in([str(text)], widths[c] - 0.2, size, gap_pt=0) / (size * 1.22 / 72))
                               for row in [header] + rows for c, text in enumerate(row)))
            row_h = min(table_room / (len(rows) + 1), max(row_h, lines * size * 1.3 / 72 + 0.16))
            shape = slide.shapes.add_table(len(rows) + 1, len(header), Inches(0.8), Inches(top), Inches(11.7), Inches(row_h * (len(rows) + 1)))
            grid = shape.table
            grid.first_row, grid.horz_banding = True, False
            for c, w in enumerate(widths):
                grid.columns[c].width = Inches(w)
            for r, row in enumerate([header] + rows):
                grid.rows[r].height = Inches(row_h)
                for c, text in enumerate(row):
                    cell = grid.cell(r, c)
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = rgb("accent" if r == 0 else ("surface" if r % 2 else "bg"))
                    cell.margin_left = cell.margin_right = Inches(0.1)
                    cell.margin_top = cell.margin_bottom = Inches(0.04)
                    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                    frame = cell.text_frame
                    frame.word_wrap = True
                    frame.paragraphs[0].text = str(text)
                    frame.paragraphs[0].font.size = Pt(size)
                    frame.paragraphs[0].font.bold = r == 0 or c == 0
                    frame.paragraphs[0].font.color.rgb = rgb("bg" if r == 0 else "text")
            if insights:
                box(slide, 0.8, top + row_h * (len(rows) + 1) + 0.2, 11.7, 0.5, ["  ·  ".join(insights)], 14, "muted")
        elif layout == "chart":
            chart = s["chart"]
            data = CategoryChartData()
            data.categories = chart["categories"]
            for series in chart["series"]:
                data.add_series(series["name"], series["values"])
            insights = s.get("insights") or []
            chart_w = 7.6 if insights else 11.7
            kind = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "line": XL_CHART_TYPE.LINE_MARKERS, "pie": XL_CHART_TYPE.PIE}[chart["kind"]]
            graphic = slide.shapes.add_chart(kind, Inches(0.8), Inches(top), Inches(chart_w), Inches(room), data).chart
            graphic.font.size = Pt(12)
            graphic.font.color.rgb = rgb("text")
            graphic.has_legend = len(chart["series"]) > 1 or chart["kind"] == "pie"
            if graphic.has_legend:
                graphic.legend.position = XL_LEGEND_POSITION.BOTTOM
                graphic.legend.include_in_layout = False
                graphic.legend.font.color.rgb = rgb("text")
            palette = ("accent", "accent2", "accent3", "muted")
            if chart["kind"] == "pie":
                for n, point in enumerate(graphic.plots[0].series[0].points):
                    point.format.fill.solid()
                    point.format.fill.fore_color.rgb = rgb(palette[n % 4])
            else:
                for n, series in enumerate(graphic.plots[0].series):
                    if chart["kind"] == "line":
                        series.format.line.color.rgb = rgb(palette[n % 4])
                        series.format.line.width = Pt(2.5)
                        series.smooth = False
                        series.marker.format.fill.solid()
                        series.marker.format.fill.fore_color.rgb = rgb(palette[n % 4])
                        series.marker.format.line.color.rgb = rgb(palette[n % 4])
                    else:
                        series.format.fill.solid()
                        series.format.fill.fore_color.rgb = rgb(palette[n % 4])
                graphic.value_axis.has_major_gridlines = True
                graphic.value_axis.major_gridlines.format.line.color.rgb = rgb("surface")
                for axis in (graphic.value_axis, graphic.category_axis):
                    axis.tick_labels.font.color.rgb = rgb("muted")
                    axis.format.line.color.rgb = rgb("surface")
                biggest = max((abs(v) for series in chart["series"] for v in series["values"] if v is not None), default=0)
                if biggest >= 1000:  # 250,000 rather than 250000
                    graphic.value_axis.tick_labels.number_format = "#,##0"
                    graphic.value_axis.tick_labels.number_format_is_linked = False
            if insights:
                panel(slide, 8.7, top, 3.8, room, "surface")
                box(slide, 8.95, top + 0.2, 3.3, 0.45, ["Insights"], 16, "accent", bold=True)
                size = fit_size(insights, 3.3, room - 0.9, 18) or MIN_PT
                box(slide, 8.95, top + 0.75, 3.3, room - 0.9, insights, size, bullet=True)
    pres.save(str(target))
    return len(slides)


def create_deck(markdown: str, target, request: str = "") -> dict:
    """Markdown -> deck -> .pptx, then reopened and checked. Returns the deck that was drawn."""
    from pptx import Presentation

    deck = markdown_to_deck(markdown, request)
    count = render_deck(deck, target)
    reopened = Presentation(str(target))
    if len(reopened.slides) != count:
        raise ValueError("The saved presentation does not have the planned slides.")
    deck["slideCount"] = count
    return deck
