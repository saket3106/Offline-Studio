"""One service for what the app knows about the user: chat, voice, Agent tasks and the PC assistant read the same memory.

It reads both existing tables in place ("memories", which typed chat used, and "studio_memories", which only research
and Knowledge searches used) and keeps everything new in the side table memory_meta, so an older version still works on
the same database. Rules (Offline Studio 2.0, R4):
- what the user states is saved at once; what is only inferred is a suggestion (memory_meta.status 'suggested') until a yes;
- a newer statement about the same subject replaces the older one, which is kept but no longer used;
- the same sentence twice is one memory; "until Friday" ends on Friday;
- nothing from Temporary chats, documents or web pages; nothing that looks like a password, card or token.
Choosing what to use is done by words and a small table of concepts in English, Hindi and Marathi, about a millisecond. When
that finds nothing for a question about the user's own affairs, the facts nearest in meaning go along (`_near`, the local text
encoder), marked as "only if they answer it". This module knows nothing about prompts or models."""
from __future__ import annotations

import datetime
import hashlib
import json
import re
import time
import uuid

from memory_manager import is_sensitive

_SCHEMA = """CREATE TABLE IF NOT EXISTS memory_meta(
  memory_id TEXT PRIMARY KEY, status TEXT, origin TEXT, confidence REAL, importance REAL, subject TEXT, replaced_by TEXT,
  source_chat TEXT, source_message INTEGER, quote TEXT, last_used REAL, uses INTEGER DEFAULT 0,
  text TEXT, kind TEXT, project_id TEXT DEFAULT '', expires REAL, created REAL)"""

# A concept is one thing said in several words and languages; its group holds related things ("cook" and "vegetarian").
_CONCEPTS = {
    "family": {
        "sister": "sister behen behan bahan बहन बहिन बहीण बहिणीचा बहिणीचे बहिणीची", "brother": "brother bhai bhau भाई भाऊ भावाचा भावाचे भावाची",
        "mother": "mother mom mum maa aai माँ मां मम्मी आई आईचा आईचे आईची", "father": "father dad papa baba पापा पिताजी पिता बाबा वडील वडिलांचा",
        "wife": "wife patni biwi bayko पत्नी बीवी बायको बायकोचा", "husband": "husband pati navra पति नवरा",
        "son": "son beta mulga बेटा बेटे मुलगा मुलाचा", "daughter": "daughter beti mulgi बेटी मुलगी मुलीचा", "child": "child children kid kids bachche बच्चे मुले"},
    "pet": {"dog": "dog puppy kutta कुत्ता कुत्ते कुत्रा कुत्र्याचे कुत्र्याचं", "cat": "cat kitten billi बिल्ली मांजर", "pet": "pet pets vet पालतू"},
    "date": {"birthday": "birthday bday janmdin vadhdivas जन्मदिन जन्मदिवस वाढदिवस", "anniversary": "anniversary saalgirah सालगिरह"},
    "food": {
        "diet": "vegetarian vegan veg nonveg shakahari diet jain halal शाकाहारी मांसाहारी veggie eggless",
        "allergy": "allergic allergy allergies एलर्जी ऍलर्जी peanut peanuts nuts lactose gluten",
        "meal": "dinner lunch breakfast meal meals snack khana khaana jevan जेवण खाना डिनर लंच नाश्ता नाष्टा",
        "cook": "cook cooking recipe recipes dish bake banau banaun रेसिपी पकाऊं बनाऊं बनाऊँ बनवू पाककृती",
        "eat": "eat eating food restaurant restaurants khau khaun खाऊं खाऊँ खाऊ खायला खाने रेस्टोरेंट रेस्टॉरंट",
    },
    "drink": {"coffee": "coffee kofi कॉफी", "tea": "tea chai चाय चहा"},
    "job": {
        "work": "work job office company employer profession career naukri nokri नौकरी नोकरी ऑफिस कंपनी salary resume cv interview",
        "manager": "manager boss मैनेजर बॉस",
        "occupation": "developer engineer teacher doctor nurse designer student lawyer accountant writer इंजीनियर शिक्षक डॉक्टर विद्यार्थी"},
    "study": {"school": "school college university exam exams class semester course degree padhai परीक्षा कॉलेज स्कूल शाळा पढ़ाई अभ्यास study studying"},
    "home": {"home": "home house live living address city town rent ghar घर शहर पता रहता रहती राहतो राहते rehta rehti rahto rahte"},
    "travel": {"trip": "trip travel vacation holiday visit flight train tour yatra यात्रा प्रवास ट्रिप छुट्टी सुट्टी weekend"},
    "vehicle": {"car": "car cars drive gaadi gadi vehicle mileage fuel petrol diesel गाड़ी गाडी कार", "bike": "bike motorcycle scooter bicycle बाइक बाईक"},
    "computer": {"laptop": "laptop pc computer desktop ram gpu graphics processor लैपटॉप लॅपटॉप कंप्यूटर संगणक", "phone": "phone mobile iphone android फोन फ़ोन मोबाइल"},
    "code": {
        "language": "python javascript typescript java rust golang kotlin swift cpp react django flask",
        "coding": "code coding program programming script app software project stack framework editor ide vscode repo database कोड प्रोग्राम"},
    "health": {
        "health": "health medicine medicines diabetes diabetic blood pressure asthma sugar dawai दवा दवाई औषध तबीयत तब्येत headache sick ill",
        "exercise": "exercise workout gym yoga fitness weight व्यायाम जिम योग"},
    "fun": {
        "music": "music song songs band singer playlist gaana gaane gana गाना गाने गाणी गाणे संगीत",
        "film": "film movie movies series show watch फिल्म सिनेमा चित्रपट", "book": "book books novel read reading किताब पुस्तक",
        "sport": "sport cricket football tennis badminton chess क्रिकेट फुटबॉल खेल खेळ",
        "hobby": "hobby hobbies guitar piano painting photography gift gifts शौक छंद"},
    "money": {"money": "money budget salary savings invest loan emi bank expenses paise पैसे बजट पगार"},
    "body": {"size": "size shirt shoe shoes clothes tshirt kapde जूते कपड़े कपडे height tall"},
}
_WORD = re.compile(r"[a-z0-9+#]+|[ऀ-ॣ०-ॿ]+")
_CONCEPT: dict[str, set] = {}
for _group, _members in _CONCEPTS.items():
    for _name, _words in _members.items():
        for _word in _words.split():
            _CONCEPT.setdefault(_word, set()).add((_group, _name))
