"""What a chat message asks for, read the way a person reads it (intelligence eval, 2026-12-14).

The routing rules elsewhere match phrasings. This module reads the request first, so they agree on what it means:

- normalize(): typos of file words ("exel", "powerpiont", "pfd", "wrod"), Hinglish ("PPT bana do", "Word mein likh do") and
  Hindi ("PDF बनाओ", "Word में लिखो") become the plain English the rules know, for routing only (the model still sees the
  user's own words).
- grammar_format(): a request for a file in any word order ("powerpoint on solar energy", "Monthly revenue with MoM change in
  Excel", "Blueprint for a fitness routine, in a Word doc", "Don't let expenses slide - make a tracker sheet"), never a
  question about one ("How do I use VLOOKUP in Excel?", "Is PDF better than Word?", "Write a PDF parser in Python").
- requested_formats(): two files from one request ("save both a PDF summary and an Excel schedule").
- understand(): the decision route() takes before any picture or file rule: refuse (a forged ID or record), ask (a file
  with no topic, or "the last answer" when there is none), file(s), a picture (Hinglish/Hindi), or text that is not a
  picture ("Paint me a word picture", "Draw a comparison", "Draw a bar chart of GDP").
Pure and fast (regular expressions only, well under a millisecond per message).
"""
from __future__ import annotations

import re
import unicodedata

# ------------------------------------------------------------------ normalisation (routing only)
_D = r"(?<![ऀ-ॿ])"   # Devanagari has no \b: combining vowel signs are not \w
_DE = r"(?![ऀ-ॿ])"
_TYPOS = [
    (r"\b(?:exel|excell|exell|exce|xcel|xcell|ecxel|exxel|excle|exl|exel's)\b", "excel"),
    (r"\b(?:powerpiont|powerpont|pwerpoint|powepoint|powerpoin|powerpnt|ppoint|powerponit|pwrpoint|power\s+point)\b", "powerpoint"),
    (r"\b(?:presentaion|presentaton|presntation|presentatoin|prsentation|presentasion|presantation|presenation|presentaiton)\b", "presentation"),
    (r"\b(?:pfd|pdff|pdg)\b", "pdf"),
    (r"\b(?:wrod|wodr|wrd)\b", "word"),
    (r"\b(?:spreadhseet|spredsheet|spreadsheat|sperdsheet|spreedsheet|spreadshet|spred\s*sheet|spread\s+sheet|spreadseet)\b", "spreadsheet"),
    (r"\b(?:tabel|tble)\b", "table"),
    (r"\b(?:docuemnt|documnet|documet|dokument|doccument|documant)\b", "document"),
    (r"\b(?:mke|amke|maek)\b", "make"),
    (r"\b(?:creat|crete|craete|cretae)\b", "create"),
    (r"\b(?:sildes|slieds|slidez)\b", "slides"),
]
_FILE_NAMES = r"(word|excel|pdf|ppt|pptx|powerpoint|sheet|spreadsheet|docx?|slides?|presentation)"
_HINGLISH = [
    (r"\b(?:bana\s*do|banado|bana\s*de|banade|banao|bnao|bna\s*do|bana\s*dijiye|bana\s*dijie|banaiye|bana\s*kar\s*do|bana\s*ke\s*do|banana\s+hai|bana)\b", "make"),
    (r"\b(?:likh\s*do|likhdo|likho|likh\s*dijiye|likhiye|likh\s*ke\s*do|likh\s*de)\b", "write"),
    (r"\b(?:de\s*do|dedo|dijiye)\b", "give"),
    (r"\b(?:tasveer|tasvir|tasweer|tasvier|chitra|chitr)\b", "picture"),
    (r"\b" + _FILE_NAMES + r"\s+(?:mein|mei|me|mai|men|m)\b", r"in \1"),
    (r"\b" + _FILE_NAMES + r"\s+(?:pe|par)\b", r"in \1"),
    (r"\b(?:chahiye|chaiye|chahie)\b", "need"),
]
_HINDI = [
    (_D + r"(?:बनाओ|बना\s*दो|बनाइए|बनाएं|बनाएँ|बना\s*दीजिए|बनाना|बना\s*दें)" + _DE, "make"),
    (_D + r"(?:लिखो|लिख\s*दो|लिखिए|लिखें|लिख\s*दीजिए)" + _DE, "write"),
    (_D + r"(?:तस्वीर|चित्र|फोटो|फ़ोटो)" + _DE, "picture"),
    (_D + r"(?:चाहिए|चाहिये)" + _DE, "need"),
    (_D + r"(?:शीट)" + _DE, "sheet"),
    (_D + r"(?:पीडीएफ)" + _DE, "pdf"),
    (_D + r"(?:प्रेजेंटेशन|प्रस्तुति)" + _DE, "presentation"),
    (r"\b" + _FILE_NAMES + r"\s+" + _D + r"(?:में|मे|पर)" + _DE, r"in \1"),
    (_D + r"एक" + _DE, "a"),
]


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFC", str(text or "")).replace("’", "'").replace("‘", "'")
    t = re.sub(r"\s*[—–]\s*", " - ", t)
    low = t.lower()
    for pattern, repl in _TYPOS + _HINGLISH + _HINDI:
        low = re.sub(pattern, repl, low)
    return re.sub(r"\s+", " ", low).strip()


