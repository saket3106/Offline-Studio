"""PDF form filling (owner 2026-12-14, super-app suite 1): fill a PDF's own form fields on a new copy.

No model is involved. The request's "Label: value" pairs (or "check X", "set X to Y") are read here, matched to
the form's fields by their names, tooltips and the words printed beside them, written with PyMuPDF, and the
saved copy is read back so every value is confirmed before it is offered. The original file is never changed.
"""
from __future__ import annotations

import re
import time
import uuid
from pathlib import Path


class FormAnswer(ValueError):
    """A reply for the chat (the field list, or why nothing was filled); no file is made."""


_TRUE = {"yes", "y", "true", "checked", "check", "ticked", "tick", "x", "on", "✓", "✔", "1", "agree", "agreed"}
_FALSE = {"no", "n", "false", "unchecked", "uncheck", "unticked", "off", "0", "clear", "none"}
_KEY = r"[A-Za-z][\w /&().'#-]{0,48}?"
FORM_REQUEST = re.compile(r"\b(?:fill(?:\s+(?:in|out))?|complete|populate)\b[^.?!]{0,60}\b(?:form|fields?|pdf|application|this|it)\b|"
                          r"\bform\s+fields?\b|\b(?:check|tick|uncheck|untick)\s+(?:the\s+)?[\"“']?[\w ]{1,40}[\"”']?\s+(?:box|checkbox)\b|"
                          # "Fill in date of birth 12/03/1990, country India", "untick the terms": with a form attached these
                          # are fills too (battery 2026-12-14). Only used when the PDF has fields and the values match them.
                          r"^\W*(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:fill(?:\s+(?:in|out))?|populate)\b|\b(?:untick|uncheck|tick)\s+the\s+\w", re.I)
_STARTS_AS_FILL = re.compile(r"^\W*(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:fill(?:\s+(?:in|out))?|populate)\b", re.I)
LIST_REQUEST = re.compile(r"\b(?:what|which|list|show)\b[^.?!]{0,40}\b(?:form\s+)?fields\b|\bfields?\s+(?:in|on)\s+(?:this|the)\s+(?:form|pdf)\b", re.I)


def _words(text: str) -> list[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text or ""))
    return [w for w in re.split(r"[^a-z0-9]+", text.casefold()) if w]


def _norm(text: str) -> str:
    return " ".join(_words(text))


def _type_name(widget) -> str:
    import pymupdf
    return {pymupdf.PDF_WIDGET_TYPE_TEXT: "text", pymupdf.PDF_WIDGET_TYPE_CHECKBOX: "checkbox",
            pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON: "radio", pymupdf.PDF_WIDGET_TYPE_COMBOBOX: "choice",
            pymupdf.PDF_WIDGET_TYPE_LISTBOX: "choice", pymupdf.PDF_WIDGET_TYPE_SIGNATURE: "signature"}.get(widget.field_type, "button")


def _printed_label(page, rect, words, others=()) -> str:
    """The words printed left of the field on its line (not past another field), or else just above it."""
    middle = (rect.y0 + rect.y1) / 2
    wall = max([o.x1 for o in others if o.y0 - 2 <= middle <= o.y1 + 2 and o.x1 <= rect.x0 + 1] + [rect.x0 - 300])
    left = sorted((w for w in words if w[1] - 2 <= middle <= w[3] + 2 and w[2] <= rect.x0 + 2 and w[0] >= wall), key=lambda w: w[0])
    run = []
    for word in reversed(left):
        if run and run[0][0] - word[2] > 28:  # the label is one run of words; the gap before the field may be wide
            break
        run.insert(0, word)
    if not run:
        above = [w for w in words if 0 <= rect.y0 - w[3] < 16 and w[2] > rect.x0 - 4 and w[0] < rect.x1]
        line = min((w[3] for w in above), key=lambda y: rect.y0 - y, default=None)
        run = sorted((w for w in above if line is not None and abs(w[3] - line) < 3), key=lambda w: w[0])
    return " ".join(w[4] for w in run).strip().rstrip(":*").strip()


