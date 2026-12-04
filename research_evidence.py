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
        out.add(word[:-3] + "y" if len(word) > 4 and word.endswith("ies") else word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word)
    return out


_ASKING = set("what when where which who whom whose why how much many date name number value figure exact official latest current new year today full list detail information about each between".split())


def part_covered(part, sources):
    """True when one source's text has most of the part's own words: 'protein of chickpeas per 100 g' needs both subjects."""
    own = _stems(part) - _ASKING
    if not own:
        return True
    need = max(1, -(-len(own) * 2 // 3))  # two thirds, rounded up
    return any(len(own & _stems(str(source.get("title", "")) + " " + str(source.get("excerpt", "")))) >= need for source in sources)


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
    """The figures of a text without units, separators or list numbers: "₹89,900.00" and "89900" are one figure."""
    out = set()
    for value in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", str(text)):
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