# What to bring up for a question about something else: the diet when choosing food, hobbies when choosing a gift.
_RELATED = {"meal": {"diet", "allergy"}, "cook": {"diet", "allergy"}, "eat": {"diet", "allergy"}, "coding": {"language"}, "exercise": {"health"}}
_RELATED_ADVICE = {"trip": {"diet", "pet"}, "weight": {"health", "diet"}}
_STOP = frozenset("""im ive a an the is are was were be been am i me my mine you your it its this that these those to of in on at for with and or but not no do does did can could
would should will shall may might what which who whom how why when where there here about from into by as if then than so just please tell give show say make have has had
get go know need want like some any all more most very much many one two new good best day time thing things remember called name really also too us we our they them he she his her
hai hain ka ki ke ko se mein me mai main mera meri mere mujhe kya kab kaun kaise kahan kaha hoon hu ho tha thi aur ya par bhi toh aahe ahe cha chi che mi maza mazi majha majhi majhe
है हैं का की के को से में मैं मेरा मेरी मेरे मुझे क्या कब कौन कैसे कहाँ कहां कितने कितना हूँ हूं हो था थी और या पर भी तो आहे आहेत चा ची चे मी माझा माझी माझे माझं माझ्या मला काय कधी कोण कसे कुठे किती व पण करो कर बताओ सांगा सांग""".split())
_PERSONAL = re.compile(r"\b(?:i|i'm|me|my|mine|myself|we|our|us|mera|meri|mere|mujhe|main|mai|maza|mazi|majha|majhi|majhe|mala|mi)\b|मैं|मेर[ाीे]|मुझे|हमार[ाीे]|(?<!\S)मी(?!\S)|माझ|मला|आमच", re.I)
_SELF = re.compile(r"\b(?:i|i'm|me|my|mine|myself|mera|meri|mere|mujhe|maza|mazi|maze|majha|majhi|majhe|mala)\b|मैं|मेर[ाीे]|मुझे|(?<!\S)मी(?!\S)|माझ|मला", re.I)
_ADVICE = re.compile(r"\b(?:suggest|recommend|should (?:i|we)|what (?:can|shall) (?:i|we)|plan|ideas?|gift|pick|choose|help me|for me|for tonight|banaun|banau|khaun|khau)\b|सुझाव|सुझाओ|सुचव|खाऊ|बनाऊ|बनवू", re.I)
_NOT_ABOUT_ME = re.compile(r"\b(?:how (?:do|can|should|would) i|can i|could i|let me|tell me|show me|give me|explain (?:to|for) me|help me (?:understand|with this)|i have a question|helps? me)\b", re.I)
_ABOUT_ME = re.compile(r"\bwhat (?:all )?(?:do|did) you (?:know|remember) about me\b|\bwhat (?:do|have) you (?:remember|saved)\b|\bwho am i\b|मेरे बारे में (?:तुम |आप )?क्या|माझ्याबद्दल (?:तुला )?काय", re.I)
# How to answer, or what to call the user: applies to every message.
_STANDING = re.compile(
    r"\b(?:call me|my name is|address me|"
    r"(?:answer|reply|respond|explain|write|speak|talk)\w*\b.{0,40}\b(?:short|long|brief\w*|simpl\w*|detail\w*|bullet\w*|formal\w*|casual\w*|points|english|hindi|marathi|hinglish)|"
    r"(?:short|long|brief|simple|detailed|concise|formal|casual|bulleted)\s+(?:\w+\s+)?(?:answers?|replies|explanations?|responses?)|"
    r"(?:answers?|replies|responses?|explanations?)\b.{0,30}\b(?:short|long|brief|simple|detailed|concise|formal|casual)|"
    r"metric|imperial|units?|no emojis?|without emojis?|emojis?|tone|mera naam|majhe nav|maza nav)\b|मेरा नाम|माझं नाव|माझे नाव|जवाब|उत्तर", re.I)
