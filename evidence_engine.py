"""Which parts of a long document go to the model (R10b, 2026-12-16).

1. A question with several parts is split, and every part is searched for on its own ("compare A and B", "who …, and what …").
2. The words are also compared by their stems and with everyday synonyms ("who looks after" finds "is responsible for").
3. A hit brings the rest of its section: the sentence that answers is often a paragraph below the heading that names the topic.
4. Parts without evidence are searched once more inside the sections that name their subject.
5. Passages that repeat each other are sent once.

Rules only: no model, no extra files, a few milliseconds. Switch: setting `evidence_engine`."""
from __future__ import annotations

import math
import re
from dataclasses import replace

_STOP = set("a an the of to in on at for from by with and or is are was were be been do does did has have had i we you they he she it its this that these those there their our your my me us "
            "what which who whom whose when where why how much many please tell give show list find explain describe compare summarise summarize between each every any all about according document file pdf text page say says said "
            "look looks after before during while because since until can could should would may might must will shall if not no than then also more most other".split())
# What a question word asks for, in the words a document uses. Weak hints: they only break ties between passages on the subject.
_HINTS = ((r"\bwho\b|\blooks? after\b|\bin charge\b|\bcontact\b|कौन|कोण", "responsible responsibility owner manager head contact charge"), (r"\bwhy\b|\breason\b|क्यों|का(?=\s)", "because reason introduced after due cause purpose"),
          (r"\bhow long\b|\bdeadline\w*\b|\bhow many days\b|\bby when\b|\bnotice\b", "days within deadline period notice weeks months"), (r"\bhow much\b|\bcost\w*\b|\bprice\w*\b|\bfee\w*\b|कितन|किती", "amount cost price fee total limit maximum"),
          (r"\blimit\w*\b|\bmaximum\b|\bat most\b|\bcap\b", "limit maximum upper ceiling exceed"), (r"\bwhen\b|\bwhich year\b|\bdate\b|कब|केव्हा", "date year introduced since"), (r"\bpenalt\w+|\bfine[sd]?\b|\bbreach\b", "penalty fine breach damages"))
_HINTS = tuple((re.compile(pattern, re.I), words.split()) for pattern, words in _HINTS)
_QUESTION = r"(?:who|what|which|when|where|why|how|is|are|does|do|can|compare|list|give|name|explain|summari[sz]e|tell)"


def stem(word: str) -> str:
    """Plural, -ing and -ed endings off; the same for the question and the document, so it need not be a real word."""
    if not word.isascii() or len(word) < 4 or word.isdigit():
        return word
    for ending, put, least in (("ies", "y", 3), ("sses", "ss", 2), ("ing", "", 4), ("ed", "", 4), ("es", "", 4), ("s", "", 3)):
        if word.endswith(ending) and len(word) - len(ending) >= least and not word.endswith("ss"):
            word = word[:-len(ending)] + put
            break
    return word[:-1] if word.endswith("e") and len(word) > 4 else word


def subject_words(text: str) -> list[str]:
    from rag_engine import _tokenize
    return list(dict.fromkeys(stem(word) for word in _tokenize(text) if word not in _STOP))


def split_question(question: str) -> list[str]:
    """The separate things a question asks, each with the subject it needs; [question] when it is one thing."""
    text = " ".join(str(question or "").split())
    if len(text) > 1200:
        return [text]
    lead = re.match(r"^\s*(?:for|about|regarding|concerning|on)\s+([^:,]{3,80}):\s+", text, re.I)
    body = text[lead.end():] if lead else text
    parts = [part.strip(" .?!") for part in re.split(rf"(?<=[?!.;])\s+(?=\S)|,?\s+(?:and|und|or|also|then)\s+(?={_QUESTION}\b)|,\s+(?={_QUESTION}\b)|\s+(?:और|आणि)\s+(?=\S+\s+\S+)", body, flags=re.I)]
    out = []
    for part in parts:
        if not part:
            continue
        # "the deadlines for A, B and C" / "compare A and B": one search for each, with the words they share.
        match = re.match(r"(?P<head>.*\b(?:for|of|between|compare|about|in|on|from)\s+)(?P<list>[^?]{3,200})$", part, re.I)
        items = [item.strip() for item in re.split(r",\s*(?:and\s+)?|\s+(?:and|with|vs\.?|versus|or)\s+", match["list"], flags=re.I) if item.strip()] if match else []
        if 2 <= len(items) <= 6 and all(len(item.split()) <= 5 for item in items):
            out += [f"{match['head']}{item}" for item in items]
        else:
            out.append(part)
    out = [part for part in out if subject_words(part) or any(pattern.search(part) for pattern, _ in _HINTS)]
    if len(out) < 2:
        return [text]
    # "Who is responsible for X, and what is the limit for it?": a part without its own subject takes the one before.
    subject, whole = (lead[1] if lead else ""), []
    for part in out:
        named = re.search(r"\b(?:for|of|about|on|after|with)\s+((?!it\b|them\b|this\b|that\b|these\b|those\b|each\b)[^,?]{3,80})$", part, re.I)
        if lead and lead[1].casefold() not in part.casefold():
            part = f"{part} {subject}"
        elif named:
            subject = named[1]
        elif subject and (re.search(r"\b(?:it|them|this|that|these|those|its|their)\b", part, re.I) or len(subject_words(part)) < 2):
            part = f"{part} {subject}"
        whole.append(part)
    return whole[:8]