def list_fields(path: str | Path) -> list[dict]:
    """Every fillable field: {'name','label','printed','type','value','options','page'} (radio groups once)."""
    import pymupdf
    fields, seen = [], {}
    with pymupdf.open(path) as doc:
        for page in doc:
            words = page.get_text("words")
            rects = [w.rect for w in page.widgets() or []]
            for widget in page.widgets() or []:
                kind = _type_name(widget)
                if kind == "button":
                    continue
                name = widget.field_name or ""
                if kind == "radio" and name in seen:
                    state = widget.on_state()
                    if state and state not in seen[name]["options"]:
                        seen[name]["options"].append(state)
                    if widget.field_value not in ("Off", "", None, False) and seen[name]["value"] in ("", "Off"):
                        seen[name]["value"] = str(widget.field_value)
                    continue
                options = []
                if kind == "choice":
                    for item in widget.choice_values or []:
                        options.append(item[1] if isinstance(item, (list, tuple)) else str(item))
                elif kind == "radio":
                    options = [widget.on_state()] if widget.on_state() else []
                value = widget.field_value
                entry = {"name": name, "label": (widget.field_label or "").strip(), "printed": _printed_label(page, widget.rect, words, [r for r in rects if r != widget.rect]),
                         "type": kind, "value": "" if value in (None, False) else str(value), "options": options, "page": page.number + 1,
                         "maxlen": int(getattr(widget, "text_maxlen", 0) or 0)}
                fields.append(entry)
                if kind == "radio":
                    seen[name] = entry
    return fields


def describe_fields(fields: list[dict]) -> str:
    if not fields:
        return "This PDF has no fillable form fields. A scanned or flat form has nothing to fill; it would need text placed on the page instead."
    lines = []
    for f in fields[:60]:
        label = f["printed"] or f["label"] or f["name"]
        extra = f" (options: {', '.join(f['options'][:8])})" if f["options"] else ""
        filled = f" = {f['value']}" if f["value"] and f["value"] != "Off" else ""
        lines.append(f"- {label}: {f['type']}{extra}{filled}")
    more = f"\n…and {len(fields) - 60} more." if len(fields) > 60 else ""
    return (f"This form has {len(fields)} field{'s' if len(fields) != 1 else ''}:\n" + "\n".join(lines) + more +
            '\n\nTo fill it, write the values like: fill the form with Name: Jane Doe; Date: 14/12/2026; check Agree.')


def _clean_value(value: str) -> str:
    value = re.sub(r"\s+(?:and|then)\s*$", "", value.strip()).strip(" ,;")
    value = re.sub(r"[.!]+$", "", value) if not re.search(r"\b[A-Z]\.$|\d\.$|\.(?:com|org|net|in|io)$", value) else value
    return value.strip().strip("\"“”'‘’").strip()


def parse_fill_values(prompt: str, labels: list[str] | None = None) -> list[tuple[str, object]]:
    """[(label, value)] from the request; value is True/False for check/uncheck.
    labels: the form's own field labels, so "country India and postcode 560001" is read without "as" or ":"."""
    text = str(prompt or "").replace("\r", "")
    body = re.sub(r"^\s*(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:fill(?:\s+(?:in|out))?|complete|populate)\b"
                  r"(?:\s+(?:the|this|my|attached|pdf|form|fields?|it|in|out|with|using|values?|details?|following|as\s+follows|for\s+me))*\s*[:\-]?\s*",
                  "", text, flags=re.I)
    pairs: list[tuple[str, object]] = []
    for match in re.finditer(r"\b(check|tick|select|mark|uncheck|untick|clear)\s+(?:the\s+)?[\"“']?(?P<key>[^\"”',;\n:]{1,40}?)[\"”']?"
                             r"(?:\s+(?:box|checkbox|option))?(?=\s*(?:,|;|\n|\.\s|\.$|\band\b|$))", body, re.I):
        pairs.append((match.group("key").strip(), match.group(1).lower() not in ("uncheck", "untick", "clear")))
        body = body.replace(match.group(0), "\n", 1)
    # "email ravi@example.org", "phone 98765 43210": a value whose shape is plain needs no "as" or ":" (taken first,
    # so it does not run on into the value before it).
    shaped = r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\+?\d[\d -]{6,}\d|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}"
    for match in list(re.finditer(rf"(?:^|[,;\n]|\band\b)\s*(?:(?:set|put|enter)\s+)?(?:the\s+|my\s+)?(?P<key>(?!(?:and|as)\b)[A-Za-z]\w*(?:\s+(?!(?:as|and|to|is)\b)[A-Za-z]\w*){{0,4}}?)\s+"
                                  rf"(?P<val>{shaped})(?=\s*(?:[,;\n]|\.\s|\.$|\band\b|$))", body, re.I)):
        key = match.group("key").strip()
        if not re.search(r"\b(?:as|to|is|and)$", key, re.I):
            pairs.append((key, match.group("val").strip()))
            body = body.replace(match.group(0), "\n", 1)
    stop = rf"(?=\s*(?:[;\n]|,\s*{_KEY}\s*[:=]|\s+and\s+{_KEY}\s*[:=]|$))"
    for match in re.finditer(rf"(?P<key>{_KEY})\s*[:=]\s*(?P<val>.+?){stop}", body):
        pairs.append((match.group("key").strip(), _clean_value(match.group("val"))))
    if not any(not isinstance(v, bool) and not re.fullmatch(shaped, str(v)) for _, v in pairs):
        stop = rf"(?=\s*(?:[;\n]|,|\s+and\s+(?:set\s+|put\s+|enter\s+)?{_KEY}\s+(?:as|to|is)\s)|$)"
        for match in re.finditer(rf"(?:\b(?:set|put|enter|type|write)\s+(?:the\s+)?)?(?P<key>{_KEY})(?:\s+field)?\s+(?:as|to|is)\s+(?P<val>.+?){stop}", body, re.I):
            pairs.append((re.sub(r"^(?:and|then)\s+", "", match.group("key").strip(), flags=re.I), _clean_value(match.group("val"))))
    if labels and not any(not isinstance(v, bool) and not re.fullmatch(shaped, str(v)) for _, v in pairs):
        pairs += _values_after_labels(body, labels, [k for k, _ in pairs])
    return [(k, v) for k, v in pairs if k and (isinstance(v, bool) or v)]


