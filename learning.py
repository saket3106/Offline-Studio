"""What the assistant may learn from chats, always as a question to the user and never silently.

- stated_facts(message): things the user says about themselves ("I use Linux", "मैं पुणे में रहता हूँ"), found by rules and
  offered once as a memory (memory_service.propose). Nothing is used before a yes.
- feedback_note(...): a thumbs up or down counts for the next answers of the same chat and when the answer is written again.
- StyleLearner: the same style wish ("shorter please", or a thumbs down with "too long") in three different chats is offered once as the default style,
  at most one offer a day; a no is remembered.

Both run after the answer, in a background thread. Temporary and excluded chats are never read."""
from __future__ import annotations

import re
import time

# ------------------------------------------------------------------ facts stated in passing
_SPLIT = re.compile(r"(?<=[.!?।])\s+|\n+")
_NOT_ABOUT_ME = re.compile(
    r"\?\s*$|```|^\s*[>|{<]|\b(?:imagine|pretend|suppose|assume|act as|role.?play|let'?s say|if i|for example|e\.g\.|story|poem|essay|character|dialogue|translate|rewrite|rephrase|proofread|fix (?:this|the) (?:grammar|sentence))\b|"
    r"कल्पना|मान लो|समजा\b|अनुवाद", re.I)
# Passing states and the problem of the moment are not facts about a person.
_PASSING = re.compile(
    r"\b(?:today|tomorrow|tonight|yesterday|right now|at the moment|currently|this (?:week|morning|evening)|just now|tired|sad|happy|angry|bored|sorry|sure|fine|ok(?:ay)?|good|ready|done|back|late|busy|confused|stuck|unable|able|"
    r"trying|going|looking|getting|having|facing|seeing|asking|thinking|wondering|using it|broken|not working|doesn'?t work|error|crash\w*|slow|bug|issue|problem|interested in knowing|curious)\b|"
    r"आज|अभी|कल|थक|परेशान|आत्ता|उद्या|\b(?:aaj|abhi|thak|pareshan)\b", re.I)
_OWN = (r"name|birthday|date of birth|blood group|shoe size|height|wife|husband|partner|girlfriend|boyfriend|son|daughter|brother|sister|mother|father|mom|dad|dog|cat|pet|car|bike|laptop|pc|phone|job|profession|college|school|university|"
        r"company|boss|manager|team|hometown|city|native (?:place|language)|mother tongue|favou?rite \w+(?: \w+)?|goal|dream")
_FACTS = [re.compile(pattern, re.I) for pattern in (
    r"^(?:and |also,? |btw,? |by the way,? |fyi,? )?i(?: am|'m|’m) (?:an? |the )(?:\w+[- ]){0,4}?(?:student|teacher|engineer|developer|programmer|designer|doctor|nurse|lawyer|accountant|manager|founder|freelancer|writer|artist|photographer|musician|researcher|scientist|"
    r"farmer|chef|driver|pilot|analyst|consultant|architect|beginner|vegetarian|vegan|diabetic|native \w+ speaker|shop ?owner|business ?(?:man|woman|owner)|parent|father|mother|teacher|professor|intern|electrician|mechanic|tester|administrator|admin)\b",
    r"^(?:and |also,? |btw,? |by the way,? )?i(?: am|'m|’m) (?:allergic to|from|based in|vegetarian|vegan|diabetic|left.handed|colou?r.?blind|lactose intolerant|married|\d{1,2} years old)\b",
    r"^(?:and |also,? |btw,? |by the way,? )?i (?:live|work|study|teach) (?:in|at|for|as|with)\b",
    r"^(?:and |also,? |btw,? |by the way,? )?i (?:use|prefer|play|speak|own|drive|run) (?!it\b|this\b|that\b|these\b|them\b|the (?:same|above|following)\b|your?\b)",
    r"^(?:and |also,? |btw,? |by the way,? )?i (?:always|usually|never|don'?t eat|can'?t eat|hate|love) (?!it\b|this\b|that\b|you\b)",
    r"^(?:and |also,? |btw,? |by the way,? )?i have (?:an? |two |three |\d )(?:\w+ )?(?:dog|cat|son|daughter|kid|child|children|brother|sister|bike|car|shop|business|company|youtube channel|website|laptop|pc)s?\b",
    rf"^(?:and |also,? |btw,? |by the way,? )?my (?:{_OWN})(?:'s \w+)? (?:is|was|are) (?!not\b|very\b|so\b|too\b)",
    r"^(?:so |ok(?:ay)?,? )?we(?:'ve| have)? (?:decided|agreed|chose|settled)\b",
    r"^(?:ok(?:ay)?,? )?from now on\b",
    # Hindi, Hinglish and Marathi
    r"^(?:मैं|मै) .{2,80}(?:रहता|रहती|काम करता|काम करती|पढ़ता|पढ़ती|इस्तेमाल करता|इस्तेमाल करती|यूज़ करता) ?(?:हूँ|हूं)?", r"^(?:मैं|मै) (?:एक )?\S+(?: \S+)? (?:हूँ|हूं)", r"^मुझे .{2,60}(?:पसंद है|पसंद नहीं|से एलर्जी)",
    r"^(?:मेरा|मेरी|मेरे) (?:नाम|जन्मदिन|भाई|बहन|पत्नी|पति|बेटा|बेटी|कुत्ता|बिल्ली|गाड़ी|कंपनी|कॉलेज|स्कूल|लैपटॉप|फोन) .{2,80}(?:है|हैं)", r"^(?:हमने तय किया|अब से)\b",
    r"^main .{2,80}(?:reh?ta|reh?ti|kaam karta|kaam karti|padhta|padhti|use karta|use karti) ?(?:hoon|hu|hun|hoo)?\b", r"^mujhe .{2,60}(?:pasand hai|pasand nahi|allergy)\b", r"^(?:mera|meri|mere) (?:naam|birthday|bhai|behen|wife|husband|beta|beti|kutta|gaadi|car|company|college|school|laptop|phone) .{2,80}(?:hai|hain)\b", r"^ab se\b",
    r"^मी .{2,80}(?:राहतो|राहते|काम करतो|काम करते|शिकतो|शिकते|वापरतो|वापरते)", r"^मला .{2,60}(?:आवडते|आवडतो|आवडतात|आवडत नाही|ची एलर्जी)", r"^(?:माझा|माझी|माझे|माझं) (?:नाव|वाढदिवस|भाऊ|बहीण|पत्नी|नवरा|मुलगा|मुलगी|कुत्रा|मांजर|गाडी|कंपनी|कॉलेज|शाळा|लॅपटॉप|फोन) .{2,80}(?:आहे|आहेत)", r"^(?:आम्ही ठरव|यापुढे)",
)]