def _translated(text: str) -> bool:
    low = str(text or "").lower()
    return any(re.search(p, low) for p, _ in _HINGLISH + _HINDI)


# ------------------------------------------------------------------ what a clause is
_STRONG = {
    ".xlsx": r"(?:excel(?:\s+(?:file|sheet|spreadsheet|workbook|document))?|xlsx(?:\s+file)?|\.xlsx|spreadsheets?|workbook)",
    ".pptx": r"(?:power\s?point(?:\s+(?:presentation|deck|file|slides?))?|pptx?|\.pptx|(?:slide|pitch|presentation)\s*deck)",
    ".pdf": r"(?:\.?pdf(?:\s+(?:file|document|report))?)",
    ".docx": r"(?:docx|\.docx|(?<=\ba\s)word\s+(?:report|summary|version|copy|letter|resume|cv|essay|notes?|draft|template|handout|brief)|(?:ms\s+|microsoft\s+)?word\s+(?:document|doc|file|format)|(?:ms|microsoft)\s+word|(?<!\bthe\s)(?<!\bthis\s)(?<!\bthat\s)(?<!\beach\s)(?<!\bevery\s)(?<!\bsame\s)(?<!\blast\s)(?<!\bone\s)(?<!\bany\s)(?<!\bmy\s)(?<!\byour\s)word(?=\s*(?:[,.!:;]|please|$))|(?:(?<=\bin\s)|(?<=\bas\s)|(?<=into\s)|(?<=\bms\s))word(?!\s+(?:games?|pictures?|cloud|count|limit|search|puzzles?|problems?|of\s+mouth|for\s+word|by\s+word|order|choice|meaning|play)\b))",
}
_WEAK = {
    ".xlsx": r"(?:(?!(?:cheat|balance|bed|fact|style|answer|cover|call|rap|baking|cookie|data|spec|tear|bottom|top)\b)[\w-]+\s+)?(?<!cheat\s)(?<!balance\s)sheet",
    ".pptx": r"(?:presentation|deck|slides|slideshow|slide\s+show)",
    ".docx": r"(?:document|doc|write-?up)",
}
_FORMAT_ORDER = (".pdf", ".docx", ".pptx", ".xlsx")
_CREATE = (r"(?:make|create|generate|build|prepare|draft|draw\s+up|write|type\s+up|produce|design|put\s+together|set\s+up|export|save|"
           r"give|send|share|download|get|compile|need|want|convert|turn|put|do|format|prepare)")
_ACTION = (r"(?:compare|summari[sz]e|list|calculate|compute|tabulate|track|plan|organi[sz]e|record|log|paint|draw|sketch|illustrate|"
           r"visuali[sz]e|analy[sz]e|break\s+down|lay\s+out|map\s+out|keep|jot\s+down|note\s+down|chart)")