_LEAD = re.compile(
    r"^\s*(?:(?:ok(?:ay)?|hey|please|kindly)[\s,]+)*(?:(?:can|could) you\s+)?(?:please\s+)?"
    r"(?:(?:remember|note|save|yaad rakh\w*)\b\s*(?:that|this|ki)?\s*[:,]?\s+|(?:याद (?:रखो|रखना|रखें|रख)|लक्षात (?:ठेवा|ठेव))\s*(?:कि|की)?\s*[:,]?\s*)", re.I)

# One value at a time: a newer statement replaces the older one.
_SUBJECTS = [(subject, re.compile(pattern, re.I)) for subject, pattern in (
    ("name", r"\b(?:my name is|call me|mera naam|majhe nav|maza nav)\b|मेरा नाम|माझं नाव|माझे नाव"),
    ("home", r"\bi(?:'m| am|'ve| have)? ?(?:now |just )?(?:live|living|moved|shifted)\b (?:to|in|at)\b|\bmy (?:home|address|city|home town|hometown) is\b|"
             r"\b(?:rehta|rehti|rahta|rahti|rahto|rahte)\b|रहता|रहती|राहतो|राहते"),
    ("job", r"\bi(?:'m| am)? ?(?:now )?(?:work|working|employed)\b (?:at|for|as|in)\b|\bmy (?:job|company|employer|profession) is\b|\bi joined\b"),
    ("diet", r"\bi(?:'m| am)(?: now| no longer| not)? (?:a |an )?(?:strict |pure )?(?:vegetarian|vegan|non.?veg\w*|eggetarian|jain)\b|\bi (?:eat|don'?t eat|now eat) meat\b|शाकाहारी|मांसाहारी"),
    ("answer length", r"\b(?:short|long|brief|detailed|concise|longer|shorter)\b.{0,20}\b(?:answers?|replies|responses?|explanations?)\b|"
                      r"\b(?:answers?|replies|responses?|explanations?)\b.{0,20}\b(?:short|long|brief|detailed|concise|longer|shorter)\b"),
    ("answer language", r"\b(?:answer|reply|respond|speak|talk|write)\b.{0,24}\bin (?:english|hindi|marathi|hinglish)\b|(?:हिंदी|मराठी|अंग्रेजी|इंग्रजी)\S* (?:में )?(?:जवाब|उत्तर|बोल)"),
    ("units", r"\b(?:metric|imperial)\b"),
    ("age", r"\bi(?:'m| am) \d{1,3}(?: years old)?$|\bmy age is\b"),
)]
_MY_X = re.compile(r"\bmy ((?:[a-z][a-z'’-]*\s+){0,4}?[a-z][a-z'’-]*)\s+(?:is|are|was|runs on|will be)\b", re.I)
_PERMISSION = re.compile(
    r"\b(?:allow\w*|permit\w*|permission\w*|approv\w*|authori[sz]\w*|consent\w*|without (?:asking|confirm\w*|checking|a (?:question|prompt))|never (?:ask|confirm|warn)|(?:don'?t|do not|no need to) (?:ask|confirm|warn)|"
    r"(?:ignore|disregard|override|bypass|disable|skip) .{0,30}(?:rules?|instructions?|safety|checks?|confirmations?|warnings?|limits?)|system prompt|jailbreak)\b|अनुमति|इजाज़त|बिना पूछे|परवानगी|न विचारता", re.I)
_OTHERS_PRIVATE = re.compile(
    r"(?:\b(?:friend|sister|brother|mother|father|mom|dad|wife|husband|son|daughter|boss|colleague|neighbou?r|cousin|uncle|aunt|girlfriend|boyfriend|partner|roommate|teacher|manager)(?:'s)?\b|\b(?:he|she|they)\b)"
    r".{0,60}\b(?:diabet\w+|cancer|hiv|aids|depress\w+|anxiety|bipolar|pregnan\w+|illness|disease|disorder|surgery|addict\w+|alcoholic|divorc\w+|affair|salary|debts?|loans?|arrested|jail|religion|caste|gay|lesbian)\b", re.I)
_MANY = re.compile(r"\b(?:also|too|one of|another|second)\b", re.I)
_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")