def stated_facts(message, limit=2) -> list[str]:
    """Sentences in which the user states something lasting about themselves or a decision; at most two per message."""
    message = str(message or "").strip()
    if not message or len(message) > 1500 or "```" in message:
        return []
    found = []
    for sentence in _SPLIT.split(message):
        sentence = sentence.strip()
        # "I use Linux, how do I install fonts?" states a fact and then asks.
        first = re.split(r",\s*(?:so |and |but )?(?=(?:how|what|which|can|could|should|please|give|tell|help|is|are|do|does)\b)|\s+(?=so (?:how|what|which|can|should)\b)", sentence, maxsplit=1, flags=re.I)[0].strip(" ,;")
        if not 8 <= len(first) <= 160 or _NOT_ABOUT_ME.search(first) or _PASSING.search(first):
            continue
        if any(pattern.search(first) for pattern in _FACTS):
            found.append(re.sub(r"^(?:and|also|btw|by the way|fyi|ok(?:ay)?|so),? ", "", first, flags=re.I).rstrip(".!।"))
    return found[:limit]


# ------------------------------------------------------------------ the same style wish again and again
_WISHES = {  # kind -> (field, choice, what is offered, pattern)
    "short": ("length", "short", "You often ask for shorter answers. Make that your default?",
              r"\b(?:shorter|too long|more brief\w*|briefer|more concise|keep it short|in short|cut it down|tl;?dr|less words|fewer words|just the (?:answer|gist))\b|छोटा (?:करो|जवाब)|\bchhota (?:karo|jawab)\b|थोडक्यात"),
    "long": ("length", "long", "You often ask for more detail. Make that your default?", r"\b(?:more detail\w*|in (?:more )?detail|longer (?:answer|version)|elaborate|explain more|go deeper)\b|विस्तार से|\bdetail mein\b|सविस्तर"),
    "simple": ("technical", "beginner", "You often ask for simpler words. Make that your default?", r"\b(?:simpler|simple (?:words|language|terms|english)|easier (?:words|language)|like i'?m (?:five|5|ten|10)|less technical|no jargon)\b|आसान (?:शब्दों|भाषा)|\baasan (?:bhasha|shabdo)\b|सोप्या (?:शब्दात|भाषेत)"),
    "examples": ("examples", "often", "You often ask for an example. Add one to every explanation?", r"\b(?:give (?:me )?(?:an?|some|another) example|with (?:an? )?examples?|real.?life example)\b|उदाहरण"),
    "plain": ("formatting", "light", "You often ask for fewer lists. Write in plain paragraphs by default?", r"\b(?:no (?:bullets?|bullet points|lists|tables|headings)|without (?:bullets?|bullet points|lists|headings)|in (?:a )?paragraphs?)\b"),
}
_WISHES = {kind: (field, choice, offer, re.compile(pattern, re.I)) for kind, (field, choice, offer, pattern) in _WISHES.items()}
CHATS_NEEDED, WINDOW_S, DAY_S = 3, 60 * 86400, 86400