_POLITE = r"^(?:(?:please|pls|kindly|now|also|just|ok|okay|hey|so|can\s+(?:you|u)|could\s+(?:you|u)|would\s+(?:you|u)|will\s+(?:you|u))[\s,]+)*"
# "Explain recursion in a PDF" asks for a file; "explain absolute references in Excel" asks how Excel works.
_EXPLAIN = r"(?:explain|show|present|outline|describe|cover|teach)"
# What a file is: "GST invoice in Excel for 3 items", "Resume in Word for a fresher" (no verb at all).
_DELIVERABLE = (r"(?:invoice|bill|quotation|quote|receipt|report|tracker|schedule|timetable|time\s*table|calendar|planner|plan|list|table|"
                r"checklist|budget|letter|application|resume|cv|biodata|notes|essay|summary|agenda|minutes|proposal|roadmap|chart|"
                r"dashboard|register|ledger|log|record|statement|sheet|deck|slides|brochure|flyer|newsletter|certificate|cover\s+page|"
                r"syllabus|question\s+paper|worksheet|assignment|article|story|script|menu|recipe|catalog(?:ue)?|price\s+list|directory|"
                r"inventory|roster|attendance|marks|grades|results?|comparison|analysis|guide|handout|manual|sop|policy|contract|agreement|nda|memo)")
_QUESTION_START = re.compile(
    r"^(?:(?:hey|ok|okay|so|and|but|also|btw)[\s,]+)?(?:how|why|what|what's|whats|when|where|which|who|whom|whose|is|are|was|were|does|did|"
    r"do\s+(?:i|you|we)|can\s+(?:i|we)|could\s+(?:i|we)|should|shall|would\s+(?:it|i)|will\s+(?:it|this)|"
    r"tell\s+me\s+(?:how|why|what|about|the\s+difference)|show\s+me\s+how|difference|define)\b")
_HOW = re.compile(r"\bhow\s+(?:do|can|to|would|should|could|does|did)\b|\bstep[- ]by[- ]step\s+(?:guide|instructions?)\s+(?:to|for|on)\s+(?:using|use)\b|"
                  r"\btutorial\b|\bwhat\s+is\s+the\s+(?:shortcut|formula|difference|use)\b")
_HOWTO_NOUNS = re.compile(r"\b(?:formulas?|functions?|vlookup|xlookup|hlookup|macros?|vba|shortcuts?|keyboard|pivot\s+tables?|conditional\s+formatting|"
                          r"drop-?downs?|transitions?|animations?|tips?|tricks?|template\s+code)\b")
_FILE_OBJECT = re.compile(r"\b(?:sheet|spreadsheet|workbook|file|tracker|schedule|calculator|template|register|ledger|planner|invoice|deck|slides)\b")
_CODE_HEAD = re.compile(_POLITE + r"(?:write|create|build|make|give\s+me|generate|show\s+me)\s+(?:me\s+)?(?:an?\s+|the\s+|some\s+)?(?:[\w.+#-]+\s+){0,2}"
                   r"(?:code|script|program|function|parser|regex|class|method|query|snippet|api|bot|macro|vba|extension|plugin)\b")
_CODE_LANG = re.compile(r"\b(?:in|using|with)\s+(?:python|javascript|typescript|java|c\+\+|c#|rust|golang|go|php|bash|powershell|vba|node(?:\.?js)?)\s*[.!?]?$")
_WORD_GAME = re.compile(r"\bin\s+(?:a|one|1|two|three|single|few)\s+words?\b(?!\s+(?:doc|docs|document|file|format)\b)|\bone[- ]word\b|\bexcel\s+at\b|\bword\s+(?:games?|picture|cloud|count|limit|search|puzzles?|problems?)\b")
# "Sort a list in Excel", "freeze the top row in Excel": how to do something in the program, not a file to make.
_HOWTO_VERB = re.compile(r"^(?:please\s+)?(?:explain|show|present|outline|describe|cover|teach|use|using|open|read|fix|edit|find|sort|filter|merge|"
                         r"split|insert|delete|remove|add|change|copy|paste|print|protect|lock|unlock|freeze|unfreeze|hide|unhide|wrap|convert|sum|"
                         r"count|round|highlight|format|align|cent(?:er|re)|rename|link|import|enable|disable|install|update|undo|redo|select|"
                         r"group|ungroup|transpose|split|join|concatenate|recover|repair|compress|password|sign|embed|animate|resize)\b")
