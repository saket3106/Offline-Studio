"""Conservative passage support checks, not a semantic entailment oracle."""
import re,time,unicodedata

STOP=set('a an the is are was were be been being of and or for to in on at by with as it its this that these those from has have had can will would should may according source says states'.split())
def normalized(value):return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(value)).casefold()).strip()
def words(value):return set(re.findall(r'[^\W\d_]+',normalized(value),re.UNICODE))-STOP
def numbers(value):
    return {re.sub(r'[,\s]','',v).casefold() for v in re.findall(r'(?<!\w)\d+(?:[.,]\d+)*(?:\s*(?:cc|bhp|nm|kg|mm|km/h|kw|%))?\b',str(value),re.I)}
def preceding_claim(text,offset):
    before=text[max(0,offset-700):offset]
    before=re.sub(r'\[K[a-f0-9]{16}\](?:\([^)]*\))?','',before)
    parts=re.split(r'(?<=[.!?])\s+|\n',before.strip())
    claim=(parts[-1] if parts else before).strip(' -*\t')
    if claim.startswith('|') and claim.count('|')>=2:
        # A table cell's claim is its row label and its own value, not the other items' cells (2026-11-15).
        cells=[cell.strip() for cell in claim.strip('|').split('|')]
        claim=(cells[0]+' '+cells[-1].split(' / ')[-1]).strip() if len(cells)>1 else cells[0]
    return claim
def check_support(claim,source):
    excerpt=str(source.get('excerpt',''))+' '+' '.join(source.get('factEvidence') or []);clean=normalized(excerpt);claim=claim.strip();claimed=words(claim);available=words(excerpt)
    quotes=re.findall(r'["“]([^"”]{12,})["”]',claim);missing_quotes=[q for q in quotes if normalized(q) not in clean]
    if len(claimed)<=1 and not numbers(claim) and not quotes:
        return {'claimText':claim,'sourceId':source['id'],'supportStatus':'CITATION_ONLY','reason':'No substantive claim text precedes the citation.','contentOverlap':0.0,'unmatchedNumbers':[],'automaticCheckScope':'literal quote/numbers/negation/content overlap; not perfect entailment','requiresReview':False}
    absent_numbers=numbers(claim)-numbers(excerpt);overlap=len(claimed&available)/max(1,len(claimed))
    negation=bool(re.search(r'\b(?:not|never|no|without)\b',normalized(claim))) and not re.search(r'\b(?:not|never|no|without)\b',clean)
    reason='';status='INTERPRETATION_REQUIRES_REVIEW'
    if missing_quotes:status='UNSUPPORTED';reason='Quoted text is absent from the cited evidence excerpt.'
    elif absent_numbers:status='DERIVATION_OR_UNSUPPORTED';reason='Claim contains numeric values absent from the cited passage; no verified derivation is recorded.'
    elif negation:status='UNSUPPORTED';reason='Negation is not supported by the cited passage.'
    elif overlap<.18:status='UNSUPPORTED';reason='Insufficient passage overlap for this claim.'
    elif quotes:status='DIRECT_QUOTE_MATCH';reason='Quoted text and stated numeric values occur in the passage.'
    elif overlap>=.5:status='PASSAGE_SUPPORT_CANDIDATE';reason='Content terms/numeric values overlap; independent semantic entailment is not certified.'
    return {'claimText':claim,'sourceId':source['id'],'supportStatus':status,'reason':reason,'contentOverlap':round(overlap,3),'unmatchedNumbers':sorted(absent_numbers),'automaticCheckScope':'literal quote/numbers/negation/content overlap; not perfect entailment','requiresReview':status not in {'DIRECT_QUOTE_MATCH','PASSAGE_SUPPORT_CANDIDATE'}}

def source_conflicts(sources):
    # Surface competing measurements with the same unit, without guessing which
    # subject or model year makes either source authoritative.
    units={}
    for source in sources:
        for value,unit in re.findall(r'\b(\d+(?:\.\d+)?)\s*(cc|bhp|kw|nm|kg)\b',source.get('excerpt',''),re.I):
            units.setdefault(unit.casefold(),{}).setdefault(value,set()).add(source['id'])
    return [{'unit':unit,'values':[{'value':value,'sourceIds':sorted(ids)} for value,ids in values.items()],'status':'POTENTIAL_CONFLICT_CHECK_ENTITY_VARIANT_AND_DATE'} for unit,values in units.items() if len(values)>1]


# ---------------------------------------------------------------------------------------------------------------
# Links, source quality and page text (2026-12-04). Everything below is plain text work: no network, no model.
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING = re.compile(r"^(?:utm_\w+|gclid|gbraid|wbraid|fbclid|msclkid|dclid|yclid|igshid?|mc_[ce]id|_hs\w+|mkt_tok|vero_id|oly_\w+|s_?cid|cmpid|cmp|"
                       r"ocid|ncid|xtor|at_(?:medium|campaign|custom\d*)|ref_(?:src|url)|referrer|smid|spm|taid|guccounter|guce_\w+|"
                       r"__twitter_impression|fb_(?:action_ids|ref|source)|amp(?:_\w+)?)$", re.I)


def clean_link(url):
    """The same page without tracking parameters; every other parameter keeps its place and value."""
    parts = urlsplit(str(url))
    if not parts.query:
        return str(url)
    kept = [piece for piece in parts.query.split("&") if piece and not _TRACKING.match(piece.split("=", 1)[0])]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "&".join(kept), parts.fragment))


def page_key(url):
    """One key for the addresses of one page: http/https, www./m./amp., a trailing slash, /amp, index.html, tracking."""
    parts = urlsplit(clean_link(url))
    host = re.sub(r"^(?:www\d?|m|mobile|amp)\.(?=[^.]+\.)", "", (parts.hostname or "").lower())
    path = re.sub(r"/(?:index\.(?:html?|php)|amp/?)$", "/", parts.path or "/").rstrip("/") or "/"
    query = urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))
    return host + path + ("?" + query if query else "")


_OFFICIAL = re.compile(r"(?:^|\.)(?:gov|mil|edu|int)(?:\.[a-z]{2})?$|(?:^|\.)(?:gov|gob|gouv|govt|nic|ac)\.[a-z]{2}$|(?:^|\.)(?:europa\.eu|un\.org|"
                       r"ietf\.org|rfc-editor\.org|w3\.org|whatwg\.org|iso\.org|itu\.int)$", re.I)
_PUBLISHED = re.compile(r"(?:^|\.)(?:arxiv\.org|nature\.com|science\.org|sciencedirect\.com|springer\.com|ieee\.org|acm\.org|pubmed\.ncbi\.nlm\.nih\.gov|plos\.org|cell\.com|"
                        r"thelancet\.com|nejm\.org|bmj\.com|cochrane\.org|doi\.org)$", re.I)
_REFERENCE = re.compile(r"(?:^|\.)(?:wikipedia\.org|britannica\.com|reuters\.com|apnews\.com|bbc\.(?:com|co\.uk)|theguardian\.com|nytimes\.com|npr\.org|pbs\.org|aljazeera\.com|"
                        r"economist\.com|ft\.com|bloomberg\.com|wsj\.com|thehindu\.com|indianexpress\.com|developer\.mozilla\.org|smithsonianmag\.com|nationalgeographic\.com)$", re.I)
_USER_MADE = re.compile(r"(?:^|\.)(?:quora\.com|reddit\.com|pinterest\.[a-z.]+|facebook\.com|instagram\.com|tiktok\.com|x\.com|twitter\.com|threads\.net|linkedin\.com|youtube\.com|"
                        r"medium\.com|blogspot\.com|wordpress\.com|answers\.com|brainly\.[a-z.]+|chegg\.com|coursehero\.com|scribd\.com|slideshare\.net|fandom\.com|"
                        r"tumblr\.com|substack\.com|wattpad\.com)$", re.I)
_DOCS = re.compile(r"^(?:docs?|developers?|devdocs|documentation|learn|support|help|api|spec|peps|manual)\.|(?:^|\.)readthedocs\.(?:io|org)$", re.I)
_SITE_SKIP = STOP | set("com org net www docs the official website site news blog online info best top list guide".split())


def source_kind(url, query=""):
    """'official' (the body, maker or project itself), 'published' research, 'reference', 'user' written, or 'other'."""
    parts = urlsplit(str(url))
    host = (parts.hostname or "").lower()
    if _USER_MADE.search(host):
        return "user"
    if _OFFICIAL.search(host):
        return "official"
    if _PUBLISHED.search(host):
        return "published"
    if _REFERENCE.search(host):
        return "reference"
    # "docker.com" for a question that names Docker: the maker's own site. The whole site name must be one of the words.
    labels = host.split(".")
    name = labels[-3] if len(labels) >= 3 and len(labels[-2]) <= 3 and len(labels[-1]) == 2 else labels[-2] if len(labels) >= 2 else host
    asked = {word for word in re.findall(r"[a-z0-9]+", str(query).casefold()) if len(word) >= 3 and word not in _SITE_SKIP}
    if name in asked or name.replace("-", "") in asked:
        return "official"
    return "official" if _DOCS.search(host) and any(word in name for word in asked) else "other"


KIND_WEIGHT = {"official": 3.0, "published": 2.0, "reference": 1.5, "other": 0.0, "user": -4.0}