def style_wish(message) -> str:
    """The kind of a short style remark ("make it shorter"), or ''. A long request with its own limits is not one."""
    message = str(message or "")
    if len(message) > 120 or re.search(r"\b(?:e-?mail|essay|story|poem|letter|article|code|function|title|caption)\b", message, re.I):
        return ""
    return next((kind for kind, (*_, pattern) in _WISHES.items() if pattern.search(message)), "")


# ------------------------------------------------------------------ thumbs up and down
# reason -> (what the model is told, the style wish it stands for)
_DO = {"long": "Write this answer clearly shorter than you would otherwise, about half as long", "short": "Write this answer clearly fuller than you would otherwise, with more explanation and an example",
       "complicated": "Write this answer in everyday words and short sentences, and explain any technical word"}
FEEDBACK_REASONS = {"long": ("too long", "short"), "short": ("too short", "long"), "complicated": ("too complicated", "simple"), "wrong": ("not correct", ""), "offtopic": ("not what was asked", "")}


def feedback_note(ratings, again="") -> str:
    """One instruction from the marks in this chat, '' without any. ratings: [(value, reason)] of its answers, newest first.
    again: the mark of the answer that is being written anew ("down" or "down:wrong")."""
    if again.startswith("down"):
        said = FEEDBACK_REASONS.get(again.partition(":")[2], ("",))[0]
        return "The user rejected the previous answer to this message" + (f" as {said}" if said else "") + ". Work it out again from the start and write a better one; do not mention this note."
    style = list(dict.fromkeys(reason for value, reason in ratings[:6] if value != "up" and FEEDBACK_REASONS.get(reason, ("", ""))[1]))[:1]  # the newest wish counts
    value, reason = ratings[0] if ratings else ("", "")
    if style:
        return f"In this chat the user marked an answer of yours as {FEEDBACK_REASONS[style[0]][0]}. {_DO[style[0]]}, unless the message itself asks for another length or form; do not mention it."
    if value == "down":
        said = FEEDBACK_REASONS.get(reason, ("not good",))[0]
        return f"The user marked your previous answer as {said}. Do not rely on it or repeat it without checking; do not mention this note unless the message is about it."
    if value == "up":
        return "The user marked your previous answer as good: keep its length and style where that fits this message."
    return ""


class StyleLearner:
    def __init__(self, con, lock, profiles):
        self.con, self.lock, self.profiles = con, lock, profiles
        with self.lock, self.con:
            self.con.execute("CREATE TABLE IF NOT EXISTS style_events(id INTEGER PRIMARY KEY, chat_id TEXT, kind TEXT, created REAL)")
            self.con.execute("CREATE TABLE IF NOT EXISTS style_offers(kind TEXT PRIMARY KEY, state TEXT, created REAL)")

    def seen(self, kind, chat, cfg, now=None) -> dict | None:
        """Note one wish; returns an offer {kind, text} when it is time to ask."""
        if kind not in _WISHES or not chat:
            return None
        now = time.time() if now is None else now
        field, choice, offer, _ = _WISHES[kind]
        with self.lock, self.con:
            self.con.execute("DELETE FROM style_events WHERE created<?", (now - WINDOW_S,))
            self.con.execute("INSERT INTO style_events(chat_id,kind,created) VALUES(?,?,?)", (str(chat), kind, now))
            chats = self.con.execute("SELECT count(DISTINCT chat_id) FROM style_events WHERE kind=?", (kind,)).fetchone()[0]
            asked = self.con.execute("SELECT 1 FROM style_offers WHERE kind=?", (kind,)).fetchone()
            recent = self.con.execute("SELECT 1 FROM style_offers WHERE created>?", (now - DAY_S,)).fetchone()
        if chats < CHATS_NEEDED or asked or recent or self.profiles.active("", cfg)["spec"][field] == choice:
            return None
        with self.lock, self.con:
            self.con.execute("INSERT INTO style_offers(kind,state,created) VALUES(?,'asked',?)", (kind, now))
        return {"kind": kind, "text": offer}

    def accept(self, kind, cfg) -> str:
        """Put the wish into the default style; the shipped Standard stays as it is and becomes "My style". Returns the style's id."""
        field, choice, *_ = _WISHES[kind]
        current = self.profiles.active("", cfg)
        spec = {**current["spec"], field: choice}
        saved = self.profiles.save("My style" if current["id"] == "standard" else current["name"], spec, "" if current["id"] == "standard" else current["id"], current["memory"])
        self._state(kind, "accepted")
        return saved["id"]

    def refuse(self, kind) -> None:
        if kind in _WISHES:
            self._state(kind, "refused")

    def _state(self, kind, state):
        with self.lock, self.con:
            self.con.execute("INSERT INTO style_offers(kind,state,created) VALUES(?,?,?) ON CONFLICT(kind) DO UPDATE SET state=excluded.state", (kind, state, time.time()))
