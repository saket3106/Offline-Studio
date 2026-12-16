"""Studio Live: search a website or app and open a result, by hand like a person ("open YouTube, search for guitar
lessons and open the second video").

Only sentences and choices live here, without Windows and without a model: `web_task` turns a sentence into steps,
`search_field` and `results` pick the page's search box and its result links. desktop_control.py moves the mouse and types."""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, unquote, urlsplit

from desktop_awareness import TEXT_FIELDS, _norm

BROWSERS = re.compile(r"^(?:chrome|msedge|firefox|brave|opera|vivaldi|arc)$", re.I)
_LEAD = r"(?:(?:please|now|then|and|ok(?:ay)?|hey|can you|could you|will you|i want you to)[\s,]+)*"
_ORDER = {"first": 1, "1st": 1, "top": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "fifth": 5, "5th": 5,
          "sixth": 6, "6th": 6, "seventh": 7, "7th": 7, "eighth": 8, "8th": 8, "last": -1}
_THING = r"(?:videos?|results?|links?|ones?|songs?|items?|products?|articles?|posts?|shorts?|pages?|playlists?)"
_OPEN = r"(?:open|play|click(?: on)?|start|watch|select|choose|show(?: me)?)"
_NEXT = r"\s*(?:[,.;]+\s*(?:and\s+)?(?:then\s+)?|\s+and\s+then\s+|\s+and\s+|\s+then\s+)"
_RESULT = re.compile(rf"{_OPEN}\s+(?:the\s+)?(?:very\s+)?(?:(?P<order>{'|'.join(_ORDER)})\s+)?(?:search\s+)?{_THING}(?:\s+(?:number\s+)?(?P<number>\d\d?))?"
                     r"(?:\s+(?:called|named|titled|about|by|from|with|of|that says)\s+(?P<name>.{2,80}))?|"
                     rf"{_OPEN}\s+(?P<it>it|that|the same)", re.I)
# Where the words to search for end: only before something else to do.
_REST = re.compile(_NEXT + r"(?=(?:open|play|click|start|watch|select|choose|show|sort|filter|add|scroll|read|go|press|like|subscribe)\b)", re.I)


def _site(name, sites):
    name = re.sub(r"^(?:the\s+)|(?:\s+(?:website|site|app|page))$|\.(?:com|in|org)$", "", str(name or "").strip().casefold()).strip()
    return name if name in sites else ""


def result_step(text) -> dict | None:
    """"open the second video", "play the one by Andy Guitar", "play it" -> one open_result step."""
    match = _RESULT.fullmatch(re.sub(r"[\s.!]+$", "", str(text or "")).strip())
    if not match:
        return None
    number = _ORDER.get((match["order"] or "").casefold(), 0) or int(match["number"] or 0)
    return {"tool": "open_result", "args": {"number": str(number or 1), "name": re.sub(r"[\"“”]", "", match["name"] or "").strip()}}