def _values_after_labels(body: str, labels: list[str], taken: list[str]) -> list[tuple[str, object]]:
    """'country India and postcode 560001': each value runs from its field's name to the next field's name or a comma."""
    names = sorted({" ".join(_words(label)) for label in labels if len(_words(label)) <= 5} - {""}, key=len, reverse=True)
    taken_words = [set(_words(k)) for k in taken]
    names = [n for n in names if not any(set(n.split()) <= t or t <= set(n.split()) for t in taken_words if t)]
    if not names:
        return []
    spots = [(m.start(), m.end(), m.group(0)) for m in re.finditer(
        r"\b(?:" + "|".join(r"\s+".join(map(re.escape, n.split())) for n in names) + r")\b", body, re.I)]
    found = []
    for i, (start, end, key) in enumerate(spots):
        stop = spots[i + 1][0] if i + 1 < len(spots) else len(body)
        value = re.split(r"[,;\n]", body[end:stop], maxsplit=1)[0]
        value = re.sub(r"^\s*(?:field\s+)?(?:as|to|is|=|:)?\s*", "", value)
        value = _clean_value(value)
        if value and len(value) <= 80:
            found.append((key, value))
    return found


_FILLER = {"i", "a", "an", "the", "to", "of", "and", "or", "my", "your", "with", "for", "in", "on", "is", "are", "have", "has", "please"}


def _score(key: str, field: dict) -> float:
    wanted = _norm(key)
    best = 0.0
    for name in (field["printed"], field["label"], field["name"]):
        have = _norm(name)
        if not have or re.fullmatch(r"(?:text|field|check ?box|combo ?box|list ?box|radio|group)? ?\d*", have):
            continue
        if have == wanted:
            return 1.0
        a, b = set(wanted.split()), set(have.split())
        if a and b and (a <= b or b <= a):
            best = max(best, 0.85 * min(len(a), len(b)) / max(len(a), len(b)) + 0.1)
            # "terms" for "I agree to the terms": filler words aside, the key is half the label or more.
            ca, cb = (a - _FILLER) or a, (b - _FILLER) or b
            ratio = min(len(ca), len(cb)) / max(len(ca), len(cb))
            if (ca <= cb or cb <= ca) and ratio >= 0.5:
                best = max(best, 0.1 + 0.9 * ratio)
        elif a & b:
            best = max(best, len(a & b) / len(a | b))
        elif have.startswith(wanted) or wanted.startswith(have):
            best = max(best, 0.6)
    return best