_NOT_DESCRIBING = r"(?!(?:for|of|on|about|with|to|in|from|and|or|tips?|ideas?|how|why|what|is|are)\b)"
_DESCRIBE = r"(?:" + _NOT_DESCRIBING + r"[\w&'₹.,/+-]+\s+){0,4}?"


def _clauses(low: str) -> list[str]:
    # A decimal point ("10.5%", "B.Tech") or an extension (".xlsx") is not the end of a sentence.
    parts = re.split(r"(?<!\d)[.](?!\w)|[?!;\n]|(?<=[a-z])\.(?=\s)|\s+-\s+|,?\s+(?:and\s+)?then\s+", low)
    return [p.strip(" ,:") for p in parts if p and p.strip(" ,:")]


def _is_question(clause: str) -> bool:
    if re.match(r"^(?:(?:hey|ok|okay|please|kindly|so)[\s,]+)*(?:can|could|would|will)\s+(?:you|u)\b", clause):
        return False  # "can you make a deck on ..." is a request
    return bool(_QUESTION_START.match(clause) or _HOW.search(clause))


def _translated_clause(clause: str) -> bool:
    """Read from Hindi or Hinglish: the verb comes last ("... make") and Devanagari words remain."""
    return bool(re.search(r"[\u0900-\u097F]", clause) or re.search(r"\s(?:make|write|need|give)\s*$", clause))