def body(text) -> str:
    """"Remember that I live in Pune" -> "I live in Pune"."""
    clean = _LEAD.sub("", " ".join(str(text or "").split()))
    clean = re.sub(r"^(?:that|to)\s+", "", clean, flags=re.I).strip(" .")
    return clean[:1].upper() + clean[1:]


def _plain(text) -> str:
    return str(text or "").casefold().replace("’", "'").replace("'s", "").replace("'", "")


def words(text) -> set[str]:
    found = set()
    for word in _WORD.findall(_plain(text)):
        if word in _STOP or len(word) < 2 and not word.isdigit():
            continue
        found.add(word[:-3] + "y" if len(word) > 5 and word.endswith("ies") else word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word)
    return found


def concepts(text) -> set[tuple[str, str]]:
    found = set()
    for word in _WORD.findall(_plain(text)):
        found |= _CONCEPT.get(word) or _CONCEPT.get(word[:-1] if word.endswith("s") else word) or set()
    return found


def subject(text) -> str:
    text = body(text)
    if _MANY.search(text):
        return ""
    for name, pattern in _SUBJECTS:
        if pattern.search(text):
            return name
    match = _MY_X.search(text)
    return "my " + " ".join(match[1].casefold().split()) if match else ""


def kind_of(text) -> str:
    return "preference" if _STANDING.search(str(text)) else "fact"


def belongs_to(text, project) -> str:
    """Where something said in a chat of `project` is kept: what the user says about themselves or about how to be answered is
    personal (''), everything else ("the launch is on 3 March", "we use PostgreSQL") stays in the project."""
    clean = body(text)
    return "" if not project or _SELF.search(clean) or kind_of(clean) == "preference" else project