def match_values(fields: list[dict], pairs: list[tuple[str, object]]) -> dict:
    """{field name: value}; raises FormAnswer naming what could not be matched or was ambiguous."""
    fillable = [f for f in fields if f["type"] != "signature"]
    chosen, problems = {}, []
    for key, value in pairs:
        scored = sorted(((_score(key, f), i) for i, f in enumerate(fillable) if fillable[i]["name"] not in chosen), key=lambda t: (-t[0], t[1]))  # ties in form order
        if isinstance(value, bool):  # "check X": X may also be an option of a radio group or a checkbox's label
            for f in fillable:
                if f["type"] == "radio" and f["name"] not in chosen and any(_norm(o) == _norm(key) for o in f["options"]):
                    scored.insert(0, (1.0, fillable.index(f)))
                    value = next(o for o in f["options"] if _norm(o) == _norm(key))
                    break
        if not scored or scored[0][0] < 0.5:
            problems.append(f"no field matches “{key}”")
            continue
        if len(scored) > 1 and scored[0][0] < 1.0 and scored[0][0] - scored[1][0] < 0.15:
            a, b = fillable[scored[0][1]], fillable[scored[1][1]]
            problems.append(f"“{key}” could be {a['printed'] or a['label'] or a['name']} or {b['printed'] or b['label'] or b['name']}")
            continue
        chosen[fillable[scored[0][1]]["name"]] = value
    if problems:
        raise FormAnswer("Nothing was filled: " + "; ".join(problems) + ".\n\n" + describe_fields(fields))
    return chosen


def _output(source: Path, output_dir) -> Path:
    folder = Path(output_dir) if output_dir else source.parent / "edited"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{source.stem}_filled_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.pdf"


def _truthy(value) -> bool | None:
    if isinstance(value, bool):
        return value
    word = str(value).strip().casefold()
    return True if word in _TRUE else False if word in _FALSE else None


def fill_form(path: str | Path, values: dict, output_dir: str | Path = "") -> tuple[str, str]:
    """Write {field name: value} into a new copy of the PDF, read it back, and describe what was filled."""
    import pymupdf
    source = Path(path)
    fields = {f["name"]: f for f in list_fields(source)}
    target = _output(source, output_dir)
    expected, shown = {}, []
    with pymupdf.open(source) as doc:
        if doc.needs_pass:
            raise FormAnswer("This PDF is password-protected; unlock it first.")
        for page in doc:
            for widget in page.widgets() or []:
                name = widget.field_name or ""
                if name not in values:
                    continue
                kind, value = _type_name(widget), values[name]
                label = fields[name]["printed"] or fields[name]["label"] or name
                if kind == "checkbox":
                    on = _truthy(value)
                    if on is None:
                        raise FormAnswer(f"“{label}” is a checkbox; say yes or no (or check / uncheck it).")
                    widget.field_value = widget.on_state() if on else "Off"
                    expected[name] = on
                    shown.append(f"{label}: {'checked' if on else 'unchecked'}")
                elif kind == "radio":
                    options = fields[name]["options"]
                    pick = next((o for o in options if _norm(o) == _norm(str(value))), None)
                    if pick is None:
                        raise FormAnswer(f"“{label}” can be {', '.join(options)}; “{value}” is not one of them.")
                    if widget.on_state() == pick:
                        widget.field_value = pick
                        expected[name] = pick
                        shown.append(f"{label}: {pick}")
                    else:
                        continue
                elif kind == "choice":
                    options = fields[name]["options"]
                    raw = [(item[0], item[1]) if isinstance(item, (list, tuple)) else (str(item), str(item)) for item in widget.choice_values or []]
                    pick = next((export for export, shown_text in raw if _norm(shown_text) == _norm(str(value)) or _norm(export) == _norm(str(value))), None)
                    if pick is None:
                        raise FormAnswer(f"“{label}” can be {', '.join(options[:12])}; “{value}” is not one of them.")
                    widget.field_value = pick
                    expected[name] = pick
                    shown.append(f"{label}: {value}")
                elif kind == "text":
                    text = str(value)
                    if widget.text_maxlen and len(text) > widget.text_maxlen:
                        raise FormAnswer(f"“{label}” holds at most {widget.text_maxlen} characters; “{text}” has {len(text)}.")
                    widget.field_value = text
                    expected[name] = text
                    shown.append(f"{label}: {text}")
                else:
                    raise FormAnswer(f"“{label}” is a signature field; sign it in a PDF reader.")
                widget.update()
        if not expected:
            raise FormAnswer("Nothing was filled.\n\n" + describe_fields(list(fields.values())))
        doc.save(target, garbage=3, deflate=True)
    try:
        with pymupdf.open(target) as check:
            got = {}
            for page in check:
                for widget in page.widgets() or []:
                    name = widget.field_name or ""
                    if name in expected:
                        kind = _type_name(widget)
                        if kind == "checkbox":
                            got[name] = widget.field_value not in ("Off", "", None, False)
                        elif kind == "radio":
                            if widget.field_value not in ("Off", "", None, False):
                                got[name] = str(widget.field_value)
                        else:
                            got[name] = str(widget.field_value)
            wrong = [n for n, v in expected.items() if got.get(n) != v]
            if wrong:
                raise ValueError("Verification failed: the saved copy does not hold " + ", ".join(wrong) + ".")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    left = [f["printed"] or f["label"] or f["name"] for f in fields.values()
            if f["name"] not in expected and f["type"] != "signature" and not (f["value"] and f["value"] != "Off")]
    summary = f"Filled {len(expected)} field{'s' if len(expected) != 1 else ''} on a new copy (the original is unchanged):\n" + \
              "\n".join(f"- {item}" for item in shown)
    if left:
        summary += f"\nStill empty: {', '.join(left[:12])}{'…' if len(left) > 12 else ''}."
    return str(target), summary