def web_task(text, sites, here="") -> list[dict] | None:
    """The steps of a sentence about searching a site and opening what it shows; None for everything else.
    sites: the names Studio can open. here: the site (or "page") in front, for sentences that name none."""
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    said = re.sub(r"[\s.!?]+$", "", re.sub("^" + _LEAD, "", raw, flags=re.I))
    if not said or len(said) > 300:
        return None
    names = "|".join(re.escape(s) for s in sorted(sites, key=len, reverse=True) if len(s) > 2)
    named = rf"(?P<site>(?:{names}))(?:\s+(?:website|site|app)|\.com|\.in)?"
    search = r"(?:search|look|find)(?:\s+(?:for|up))?"
    site, query, opens = "", "", False
    for pattern in (rf"(?:open|launch|start|go to)\s+(?:up\s+)?{named}{_NEXT}(?:please\s+)?(?:in it\s+|there\s+)?{search}\s+(?P<rest>.+)",
                    rf"search\s+(?:on\s+)?{named}\s+for\s+(?P<rest>.+)"):
        match = re.fullmatch(pattern, said, re.I)
        if match:
            site, query, opens = match["site"].casefold(), match["rest"], True
            break
    if not opens:  # "open Spotify and search for jazz": any app with a search box
        match = re.fullmatch(rf"(?:open|launch|start)\s+(?!(?:the|a|an|my|this|that|it|web|internet|files?$)\b)(?P<app>[^,;.]{{2,30}}?){_NEXT}(?:please\s+)?search(?:\s+for)?\s+(?P<rest>.+)", said, re.I)
        if match and len(match["app"].split()) <= 3 and not re.search(r"\b(?:and|then)\b", match["app"], re.I):
            site, query, opens = match["app"].strip().casefold(), match["rest"], True
    parts = None
    if not opens:
        match = re.fullmatch(rf"{search}\s+(?P<rest>.+)", said, re.I)
        if match:
            parts = _REST.split(match["rest"], maxsplit=1)
            inside = re.fullmatch(rf"(?P<query>.+?)\s+(?:on|in|at)\s+{named}", parts[0].strip(), re.I)
            if inside:
                site, query = inside["site"].casefold(), inside["query"]
            elif here and re.match(r"search\b", said, re.I) and not re.search(r"\b(?:web|internet|online|google it|my (?:files|pc|computer|documents|folders?|chats?))\b", said, re.I):
                query = re.sub(r"\s+(?:here|on this (?:page|site)|in this app)$", "", parts[0].strip(), flags=re.I)
            else:
                return None
        elif here:
            step = result_step(said)
            return [step] if step and step["args"] != {"number": "1", "name": ""} or step and re.search(r"\b(?:first|top|video|result)\b", said, re.I) else None
        else:
            return None
    if parts is None:
        parts = _REST.split(query, maxsplit=1)
        query = parts[0]
    query = query.strip(" ,.;\"“”'")
    if not query or re.fullmatch(r"(?:it|this|that|something|anything)", query, re.I):
        return None
    steps = [{"tool": "open_app", "args": {"name": site}}] if site and _site(here, sites) != site else []
    steps.append({"tool": "search_in_app", "args": {"query": query, "site": site}})
    rest = parts[1].strip() if len(parts) > 1 else ""
    if rest:
        more = [p for p in _REST.split(rest) if p and p.strip()]
        first = result_step(more[0])
        if first:
            steps.append(first)
            more = more[1:]
        last = result_step(more[-1]) if len(more) > 1 else None
        if more:  # "sort them by price", "add it to the cart": chosen on the page, step by step, with the usual questions
            steps.append({"tool": "use_app", "args": {"goal": " and ".join(more[:-1] if last else more)}})
        if last:
            steps.append(last)
    return steps


def site_in_front(window, sites) -> str:
    """The known site whose page is in front, "page" for another web page, "" when no browser is in front."""
    if not window or not BROWSERS.match(str(window.get("process") or "")):
        return ""
    title = str(window.get("title") or "").casefold()
    return next((s for s in sorted(sites, key=len, reverse=True) if len(s) > 2 and re.search(rf"\b{re.escape(s)}\b", title)), "page")


# ---------------------------------------------------------------- on the page

_ADDRESS = re.compile(r"address|url\b|search (?:(?:google|bing) )?or (?:enter|type)", re.I)
_SEARCH = re.compile(r"search|find|look (?:for|up)|what do you want|खोज|शोध", re.I)


def in_window(name, window) -> bool:
    """The window belongs to the site or app of this name."""
    plain = lambda value: re.sub(r"[^\w]+", "", str(value or "").casefold())
    words = plain(re.sub(r"^(?:google|microsoft)\s+", "", str(name or "").casefold()))
    return not words or words in plain(window.get("title")) or words in plain(window.get("process"))


def search_field(controls, browser=False, address=False):
    """The page's own search box, not the browser's address bar (address=True: the address bar, for "open Chrome and search")."""
    if address:
        return next((c for c in controls if c.type in TEXT_FIELDS and c.enabled and _ADDRESS.match(c.name)), None)
    fields = [c for c in controls if c.type in TEXT_FIELDS and c.type != "document" and c.enabled and not c.password and c.rect[2] - c.rect[0] > 40
              and (c.type != "dropdown" or {"value", "text"} & set(c.can))]
    page = next((c for c in controls if c.type == "document"), None) if browser else None
    if browser:
        fields = [c for c in fields if page is not None and c.rect[1] >= page.rect[1] - 2 and not _ADDRESS.match(c.name)]
    named = [c for c in fields if _SEARCH.search(c.name) or _SEARCH.search(c.hint)]
    # A lone box without any name may be it; one that is called something else ("Enter your email") never is.
    best = named or (fields if len(fields) == 1 and not fields[0].name.strip() else [])
    return max(best, key=lambda c: (c.rect[2] - c.rect[0], -c.rect[1])) if best else None