_HEADING = re.compile(r"^(?:#{1,6}\s+\S.{0,90}|(?:\d+(?:\.\d+)*[.)]?|chapter \w+|section \w+|annex \w+|appendix \w+|article \w+|part \w+)[ .:]\s*[^\W\d].{0,90}|[A-Z][A-Z0-9 ,&/'()-]{5,70})$", re.I)
_CAPITALS = re.compile(r"^(?:#|\d|[A-Z])")


def split_plain(text: str, name: str):
    """Chunks of a document without pages: cut at its headings, then into passages of about 160 words."""
    from rag_engine import chunk_text
    lines, starts, at = text.split("\n"), [0], 0
    for line in lines:
        plain = line.strip()
        if at and 4 <= len(plain) <= 110 and _CAPITALS.match(plain) and plain[-1] not in ".,;:" and _HEADING.match(plain) and (not plain.upper() == plain or len(plain.split()) < 9) and (plain[0] in "#0123456789" or plain.upper() == plain or plain.split()[0].casefold() in ("chapter", "section", "annex", "appendix", "article", "part")):
            starts.append(at)
        at += len(line) + 1
    chunks = []
    for start, end in zip(starts, starts[1:] + [len(text)]):
        for chunk in chunk_text(text[start:end], name, max_words=160, overlap_words=24):
            chunk.chunk_index, chunk.chunk_id = len(chunks), f"{name}_part_{len(chunks)}"
            chunks.append(chunk)
    return chunks


class Passages:
    """The chunks of one document with their stems, neighbours and section numbers; kept beside the BM25 index."""

    def __init__(self, chunks, headings=()):
        from rag_engine import _tokenize
        self.chunks = chunks
        self.terms = []
        self.freq = {}
        for chunk in chunks:
            counts = {}
            for word in _tokenize(chunk.text):
                word = stem(word)
                counts[word] = counts.get(word, 0) + 1
            self.terms.append(counts)
            for word in counts:
                self.freq[word] = self.freq.get(word, 0) + 1
        self.size = [sum(counts.values()) or 1 for counts in self.terms]
        self.mean = sum(self.size) / max(1, len(self.size))
        names = {}
        for row in headings or ():
            names.setdefault(row.get("page"), []).append(" ".join(str(row.get("heading", "")).split()).casefold())
        self.section, self.title, self.name, current, title, label = [], [], [], 0, set(), ""
        for chunk in chunks:
            first = " ".join(chunk.text.split()).casefold()
            own = next((name for name in names.get(chunk.metadata.get("page"), ()) if name and name in first), "")
            if not own:
                line = chunk.text.strip().split("\n", 1)[0].strip()
                if re.match(r"(?:#{1,6}\s+\S|(?:\d+(?:\.\d+)*[.)]?|chapter \d+|section \d+|annex \w+|appendix \w+|article \d+)\s+\S.{0,90}$)", line, re.I) and len(line) < 110 and "\n" in chunk.text.strip():
                    own = line
            if own:
                current += 1
                title, label = set(subject_words(own)), next((line.strip(" #") for line in chunk.text.splitlines() if line.strip() and line.strip().casefold() in (own.casefold(), own.casefold().strip())), own)
            self.section.append(current)
            self.name.append(label[:90])
            self.title.append(title)
        self.known_sections = current > 0
        self.vectors = {}  # chunk -> vector, filled while questions are asked and kept with the document

    def weight(self, word):
        found = self.freq.get(word, 0)
        return math.log((len(self.chunks) - found + .5) / (found + .5) + 1) if found else 0.0

    def unknown_share(self, part):
        """How much of what a question names stands nowhere in the document: 0 "taxi fares", 1 "cab rides"."""
        words = subject_words(part)
        return sum(word not in self.freq for word in words) / len(words) if words else 0.0

    def score(self, words, hints, index):
        counts, total = self.terms[index], 0.0
        for word in words:
            count = counts.get(word, 0)
            if count:
                total += self.weight(word) * count * 2.2 / (count + 1.2 * (.25 + .75 * self.size[index] / self.mean))
            elif word in self.title[index]:
                total += self.weight(word) * .9  # a later paragraph of the section that is named after it
        if not total and words:
            return 0.0
        hinted = sum(self.weight(word) * (1.0 if counts.get(word) else 0) for word in hints)
        return total + min(hinted, 4.0)

    def search(self, part, depth):
        words = subject_words(part)
        hints = [word for word in dict.fromkeys(stem(word) for pattern, says in _HINTS if pattern.search(part) for word in says) if word not in words]
        if not words:
            words, hints = hints, []
        scored = [(self.score(words, hints, index), index) for index in range(len(self.chunks))]
        return [(index, score) for score, index in sorted(scored, key=lambda row: (-row[0], row[1]))[:depth] if score > 0]