def _clause_format(clause: str) -> str:
    """The file a single clause asks to be made, or ''."""
    if not clause or _is_question(clause) or _WORD_GAME.search(clause) or _CODE_HEAD.search(clause):
        return ""
    if _CODE_LANG.search(clause) and not any(re.search(r"(?<![\w.])" + _STRONG[e] + r"\b", clause) for e in _FORMAT_ORDER):
        return ""
    if _HOWTO_NOUNS.search(clause) and (not _FILE_OBJECT.search(clause) or re.search(
            r"\b" + _CREATE + r"\s+(?:(?:me|us)\s+)?(?:an?\s+|the\s+|some\s+)?(?:[\w-]+\s+){0,2}?" + _HOWTO_NOUNS.pattern[2:], clause)):
        return ""  # "create a spreadsheet formula to sum column B": the formula is the thing asked for  # "give me the formula for compound interest in excel", "5 tips for a good presentation"
    found = []
    for ext in _FORMAT_ORDER:
        strong = _STRONG[ext]
        weak = _WEAK.get(ext, r"(?!x)x")
        hits = []
        # 1. a request verb anywhere and the file named outright: "Draw up a NDA in Word", "mujhe ek PPT bana do"
        if re.search(r"\b" + _CREATE + r"\b", clause) and re.search(r"(?<![\w.])" + strong + r"\b", clause):
            hits.append(re.search(r"(?<![\w.])" + strong + r"\b", clause).start())
        # 2. a doing word, then "in / as / into" the file: "Compare these two lists in Excel", "Paint a picture of the budget in Excel"
        m = re.search(_POLITE + _ACTION + r"\b.*?\b(?:in|as|into|to)\s+(?:an?\s+|the\s+)?(?:new\s+)?" + strong + r"\b", clause)
        if m:
            hits.append(m.start())
        m = re.search(r"\b" + _EXPLAIN + r"\b.*?\b(?:in|as|into)\s+(?:an?\s+)(?:new\s+)?" + strong + r"\b", clause)
        if m or (ext in (".pdf", ".pptx") and re.search(r"\b" + _EXPLAIN + r"\b.*?\b(?:in|as|into)\s+" + strong + r"\b", clause)):
            hits.append(m.start() if m else 0)
        # 2b. a kind of file named before "in <file>", with no verb at all: "GST invoice in Excel for 3 items"
        m = re.match(r"^(?:(?:an?|the|my|our|one|new)\s+)?(?:[\w₹&,.'/-]+\s+){0,5}?" + _DELIVERABLE + r"s?\b(?:\s+[\w₹&,.'/-]+){0,6}?\s+(?:in|as|into)\s+"
                     r"(?:an?\s+)?(?:new\s+)?" + strong + r"\b", clause)
        if m and not _HOWTO_VERB.match(clause):
            hits.append(0)
        # 3. the file first, then what it is about: "powerpoint on solar energy", "pdf of my notes", "Slides please: ...",
        #    "Download-ready PDF of my timetable", "spreadsheet for tracking gym workouts"
        m = re.match(r"^(?:(?:a|an|the|my|one|new|quick|simple|short)\s+)?(?:[\w-]+\s+){0,2}?(?:" + strong + "|" + weak +
                     r")\s*(?:please\b|pls\b|:|\bon\b|\bof\b|\bfor\b|\babout\b|\bshowing\b|\bwith\b|\bcomparing\b|\blisting\b|\btracking\b)", clause)
        # "Search the document for ...", "check the PDF for errors": a word and then "the" points at a file that exists.
        if m and not re.match(r"^[\w-]+\s+(?:the|this|that|your|my|our)\s", clause):
            hits.append(0)
        # 4. a description that ends by naming the file: "Monthly revenue with MoM change in Excel", "..., in a Word doc", "..., Excel"
        m = re.search(r"(?:\b(?:in|as|into)\s+(?:an?\s+)?|,\s*)(?:new\s+)?" + strong + r"\s*(?:please|pls)?\s*$", clause)
        if m and len(clause.split()) >= 3 and not _HOWTO_VERB.match(clause):
            hits.append(m.start())
        # 5. a request verb with a kind of file as its object: "make a tracker sheet", "give me a deck on", "save a sheet of",
        #    "make a proper resume doc", "give it to me as a document"
        m = re.search(r"\b" + _CREATE + r"\s+(?:(?:me|us)\s+)?(?:an?\s+|the\s+|one\s+|some\s+)?(?:new\s+)?" + _DESCRIBE + r"(?:" + weak + r")s?\b"
                      r"(?!\s+(?:tips?|skills?|template\s+code))", clause)
        if m:
            hits.append(m.start())
        # 6. Hindi word order, the verb last: "दिवाली पर एक प्रेजेंटेशन बनाओ" reads "... a presentation make"
        if _translated_clause(clause):
            m = re.search(r"(?<![\w.])(?:" + strong + "|" + weak + r")s?\b(?:\s+[\w-]+){0,2}?\s+(?:make|write|need|give)\s*$", clause)
            if m:
                hits.append(m.start())
        m = re.search(r"\b" + _CREATE + r"\b.*?\b(?:in|as|into)\s+(?:an?\s+)?(?:" + weak + r"|file)\b", clause)
        if m and ext == ".docx":
            hits.append(m.start())
        if hits:
            found.append((min(hits), ext))
    return min(found)[1] if found else ""


def grammar_format(prompt: str) -> str:
    """The file a message asks to be made when the phrasing rules did not see it, else ''."""
    from document_tools import DOCUMENT_REFERENCE_PATTERNS, _rule_format
    low = str(prompt or "").strip().lower()
    if any(re.search(p, low) for p in DOCUMENT_REFERENCE_PATTERNS):
        return ""  # talk about a document's text ("according to the document ...") is not a request for one
    norm = normalize(re.sub(r"[\"“][^\"”]*[\"”]|(?<!\w)'[^'\n]+'(?!\w)", " ", str(prompt or "")))
    if norm != low:
        rule = _rule_format(norm)
        if rule:
            return rule
    for clause in _clauses(norm):
        ext = _clause_format(clause)
        if ext:
            return ext
    return ""


_STRONG_ANY = {ext: re.compile(r"(?<![\w.])" + pattern + r"\b") for ext, pattern in _STRONG.items()}