def search_button(controls, browser=False):
    """A button that brings up the search box, where none is shown."""
    top = next((c.rect[1] for c in controls if c.type == "document"), 0) if browser else 0
    return next((c for c in controls if c.type in ("button", "tab", "item") and c.enabled and c.rect[1] >= top - 2 and re.match(r"(?:open )?search\b|find$", c.name, re.I)), None)


_NOT_A_RESULT = re.compile(r"(?:go to |sign (?:in|up)|log ?in|skip|see (?:all|more)|show more|more results|cached|translate|advert|sponsored|ad\b|feedback|help|privacy|terms|"
                           r"filters?|customer service|apply the filter|next|previous|thumbnail for|search domain|rated |https?:|choose a language)|[₹$€£]\s?\d|[\d,.]+k? (?:stars|ratings|reviews|comments)\b", re.I)
_ADVERT = re.compile(r"ad_domain=|/sspa/|sponsored-ads\.|/aclk\b|googleadservices|doubleclick", re.I)
_SIDE = re.compile(r"/topics/|/stargazers|[?&]action=edit|/(?:login|signin|signup|register|cart|viewcart)\b|#[\w-]*$", re.I)
_VIDEO = re.compile(r"/watch\?|youtu\.be/|/video/|vimeo\.com/\d", re.I)
_PRODUCT = re.compile(r"/dp/|/gp/product/|/p/itm|/itm/|/product/|/products/|/buy$", re.I)
_words = lambda text: {w[:5] for w in re.findall(r"[^\W_][\w\u0900-\u097f]{2,}", str(text or "").casefold())}  # with the vowel signs of Hindi and Marathi


def results(links, page="", query="") -> list:
    """links: (control, address); page: the address of the page; query: what was searched for a moment ago. Its results in reading order: the videos of a video page, the
    products of a shop, otherwise the links of the column that holds most text about what was searched for (menus, side columns
    and advertisements are left out)."""
    here = urlsplit(str(page or ""))
    asked = _words(" ".join(v for k, v in parse_qsl(here.query) if k in ("q", "k", "s", "search", "query", "search_query", "keyword", "text", "p"))) or _words(query)
    best = {}
    for control, address in links:
        address = str(address or "")
        there, product = urlsplit(address), _PRODUCT.search(unquote(address))  # shops list paid products among the others
        product = product and not re.match(r"[₹$€£+]|[\d,.]+ ", control.name)
        if len(control.name) < 4 or control.rect[3] - control.rect[1] < 8 or _NOT_A_RESULT.match(control.name) and not product or \
                _ADVERT.search(address) and not product or _SIDE.search(address):
            continue
        if here.netloc and there.netloc == here.netloc and there.path in (here.path, "/", ""):
            continue  # another view of this search, or the front page
        same = best.get(address or control.index)
        if same is None or len(control.name) > len(same[0].name):  # picture, title and price lead to one place
            best[address or control.index] = (control, address)
    order = lambda found: sorted(found, key=lambda c: (c.rect[1], c.rect[0]))
    for kind in (_VIDEO, _PRODUCT):
        found = [c for c, a in best.values() if kind.search(unquote(a))]
        if found:
            return order(found)
    width = max((c.rect[2] for c, _ in links), default=0)
    columns: dict[int, list] = {}
    for control, _address in best.values():
        near = next((x for x in columns if abs(x - control.rect[0]) <= 12), control.rect[0])
        columns.setdefault(near, []).append(control)

    def weight(group):
        about = sum(1 for c in group if asked & _words(c.name))
        aside = .4 if min(c.rect[0] for c in group) > width * .5 else 1  # a side column
        return sum(12 + min(len(c.name), 60) for c in group) * (1 + 3 * about / len(group)) * aside
    group = max(columns.values(), key=weight, default=[])
    # Nothing about the words that were searched for: the page is still loading.
    return order(group) if not asked or any(asked & _words(c.name) for c in group) else []


def named_result(found, name, links=()):
    """The result that shares most words with what the user called it, or None. links: all links of the page in its order; the
    short ones after a result (its channel, its author) count as part of it."""
    wanted = {w for w in _norm(name).split() if len(w) > 1 and w not in ("the", "and", "video", "for")}
    about, at = {c.index: c.name for c in found}, None
    for link in links:
        at = link.index if link.index in about else at
        if at is not None and link.index != at and len(link.name) < 60:
            about[at] += " " + link.name
    scored = [(len(wanted & set(_norm(about[c.index]).split())), -i, c) for i, c in enumerate(found)]
    best = max(scored, default=None, key=lambda s: s[:2])
    return best[2] if best and wanted and best[0] >= max(1, (len(wanted) + 1) // 2) else None