def readable(text) -> bool:
    """The encoder knows Latin script only; a Hindi question is ranked by its words."""
    letters = [char for char in str(text) if char.isalpha()]
    return len(letters) >= 3 and sum(char < "\u0250" for char in letters) >= .7 * len(letters)


MEANING_SECONDS = 5.0  # encoding of one document for one question; a long one is finished by the next questions


def by_meaning(passages: Passages, parts, encoder, pools) -> list[list[int]]:
    """Per part, the chunks whose text is closest to it, best first. "Cab rides" has no word in common with "taxi fares".

    A chunk is read together with the name of its section. The chunks that share words come first, then an even spread over the
    document, so a document too long for the time still has every region compared."""
    import time
    import numpy as np
    asked = [part if readable(part) else "" for part in parts]
    if not any(asked):
        return [[] for _ in parts]
    until = time.perf_counter() + MEANING_SECONDS
    count = len(passages.chunks)
    step = max(1, count // 64)
    order = list(dict.fromkeys([index for pool in pools for index, _ in pool] + [index for offset in range(step) for index in range(offset, count, step)]))
    waiting = [index for index in order if index not in passages.vectors]
    for at in range(0, len(waiting), 32):
        if time.perf_counter() > until:
            break
        group = sorted(waiting[at:at + 32], key=lambda index: len(passages.chunks[index].text))
        texts = [(passages.name[index] + ". " if passages.name[index] else "") + passages.chunks[index].text[:1100] for index in group]
        passages.vectors.update(zip(group, np.asarray(encoder.encode_batch(texts, 16), dtype=np.float32)))
    known = sorted(passages.vectors)
    if not known:
        return [[] for _ in parts]
    matrix = np.stack([passages.vectors[index] for index in known])
    like = np.asarray(encoder.encode_batch([part or "-" for part in asked], 8), dtype=np.float32) @ matrix.T
    return [[known[place] for place in np.argsort(-row, kind="stable")] if part else [] for part, row in zip(asked, like)]


def _without_overlap(before: str, text: str) -> str:
    """Neighbouring chunks share about 24 words; the second copy is cut."""
    head = text[:60]
    at = before.rfind(head) if len(head) >= 20 else -1
    return text[len(before) - at:].lstrip() if at >= 0 and text.startswith(before[at:]) else text


def choose(passages: Passages, queries, room: int, encoder=None) -> list[tuple]:
    """[(chunk, score)] for the questions, at most `room` characters, the best of every part first.

    `encoder`: the local text encoder; with it the chunks are ranked by words and by meaning together, else by words."""
    parts = list(dict.fromkeys(part for query in queries for part in split_question(query)))
    if not parts:
        return []
    depth = max(8, room // 500)
    pools = [passages.search(part, depth) for part in parts]
    if encoder is not None:
        strange = [passages.unknown_share(part) for part in parts]
        near = by_meaning(passages, [part if share else "" for part, share in zip(parts, strange)], encoder, pools) if any(strange) else []
        for place, found in enumerate(near):
            if found:  # the words the document does not know weigh for meaning, those it does know for the words
                total = {}
                for share, ranking in ((1 - strange[place], [index for index, _ in pools[place]]), (strange[place], found[:depth])):
                    for rank, index in enumerate(ranking):
                        total[index] = total.get(index, 0) + share / (20 + rank + 1)
                scores = dict(pools[place])
                pools[place] = [(index, scores.get(index, 0.0)) for index in sorted(total, key=lambda index: (-total[index], index))[:depth]]
    taken, left = {}, room

    def take(index, score):
        nonlocal left
        size = len(passages.chunks[index].text) + 110
        if index in taken or size > left and taken:
            return index in taken
        taken[index] = score
        left -= size
        return True

    def neighbours(index):
        section = passages.section[index]
        for step in (1, 2, -1, 3):
            other = index + step
            if 0 <= other < len(passages.chunks) and (passages.section[other] == section if passages.known_sections else abs(step) == 1):
                yield other

    # Every part gets its best hit, then the rest of those sections where the subject is the heading, then the next hits.
    for rank in range(max((len(pool) for pool in pools), default=0)):
        for pool in pools:
            if rank < len(pool):
                take(*pool[rank])
        if rank == 1:
            for pool in pools:
                for index, score in pool[:2]:
                    for other in neighbours(index):
                        if left > len(passages.chunks[other].text) + 110 and (passages.known_sections or rank == 0):
                            take(other, round(score / 2, 4))
        if left < 300:
            break
    order = sorted(taken)
    result = []
    for index in order:
        chunk = passages.chunks[index]
        if result and index - 1 in taken:
            text = _without_overlap(passages.chunks[index - 1].text, chunk.text)
            chunk = replace(chunk, text=text, metadata=dict(chunk.metadata)) if text else None
        if chunk is not None:
            # "The upper limit is 510" says nothing without the heading two pages before it.
            if passages.name[index] and passages.name[index].casefold() not in " ".join(chunk.text.split()).casefold():
                chunk = replace(chunk, metadata={**chunk.metadata, "section": passages.name[index]})
            result.append((chunk, round(taken[index], 4)))
    return result