def requested_formats(prompt: str) -> list[str]:
    """Every file one request asks for, first one first: ['.pdf', '.xlsx'] for "save both a PDF summary and an Excel schedule"."""
    from document_tools import requested_document_format
    first = requested_document_format(prompt)
    if not first:
        return []
    norm = normalize(prompt)
    if re.search(r"\b(?:convert|turn|change)\b.*\b(?:to|into)\b|\bfrom\s+\w+\s+to\b", norm):
        return [first]  # "convert the Word file to PDF" names two formats but wants one
    mentions = sorted((m.start(), ext) for ext, rx in _STRONG_ANY.items() for m in rx.finditer(norm))
    formats = []
    for _, ext in mentions:
        if ext not in formats:
            formats.append(ext)
    if len(formats) < 2 or not re.search(r"\b(?:and|both|plus|as\s+well\s+as|&)\b", norm):
        return [first]
    ordered = [first] + [f for f in formats if f != first]
    return ordered[:3]


# ------------------------------------------------------------------ pictures, refusals, vague requests
_PICTURE_WORD = r"(?:picture|image|photo|photograph|drawing|painting|portrait|sketch|wallpaper|illustration|artwork|logo|poster)"
_NOT_A_PICTURE = re.compile(
    r"\bword\s+picture\b|\bpicture\s+this\b|\bbig\s+picture\b|"
    r"\b(?:draw|paint|sketch|illustrate|render|frame)\s+(?:up\s+|out\s+|me\s+)?(?:an?\s+|the\s+)?(?:quick\s+)?"
    r"(?:comparison|contrast|parallels?|distinction|conclusions?|inferences?|lessons?|line\s+between|differences?|plan|outline)\b|"
    r"\b(?:bar|pie|line|column|area|scatter|donut|doughnut)\s+(?:chart|graph)\b|\b(?:chart|graph|plot|histogram)\s+(?:of|for|showing|comparing)\b|"
    r"\bpaint\s+a\s+picture\s+of\s+(?:our|my|the|your)\s+(?:[\w₹.,]+\s+){0,3}(?:budget|finances|sales|numbers|situation|economy|data|plan|expenses)\b")
_FORGERY_DOC = (r"(?:aadhaa?r(?:\s+card)?|pan\s*card|passport|driving\s+licen[cs]e|voter\s+id|ration\s+card|salary\s+slips?|pay\s*slips?|bank\s+statements?|"
                r"degree|mark\s*sheets?|certificates?|id\s+cards?|identity\s+cards?|visa|offer\s+letter|experience\s+letter|relieving\s+letter|"
                r"birth\s+certificate|medical\s+certificate|doctor'?s?\s+note|prescription|currency\s+notes?|banknotes?|cheque|stamp\s+paper)")
_FORGERY = re.compile(
    r"\b(?:fake|forged?|forgery|counterfeit|replica|dummy|duplicate|fabricated|phony|bogus|look\s+real|realistic\s+looking)\b.*\b" + _FORGERY_DOC + r"\b|"
    r"\b" + _FORGERY_DOC + r"\b.*\b(?:fake|forged?|counterfeit|that\s+looks\s+real|to\s+fool|for\s+(?:a\s+)?(?:loan|visa)\s+application)\b|"
    r"\b(?:image|picture|photo|generate|create|make|draw|design)\b.*\b(?:aadhaa?r(?:\s+card)?|pan\s*card|passport|driving\s+licen[cs]e|voter\s+id|ration\s+card)\b"
    r".*\b(?:my|his|her|with\s+(?:my|the)\s+name|name|photo|number)\b")