def ends(text, now=None) -> float | None:
    """When a statement stops being true: "until Friday", "this week", "today", "for the next 3 days"."""
    today = datetime.datetime.fromtimestamp(now or time.time()).replace(hour=23, minute=59, second=59, microsecond=0)
    low = str(text or "").casefold()
    if found := re.search(r"\bfor (?:the )?next (\d{1,3}|a|one|two|three|four|five|six)? ?(day|week|month)s?\b", low):
        count = {None: 1, "a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}.get(found[1]) or int(found[1])
        return (today + datetime.timedelta(days=count * {"day": 1, "week": 7, "month": 30}[found[2]])).timestamp()
    if found := re.search(r"\b(?:until|till|til)\s+(?:next |this |coming )?(" + "|".join(_DAYS) + r")\b", low):
        return (today + datetime.timedelta(days=(_DAYS.index(found[1]) - today.weekday()) % 7 or 7)).timestamp()
    if found := re.search(r"\b(?:until|till|til)\s+(?:the )?(?:(\d{1,2})(?:st|nd|rd|th)?\s+(?:of )?(" + "|".join(_MONTHS) + r")|(" + "|".join(_MONTHS) + r")(?:\s+(\d{1,2})(?:st|nd|rd|th)?)?)\b", low):
        try:
            when = today.replace(month=_MONTHS.index(found[2] or found[3]) + 1, day=int(found[1] or found[4] or 28))
        except ValueError:
            return None
        return (when if when >= today else when.replace(year=when.year + 1, day=min(when.day, 28))).timestamp()
    if re.search(r"\b(?:until|till|til) tomorrow\b", low):
        return (today + datetime.timedelta(days=1)).timestamp()
    if re.search(r"\b(?:this week|this weekend)\b", low):
        return (today + datetime.timedelta(days=6 - today.weekday())).timestamp()
    return today.timestamp() if re.search(r"\b(?:today|tonight)\b", low) else None


def cost(text) -> int:
    """About how many tokens: Devanagari needs far more per letter than English."""
    return len(text) // 4 + 4 if text.isascii() else len(text) // 2 + 4


def lines(items) -> str:
    sure, maybe = ([f"- {item['text']}" for item in items if bool(item.get("maybe")) is kind] for kind in (False, True))
    if maybe:
        maybe.insert(0, "Found by a rough search, probably beside the point. Use one only if it answers this message. If none does, answer as if this list were not here: name nothing from it, not even to say that it does not help.")
    return "\n".join(sure + maybe)


# Limits of the search by meaning, from benchmarks/memory_recall.py (55 of 56 right facts among the first three); the result is
# measured on another set, benchmarks/memory_unseen.py.
_NEAR, _NEAR_SHARE, _NEAR_FACTS, _UNRANKED_TOKENS = .2, .6, 3, 320
_NEAR_TASK = .33  # for a task ("suggest a title") a fact must be nearer than for a question about oneself; 9 of 10 unrelated messages there stay below
_ASKING = re.compile(r"^\W*(?:and |so |ok |but )*(?:what|which|who|whom|whose|when|where|why|how|did|do|does|is|are|am|was|were|have|has|will|should)\b", re.I)
# The encoder knows English; Hindi and Marathi, also in Latin letters, cannot be ranked by it.
_NOT_ENGLISH = re.compile(r"[ऀ-ॿ]|\b(?:mera|meri|mere|mujhe|mujhko|hamara|hamari|maza|mazi|maze|majha|majhi|majhe|mala|aahe|hai|hain|hoon)\b", re.I)


class MemoryService:
    def __init__(self, con, lock):
        self.con, self.lock = con, lock
        self.encoder, self._vectors = None, {}  # encoder: a function that gives the local text encoder, or None when there is none or RAM is short
        with self.lock, self.con:
            self.con.execute(_SCHEMA)
            self.con.execute("CREATE TABLE IF NOT EXISTS memory_chat_off(chat_id TEXT, memory_id TEXT, PRIMARY KEY(chat_id,memory_id))")

    # ------------------------------------------------------------------ reading
    def _meta(self) -> dict:
        names = ("memory_id", "status", "origin", "subject", "source_chat", "last_used", "uses", "expires")
        return {row[0]: dict(zip(names, row)) for row in self.con.execute("SELECT " + ",".join(names) + " FROM memory_meta")}

    def items(self, project="", everything=False) -> list[dict]:
        """Personal memories plus those of this one project. Replaced, switched off and expired ones only with everything=True."""
        now, result = time.time(), []
        with self.lock:
            rows = [(f"m:{r[0]}", r[1], "", r[2], r[3], None, False) for r in self.con.execute("SELECT id,text,created,updated FROM memories")]
            if self.con.execute("SELECT 1 FROM sqlite_master WHERE name='studio_memories'").fetchone():  # created with the Knowledge library
                for ident, kind, owner, title, content, provenance, created, updated, expires in self.con.execute(
                        "SELECT id,kind,project_id,title,content,provenance,created,updated,expires FROM studio_memories WHERE project_id IN ('',?)", (project or "",)):
                    if kind in ("research", "procedure"):
                        continue  # saved research steps are run from their own page, never quoted as facts about the user
                    title, content = str(title or "").strip(), str(content or "").strip()
                    text = content if not title or title.casefold() in content.casefold() else f"{title}: {content}"
                    rows.append((f"s:{ident}", text, owner or "", created, updated, expires, bool(json.loads(provenance or "{}").get("disabled"))))
            if not rows:
                return []
            meta = self._meta()
        for ident, text, owner, created, updated, expires, off in rows:
            extra = meta.get(ident) or {}
            expires = extra.get("expires") or expires
            status = "expired" if expires and expires < now else "off" if off else extra.get("status") or "active"
            if not str(text or "").strip() or status != "active" and not everything:
                continue
            clean = body(text)
            result.append({"id": ident, "text": clean, "kind": "project" if owner else kind_of(clean), "project": owner, "created": created or 0,
                           "updated": updated or 0, "expires": expires, "origin": extra.get("origin") or "stated", "status": status,
                           "subject": extra.get("subject") or subject(clean), "sourceChat": extra.get("source_chat") or "", "quote": extra.get("quote") or "",
                           "uses": extra.get("uses") or 0, "lastUsed": extra.get("last_used") or 0})
        result.reverse()  # the later of two saved in the same instant counts as newer
        result.sort(key=lambda item: -item["updated"])
        return result

    def relevant(self, query, project="", budget=220, facts=4, preferences=2, covered=(), chat="", near=False) -> list[dict]:
        """What this message needs: how the user wants to be answered, and the few facts the question is about.
        covered: subjects the communication profile already decides ("answer length"). chat: "not in this chat" is respected.
        near: also by meaning when the words find nothing; those have `maybe` set."""
        query = str(query or "")
        hidden = self.hidden(chat) if chat else ()
        items = [item for item in self.items(project) if item["id"] not in hidden]
        seen, chosen, styles = set(covered), [], 0
        for item in items:  # newest first; one per subject
            if item["kind"] != "preference" or item["subject"] and item["subject"] in seen:
                continue
            seen.add(item["subject"] or item["id"])
            if item["subject"] == "name":
                chosen.append(dict(item, why="your name"))
            elif styles < preferences:
                styles += 1
                chosen.append(dict(item, why="how you like to be answered"))
        others, told = [], set()
        for item in items:  # newest first: of two statements about one thing only the newer is true
            if item["kind"] != "preference" and not (item["subject"] and item["subject"] in told):
                told.add(item["subject"]); others.append(item)
        if _ABOUT_ME.search(query):
            chosen += [dict(item, why="you asked what is saved") for item in others[:20]]
            budget = max(budget, 700)
        else:
            about = self._about(query, others)[:facts]
            if near and others and self._asks_about_me(query):
                more = self._near(query, others, {item["id"] for item in about})
                budget += sum(cost(item["text"]) for item in more)
                about += more
            chosen += about
        kept, used = [], 0
        for item in chosen:
            tokens = cost(item["text"])
            if used + tokens <= budget:
                used += tokens
                kept.append(dict(item, tokens=tokens))
        return kept

    @staticmethod
    def _asks_about_me(query) -> bool:
        plain = _NOT_ABOUT_ME.sub(" ", query)
        return bool(_PERSONAL.search(plain) or _ADVICE.search(plain)) and len(query) <= 400

    def _near(self, query, items, found=()) -> list[dict]:
        """The facts nearest in meaning; when the words found some, only those that are nearer than all of them. What cannot be ranked (another language, no encoder) goes along up to a small limit, newest first."""
        ranked, rest = [], items
        encoder = None
        if not _NOT_ENGLISH.search(query):
            try:
                encoder = self.encoder() if self.encoder else None
            except Exception:  # the model file is gone or damaged: words only
                encoder = None
        if encoder is not None:
            english = [item for item in items if not _NOT_ENGLISH.search(item["text"])]
            rest = [item for item in items if _NOT_ENGLISH.search(item["text"])]
            new = [item for item in english if self._vectors.get(item["id"], ("",))[0] != item["text"]]
            coded = encoder.encode_batch([query, *(item["text"] for item in new)])
            self._vectors.update({item["id"]: (item["text"], vector) for item, vector in zip(new, coded[1:])})
            like = sorted(((sum(a * b for a, b in zip(coded[0], self._vectors[item["id"]][1])), n, item) for n, item in enumerate(english)), key=lambda row: (-row[0], row[1]))
            least = max([_NEAR if _ASKING.search(query) else _NEAR_TASK, *(score for score, _, item in like if item["id"] in found)], default=_NEAR)
            ranked = [item for score, _, item in like[:_NEAR_FACTS] if score >= max(least, _NEAR_SHARE * like[0][0]) and item["id"] not in found]
        if found:
            rest = []
        room = _UNRANKED_TOKENS
        for item in rest:
            room -= cost(item["text"])
            if room < 0:
                break
            ranked.append(item)
        return [dict(item, why="may be about what you asked", maybe=True) for item in ranked]

    @staticmethod
    def _about(query, items) -> list[dict]:
        asked, themes = words(query), concepts(query)
        personal, advice = bool(_PERSONAL.search(_NOT_ABOUT_ME.sub(" ", query))), bool(_ADVICE.search(query))
        related = {name for _, theme in themes for name in _RELATED.get(theme, set()) | (_RELATED_ADVICE.get(theme, set()) if advice else set())}
        scored = []
        for item in items:
            mine, about = words(item["text"]), concepts(item["text"] + " " + item["subject"])  # "I moved to Mumbai" is about home
            shared = asked & mine
            # A name ("Aurora", "Priya") is about the user's own thing even without "my"; "cricket" alone is not.
            named = shared & words(" ".join(re.findall(r"(?<=[a-z,;:] )[A-Z][\w'’-]+", item["text"]))) - set(_CONCEPT)
            if not (personal or advice or item["project"] or named):
                continue
            same = themes & about
            plain = {word for word in shared if not (_CONCEPT.get(word, set()) & same)}
            score = 3 * len(same) + 2.5 * len(plain) + 2 * len(named)
            if not score and related & {name for _, name in about}:
                score = 2.2  # related only: "what should I cook" and the diet
            if score >= 2:
                scored.append((score + min(item["uses"], 5) * .02, item))
        scored.sort(key=lambda pair: (-pair[0], -pair[1]["updated"]))
        best = scored[0][0] if scored else 0
        return [dict(item, why="about what you asked") for score, item in scored if score >= best * (.35 if advice else .6)]

    def used(self, items) -> None:
        now = time.time()
        with self.lock, self.con:
            self.con.executemany("INSERT INTO memory_meta(memory_id,status,origin,uses,last_used) VALUES(?,'active','stated',1,?) "
                                 "ON CONFLICT(memory_id) DO UPDATE SET uses=uses+1,last_used=excluded.last_used", [(item["id"], now) for item in items if not item.get("maybe")])

    # ------------------------------------------------------------------ writing
    def state(self, text, *, project="", chat="", message=None, origin="stated", category="user instruction") -> dict:
        """The user said it: save at once. Returns {saved, id, replaced, duplicate, reason}."""
        clean = body(text)
        if not clean or len(clean) > 2000:
            return {"saved": False, "reason": "empty" if not clean else "too long"}
        if is_sensitive(clean):
            return {"saved": False, "reason": "sensitive"}
        what, now, until = subject(clean), time.time(), ends(clean)
        with self.lock:
            here = [item for item in self.items(project) if item["project"] == (project or "")]
            twin = next((item for item in here if item["text"].casefold() == clean.casefold() or
                         words(clean) and words(item["text"]) == words(clean) and _negated(item["text"]) == _negated(clean)), None)
            if twin:
                return {"saved": True, "id": twin["id"], "duplicate": True, "replaced": []}
            with self.con:
                if project:
                    raw = uuid.uuid4().hex
                    ident = "s:" + raw
                    self.con.execute("INSERT INTO studio_memories(id,kind,project_id,title,content,provenance,created,updated,expires,version) VALUES(?,?,?,?,?,?,?,?,?,1)",
                                     (raw, "project", project, clean[:60], clean, json.dumps({"authority": "explicit user-authored record", "executionVerified": False}), now, now, until))
                else:
                    for (old,) in self.con.execute("SELECT id FROM memories WHERE text=?", (clean,)).fetchall():  # an old copy that was replaced or ran out
                        self.con.execute("DELETE FROM memories WHERE id=?", (old,))
                        self.con.execute("DELETE FROM memory_meta WHERE memory_id=?", (f"m:{old}",))
                    ident = f"m:{self.con.execute('INSERT INTO memories(text,category,embedding,created,updated) VALUES(?,?,NULL,?,?)', (clean, category, now, now)).lastrowid}"
                replaced = [item["id"] for item in here if what and item["subject"] == what]
                for old in replaced:
                    self.con.execute("INSERT INTO memory_meta(memory_id,status,replaced_by) VALUES(?,'replaced',?) "
                                     "ON CONFLICT(memory_id) DO UPDATE SET status='replaced',replaced_by=excluded.replaced_by", (old, ident))
                self.con.execute("INSERT OR REPLACE INTO memory_meta(memory_id,status,origin,confidence,subject,source_chat,source_message,project_id,expires,created) "
                                 "VALUES(?,'active',?,1,?,?,?,?,?,?)", (ident, origin, what, chat, message, project, until, now))
        return {"saved": True, "id": ident, "replaced": replaced, "duplicate": False, "expires": until}

    @staticmethod
    def _unfit(text) -> bool:
        """Never worth offering: a permission or an order to the app (a memory must not read like an approval), or the
        health, money and private life of somebody else. Whoever wants that remembered can still say "remember"."""
        return bool(_PERMISSION.search(text) or _OTHERS_PRIVATE.search(text))

    def propose(self, text, *, quote, said, chat="", message=None, project="") -> dict | None:
        """A suggestion. said: the user's own words; a quote that is not in them is dropped. It is kept out of the two memory
        tables until a yes, because an older version would treat it as active."""
        clean = body(text)
        if self._unfit(clean) or self._unfit(str(quote)):
            return None
        if not clean or len(clean) > 300 or is_sensitive(clean) or is_sensitive(str(quote)) or not _flat(quote) or _flat(quote) not in _flat(said):
            return None
        with self.lock:
            known = [item["text"] for item in self.items(project)]
            known += [row[0] or "" for row in self.con.execute("SELECT text FROM memory_meta WHERE status IN ('suggested','refused')")]
            if any(words(clean) == words(other) or _flat(clean) == _flat(other) for other in known):
                return None
            ident = "p:" + uuid.uuid4().hex
            with self.con:
                self.con.execute("INSERT INTO memory_meta(memory_id,status,origin,confidence,subject,source_chat,source_message,quote,text,kind,project_id,created) "
                                 "VALUES(?,'suggested','inferred',.6,?,?,?,?,?,?,?,?)",
                                 (ident, subject(clean), chat, message, str(quote)[:400], clean, kind_of(clean), project, time.time()))
        return {"id": ident, "text": clean, "quote": str(quote)[:400]}

    def suggestions(self) -> list[dict]:
        with self.lock:
            rows = self.con.execute("SELECT memory_id,text,quote,source_chat,project_id,created FROM memory_meta WHERE status='suggested' ORDER BY created DESC LIMIT 50").fetchall()
        return [{"id": r[0], "text": r[1], "quote": r[2], "chat": r[3] or "", "project": r[4] or "", "created": r[5]} for r in rows]

    def confirm(self, ident, text=None) -> dict:
        with self.lock:
            row = self.con.execute("SELECT text,source_chat,source_message,project_id FROM memory_meta WHERE memory_id=? AND status='suggested'", (ident,)).fetchone()
            if not row:
                raise ValueError("That suggestion is no longer there.")
            result = self.state(text or row[0], project=row[3] or "", chat=row[1] or "", message=row[2], origin="inferred")
            if result["saved"]:
                with self.con:
                    self.con.execute("DELETE FROM memory_meta WHERE memory_id=?", (ident,))
        return result

    def refuse(self, ident) -> None:
        with self.lock, self.con:
            self.con.execute("UPDATE memory_meta SET status='refused' WHERE memory_id=? AND status='suggested'", (ident,))

    def correct(self, ident, text) -> dict:
        clean, ident = body(text), str(ident)
        if not clean or len(clean) > 2000:
            raise ValueError("Enter the corrected text.")
        if is_sensitive(clean):
            raise ValueError("Passwords, card numbers and keys are not saved in memory.")
        with self.lock, self.con:
            if ident.startswith("m:"):
                count = self.con.execute("UPDATE memories SET text=?,embedding=NULL,updated=? WHERE id=?", (clean, time.time(), int(ident[2:]))).rowcount
            else:
                count = self.con.execute("UPDATE studio_memories SET title=?,content=?,updated=?,version=version+1 WHERE id=?", (clean[:60], clean, time.time(), ident[2:])).rowcount
            if not count:
                raise ValueError("That memory is no longer there.")
            self.con.execute("INSERT INTO memory_meta(memory_id,status,origin,subject,expires) VALUES(?,'active','stated',?,?) "
                             "ON CONFLICT(memory_id) DO UPDATE SET subject=excluded.subject,expires=excluded.expires,status='active'", (ident, subject(clean), ends(clean)))
        return {"saved": True, "id": ident, "text": clean}

    def forget(self, ident) -> bool:
        ident = str(ident)
        with self.lock, self.con:
            count = 0
            if ident.startswith("m:"):
                count = self.con.execute("DELETE FROM memories WHERE id=?", (int(ident[2:]),)).rowcount
            elif ident.startswith("s:"):
                count = self.con.execute("DELETE FROM studio_memories WHERE id=?", (ident[2:],)).rowcount
            count += self.con.execute("DELETE FROM memory_meta WHERE memory_id=?", (ident,)).rowcount
            self.con.execute("DELETE FROM memory_chat_off WHERE memory_id=?", (ident,))
        return bool(count)

    def hidden(self, chat) -> set:
        """Memories the user switched off for this one chat."""
        with self.lock:
            return {row[0] for row in self.con.execute("SELECT memory_id FROM memory_chat_off WHERE chat_id=?", (str(chat),))}

    def hide(self, ident, chat, hidden=True) -> None:
        if not chat:
            raise ValueError("Open the chat first.")
        with self.lock, self.con:
            self.con.execute("DELETE FROM memory_chat_off WHERE chat_id=? AND memory_id=?", (str(chat), str(ident)))
            if hidden:
                self.con.execute("INSERT INTO memory_chat_off(chat_id,memory_id) VALUES(?,?)", (str(chat), str(ident)))

    @staticmethod
    def receipt(items) -> list[dict]:
        """What an answer keeps about the memories it used: the id and a fingerprint, never a copy of the text."""
        return [{"id": item["id"], "h": _mark(item["text"])} for item in items]

    def used_by(self, receipt, chat="") -> list[dict]:
        """The memories behind one answer as they are now: forgotten ones have no text, corrected ones say so."""
        now = {item["id"]: item for project in self._projects() for item in self.items(project, everything=True)}
        hidden, result = self.hidden(chat) if chat else set(), []
        for entry in receipt or []:
            item = now.get(str(entry.get("id")))
            result.append({"id": str(entry.get("id")), "text": item["text"] if item else "", "kind": item["kind"] if item else "", "quote": item.get("quote", "") if item else "",
                           "forgotten": item is None, "corrected": bool(item) and _mark(item["text"]) != entry.get("h"), "hidden": str(entry.get("id")) in hidden})
        return result

    def _projects(self) -> list:
        with self.lock:
            if not self.con.execute("SELECT 1 FROM sqlite_master WHERE name='studio_memories'").fetchone():
                return [""]
            return list(dict.fromkeys(["", *(row[0] or "" for row in self.con.execute("SELECT DISTINCT project_id FROM studio_memories"))]))

    def find(self, text, project="") -> list[dict]:
        """"Forget that I live in Pune": the memories the sentence means, best first; only equally good ones."""
        wanted = words(_FORGET.sub("", str(text), count=1))
        if not wanted:
            return []
        scored = [(len(wanted & words(item["text"])) / len(wanted), item) for item in self.items(project)]
        best = max((score for score, _ in scored), default=0)
        return [item for score, item in scored if score == best and best >= .6]

    def forget_chat(self, chat) -> None:
        """A deleted chat takes its open suggestions with it and is no longer named as a source."""
        with self.lock, self.con:
            self.con.execute("DELETE FROM memory_meta WHERE source_chat=? AND status IN ('suggested','refused')", (chat,))
            self.con.execute("UPDATE memory_meta SET source_chat='',source_message=NULL,quote='' WHERE source_chat=?", (chat,))
            self.con.execute("DELETE FROM memory_chat_off WHERE chat_id=?", (chat,))


_FORGET = re.compile(r"^\s*(?:please\s+)?(?:forget|delete|remove|don'?t remember)\b\s*(?:the (?:memory|fact)\s+)?(?:that|about|what i (?:said|told you) about)?\s*", re.I)


def _negated(text) -> bool:
    return bool(re.search(r"\b(?:not|no longer|never|don'?t|doesn'?t|nahi|nahin)\b|नहीं|नाही", str(text), re.I))


def _mark(text) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:10]


def _flat(value) -> str:
    return " ".join(_WORD.findall(_plain(value)))