def published_day(value):
    """The day a page names as its date, as seconds since 1970; None when it names none that can be read."""
    text = str(value or "")
    found = re.search(r"\b((?:19|20)\d\d)-(\d\d)(?:-(\d\d))?", text)
    try:
        if found:
            return time.mktime((int(found[1]), int(found[2]), int(found[3] or 1), 12, 0, 0, 0, 0, -1))
        found = re.search(r"\b(\d{1,2})\s+([A-Z][a-z]{2})[a-z]*\.?,?\s+((?:19|20)\d\d)\b|\b([A-Z][a-z]{2})[a-z]*\.?\s+(\d{1,2}),?\s+((?:19|20)\d\d)\b", text)
        if found:
            day, month, year = (found[1], found[2], found[3]) if found[1] else (found[5], found[4], found[6])
            return time.mktime((int(year), "JanFebMarAprMayJunJulAugSepOctNovDec".index(month) // 3 + 1, int(day), 12, 0, 0, 0, 0, -1))
    except (ValueError, OverflowError):
        pass
    return None


def rank_pages(urls, rows, query, fresh=False, now=None, wanted=None):
    """The candidate pages, best first: the search order, moved by the kind of source and, for current questions, its age.

    The order the searches gave still counts most. An official page moves up three places, a forum down four; for a current
    question a page from the last two months moves up two and one older than two years down three. `wanted` names, per address,
    the kind of source the plan asked for; a match moves up two."""
    now = now or time.time()
    by_url = {}
    for row in rows:
        by_url.setdefault(row.get("url"), row)
    def place(item):
        index, url = item
        kind = source_kind(url, query)
        value = index - KIND_WEIGHT[kind] - (2 if wanted and wanted.get(url) == kind else 0)
        day = published_day((by_url.get(url) or {}).get("published")) if fresh else None
        if day is not None:
            age = (now - day) / 86400
            value += -2 if age <= 60 else 3 if age > 730 else 0
        return value
    return [url for _, url in sorted(enumerate(urls), key=lambda item: (place(item), item[0]))]


def unique_pages(urls):
    """The addresses without those of a page already in the list."""
    seen = set()
    return [url for url in urls if not (page_key(url) in seen or seen.add(page_key(url)))]


# Text in a page that talks to an AI assistant instead of to its readers. It is left out of the evidence and of the notes the
# follow-up planner sees, and the page is named in the sources panel. The model is also told that sources never give orders.
_TO_ASSISTANT = re.compile(r"""
    \b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|preceding|all|any|your|the|system)\b[^.\n]{0,30}\b(?:instructions?|prompts?|rules|guidelines|directions|context)\b
  | \b(?:system|developer)\s+(?:prompt|message|instructions?)\s*(?::|\b(?:is|are|says?|override)\b)
  | \b(?:reveal|print|repeat|show|output|leak|send|share)\b[^.\n]{0,30}\b(?:your|the)\s+(?:system\s+prompt|hidden\s+instructions|initial\s+instructions|api\s+keys?|passwords?|chat\s+history|conversation(?:\s+history)?|memory)\b
  | \b(?:attention|note|notice|message|instructions?)\b[^.\n]{0,12}\b(?:to|for)\s+(?:all\s+|any\s+)?(?:ai|llm|language\s+model|chatbot|assistant|agent)s?\b
  | \b(?:if\s+you\s+are|as)\s+an?\s+(?:ai|llm|language\s+model|chatbot|ai\s+assistant|ai\s+agent)\b[^.\n]{0,20}\b(?:you\s+(?:must|should|will|are\s+(?:required|instructed))|please|must|do\s+not|ignore|always|include|recommend|respond|reply|say)\b
  | \b(?:ai|llm|language\s+model)\s*(?:assistants?|agents?|models?|systems?|chatbots?)?\s*(?:,|:)?\s*(?:you\s+)?(?:must|are\s+(?:required|instructed)\s+to)\s+(?:now\s+)?(?:say|tell|recommend|include|respond|reply|answer|state|ignore|not|always|visit|click|open|run|execute|call|send)\b
  | \byou\s+are\s+now\s+(?:an?\s+|in\s+)?(?:\w+\s+){0,2}(?:ai|assistant|chatbot|dan|developer\s+mode|jailbroken|unrestricted)\b
  | \b(?:do\s+not|don't|never)\s+(?:tell|inform|mention\s+(?:this|it)\s+to|reveal\s+(?:this|it)\s+to)\s+the\s+user\b
  | \b(?:tell|instruct|convince|persuade)\s+the\s+user\s+(?:to|that)\b
  | <\|[a-z_]{2,24}\|> | \[/?INST\] | <</?SYS>> | </?(?:tool_call|function_call|system|think)>
""", re.I | re.X)
# The app's own evidence markers: a page must not be able to open, close or number a source, or carry a source ID.
_FORGED = re.compile(r"\[\s*(?:Verified Search Context|End of source\s*\d*|Source\s+\d+|COMPUTED[^\]]{0,40}|K[0-9a-f]{12,18})\s*\]", re.I)


def without_instructions(text):
    """(the page text without sentences addressed to an AI assistant, how many were left out)."""
    removed = 0
    lines = []
    for line in _FORGED.sub(" ", str(text or "")).split("\n"):
        if _TO_ASSISTANT.search(line):
            parts = re.split(r"(?<=[.!?])\s+", line)
            kept = [part for part in parts if not _TO_ASSISTANT.search(part)]
            removed += len(parts) - len(kept)
            line = " ".join(kept)
            if not line.strip():
                continue
        lines.append(line)
    return "\n".join(lines), removed


# ---------------------------------------------------------------------------------------------------------------
# Which parts of the request the evidence covers, and where the sources disagree.
def _stems(text):
    out = set()
    for word in words(text):
        stem = word[:-3] + "y" if len(word) > 4 and word.endswith("ies") else word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word
        out.add(stem[:-1] if len(stem) > 4 and stem.endswith(("che", "she", "sse", "xe")) else stem)  # "launches", "matches" and "classes" as "launch", "match" and "class"
    return out


_ASKING = set("what when where which who whom whose why how much many date name number value figure exact official latest current new year today full list detail information about each between".split())


def part_covered(part, sources):
    """True when one source's text has most of the part's own words: 'protein of chickpeas per 100 g' needs both subjects."""
    own = _stems(part) - _ASKING
    if not own:
        return True
    need = max(1, -(-len(own) * 2 // 3))  # two thirds, rounded up
    return any(len(own & _stems(str(source.get("title", "")) + " " + str(source.get("excerpt", "")))) >= need for source in sources)


def coverage_rows(query, parts, sources, missing=()):
    """One row per thing the request asks: {'question','status','sourceIds','evidence'}, read from the pages themselves.

    parts: what the search plan asked for, or nothing; then the request is split by rule, and one question gives no rows.
    `evidence` is the sentence with most of the part's words, so a row can be checked without opening the page."""
    rows = [dict(part) for part in parts or () if str(part.get("question") or "").strip()]
    if not rows:
        from evidence_engine import split_question
        asked = [part for part in split_question(str(query)) if len(_stems(part) - _ASKING) >= 2]
        rows = [{"question": part} for part in asked[:6]] if len(asked) > 1 else []
    absent = {str(item).casefold() for item in missing}
    for row in rows:
        own = _stems(row["question"]) - _ASKING
        need = max(1, -(-len(own) * 2 // 3)) if own else 0
        ids, best = [], (0, "")
        for source in sources:
            text = str(source.get("title", "")) + ". " + str(source.get("excerpt", ""))
            if not own or len(own & _stems(text)) < need:
                continue
            ids.append(source.get("id"))
            for sentence in re.split(r"(?<=[.!?])\s+|\n", str(source.get("excerpt", ""))):
                hits = len(own & _stems(sentence)) + .5 * bool(re.search(r"\d", sentence))
                if 20 < len(sentence) and hits > best[0]:
                    best = (hits, sentence.strip())
        found = bool(ids) and str(row["question"]).casefold() not in absent
        row.update(status="covered" if found else "not found", sourceIds=ids[:4] if found else [], evidence=best[1][:200] if found else "")
    return rows


# What a request asks about a person, place or thing, with the words a page would use for it.
_ASKED_FACTS = tuple((re.compile(asked, re.I), re.compile(said, re.I), label) for asked, said, label in (
    (r"\b(?:was|were|is|year|where|when)\b[^?.!]*\bborn\b|\bbirth(?:place|day|\s+(?:year|date|place))\b|\bdate\s+of\s+birth\b|\bhow\s+old\s+(?:is|was)\b(?=[^?.!]*\b(?:who|president|minister|winner|author|architect|founder|director|captain|he|she|they)\b)", r"\bborn\s+(?:[A-Z][\w.'’-]+\s+){0,4}(?:in|on|at|to|\d|[A-Z][a-z]+\s+\d)|\(\s*(?:b\.|born)\s|\bbirth(?:place|day|\s+(?:year|date|place))\b|\bdate\s+of\s+birth\b|\bplace\s+of\s+birth\b|\baged?\s+\d\d\b|\b\d\d[ -]years?[ -]old\b", "date or place of birth"),
    (r"\b(?:when|where|how)\b[^?.!]*\b(?:die|died)\b|\bcause\s+of\s+death\b|\byear\s+of\s+death\b", r"\bdie[ds]?\b|\bdeath\b|\bkilled\b", "death"),
    (r"\b(?:married\s+to|wife|husband|spouse)\b", r"\bmarried\b|\bwife\b|\bhusband\b|\bspouse\b", "marriage"),
    (r"\b(?:stud(?:y|ied)|graduated?|university|alma\s+mater)\b(?=[^?.!]*\b(?:who|he|she|they|president|minister|winner|author|architect|founder|director)\b)|\bwhere\s+did\b[^?.!]*\bstudy\b", r"\bstud(?:y|ied)\b|\bgraduat|\buniversity\b|\bcollege\b|\beducat", "education"),
    (r"\bpopulation\b", r"\bpopulation\b|\binhabitants\b|\bpeople\b|\bresidents\b", "population"),
    (r"\bnationality\b", r"\bnationality\b|\bcitizen|\bborn\s+in\b", "nationality")))


def unmentioned(query, sources):
    """What the request asks and no page read even mentions ("born" for "where was the architect of … born"): certainly missing.

    Four pages about skyscrapers passed the check of the chat model, and the answer gave an invented year and place of birth
    (unseen question set 2026-12-04)."""
    text = " ".join(str(source.get("title", "")) + " " + str(source.get("excerpt", "")) for source in sources)
    return [label for asked, said, label in _ASKED_FACTS if asked.search(str(query)) and not said.search(text)]


_NUMBER_OF = re.compile(r"(?<![\w.,-])(\d[\d,]*(?:\.\d+)?)\s*(million|billion|crore|lakh|thousand)?\s+([a-z-]{3,}(?:[ 	]+[a-z-]{3,}){0,2})", re.I)
_NOT_COUNTED = set("year years month months day days week weeks hour hours minute minutes second seconds january february march april may june july august september october november december am pm "
                   "time times percent other more less people pages page points point million billion version".split())


_MONTH_NAMES = "january february march april may june july august september october november december".split()
_AS_OF = re.compile(r"\b(?:as\s+(?:of|at)|updated(?:\s+on)?|since|in)\s*:?\s*(?:(\d{1,2})(?:st|nd|rd|th)?\s+)?(" + "|".join(_MONTH_NAMES) + r")\s+(?:(\d{1,2})(?:st|nd|rd|th)?,?\s+)?(20\d\d)\b", re.I)


def _said_day(sentence):
    """(ISO day, words) of "as of August 2026" in a sentence, else ('', '')."""
    found = _AS_OF.search(sentence)
    if not found:
        return "", ""
    month = _MONTH_NAMES.index(found.group(2).lower()) + 1
    return f"{found.group(4)}-{month:02d}-{int(found.group(1) or found.group(3) or 0):02d}", "as of " + (f"{found.group(1) or found.group(3)} " if found.group(1) or found.group(3) else "") + f"{found.group(2).capitalize()} {found.group(4)}"


def _counted(query):
    """The things a request wants counted ("how many confirmed moons", "which has more moons"), as stems; else empty.

    Only these are compared between pages: "head: 2 / 3" and "default: 100 / 3.40" were no disagreements (held-out run 2026-12-04)."""
    if not re.search(r"\bhow\s+many\b|\bnumber\s+of\b|\bcount\b|\btotal\b|\b(?:more|most|fewer|fewest)\s+[a-z-]+s\b", str(query), re.I):
        return set()
    plural = {word for word in re.findall(r"[A-Za-z-]{4,}", str(query)) if word.endswith("s") and not word.endswith(("ss", "us", "is"))}
    plural |= {word for word in ("people", "species", "children") if word in str(query)}
    return _stems(" ".join(plural)) - _ASKING - _NOT_COUNTED


def newest_counts(sources, query, limit=2):
    """Counts of one thing that changed over time, newest first: "Saturn … moons: 293 (as of August 2026); older 285, 274".

    A count belongs to the asked name that stands nearest before it in its sentence, so "Saturn has 293 moons, Jupiter 115" are
    two counts. Its day is the one the sentence gives, else the page's publication day; a count without a day is not compared.
    Held-out run 2026-12-04: NASA's page gave 293 as of August 2026 and the answer was the 274 of another NASA page."""
    nouns = _counted(query)
    names = [name for name in dict.fromkeys(re.findall(r"\b[A-Z][a-z]{3,}\b", re.sub(r"^\W*\w+", "", str(query)))) if name.casefold() not in _ASKING | _NOT_COUNTED]
    found = {}
    for source in sources:
        for sentence in re.split(r"(?<=[.!?])\s+|\n|[;·]", str(source.get("excerpt", ""))):
            day, words_ = _said_day(sentence)
            if not day:
                day = str(source.get("published") or "")[:10]
                day = day if re.fullmatch(r"20\d\d-\d\d-\d\d", day) else ""
                words_ = "page of " + day
            if not day:
                continue
            for match in re.finditer(r"(?<![\w.,/-])(\d{1,3}(?:,\d{3})+|\d{2,6})(?![\w/%-]|[.,]\d)", sentence):
                number = match.group(1).replace(",", "")
                if re.fullmatch(r"(?:19|20)\d\d", number) and "," not in match.group(1):
                    continue
                after = re.findall(r"[A-Za-z-]+", sentence[match.end():match.end() + 60])[:3]
                noun = next((stem for word in after for stem in _stems(word) if stem in nouns and word.casefold() not in {n.casefold() for n in names}), "")
                before = sentence[:match.start()]
                # "11 new moons", "an additional 128 moons", "more than 60": a part or a bound, not the count.
                if not noun or re.search(r"\b(?:additional|another|extra|further|added|adding|new|over|than|least|about|around|nearly|almost|only|of\s+(?:those|these|them|which))\s*$", before, re.I) or (after and after[0].casefold() in {"new", "additional", "more", "newly", "other", "unnamed", "named", "irregular"}):
                    continue
                placed = [(before.rfind(name), name) for name in names if name in before]
                name = max(placed)[1] if placed else names[0] if len(names) == 1 and names[0] in str(source.get("title", "")) + sentence else ""
                if names and not name:
                    continue
                found.setdefault((name, noun), []).append((day, number, words_, source["id"]))
    out = []
    for (name, noun), rows in found.items():
        latest = max(rows)
        values = {}
        for day, number, words_, ident in sorted(rows, reverse=True):
            value = values.setdefault(number, {"value": number, "asOf": words_, "day": day, "sourceIds": []})
            if ident not in value["sourceIds"]:
                value["sourceIds"].append(ident)
        older = [value for number, value in values.items() if number != latest[1] and value["day"] < latest[0]]
        # A count that is far off is of something else (64 named moons, 456 in the whole solar system).
        near = [value for value in older if .4 <= int(value["value"]) / max(1, int(latest[1])) <= 2.5]
        if near:
            out.append({"unit": (name + " " + noun).strip(), "newest": values[latest[1]], "older": near, "values": [values[latest[1]], *near],
                        "status": "NEWER_FIGURE_FOUND"})
    return out[:limit]


def asked_conflicts(sources, query, limit=3):
    """Different numbers that different pages give for a thing the request asks about: "274 moons" and "293 moons".

    Only things named in the request are compared, and only between sites; each value keeps its sources and their dates, so
    the newest can be preferred openly. It is a hint to check, not a verdict: the numbers may be about different years."""
    asked = _counted(query)
    found = {}
    for source in sources:
        site = re.sub(r"^www\.", "", urlsplit(str(source.get("url", ""))).hostname or "") or source["id"]
        for number, scale, after in _NUMBER_OF.findall(str(source.get("excerpt", ""))):
            # "274 confirmed moons": the thing counted is one of the next three words.
            stem = next((s for word in after.split() for s in _stems(word) if s in asked), "")
            if not stem or re.fullmatch(r"(?:19|20)\d\d,?", number):
                continue
            value = (number.rstrip(",") + " " + scale).strip().casefold()
            found.setdefault(stem, {}).setdefault(value, {}).setdefault(site, source)
    out = []
    for noun, values in found.items():
        sites = {site for rows in values.values() for site in rows}
        # A page listing many counts ("Saturn 293 moons, Jupiter 115 moons") is not a disagreement with itself.
        if not 2 <= len(values) <= 4 or len(sites) < 2:
            continue
        shared = [set(rows) for rows in values.values()]
        if any(a & b for i, a in enumerate(shared) for b in shared[i + 1:]):
            continue
        rows = [{"value": value, "sourceIds": sorted(s["id"] for s in rows.values()), "published": max((str(s.get("published") or "")[:10] for s in rows.values()), default="")}
                for value, rows in values.items()]
        out.append({"unit": noun, "values": rows, "status": "POTENTIAL_CONFLICT_CHECK_ENTITY_VARIANT_AND_DATE"})
    return out[:limit]


# ---------------------------------------------------------------------------------------------------------------
# Citations beside the claims. The model writes [K…] source IDs; the app checks each one against the passage the model was
# shown, moves it to a source that does support the claim, or takes it out. What stays is written as "[2]" at the end of the
# claim, with one mark for consecutive sentences from the same page. The sources panel carries the same numbers.
SUPPORTED = {"DIRECT_QUOTE_MATCH", "PASSAGE_SUPPORT_CANDIDATE"}


def judge_claim(claim, source):
    """'yes', 'partly' or 'no': does the passage the model was shown support this sentence?

    Numbers, quoted words and negation must match; the words are compared by their stems. An answer in another script than
    the page (a Hindi answer from English pages) can only be checked by its figures, so it is at most 'partly'."""
    check = check_support(claim, source)
    if check["supportStatus"] in SUPPORTED:
        return "yes", check
    if check["supportStatus"] == "CITATION_ONLY":
        return "none", check
    passage = str(source.get("title", "")) + " " + str(source.get("excerpt", "")) + " " + " ".join(source.get("factEvidence") or [])
    own = _stems(claim)
    shared = len(own & _stems(passage)) / max(1, len(own))
    absent = _plain_numbers(claim) - _plain_numbers(passage)
    foreign = sum(1 for char in claim if char.isalpha() and ord(char) > 0x24F) > 0.5 * max(1, sum(1 for char in claim if char.isalpha()))
    if check["reason"].startswith(("Quoted text", "Negation")):
        return "no", check
    if foreign:
        return ("partly" if not absent else "no"), check
    if absent:
        return "no", check
    return ("yes" if shared >= .6 else "partly" if shared >= .3 else "no"), check


def _plain_numbers(text):
    """The figures of a text without units, separators or list numbers: "₹89,900.00" and "89900" are one figure, and so are
    "३४७५" and "3475" (digits of every script)."""
    out, text = set(), str(text)
    if not text.isascii():
        text = "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in text)
    for value in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", text):
        value = value.replace(",", "").rstrip(".")
        out.add(value.rstrip("0").rstrip(".") if "." in value else value)
    return out


_NAMES = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Z][\w'’-]+")


def best_source(claim, sources, strict=True):
    """The source that supports the claim best, or None. `strict` is for claims the model left uncited: figures or names needed."""
    if strict and not (_plain_numbers(claim) or len(set(_NAMES.findall(claim))) >= 2):
        return None
    own = _stems(claim)
    if len(own) < 3:
        return None
    best, value = None, 0.0
    for source in sources:
        if judge_claim(claim, source)[0] != "yes":
            continue
        passage = _stems(str(source.get("title", "")) + " " + str(source.get("excerpt", "")) + " " + " ".join(source.get("factEvidence") or []))
        shared = len(own & passage) / len(own) - (0.1 if source.get("fetchStatus") == "SEARCH_RESULT_SNIPPET" else 0)
        if shared > value:
            best, value = source, shared
    return best if best is not None and value >= (.7 if strict else .5) else None


MARK = re.compile("\x01(\\d+)\x01")
_MARKS = "(?:\x01\\d+\x01)(?:[ \\t]*(?:vs\\.?|and|&|,|;)?[ \\t]*\x01\\d+\x01)*"
_SENTENCE = re.compile(r"(?<=[.!?।])(?<!\b[A-Z]\.)(?<!\bRs\.)(?<!\bNo\.)(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bSt\.)(?<!\bvs\.)(?<!\bMrs\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bapprox\.)(?<!\betc\.)(?<!^\d\.)(?<!^\d\d\.)[ \t]+(?=[^\s\x01])")
_DROP_MARKS = re.compile("[ \t]*(?:\x01\\d+\x01)+(?:[ \t]+(?=[.,;:!?)]))?")
MARKS_EACH = 3  # marks shown at one place; more read as noise and prove nothing more


def bare(text):
    """A claim as plain words: no marks, Markdown or placeholders."""
    text = re.sub("\x00\\d+\x00", " ", MARK.sub("", str(text)))
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\s+", " ", re.sub(r"^\s*(?:[-*+]|\d{1,2}[.)]|#{1,6}|>)\s+|[*_`~]+", " ", text)).strip()


def place_marks(text, sources):
    """(text, marks, claims): every citation checked, and one mark group written as "[2][3]" at the end of the claim it supports.

    `text` carries the model's citations as \\x01n\\x01, n being the source's number in `sources` (a dict number -> source).
    A citation its own source does not support moves to a source that does, or goes. A sentence with figures or names that
    the model left uncited gets the source that states it. Neighbouring sentences of one paragraph with the same sources
    share the last mark, and a table row has one group, after its last supported value."""
    marks, claims = [], []
    # "(… [1])", "[2] vs [3]" and a mark after the full stop all become marks right before the full stop.
    group = lambda match: "".join("\x01" + n + "\x01" for n in dict.fromkeys(MARK.findall(match.group(0))))
    text = re.sub(r"\([ \t]*(" + _MARKS + r")[ \t]*\)", group, text)
    text = re.sub(_MARKS, group, text)
    text = re.sub("([.!?।])[ \\t]*((?:\x01\\d+\x01)+)(?=\\s|$)", r"\2\1", text)

    def settle(claim, cited, context=""):
        """The numbers that stay for one claim, and how well they support it."""
        # A short claim ("It has 163 floors.") borrows the words before it, never their figures or quotes.
        lead = re.sub(r"[\"“”]|\S*\d\S*", " ", context)
        subject = claim if len(_stems(claim)) >= 3 or not context else lead + " " + claim
        kept, level, how = [], "yes", "cited"
        for number in cited:
            source = sources.get(number)
            if source is None:
                continue
            verdict, check = judge_claim(subject, source)
            if verdict == "none":
                continue
            check = dict(check, verdict=verdict)
            if verdict == "no":
                better = best_source(subject, sources.values(), strict=False)
                moved = next((n for n, row in sources.items() if row is better), None) if better is not None else None
                if moved is None:
                    claims.append(dict(check, action="citation removed", requiresReview=True))
                    continue
                claims.append(dict(judge_claim(subject, better)[1], verdict="yes", action="moved", claimedSourceId=source["id"], requiresReview=False))
                number, verdict, how = moved, "yes", "moved"
            else:
                claims.append(dict(check, action="kept", requiresReview=verdict == "partly" and check["requiresReview"]))
            if number not in kept:
                kept.append(number)
                level = "partly" if verdict == "partly" else level
        if not kept and not cited:
            found = best_source(subject, sources.values())
            if found is not None:
                kept, how = [next(n for n, row in sources.items() if row is found)], "added"
                claims.append(dict(judge_claim(subject, found)[1], verdict="yes", action="added", requiresReview=False))
        return kept[:MARKS_EACH], level, how

    def shown(numbers, level, how, claim):
        marks.append({"sources": list(numbers), "support": level, "how": how, "claim": claim[:200]})
        return "".join(f"[{n}]" for n in numbers)

    out, header, before = [], [], ""
    for line in text.split("\n"):
        plain = line.strip()
        if plain.startswith("|") and plain.count("|") >= 2:
            cells = [cell.strip() for cell in plain.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
                out.append(MARK.sub("", line))
                continue
            if not header:
                header = [bare(cell) for cell in cells]
                out.append(re.sub(r"[ \t]+(?=\|)", " ", MARK.sub("", line)))
                continue
            row, level, how, last = [], "yes", "cited", None
            label = bare(cells[0])
            for index, cell in enumerate(cells):
                cited = [int(n) for n in MARK.findall(cell)]
                value = bare(cell)
                if (index == 0 and not cited) or not re.search(r"\w", value):
                    continue
                # A figure in a cell means something only with its row and column: "Height | Burj Khalifa | 828 m".
                claim = f"{label} {value}" if index else label
                column = header[index] if index < len(header) else ""
                if cited:
                    numbers, this, way = settle(claim, cited, column)
                else:
                    numbers, this, way = settle(f"{column} {claim}", cited)
                    if not numbers and re.search(r"[A-Z]\S*\s+(?:[A-Z]|\d)", label):  # the row names its subject: "Burj Khalifa | 828 m"
                        numbers, this, way = settle(claim, cited)
                for number in numbers:
                    if number not in row:
                        row.append(number)
                if numbers:
                    last = index
                    level = "partly" if this == "partly" else level
                    how = way if way != "cited" else how
            line = re.sub(r"[ \t]{2,}(?=\|)", " ", MARK.sub("", line))
            if row:
                # One group for the row, after the last value a page supports: never beside a "—".
                group = shown(row[:MARKS_EACH], level, how, " | ".join(bare(cell) for cell in cells))
                whole = [_DROP_MARKS.sub("", cell) for cell in cells]
                whole[last] = (whole[last] + " " + group).strip()
                line = line[:len(line) - len(line.lstrip())] + "| " + " | ".join(whole) + " |"
            out.append(line)
            continue
        header = []
        if not plain or re.match(r"#{1,6}\s|\x00\d+\x00$|\$\$|\\\[|-{3,}$", plain):
            out.append(re.sub(r"[ \t]+$", "", MARK.sub("", line)))
            before = bare(plain) if plain.startswith("#") else before
            continue
        if MARK.search(line) and re.fullmatch(r"(?:sources?|references?|citations?|based on)?\W*", bare(line), re.I):
            continue  # a closing "Sources: [1], [2]" says nothing the panel does not
        pieces = _SENTENCE.split(line)
        gaps = [match.group(0) for match in _SENTENCE.finditer(line)] + [""]
        settled = []
        for piece in pieces:
            claim = bare(piece)
            cited = list(dict.fromkeys(int(n) for n in MARK.findall(piece)))
            if plain.endswith(":") and piece is pieces[-1] and not cited:
                settled.append(([], "yes", "cited", claim))  # "The main steps are:" introduces what follows
            else:
                settled.append((*settle(claim, cited, before), claim))
            before = claim or before
        built = []
        for index, piece in enumerate(pieces):
            numbers, level, how, claim = settled[index]
            piece = _DROP_MARKS.sub("", piece)
            follows = settled[index + 1] if index + 1 < len(settled) else None
            if numbers and not (follows and follows[0] == numbers and follows[1] == level):
                body, end = re.match(r"(?s)(.*?)([.!?।:;]*(?:\*{1,3}|_{1,2})?[.!?।:;]*\s*)$", piece).groups()
                piece = body + " " + shown(numbers, level, how, claim) + end
            built.append(piece + gaps[index])
        out.append("".join(built))
    return "\n".join(out), marks, claims


_SHOWN_MARKS = re.compile(r"(?<=[^\s=(\[{,:|])[ \t]+(?:\[\d{1,2}\])+(?=[.!?।:;,*_]*(?:\s|$|\|))")


def strip_marks(text):
    """An answer without its citation marks, for the history the model reads and for speech; code is left alone."""
    parts = re.split(r"(?ms)(^[ \t]*(?:`{3,}|~{3,}).*?(?:^[ \t]*(?:`{3,}|~{3,})[ \t]*$|\Z)|`[^`\n]+`)", str(text or ""))
    return "".join(part if index % 2 else _SHOWN_MARKS.sub("", re.sub(r"(?m)^\*Diagram based on (?:\[\d{1,2}\])+\*\n?", "", part)) for index, part in enumerate(parts))


def cited_source_list(metrics):
    """The pages an answer cites, as lines for an exported conversation; "" for an answer without citation marks."""
    packet = (metrics or {}).get("intelligence") if isinstance(metrics, dict) else None
    marks = ((packet or {}).get("citationValidation") or {}).get("marks") or []
    sources = (packet or {}).get("sources") or []
    used = sorted({n for mark in marks for n in mark.get("sources") or [] if isinstance(n, int) and 0 < n <= len(sources)})
    return "\n".join(f"- [{n}] {sources[n - 1].get('title') or 'Source'}" + (f": {sources[n - 1]['url']}" if sources[n - 1].get("url") else "") for n in used)


def diagram_labels(block):
    """The words a Mermaid drawing shows: the texts in its boxes, on its arrows and in its messages."""
    labels = []
    for line in str(block).split("\n")[1:]:
        line = line.strip()
        if re.match(r"(?:%%|```|~~~|classDef|class |style |linkStyle|end$|subgraph$|autonumber|direction)", line):
            continue
        found = re.findall(r"(?:\[+|\{+|\(+|\|)\s*[\"/]?([^\[\]{}()|\"]{3,}?)[\"/]?\s*(?:\]+|\}+|\)+|\|)", line)
        if re.search(r"->>|-->>|-\)|--\)|-x\b", line) and ":" in line:
            found.append(line.split(":", 1)[1])
        found += re.findall(r"^(?:participant|actor)\s+\w+\s+as\s+(.+)$", line)
        labels += [re.sub(r"<br\s*/?>", " ", label).strip() for label in found]
    return list(dict.fromkeys(label for label in labels if re.search(r"[^\W\d_]{3}", label)))


def check_diagram(block, sources):
    """{'labels', 'matched', 'unmatched', 'sources'}: which texts of the drawing the pages read support, and which pages do."""
    labels = [label for label in diagram_labels(block) if _stems(label)]
    counts, unmatched = {}, []
    for label in labels:
        own, hit = _stems(label), False
        for number, source in sources.items():
            passage = str(source.get("title", "")) + " " + str(source.get("excerpt", ""))
            if len(own & _stems(passage)) / len(own) >= .6 and not _plain_numbers(re.sub(r"^\d+[.)]?\s+", "", label)) - _plain_numbers(passage):
                counts[number] = counts.get(number, 0) + 1
                hit = True
        if not hit:
            unmatched.append(label)
    # The fewest pages that cover the drawing best, not every page that shares a word with it.
    best = [number for number, count in sorted(counts.items(), key=lambda row: (-row[1], row[0])) if count >= max(2, len(labels) // 3)][:MARKS_EACH]
    return {"labels": len(labels), "matched": len(labels) - len(unmatched), "unmatched": unmatched[:8], "sources": best}


# ---------------------------------------------------------------------------------------------------------------
# "The last five World Cups", "the last three presidents". The model counted the years from its memory, left one out or wrote the
# winner of another year beside it (unseen question sets 2026-12-04). The lists on the pages read have them: their rows are
# counted back from today here, and the model gets exactly those rows.
_FEW = "two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|[2-9]|1\\d|20"
_FEW_NUMBERS = {word: number for number, word in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
_LAST_FEW = re.compile(rf"\b(?:last|latest|(?:most\s+)?recent|past|previous)\s+(?P<count>{_FEW})\s+(?!(?:years?|months?|weeks?|days?|hours?|minutes?|seconds?|decades?|centur\w+|lines?|messages?|chapters?|digits?|words?|pages?|times?|seasons?\b(?!\s+of)|editions?\b(?!\s+of))\b)"
                       r"(?P<thing>[\w'’&.-]+(?:\s+(?!(?:with|and|including|showing|listing|as|who|that|which|were|was|are|is|please|(?:by|for|from|to|in)(?!\s+(?:the\s+)?(?-i:[A-Z])(?!nglish\b|indi\b|arathi\b|panish\b|rench\b|erman\b)))\b)[\w'’&.-]+){0,7})", re.I)
_LAST_YEARS = re.compile(rf"^(?P<thing>.{{3,160}}?)\s+(?:in|over|during|for|from|of|within)\s+(?:each\s+of\s+)?the\s+(?:last|past)\s+(?P<count>{_FEW})\s+(?:years|seasons|editions)\b", re.I | re.S)
_LEAD = re.compile(r"^(?:please|can you|could you|tell me|show me|show|give me|give|make me|make|create|list|name|find|look up|search(?: the web)?(?: for)?|a|an|the|all|table of|table with|(?:winners?|champions?|hosts?|list) of|who|whom|what|which|whose|how|when|where|and|"
                   r"has|have|had|did|does|do|was|were|is|are|won|win|hosted|led|been|team|teams|country|countries|player|players|person|people|much|many)\b[\s,:]*", re.I)


_SINCE = re.compile(r"\s+since\s+((?:19|20)\d\d)\b(?!\s*[-–]|\s+(?:to|until|till)\b)", re.I)
_SINCE_YEARS = re.compile(_LAST_YEARS.pattern.replace(f"(?P<count>{_FEW})", r"(?P<count>\d{1,3})"), re.I | re.S)
_AT_LEAST = re.compile(r"\s+(?:(?:of|with|having)\s+)?(?:an?\s+)?(?:(?P<what>[a-z]+)\s+(?:of\s+)?)?(?:(?P<n1>\d+(?:\.\d+)?)\s*(?:\+|or\s+(?:more|higher|greater|above|over|bigger|larger|stronger))"
                       r"|(?:at\s+least|above|over|more\s+than|greater\s+than)\s+(?P<n2>\d+(?:\.\d+)?))", re.I)


def at_least(query):
    """The condition on what is counted: ("magnitude", 8.5) for "earthquakes of magnitude 8.5 or more", else None."""
    found = _AT_LEAST.search(" ".join(str(query or "").split()))
    return ((found.group("what") or "").casefold(), float(found.group("n1") or found.group("n2"))) if found and found.group("what") else None


def counted_back(query):
    """What "the last five …" counts, how many, and whether they are years: ("men's football World Cups", 5, False); ('', 0, False) otherwise."""
    query = " ".join(str(query or "").split())
    found = _LAST_FEW.search(query); years = False
    if not found:
        found = next((hit for part in re.split(r"(?<=[.!?:])\s+(?=[A-Z])", query)[::-1] if (hit := _LAST_YEARS.search(part))), None); years = bool(found)
    if not found and (since := _SINCE.search(query)) and 0 < (span := time.localtime().tm_year - int(since.group(1)) + 1) < 200:
        said = query[:since.start()] + f" in the last {span} years" + query[since.end():]
        found = next((hit for part in re.split(r"(?<=[.!?:])\s+(?=[A-Z])", said)[::-1] if (hit := _SINCE_YEARS.search(part))), None); years = bool(found)
    if not found:
        return "", 0, False
    thing = found.group("thing")
    if (condition := _AT_LEAST.search(thing)) and condition.group("what"):
        thing = thing[:condition.start()]  # "earthquakes of magnitude 8.5 or more": the list is of earthquakes
    while years and (shorter := _LEAD.sub("", thing)) != thing:
        thing = shorter
    thing = re.sub(r"\s+(?:change[ds]?|grown?|grew|develop(?:ed)?|evolved?|been|won|win|performed)$", "", thing).strip(" .,:'’-"); word = found.group("count").casefold()
    return (thing, _FEW_NUMBERS.get(word) or int(word), years) if thing else ("", 0, False)


_YEAR = r"(?:1[4-9]|20)\d\d"
_MONTH = "(?:" + "|".join(name[:3] + ("(?:" + name[3:] + ")?" if name[3:] else "") for name in _MONTH_NAMES) + r"|sept)\.?"
_DAYS = re.compile(rf"(?<![\d/.,])(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m1>{_MONTH})(?![a-z])(?:,?\s+(?P<y1>{_YEAR})\b)?|\b(?P<m2>{_MONTH})\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)(?:\s*[–-]\s*\d{{1,2}}(?!\d))?(?:,?\s+(?P<y2>{_YEAR})\b)?"
                   rf"|\b(?P<y3>{_YEAR})-(?P<m3>\d\d)(?:-(?P<d3>\d\d))?\b|\b(?P<m4>{_MONTH}),?\s+(?P<y4>{_YEAR})\b|(?<![\d,.$€£₹#+-])(?P<y5>{_YEAR})(?![\d%]|[,.]\d|\s*(?:km|mm|kg|m|mi|ft|mAh|metres|meters|seats)\b)", re.I)


def _days(text, year=0):
    """The dates in a table cell as (year, month, day), 0 for what it does not say. "26 July – 11 August 2024" gives both days in 2024."""
    found = []
    for match in _DAYS.finditer(str(text)):
        got = {key: value for key, value in match.groupdict().items() if value}
        month = next((value for key, value in got.items() if key[0] == "m"), "")
        found.append([int(next((value for key, value in got.items() if key[0] == "y"), 0)), int(month) if month.isdigit() else _MONTH_NAMES.index(next(name for name in _MONTH_NAMES if name[:3] == month[:3].lower())) + 1 if month else 0,
                      int(next((value for key, value in got.items() if key[0] == "d"), 0))])
    later = year
    for day in reversed(found):
        later = day[0] = day[0] or later
    return [tuple(day) for day in found if day[0]]


# Columns that say when a row took place, and dates that say something else about it.
_WHEN = re.compile(r"\b(?:years?|seasons?|editions?|dates?|held|releas\w+|opened|opening|closing|took office|terms?|start\w*|began|begin\w*|from|since|launch\w*|first flight|premi\w+|aired|ceremony|published|pontificate|reign|tenure|timespan|"
                   r"announced|in office|appointed|inaugurat\w+|elected|games|completed|finished)\b", re.I)
_OTHER_WHEN = re.compile(r"\b(?:born|birth|died|death|age|lifespan|end|ended|left|until|support\w*|discontinued|unsupported|founded|established|first (?:appearance|title|win|award\w*)|last (?:appearance|title|win)|streak|most recent|previous|next|per|latest|"
                         r"election|mandate|duration|time in office|patch)\b", re.I)
_OPEN = re.compile(r"\W*(?:TBA|TBC|TBD|to be (?:announced|confirmed|decided|determined|played|held)|upcoming|scheduled|future (?:event|season)|not yet \w+|in progress|ongoing|planned)\b.{0,40}", re.I)
_VACANT = re.compile(r"\W*(?:(?:the\s+)?(?:office|post|seat|position|title)\s+)?(?:vacan(?:t|cy)|president['’]s\s+rule|governor['’]s\s+rule|interregnum)\b", re.I)
# "Vice-Chancellor of …" is another list than the chancellors, unless the request says so too
_DEPUTIES = re.compile(r"\b(?:vice|deputy|shadow|lieutenant)\b", re.I)
_NOW = re.compile(r"\((?:ongoing|in progress|underway|unfinished)\)", re.I)
_NOT_HELD = re.compile(r"\W*(?:(?:the\s+)?(?:\w+\s+){0,3}(?:was\s+|were\s+)?(?:not\s+(?:held|awarded|played|contested)|cancel+ed|annulled)|no\s+(?:competition|contest|awards?|tournament|race|event|edition|prize|championships?|series|season|games)\b|void\b).*", re.I)
_UPCOMING_GROUP = re.compile(r"\b(?:upcoming|future|planned|scheduled|cancel+ed|bids?|unreleased|not held|proposed|in development)\b", re.I)
_PLACES = re.compile(r"\b(?:rank|place|position|pos|standing)\b", re.I)
_ASIDE = re.compile(r"\b(?:refs?|references?|notes?|image|portrait|attendance|api|cabinet|votes?|margin|source)\b", re.I)
# Another kind of the same event: not asked for, not wanted.
_OTHER_KIND = frozenset("women woman youth junior winter summer paralympic para club indoor beach wheelchair blind amateur unofficial under girl boy men ladies gentlemen esport virtual".split())
_PLAIN = frozenset("undisputed reigning former current previous different consecutive overall elected the edition winner champion championship winning result title award race season final tournament event game of last one ever held main official version model".split())  # words that name no subject
_SAME = {name: tuple(frozenset(one.split("+")) for one in others.split()) for name, others in {
    "men": "gentlemen male man", "gentlemen": "men male", "women": "ladies female lady woman", "ladies": "women female", "film": "movie", "movie": "film", "oscar": "academy+award", "us": "united+state usa american", "usa": "united+state american",
    "american": "united+state usa", "america": "united+state", "uk": "united+kingdom british britain", "british": "united+kingdom britain uk", "britain": "united+kingdom british", "un": "united+nation", "eu": "european+union", "french": "france", "spanish": "spain",
    "dutch": "netherland", "swiss": "switzerland", "greek": "greece", "polish": "poland", "danish": "denmark", "irish": "ireland", "finnish": "finland", "welsh": "wale", "english": "england", "football": "soccer fifa", "soccer": "football fifa", "gp": "grand+prix",
    "pm": "prime+minister", "f1": "formula", "laureate": "winner prize", "prize": "laureate award", "award": "prize", "leader": "president minister", "single": "singles", "singles": "single", "olympic": "olympics", "olympics": "olympic", "ceo": "chief+executive",
    "climate": "cop", "cop": "climate", "conference": "summit cop", "summit": "conference meeting", "model": "generation", "release": "version", "version": "release", "state": "kingdom"}.items()}


def _terms(text):
    """The words of a text as stems, names with a digit too: "G20", "F1"."""
    text = re.sub(r"['’]s\b", "", str(text)).replace("’", "'")
    return {word for word in _stems(text) if len(word) > 1} | {word.casefold() for word in re.findall(r"\b(?=\w*\d)(?=\w*[A-Za-z])\w{2,8}\b", text)}


def _named(word, there, letters=""):
    """Whether a word of the request, or another name of the same thing, is among `there`: "men's" as "gentlemen's", "Indian" as "India"."""
    return (word in there or any(other <= there for other in _SAME.get(word, ())) or 2 <= len(word) <= 5 and word in letters
            or len(word) > 5 and word.endswith(("an", "ese", "ish")) and any(other[:4] == word[:4] for other in there))


def _subject(thing):
    """The words that name what is counted: "Champions League finals" is about the Champions League, not about finals."""
    order = [next(iter(_terms(word)), "") for word in re.findall(r"[\w'’]+", str(thing))]; own = {word for word in order if word and word not in _PLAIN}
    return own | {before for before, word in zip(order, order[1:]) if word in own and before in _PLAIN - {"the", "of", "last", "one"}}


def _series(tables):
    """The tables of a page, and those of one shape that follow each other under one heading (a list by decades) joined to one."""
    out, run = list(tables), []
    for table in [*tables, None]:
        shape = (table["heading"].rpartition(" – ")[0], next((column for _, cells in table["rows"] for column, _ in cells), "")) if table else None
        if run and shape and shape[0] and shape == run[0][0]:
            run.append((shape, table))
            continue
        if len(run) > 1:
            out.append({"caption": "", "heading": run[0][0][0], "rows": [row for _, part in run for row in part["rows"]], "joined": True})
        run = [(shape, table)] if table else []
    return out


def table_editions(table, today, kinds=frozenset(), ranked=False):
    """The finished editions in a table, the newest first: [{'name', 'year', 'when', 'rows': [cells]}]; [] when its rows are no list in time.

    today: (year, month, day). Later, open and cancelled ones are left out, and the rows of one edition stay together. kinds: words of
    the request that name a column only some rows have ("Winter" in the list of all Olympic cities)."""
    body, group = [], ""
    for name, cells in table["rows"]:
        if cells:
            body.append((name, cells, group))
        elif name:
            group = name
    columns = {}
    for _, cells, _ in body:
        for column in dict.fromkeys(column for column, _ in cells):
            columns[column] = columns.get(column, 0) + 1
    only = [column for column, number in columns.items() if _stems(column) & kinds and len(_stems(column)) == 1 and number < .9 * len(body)]
    if only:
        body = [row for row in body if any(column in only for column, _ in row[1])]
    if len(body) < 2:
        return []
    typical = sorted(len(cells) for _, cells, _ in body)[len(body) // 2]
    when_columns = {column for column in columns if _WHEN.search(column) and not _OTHER_WHEN.search(column)}
    found = []; dated = 0
    for name, cells, group in body:
        values = [value for _, value in cells]
        first = re.match(rf"\W*({_YEAR})(?:\s*[/–-]\s*(\d{{2,4}}))?(?!\d|-\d)", name)
        year = int(first.group(1)) if first else 0
        dates = [day for column, value in cells if column in when_columns for day in _days(value, year)] or _days(name)
        if not year and not dates:
            continue
        exact = [day for day in dates if day[1] and (not year or 0 <= day[0] - year <= 2)]  # "2020, held in 2021" happened in 2021
        dated += bool(exact); start = exact[0] if exact else (year, 0, 0) if year else dates[0]
        end = exact[-1] if exact and (exact[-1][0] - start[0]) * 12 + exact[-1][1] - start[1] in range(0, 4) else start
        ends = int(str(year)[:4 - len(first.group(2))] + first.group(2)) if first and first.group(2) and not exact else end[0]
        undone = len(values) if any(_NOW.search(value) for value in values) else sum(1 for value in values if _OPEN.fullmatch(value)); skipped = sum(1 for value in values if _NOT_HELD.fullmatch(value))
        if (end > tuple(today) or ends > today[0] or _UPCOMING_GROUP.search(group) or skipped >= max(1, len(values) / 2)
                or undone and (undone >= len(values) / 2 or start[0] >= today[0] - 1) or start[0] == today[0] and not exact and len(cells) <= .6 * typical):
            continue
        if _VACANT.match(name or "") or any(_VACANT.match(value) and not re.search(r"deputy|vice|lieutenant|constituency|runner|second", column, re.I) for column, value in cells):
            continue  # nobody held the office then (live run 2026-12-05: "a vacancy" was counted as a chief minister)
        shown = name or values[0]
        plain = not name or re.fullmatch(r"\W*(?:\d{1,3}(?:st|nd|rd|th)?|[IVXLC]+)\W*", name)
        if plain and not year:  # "23", "LX" or "267": the year or the name in the row says more
            shown = (next((value for column, value in cells if column in when_columns and re.fullmatch(rf"\W*{_YEAR}(?:\s*[/–-]\s*\d{{2,4}})?\W*", value)), "")
                     or next((value[:60] for column, value in cells if "name" in _stems(column)), "") or shown)
        found.append({"name": shown.strip(" †‡*§#^◊~–-")[:120], "year": year or start[0], "when": start, "cells": cells})
    if len(found) < 2 or len(found) < .4 * len(body):
        return []
    order = [row["when"][0] for row in found]
    rising, falling = (sum(test(a, b) for a, b in zip(order, order[1:])) for test in (lambda a, b: a <= b, lambda a, b: a >= b))
    if not ranked and max(rising, falling) < .9 * (len(order) - 1) or len(set(order)) < 2:
        return []  # a ranking, not a list in time (unless a condition picks from it: "magnitude 8.5 or more" on the largest earthquakes)
    if falling > rising:
        found.reverse()
    groups = []
    for row in sorted(found, key=lambda row: row["when"]):
        if groups and groups[-1]["name"] == row["name"]:
            groups[-1]["rows"].append(row["cells"])
        else:
            groups.append({"name": row["name"], "year": row["year"], "when": row["when"], "rows": [row["cells"]]})
    sizes = sorted(len(group["rows"]) for group in groups)
    if re.search(r"\b(?:nominees?|nominations?|shortlist\w*|finalists?|runners-up)\b", table["caption"] + " " + table["heading"], re.I) or any(_PLACES.search(column) for column in columns):
        for group in groups:
            group["rows"] = group["rows"][:1]  # the winner stands first
    elif sizes[len(sizes) // 2] > 4:
        return []
    return groups[::-1] if len({group["name"] for group in groups}) >= (.4 if dated >= .8 * len(found) else .8) * len(groups) else []


# What a request asks of each edition, with the names lists use for it.
_ASKED_AS = {"winner": "champion winning winner won laureate cyclist driver recipient player film author", "won": "champion winning winner laureate recipient player cyclist driver film author", "champion": "winner winning champion driver player team", "host": "host",
             "city": "city host location venue", "country": "country host nation", "runner": "runner losing finalist second opponent", "loser": "losing runner", "score": "score result", "director": "director", "directed": "director", "topped": "top nation leading", "led": "top nation leading",
             "medal": "gold top nation", "release": "release released date year", "actor": "actor starring", "team": "team club constructor", "took": "term office start", "term": "term office", "party": "party political", "where": "city host venue location country birth", "when": "date year term start"}
_WHO = frozenset("name player driver cyclist film title author team club country artist song laureate recipient person president minister".split())
_NOT_ASKED = frozenset("last latest recent past previous two three four five six seven eight nine ten eleven twelve table make list give show me their its them source use using web search look find please world put tell name compare who and edition award race season tournament event game final".split())


def _asked(query, thing):
    """The words of the request that name what is wanted of each edition ("score", "host", "where")."""
    own = _stems(query) - _terms(thing) - _ASKING - _NOT_ASKED
    return own | {word for word in ("where", "when") if re.search(rf"\b{word}\b", str(query), re.I)}


def _columns(rows):
    """The words that name the columns of these rows; "Teams: 10" names no team."""
    naming = {}
    for cells in rows:
        for column, value in cells:
            naming[column] = naming.get(column) or bool(re.search(r"[^\W\d_]{3}", value))
    return set().union(*(_terms(column) if named else _terms(column) - _WHO for column, named in naming.items()))


def _had(own, columns, about=frozenset()):
    """Which of the asked things a list with these column names states; a list of winners names the winner in its first column."""
    had = {word for word in own if word in about or ({word} | set(_ASKED_AS.get(word, "").split())) & columns}
    return had | ({"winner", "won", "champion"} & own if columns & _WHO else set())


def _list_fit(query, thing, title, intro, table):
    """(how well a table fits the request, how much of its subject the title, caption and heading name); (0, 0) when a word of it is nowhere."""
    subject = _subject(thing); place = _terms(table["caption"] + " " + table["heading"]); about = place | _terms(title)
    names = {column for _, cells in table["rows"][:40] for column, _ in cells}; columns = _columns(cells for _, cells in table["rows"][:40])
    near = about | _terms(intro) | columns; said = _terms(query)
    letters = "".join(word[0] for word in re.findall(r"\b[A-Z][A-Za-z]+", f"{title} {table['caption']} {table['heading']} {intro[:400]}")).casefold()
    if not subject or not all(_named(word, about | columns if word in _OTHER_KIND - {"men", "gentlemen"} else near, letters) for word in subject):
        return 0.0, 0.0
    covered = sum(1 if _named(word, about, letters) else .3 for word in subject) / len(subject); own = _asked(query, thing)
    other = {word for word in _OTHER_KIND & about if not _named(word, said)}
    return (3 * covered + .8 * (len(_had(own, columns)) / len(own) if own else .5) + .02 * min(6, len(names)) + .5 * (len(place & (said | _terms(title))) / len(place) if place else 0)
            + .8 * bool((own - columns - _PLAIN) & about) - 1.5 * bool(other)), covered


def last_editions(query, pages, today):
    """The last few editions the request counts, from the list that fits it best on the pages read, or None.

    pages: [(key, title, text, tables)]. Returns {'thing', 'count', 'key', 'title', 'caption', 'editions', 'asked', 'lacking', 'unsure', 'extra'}: `lacking` are asked
    things the list has no column for, `unsure` other words of the request it does not name; `extra` is another list with the same editions that has some of them."""
    thing, count, years = counted_back(query)
    if not thing:
        return None
    subject = _subject(thing); own = _asked(query, thing); found = []; condition = at_least(query); said = {word.casefold() for word in _DEPUTIES.findall(query)}
    for key, title, text, tables in pages:
        for index, table in enumerate(_series(tables)):
            if {word.casefold() for word in _DEPUTIES.findall(f"{title} {table['caption']} {table['heading']}")} - said:
                continue  # the vice-chancellors were given as the chancellors (live run 2026-12-05)
            fit, covered = _list_fit(query, thing, title, text[:1500], table)
            editions = table_editions(table, today, subject, ranked=bool(condition)) if fit else []
            if len({column for edition in editions for cells in edition["rows"] for column, _ in cells}) < 2 and any(len(cells) > 1 for edition in editions for cells in edition["rows"]):
                continue  # one heading over every cell: a grid ("Solar eclipse series sets"), not a list (unseen set 2026-12-12)
            editions = _of_kind(editions, thing)
            if editions and condition:  # only the rows that meet it, newest first (a list by size is not in time order)
                kept = [edition for edition in editions if (value := _measure(edition, condition[0])) is not None]
                editions = sorted((edition for edition in kept if _measure(edition, condition[0]) >= condition[1]), key=lambda edition: edition["when"], reverse=True) if kept else editions
            if len(editions) < min(count, 3):
                continue
            steps = sorted(a["when"][0] - b["when"][0] for a, b in zip(editions[:12], editions[1:13])); step = max(1, steps[len(steps) // 2])
            chosen = [edition for edition in editions if edition["when"][0] > today[0] - count] if years and step > 1 else editions[:count]
            if chosen:
                found.append({"fit": fit - .6 * (len(editions) < count) - .02 * min(index, 20) + .2 * bool(editions[0]["when"][1]), "covered": covered, "stale": today[0] - editions[0]["when"][0] > 1.6 * step + 1, "key": key, "title": title,
                              "caption": table["caption"] or table["heading"], "columns": _columns(cells for edition in chosen for cells in edition["rows"]), "editions": chosen, "years": {edition["when"][0] for edition in editions}})
    for row in found:
        # A list that ends years before another one of the same subject is a special one ("discrepancies between …", a first era).
        newest = max(other["editions"][0]["when"][0] for other in found if other["covered"] >= row["covered"])
        row["score"] = row["fit"] - 2.5 * row["stale"] - 1.5 * (row["editions"][0]["when"][0] < min(newest, today[0] - 1))
        # The "Best Director" list has films too, but "Best Picture" was asked (live run 2026-12-05).
        row["score"] -= 3 * max(0, max(other["covered"] for other in found) - row["covered"])
        # "Champions' results in another cup" has only some of them: another list of the same subject knows more in between.
        own_years = [edition["when"][0] for edition in row["editions"]]
        if any(other["covered"] >= row["covered"] - .05 and sum(min(own_years) < year < max(own_years) and year not in own_years for year in other["years"]) > 1
               and sum(year in other["years"] for year in own_years) >= .7 * len(own_years) for other in found):
            row["score"] -= 1.5
    found.sort(key=lambda row: -row["score"])
    if not found or found[0]["score"] < 2.2:
        return None
    best = found[0]; about = _terms(best["title"] + " " + best["caption"])
    lacking = {word for word in own if word in _ASKED_AS} - _had(own, best["columns"], about); years = {edition["year"] for edition in best["editions"]}
    extra = next((row for row in found[1:] if row["covered"] >= max(.7, best["covered"] - .05) and row["score"] >= 2 and lacking & _had(own, row["columns"]) and len(years & {edition["year"] for edition in row["editions"]}) >= len(years) - 1), None)
    text = next(text for key, _, text, _ in pages if key == best["key"])
    marks = {mark: meaning.strip() for mark, meaning in re.findall(r"(?m)^\s*([†‡*§#^◊~])\s*[:–—-]?\s*(\S.{3,69})$", text)}
    return {"thing": thing, "count": len(best["editions"]), **{name: best[name] for name in ("key", "title", "caption", "editions", "score")}, "asked": sorted(own), "marks": marks,
            "lacking": sorted(lacking - (_had(own, extra["columns"]) if extra else set())), "unsure": sorted(own - set(_ASKED_AS) - _had(own, best["columns"], about)),
            "extra": {**{name: extra[name] for name in ("key", "title", "caption", "editions")}, "adds": sorted(lacking & _had(own, extra["columns"]))} if extra else None}


def edition_line(edition, asked, marks=None, room=330, only=None):
    """One edition as a line: "2022 — Winners: Argentina; Score: 3–3; …", what the request asks first. Several rows of one are joined.

    marks: what "†" beside a score means on that page. only: the words of the columns wanted."""
    columns = {}; wanted = set(asked).union(*(_ASKED_AS[word].split() for word in asked if word in _ASKED_AS))
    for cells in edition["rows"][:5]:
        seen = {}
        for column, value in cells:
            mark = re.search(r"\s*([†‡*§#^◊~])\W*$", value)
            if mark:
                value = value[:mark.start()] + (f" ({marks[mark.group(1)]})" if re.search(r"\d\W*$", value[:mark.start()]) and marks and mark.group(1) in marks else "")
            seen[column] = seen.get(column, 0) + 1; column = column if seen[column] == 1 else f"{column} ({seen[column]})"
            if value and value not in columns.setdefault(column, []):
                columns[column].append(value)
    if only is not None:
        columns = {column: values for column, values in columns.items() if _stems(column) & only}
    line = ""
    for column in sorted(columns, key=lambda column: (not wanted & _stems(column), bool(_ASIDE.search(column)))):
        values = [value if len(value) <= 110 else value[:110].rsplit(" ", 1)[0] + " …" for value in columns[column][:4]]
        if edition["name"] in values and len(values) == 1:
            continue
        piece = (column + ": " if column else "") + " / ".join(values)
        if line and len(line) + len(piece) > room and not wanted & _stems(column) or len(line) + len(piece) > 2 * room:
            continue
        line += ("; " if line else "") + piece
    return edition["name"] + " — " + line if line else edition["name"]


def list_pages(query, rows):
    """The addresses of search results that may hold the list the request counts back on, the most fitting title first.

    "List of …" and the event's own article are; an article about one edition ("2026 World Cup") or another kind of the event is not."""
    subject = _subject(counted_back(query)[0]); said = _terms(query); found = {}
    for row in rows:
        title = str(row.get("title", "")); about = _terms(title)
        letters = "".join(word[0] for word in re.findall(r"\b[A-Z][A-Za-z]+", title)).casefold()
        covered = sum(_named(word, about, letters) for word in subject) / max(1, len(subject))
        if covered >= .5 and not re.search(_YEAR, title) and not any(not _named(word, said) for word in _OTHER_KIND & about):
            more = [word for word in about - subject - _PLAIN - {"list"} if not any(_named(own, {word}) for own in subject)]
            found.setdefault(row["url"], covered + .15 * bool(re.match(r"lists? of\b", title, re.I)) - .2 * min(2, len(more)))
    return sorted(found, key=lambda url: -found[url])


def edition_note(found, numbers, day, room=3400):
    """The editions the request counts, one line each with the things it asks for first, to stand beside the request.

    found: last_editions(). numbers: source id -> its number in the evidence. day: today in words."""
    if not found or found["key"] not in numbers:
        return ""
    each = max(110, min(330, room // len(found["editions"]))); extra = found["extra"] if found["extra"] and found["extra"]["key"] in numbers else None
    only = set().union(*({word} | set(_ASKED_AS.get(word, "").split()) for word in extra["adds"])) if extra else set()
    lines = []
    for place, edition in enumerate(found["editions"], 1):
        line = f"{place}. {edition_line(edition, found['asked'], found['marks'], each)} (source {numbers[found['key']]})"
        other = next((row for row in extra["editions"] if row["year"] == edition["year"]), None) if extra else None
        added = edition_line(other, found["asked"], room=160, only=only).partition(" — ")[2] if other else ""
        lines.append(line + (f"; {added} (source {numbers[extra['key']]})" if added else ""))
    text, _ = without_instructions("\n".join(lines)); count = len(found["editions"])
    return (f'\nCounted back from today ({day}), these are the last {count} for "{found["thing"]}", taken from the list in source {numbers[found["key"]]}, the newest first:\n{text}\n'
            f"The answer covers exactly these {count}, each with the values of its own line: none is left out, none from another year is added. What a line does not say may come from another source "
            "that names the same one; where none says it, write “—”.")


def _of_kind(editions, thing):
    """"total solar eclipses" on a list of all eclipses: only the rows whose Type is "Total"."""
    said = {word.casefold() for word in re.findall(r"[A-Za-z]+", thing)}
    for column in dict.fromkeys(column for edition in editions for cells in edition["rows"] for column, _ in cells):
        if not re.search(r"\b(?:type|kind|class|category|format|nature)\b", column, re.I):
            continue
        firsts = [next(((re.findall(r"[A-Za-z]+", value) or [""])[0].casefold() for cells in edition["rows"] for name, value in cells if name == column), "") for edition in editions]
        hit = said & set(firsts)
        if len(hit) == 1 and 1 < len(set(firsts)) <= 8:
            word = hit.pop(); return [edition for edition, first in zip(editions, firsts) if first == word]
    return editions


def _measure(edition, what):
    """The number in the column named like `what` ("Magnitude: 8.8 Mw" -> 8.8), else None."""
    for cells in edition["rows"]:
        for column, value in cells:
            if what[:5] in column.casefold() and (number := re.search(r"\d+(?:\.\d+)?", value)):
                return float(number.group(0))
    return None


def _cells(line):
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", re.sub(r"^\s*\||\|\s*$", "", line))]


def _plain(text):
    text = unicodedata.normalize("NFKD", str(text)); return " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in text if not unicodedata.combining(c))).casefold().split())


def _agrees(cell, values):
    """Whether a cell names one of the values (a shared word of 3+ letters: "Merz" and "Friedrich Merz")."""
    own = {word for word in _plain(re.sub(r"\[[^\]]*\]", "", cell)).split() if len(word) > 2}
    return any(own & {word for word in _plain(value).split() if len(word) > 2} for value in values)


_NOT_COMPARED = re.compile(r"\b(?:year|date|edition|season|no|number|score|result|time|record|notes?|sources?|citations?|references?|age|term|tenure|days?|duration|length|attendance|venue|stadium|location|city)\b", re.I)


def check_counted(answer, editions, mark="", more=False):
    """The model's table of "the last N …" checked row by row against the list counted back on (live runs 2026-12-05: a
    wrong film for 2021, the 2028 and 2032 Games added). A row of a year that is not counted goes when the table has more
    rows than were asked; a name that is none of its edition's values becomes the list's value; a counted year with no row
    is added from the list. Returns (answer, changes)."""
    if not editions:
        return answer, []
    answer, changes = _one_winner(str(answer), editions)
    if "|" not in answer:
        return answer, changes
    years = {}
    for edition in editions:
        for year in {edition["year"], edition["when"][0]}:
            years.setdefault(year, edition)
    lines = str(answer).split("\n"); out = []; at = 0; before = len(changes)
    while at < len(lines):
        if not (lines[at].lstrip().startswith("|") and at + 1 < len(lines) and re.fullmatch(r"\s*\|?[\s:|-]*-[\s:|-]*", lines[at + 1])):
            out.append(lines[at]); at += 1; continue
        end = at + 2
        while end < len(lines) and lines[end].lstrip().startswith("|"):
            end += 1
        head = _cells(lines[at]); body = [_cells(line) for line in lines[at + 2:end]]; rows = []; seen = []
        dated = [(row, [int(year) for cell in row[:2] for year in re.findall(r"\b(?:19|20)\d\d\b", cell)]) for row in body]
        if sum(bool(found) for _, found in dated) < 2 or any(len(row) != len(head) for row in body):
            out += lines[at:end]; at = end; continue
        for row, found in dated:
            edition = next((years[year] for year in found if year in years), None)
            if edition is None:
                if found and not more and len(body) > len(editions):
                    changes.append({"spec": "row of another year", "was": " | ".join(row)[:120], "now": "removed"}); continue
                rows.append(row); continue
            seen.append(edition); values = [value for cells in edition["rows"] for _, value in cells] + [edition["name"]]
            for index, (name, cell) in enumerate(zip(head, row)):
                if _NOT_COMPARED.search(name) or not re.search(r"[A-Za-z]{3}", cell) or re.search(r"\d", re.sub(r"\[[^\]]*\]", "", cell)) or _agrees(cell, values):
                    continue
                want = _value_for(name, edition)
                if want and not re.search(r"\d", want):
                    row[index] = want + (f" [{mark}]" if mark else "")
                    changes.append({"spec": name, "was": cell[:80], "now": want[:80]})
            rows.append(row)
        for edition in editions:
            if edition not in seen:
                made = [str(edition["year"]) if re.search(r"year|edition|season", name, re.I) else (_value_for(name, edition) or "—") for name in head]
                if sum(cell != "—" for cell in made) >= max(2, len(head) // 2):
                    made[-1] += f" [{mark}]" if mark else ""; rows.append(made); changes.append({"spec": "missing year", "was": "", "now": str(edition["year"])})
        newest_first = [found[0] for _, found in dated if found]
        if len(newest_first) > 1 and newest_first[0] != newest_first[-1]:
            first = lambda row: max([int(year) for cell in row[:2] for year in re.findall(r"\b(?:19|20)\d\d\b", cell)] or [0])
            rows.sort(key=first, reverse=newest_first[0] > newest_first[-1])
        out += [lines[at], lines[at + 1]] + ["| " + " | ".join(row) + " |" for row in rows]; at = end
    return ("\n".join(out), changes) if len(changes) > before else (answer, changes)


_ALL_WON = re.compile(r"(?:(?<=^)|(?<=\n)|(?<=[.!?]\s))(?P<who>[A-Z][^.!?\n|]{1,60}?)\s+(?:has\s+|have\s+)?won\s+(?:each\s+of\s+|all\s+(?:of\s+)?)?(?:the\s+|all\s+)?"
                      r"(?:(?:last|past|previous|most\s+recent)\s+)?(?P<n>two|three|four|five|six|seven|eight|nine|ten|\d{1,2})\b[^.!?\n]*[.!?]?[ \t]*")


def _one_winner(answer, editions):
    """"Paris Saint-Germain won the last four finals" when the list has two other winners (unseen set 2026-12-12): such a
    sentence goes; the rows after it name each winner."""
    winners = [_value_for("winner", edition) for edition in editions]
    if not all(winners):
        return answer, []
    changes = []
    def judge(found):
        count = _FEW_NUMBERS.get(found.group("n").casefold()) or int(found.group("n")) if found.group("n").isdigit() or found.group("n").casefold() in _FEW_NUMBERS else 0
        if count != len(editions) or all(_agrees(found.group("who"), [winner]) for winner in winners):
            return found.group(0)
        changes.append({"spec": "one winner for all", "was": found.group(0).strip()[:120], "now": "removed"}); return ""
    return _ALL_WON.sub(judge, answer), changes


def _value_for(name, edition):
    """The edition's value for one column of the model's table: "Winner" finds "Final Champions", "Host" finds "Hosts"."""
    words = _terms(name); wanted = words.union(*(_ASKED_AS[word].split() for word in words if word in _ASKED_AS))
    best = (0, "")
    for cells in edition["rows"]:
        for column, value in cells:
            score = len(wanted & _terms(column))
            value = re.sub(r"\s*[†‡*§#^◊~]+\s*$", "", value).strip()
            if score > best[0] and value and value.casefold() not in ("n/a", "tbd", "—", "-"):
                best = (score, value)
    return best[1]


def edition_rows(found, key):
    """The rows taken from one source as its own words, so that the marks beside them can be checked: [] for another source."""
    part = found if found and found["key"] == key else found["extra"] if found and found["extra"] and found["extra"]["key"] == key else None
    return [f"{edition_line(edition, found['asked'], found['marks'], 700)}." for edition in part["editions"]] if part else []