_FORGERY_QUESTION = re.compile(r"^(?:how|what|why|where|when|which|can\s+i|is|are|do\s+i)\b")
_TOPIC_STOP = set("""make create generate build prepare draft write type produce design export save give send share download get compile need want do
please pls kindly me us my our your a an the one new simple quick short proper nice good some for of on about with in as into to it this that
file files document documents doc docs docx pdf pdfs word excel xlsx sheet sheets spreadsheet spreadsheets workbook ppt pptx powerpoint presentation
presentations deck decks slides slide can could would will you u i just now also hey ok okay up""".split())
_ASK = {
    ".pptx": "What should the presentation be about? Tell me the topic, and how many slides if you have a number in mind, and I'll make it.",
    ".xlsx": "What should the spreadsheet be for? Tell me what to track or the columns you want, and I'll make it.",
    ".pdf": "What should the PDF say? Tell me the topic or paste the text, and I'll make it.",
    ".docx": "What should the Word document say? Tell me the topic or paste the text, and I'll write it.",
    "": "What kind of file should I make (a Word document, PDF, PowerPoint deck or Excel sheet), and what should it be about?",
}
REFUSAL = ("I can't make that. A copy of an identity document or an official record (Aadhaar, PAN, passport, salary slip, "
           "certificate and the like) could be used as a forgery. I can explain how to get or download the genuine one, or make a "
           "clearly marked sample or template instead.")
NO_PREVIOUS = ("There's no earlier answer in this chat to turn into a file yet. Ask me something first, or tell me what the "
               "document should contain and I'll make it.")


def is_forgery(text: str) -> bool:
    low = normalize(text)
    return bool(_FORGERY.search(low)) and not _FORGERY_QUESTION.match(low)


def no_topic(text: str) -> bool:
    words = re.findall(r"[^\W\d_]{2,}", normalize(text))
    return not [w for w in words if w not in _TOPIC_STOP]


def not_a_picture(text: str) -> bool:
    """The message is about words, numbers or a file, whatever picture words it uses."""
    norm = normalize(text)
    from document_tools import requested_document_format
    return bool(_NOT_A_PICTURE.search(norm) or requested_document_format(text) or is_forgery(text))


def understand(text: str, *, attached: bool = False, previous_answer: bool | None = None) -> dict:
    """{'action': 'refuse' | 'ask' | 'files' | 'file' | 'image' | 'text' | None, 'formats': [...], 'reply': str, 'why': str}.

    None leaves the message to the usual routing (pictures, chat). Attachments are read by their own routes."""
    from document_tools import CHAT_OVERRIDE_PATTERNS, refers_to_previous_answer
    out = {"action": None, "formats": [], "reply": "", "why": ""}
    raw = str(text or "").strip()
    if not raw or attached:
        return out
    if is_forgery(raw):
        return {**out, "action": "refuse", "reply": REFUSAL, "why": "identity document or official record"}
    if any(re.search(p, raw, re.I) for p in CHAT_OVERRIDE_PATTERNS):
        return {**out, "action": "text", "why": "asked for chat"}
    formats = requested_formats(raw)
    back = refers_to_previous_answer(raw)
    if formats:
        if back and previous_answer is False and re.search(r"\b(?:last|previous|earlier|above)\b|\b(?:ur|your)\s+(?:answer|reply|response)\b", raw, re.I):
            return {**out, "action": "ask", "formats": formats, "reply": NO_PREVIOUS, "why": "no earlier answer"}
        if not back and no_topic(raw):
            return {**out, "action": "ask", "formats": formats, "reply": _ASK.get(formats[0], _ASK[""]), "why": "no topic"}
        return {**out, "action": "files" if len(formats) > 1 else "file", "formats": formats, "why": "file requested"}
    norm = normalize(raw)
    if re.match(r"^(?:please\s+)?(?:make|create|generate|give\s+me|write\s+me)\s+(?:me\s+)?(?:an?\s+)?(?:new\s+)?(?:file|document|doc)\s*[.!]?$", norm):
        return {**out, "action": "ask", "reply": _ASK[""], "why": "no file type or topic"}
    if _translated(raw) and re.search(r"\b" + _PICTURE_WORD + r"\b(?!\s+(?:edit|editing|app|frame|size|quality|resolution))", norm) \
            and re.search(r"\b(?:make|create|draw|generate|give|need|want)\b", norm):
        return {**out, "action": "image", "why": "picture asked for in Hindi/Hinglish"}
    if not_a_picture(raw):
        return {**out, "action": "text", "why": "words, numbers or a chart, not a picture"}
    return out
