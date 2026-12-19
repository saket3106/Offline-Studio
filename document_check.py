"""Are the figures and names of an answer about a file really in that file? (R9, 2026-12-16)

Rules only, a few milliseconds, after the answer. Nothing is rewritten: a correct answer must not be replaced by a wrong
"correction". What the file does not contain is named in one line under the answer; the pages that support the rest go
to "What shaped this answer". Figures the answer itself works out (sums, differences, shares) are recognised."""
from __future__ import annotations

import re

from research_evidence import _SENTENCE, _plain_numbers, _stems

_FENCE = re.compile(r"```.*?```|`[^`\n]*`|\$\$.*?\$\$", re.S)
_WORKED_OUT = re.compile(r"\b(?:total(?:s|ling)?|sum|altogether|combined|difference|average|mean|median|approx\w*|about|around|roughly|nearly|almost|percent(?:age)?|increase\w*|decrease\w*|more than|less than|fewer|double|half|twice|times|"
                         r"calculat\w+|equals?|would|example|for instance|e\.g\.)\b|[=×÷≈~%]|कुल|एकूण|लगभग|सुमारे", re.I)
_NAME = re.compile(r"(?<![\w.])(?:[A-Z][a-z’'-]+(?:\s+(?:[A-Z]\.|[a-z]{2,3}))?\s+[A-Z][a-z’'-]+)(?![\w])")
_NO_NAME = set("the this that these those in on at for from by with if when while after before however also and but or note see key main first second third next yes no not only each every both all".split())
_PLACE = re.compile(r"[\[(]?\b(?:(?:PDF )?pages?|p\.|pp\.|chunks?|sections?|annex|chapter|lines?|relevance)\b:?\s*\d+(?:\.\d+)*(?:\s*(?:,|-|–|and|to|of)\s*\d+)*[\])]?|\b\d+[ -](?:PDF )?(?:pages?|chapters?|sections?)\b", re.I)  # where it stands, not what it says
_ABSENT = re.compile(r"\b(?:not (?:mention|state|say|specif|contain|includ|given|found|provid|list|cover)\w*|no (?:mention|information|details?|data)|does(?:n'?t| not)|isn'?t|cannot|can'?t|only part|outside (?:the|this) (?:document|file))\b|नहीं|नाही", re.I)


def _derived(value, known) -> bool:
    """A figure that two known figures give: sum, difference, product, quotient or share."""
    try:
        wanted = float(value)
        numbers = [float(item) for item in list(known)[:60]]
    except ValueError:
        return False
    close = lambda other: abs(other - wanted) <= max(.051, abs(wanted) * .006)
    if any(close(sum(numbers[:count])) for count in range(2, min(len(numbers), 12) + 1)):
        return True
    for i, a in enumerate(numbers):
        for b in numbers[i + 1:]:
            if close(a + b) or close(abs(a - b)) or close(a * b) or a and b and (close(a / b) or close(b / a) or close(100 * a / b) or close(100 * b / a) or close(100 * abs(a - b) / a) or close(100 * abs(a - b) / b)):
                return True
    return False


def check_answer(answer: str, documents, question: str = "") -> dict:
    """{'checked': sentences with a figure or a name, 'missing': [what no file contains], 'pages': {file: [pages]}}"""
    texts = [(name, str(text or ""), meta or {}) for name, text, meta in documents]
    whole = "\n".join(name + "\n" + text for name, text, _ in texts)
    plain = " ".join(whole.split()).casefold()
    figures, asked = _plain_numbers(whole) | _plain_numbers(re.sub(r"(?<=\d)(?=[A-Za-z%])", " ", whole)), str(question or "")
    allowed = figures | _plain_numbers(asked)
    missing, checked, pages, earlier = [], 0, {}, []
    # "Person Responsible" and "Responsibility for Air" are titles the model wrote: a word the file or the question also
    # uses in lower case is no part of a person's name.
    ordinary = _stems(" ".join(re.findall(r"(?<![\w])[a-z][a-z’'-]{2,}", whole + " " + asked)))
    spoken = [(_stems(part), _plain_numbers(part)) for part in _SENTENCE.split(" ".join(whole.split()))] if len(whole) < 400_000 else []

    def about(sentence):
        """Figures of the file's own sentences on the same thing: "rent and deposit come to 98,000" adds two of them."""
        own = _stems(sentence)
        near = sorted(((len(own & said), number) for number, (said, values) in enumerate(spoken) if values and own & said), reverse=True)[:4]
        return list(dict.fromkeys(value for _, number in near for value in sorted(spoken[number][1])))[:8]

    for line in _FENCE.sub(" ", str(answer or "")).splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d{1,2}[.)]|#{1,6})\s+", "", line)
        table = line.count("|") > 1
        line = re.sub(r"[*_>]+", " ", line.replace("|", " ; ")).strip()
        line = _PLACE.sub(" ", line)
        for sentence in _SENTENCE.split(line):
            numbers = {value for value in _plain_numbers(sentence) if len(value.replace(".", "")) > 1}
            names = [" ".join(name.split()) for name in _NAME.findall(sentence) if name.split()[0].casefold() not in _NO_NAME] if not table and re.search(r"(?<!\w)[a-z]{2,}", sentence) else []  # a line of capitals only is a heading
            names = [name for name in names if not re.search(re.escape(name) + r"\s*:", " ".join(sentence.split())) and not _stems(name) & ordinary]
            if not numbers and not names:
                continue
            checked += 1
            if not _ABSENT.search(sentence):
                for value in sorted(numbers - allowed):
                    if not _WORKED_OUT.search(sentence) and not _derived(value, [*dict.fromkeys([*earlier, *(numbers & allowed)])]) and not _derived(value, about(sentence)):
                        missing.append(value)
                for name in names:
                    if name.casefold() not in plain and name.casefold() not in asked.casefold() and not all(word.casefold() in plain for word in name.split()):
                        missing.append(name)
            earlier = (earlier + sorted(numbers & allowed))[-24:]
            own = _stems(sentence)
            for name, text, meta in texts:
                best, page = .34, None
                for row in meta.get("page_map") or ():
                    body = text[row["start"]:row["end"]]
                    here = _plain_numbers(body)
                    if numbers and not (numbers & here) or not own:
                        continue
                    share = len(own & _stems(body)) / len(own)
                    if share > best:
                        best, page = share, row["page"]
                if not page:
                    # An answer in another language than the file shares no words with the page, but its figure does stand there:
                    # a longer figure that only one page has names that page.
                    holding = {}
                    for row in meta.get("page_map") or ():
                        for value in numbers & _plain_numbers(text[row["start"]:row["end"]]):
                            holding.setdefault(value, []).append(row["page"])
                    page = next((found[0] for value, found in sorted(holding.items()) if len(found) == 1 and len(value.replace(".", "")) >= 3), None)
                if page:
                    pages.setdefault(name, set()).add(page)
    return {"checked": checked, "missing": list(dict.fromkeys(missing))[:4], "pages": {name: sorted(found)[:12] for name, found in pages.items()}}


def note(result, count: int = 1) -> str:
    """One line under the answer, or ''. Many misses mean a free text (a poem, a letter), not a slip."""
    missing = result["missing"]
    if not missing or result["checked"] > 3 and len(missing) >= result["checked"]:
        return ""
    return f"Not found in the {'file' if count == 1 else 'files'}: {', '.join(missing)}. Check {'this' if len(missing) == 1 else 'these'} yourself."