def _flat(text: str, path, minimum: int) -> dict | None:
    """A form printed without fields (flat or scanned): values go beside its printed labels (pdf_editor).
    Values sent alone must not be an instruction: "redact the email and phone numbers" names labels, not values."""
    if minimum > 1 and re.search(r"\b(?:redact|remove|delete|hide|black\s*out|replace|change|highlight|translate|summari[sz]e|convert|extract|"
                                 r"merge|split|rotate|find|search|show|list|count|explain|check|read|copy|compress|watermark)\b", text, re.I):
        return None
    try:
        import pdf_editor
        command = pdf_editor.flat_form_command(text, path)
    except Exception:
        return None
    return command if command and len(command["pairs"]) >= minimum else None


def form_command(prompt: str, path: str | Path) -> dict | None:
    """The document-command hook: {'command': 'fill_form', 'values': {...}} for a fill request on a form PDF.
    Raises FormAnswer for a field list or for a request that names nothing fillable."""
    text = str(prompt or "")
    wants_list, wants_fill = bool(LIST_REQUEST.search(text)), bool(FORM_REQUEST.search(text))
    # "Name Priya Sharma, mobile 9876543210, DOB 15/08/1995" sent with a form: the values alone are the fill request
    # (intelligence eval 2026-12-14), when two or more of them name this form's own fields.
    values_only = bool(not (wants_list or wants_fill) and len(text) <= 600 and "?" not in text
                       and len(re.findall(r"[,;\n]|\band\b", text)) >= 1
                       and not re.match(r"\s*(?:how|why|what|when|where|which|who|is|are|does|do|can|could|would|should|explain|tell|summari[sz]e|translate)\b", text, re.I))
    if not (wants_list or wants_fill or values_only) or Path(path).suffix.lower() != ".pdf":
        return None
    if values_only:
        try:
            fields = list_fields(path)
        except Exception:  # not a readable form (missing, damaged, encrypted): the message is a plain document request
            return None
        if not fields:
            return _flat(text, path, minimum=2)
        pairs = parse_fill_values(text, [f["printed"] or f["label"] or f["name"] for f in fields])
        if len(pairs) < 2:
            return None
        try:
            return {"command": "fill_form", "values": match_values(fields, pairs)}
        except FormAnswer:
            return None
    # "complete the summary of this PDF" is not about a form: only a request that says form/field gets a form reply.
    explicit = wants_list or bool(re.search(r"\bforms?\b|\bfields?\b|\bcheck\s?box", text, re.I) or _STARTS_AS_FILL.search(text))
    fields = list_fields(path)
    if not fields:
        flat = _flat(text, path, minimum=1) if wants_fill else None
        if flat:
            return flat
        if explicit:
            raise FormAnswer(describe_fields(fields))
        return None
    labels = [f["printed"] or f["label"] or f["name"] for f in fields]
    pairs = parse_fill_values(text, labels) if wants_fill else []
    if not pairs:
        if explicit:
            raise FormAnswer(describe_fields(fields))
        return None
    try:
        values = match_values(fields, pairs)
    except FormAnswer:
        if explicit:
            raise
        return None  # "tick the right answers in this quiz pdf": not about these fields, so not a form reply
    return {"command": "fill_form", "values": values}
