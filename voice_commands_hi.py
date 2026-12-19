"""Hindi and Marathi PC commands, in Devanagari or typed Latin letters, turned into the English sentence the command rules know.

  "आवाज़ थोड़ी बढ़ा दो" -> "volume up"        "पाच मिनिटांचा टायमर लाव" -> "set a timer for 5 minutes"
  "क्रोम उघड"          -> "open chrome"      "kitne baje hain"          -> "what time is it"

Words become concepts (VOLUME, LESS, OPEN ...), and a sentence counts only when every word of it is understood or sits where
a name belongs. Anything else returns None and goes the normal way, so a question or a chat sentence is never a command.
"""
from __future__ import annotations

import re

_DEVANAGARI = re.compile("[ऀ-ॿ]")
_NUKTA = {"क़": "क", "ख़": "ख", "ग़": "ग", "ज़": "ज", "ड़": "ड", "ढ़": "ढ", "फ़": "फ"}


def _plain(word: str) -> str:
    """One spelling for words people and Whisper write in several ways (nukta, chandrabindu, short vowel signs)."""
    for old, new in _NUKTA.items():
        word = word.replace(old, new)
    word = word.replace("़", "").replace("ँ", "ं").replace("ॅ", "े").replace("ॉ", "ो").replace("ऑ", "ओ").replace("ऍ", "ए")
    return re.sub("([कखगघचछजझटठडढतथदधनपफबभमयरलवशषसह])ं(?=$)", r"\1ं", word)


_WORDS = {
    # what to do
    "OPEN": "खोलो खोल खोलिए खोलिये खोलना खोलें ओपन उघड उघडा उघडून उघडशील | kholo khol kholiye kholna ughad ughada ughda ugad",
    "CLOSE": "बंद बन्द क्लोज | band bandh",
    "ON": "चालू चालु शुरू शुरु ऑन सुरू सुरु | chalu chaalu shuru suru",
    "PLAY": "बजाओ बजा बजाइए बजाना चलाओ चला चलाइए लगाओ लगा लगाइए प्ले लाव लावा लावून वाजव वाजवा | bajao baja bajaao chalao chalaao lagao lagaao laav lav lava laava vajav vajva wajav wajva",
    "TELL": "सुनाओ सुना सुनाइए ऐकव ऐकवा | sunao suna aikav aikava",  # a song, but also a story or the news
    "STOP": "रोको रोक रोकिए थांबव थांबवा पॉज पॉझ | roko rok thambav thamb thambva thambava",
    "RESUME": "जारी | jaari",
    "LESS": "कम घटाओ घटा धीमी धीमा धीरे कमी हळू | kam ghatao dheemi dheema dhire dheere kami halu",
    "MORE": "बढ़ाओ बढ़ा बढ़ाइए बढ़ाना बढाओ बढा ज्यादा तेज जोर वाढव वाढवा जास्त मोठा मोठी मोठ्या | badhao badha badhaao badhaiye tez zyada jyada vadhav vadhva wadhav wadhva jast moth motha",
    "TAKE": "लो ले लीजिए खींचो खींच घे घ्या काढ काढा | lo ghe ghya kadh",
    "SHOW": "दिखाओ दिखा दाखव दाखवा | dikhao dikha dakhav dakhva",
    "FULL": "फुल पूरी पूरा पूर्ण मैक्स | full poori pura poora purna max",
    # things
    "VOLUME": "आवाज आवाज़ वॉल्यूम वोल्यूम वॉल्युम व्हॉल्यूम व्हॉल्युम साउंड | awaaz awaz aawaz aawaaz awaj aawaj volume sound",
    "BRIGHTNESS": "ब्राइटनेस ब्राईटनेस रोशनी चमक प्रकाश | brightness roshni chamak",
    "SONG": "गाना गाने गाणे गाणं गाणी संगीत म्यूजिक म्युझिक म्युजिक सॉन्ग वीडियो व्हिडिओ | gaana gana gaane gane gaana gaan gani ganne music song video",
    "NEXT": "अगला अगले अगली नेक्स्ट पुढचं पुढचे पुढचा पुढची पुढील | agla agle agli next pudhcha pudhche pudhchi pudhacha pudhach pudhche",
    "PREVIOUS": "पिछला पिछले पिछली मागचं मागचे मागचा मागची मागील | pichla pichhla pichle pichhle magcha magche magacha magil previous",
    "SCREENSHOT": "स्क्रीनशॉट स्क्रिनशॉट | screenshot",
    "TIMER": "टाइमर टायमर अलार्म | timer",
    "MINUTE": "मिनट मिनिट मिनिटे मिनिटं मिनिटांचा मिनिटाचा मिनिटांनी | minute minutes minat minit minitancha mintacha",
    "SECOND": "सेकंड सेकेंड सेकंदांचा सेकंद | second seconds sekand",
    "HOUR": "घंटा घंटे घंटों तास तासाचा तासांचा | ghanta ghante taas tasacha",
    "SETTINGS": "सेटिंग सेटिंग्स सेटिंग्ज | setting settings",
    "FOLDER": "फोल्डर फ़ोल्डर | folder",
    "BATTERY": "बैटरी बॅटरी बेटरी चार्जिंग | battery",
    "TIME": "समय टाइम वक्त वेळ | samay time waqt vel",
    "DATE": "तारीख तारिख डेट दिनांक | tarikh taareekh tareekh date dinank",
    "DAY": "दिन वार | din vaar",
    "OCLOCK": "बजे बज बजा वाजले वाजलेत वाजता | baje baj bajay vajle vajale wajle vajlet",
    "HOWMUCH": "कितना कितनी कितने किती | kitna kitni kitne kitane kiti",
    "WHAT": "क्या कौन कौनसा काय कोणता कोणती | kya kaay kay konta",
    "HOW": "कैसा कैसी कैसे कसे कसं कसा | kaisa kaisi kaise kase kasa",
    "WEATHER": "मौसम हवामान वेदर | mausam hawaman havaman weather",
    "LOCK": "लॉक | lock",
    "SCREEN": "स्क्रीन स्क्रिन | screen",
    "PC": "कंप्यूटर कम्प्यूटर पीसी लैपटॉप लॅपटॉप संगणक सिस्टम | computer pc laptop system",
    "SHUTDOWN": "शटडाउन शटडाऊन | shutdown",
    "RESTART": "रीस्टार्ट रिस्टार्ट | restart",
    "WINDOWS": "विंडो विंडोज खिड़की | window windows",
    "TODAY": "आज | aaj aj",
    "HALF": "आधा आधे अर्धा अर्ध्या | aadha adha ardha",
    # says nothing about the command
    "_": "करो कर करा कीजिए करिए करें करना करून करदो करशील दो दीजिए दे दें दिया द्या टाक टाका जरा ज़रा थोड़ा थोड़ी थोडा थोडी थोडासा थोडं प्लीज कृपया मेरा मेरी मेरे माझा माझी माझे माझं मला मुझे को का की के चा ची चे चं "
         "है हैं हो हुआ हुई रहा आहे आहेत झाले झाली गया अभी आता तो ना यार भाई एक वो वाला वाली ही पर वर में मध्ये पे ऐप एप्प ऐप्लिकेशन अॅप ॲप "
         "| karo kar karna kariye kijiye kara do dijiye de dena karke zara jara thoda thodi thodasa please plz mera meri mere maza mazi maze mala mujhe ko ka ki ke cha chi che "
         "hai hain ho hua hui raha aahe ahe aahet zale jhale abhi ata aata to na yaar bhai pe par var app wala wali tak",
    "NOT": "मत नहीं नही नको नाही नका | mat nahi nahin nako nahi naka",
}
_KNOWN: dict[str, str] = {}
for _concept, _forms in _WORDS.items():
    for _form in _forms.replace("|", " ").split():
        _KNOWN.setdefault(_plain(_form), _concept)

_NUMBERS = {}
for _value, _forms in {
    1: "एक ek", 2: "दो दोन don", 3: "तीन teen", 4: "चार chaar char", 5: "पांच पाँच पाच paanch panch paach pach", 6: "छह छः छे सहा chhe saha", 7: "सात saat",
    8: "आठ aath", 9: "नौ नऊ nau", 10: "दस दहा das daha", 12: "बारह बारा baarah bara", 15: "पंद्रह पंधरा pandrah pandhra", 20: "बीस वीस bees vis",
    25: "पच्चीस पंचवीस pachees pacchis", 30: "तीस tees", 40: "चालीस चाळीस chaalis chalis", 45: "पैंतालीस पंचेचाळीस paintalis", 50: "पचास पन्नास pachaas pachas pannas",
    60: "साठ saath", 70: "सत्तर sattar", 75: "पचहत्तर", 80: "अस्सी ऐंशी assi", 90: "नब्बे नव्वद nabbe navvad", 100: "सौ शंभर sau shambhar"}.items():
    for _form in _forms.split():
        _NUMBERS[_plain(_form)] = _value

# Names Whisper writes in Devanagari, as the PC calls them.
_NAMES = {_plain(k): v for k, v in {
    "क्रोम": "chrome", "गूगल": "google", "गुगल": "google", "स्पॉटिफाई": "spotify", "स्पॉटिफाय": "spotify", "स्पोटिफाई": "spotify", "यूट्यूब": "youtube", "युट्युब": "youtube", "यूटयूब": "youtube",
    "नोटपैड": "notepad", "नोटपॅड": "notepad", "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp", "वॉट्सऐप": "whatsapp", "व्हॉट्सअॅप": "whatsapp", "व्हॉट्सॲप": "whatsapp", "वाट्सएप": "whatsapp",
    "कैलकुलेटर": "calculator", "कॅल्क्युलेटर": "calculator", "पेंट": "paint", "वर्ड": "word", "एक्सेल": "excel", "पावरपॉइंट": "powerpoint", "एज": "edge", "फायरफॉक्स": "firefox",
    "वीएलसी": "vlc", "कैमरा": "camera", "कॅमेरा": "camera", "मैप्स": "maps", "मॅप्स": "maps", "जीमेल": "gmail", "नेटफ्लिक्स": "netflix", "इंस्टाग्राम": "instagram", "इन्स्टाग्राम": "instagram", "फेसबुक": "facebook",
    "टेलीग्राम": "telegram", "टेलिग्राम": "telegram", "डिस्कॉर्ड": "discord", "स्टीम": "steam", "वाईफाई": "wifi", "वाई-फाई": "wifi", "वायफाय": "wifi", "ब्लूटूथ": "bluetooth", "डिस्प्ले": "display",
    "डाउनलोड": "downloads", "डाउनलोड्स": "downloads", "डाऊनलोड": "downloads", "डाऊनलोड्स": "downloads", "डॉक्यूमेंट": "documents", "डॉक्यूमेंट्स": "documents", "डॉक्युमेंट्स": "documents", "डेस्कटॉप": "desktop",
    "फोटो": "pictures", "पिक्चर्स": "pictures", "एक्सप्लोरर": "explorer", "फाइल": "file", "फाईल": "file", "विजुअल": "visual", "स्टूडियो": "studio", "कोड": "code", "ब्राउज़र": "browser", "ब्राउजर": "browser",
    "अरिजीत": "arijit", "अरिजित": "arijit", "सिंह": "singh", "डार्क": "dark", "मोड": "mode", "ऑफ": "off", "टास्क": "task", "मैनेजर": "manager", "मॅनेजर": "manager",
}.items()}
_ANY = {"कोई", "कुछ", "अच्छा", "कोणतं", "एखादं", "छान", "koi", "kuch", "accha", "acha", "achha", "ekhada", "chhan"}
_FOLDERS = {"downloads", "documents", "desktop", "pictures"}
# Latin spellings that are English words too: alone they do not make a sentence Hindi.
_ALSO_ENGLISH = {"volume", "sound", "brightness", "music", "song", "video", "next", "previous", "screenshot", "timer", "minute", "minutes", "second", "seconds", "setting", "settings", "folder", "battery", "time",
                 "date", "weather", "lock", "screen", "computer", "pc", "laptop", "system", "shutdown", "restart", "window", "windows", "full", "max", "do", "to", "app", "please", "plz", "the", "band", "par", "var",
                 "ho", "na", "din", "de", "lo", "mat", "char", "don", "bees", "lava", "rok", "sau", "tak", "mala", "saath", "plan", "vel", "bara", "aj", "jast", "kay", "bandh", "den", "baja"}


# Letters that sound nearly the same and that speech recognition writes for each other: ढ/ध/ड/द, ठ/थ, ष/श/स, ण/न, ळ/ल, long and short vowels.
_SOUNDS = str.maketrans({"ढ": "द", "ध": "द", "ड": "द", "ठ": "थ", "ट": "त", "ष": "स", "श": "स", "ण": "न", "ळ": "ल", "ी": "ि", "ू": "ु", "ै": "े", "ौ": "ो", "ई": "इ", "ऊ": "उ", "ऐ": "ए", "औ": "ओ"})


def _sound(word: str) -> str:
    return _plain(word).translate(_SOUNDS)


def _by_sound(*tables) -> dict:
    """{how a word sounds: the word}, for longer words whose sound belongs to one meaning only."""
    out: dict = {}
    for table in tables:
        for word, meaning in table.items():
            if _DEVANAGARI.search(word) and len(word) >= (3 if table is _FRACTION_WORDS else 4):
                out.setdefault(_sound(word), {})[repr(meaning)] = word
    return {sound: next(iter(words.values())) for sound, words in out.items() if len(words) == 1}


# Halves and quarters have words of their own: "डेढ़" 1½, "ढाई"/"अडीच" 2½, "साढ़े तीन" 3½, "सवा दो" 2¼, "पौने दो" 1¾.
_FRACTIONS = {_plain(w): v for v, words in {1.5: "डेढ़ दीड dedh", 2.5: "ढाई अढ़ाई अडीच dhai adhai adich", .75: "पौन पाऊण paun"}.items() for w in words.split()}
_PARTS = {_plain(w): v for v, words in {.5: "साढ़े साडे sadhe saadhe saade", .25: "सवा sava savva", -.25: "पौने पावणे paune pavne"}.items() for w in words.split()}


def _with_fractions(words: list) -> list:
    """The words with "साढ़े तीन" as one number ("3.5")."""
    words = [_SPELLED.get(_sound(w), w) if len(w) >= 3 and _plain(w) not in _ALL_WORDS and w not in _ANY and _DEVANAGARI.search(w) else w for w in words]
    out, i = [], 0
    while i < len(words):
        word = _plain(words[i])
        part = _PARTS.get(word)
        joined = next((p for p in _PARTS if _DEVANAGARI.search(p) and word.startswith(p) and word[len(p):] in _NUMBERS), None)  # "साडेतीन"
        if word in _FRACTIONS:
            out.append(f"{_FRACTIONS[word]:g}")
        elif joined:
            out.append(f"{_NUMBERS[word[len(joined):]] + _PARTS[joined]:g}")
        elif part is not None:
            after = _plain(words[i + 1]).translate(_DIGITS) if i + 1 < len(words) else ""
            number = int(after) if after.isdigit() else 2 if after == "do" else _NUMBERS.get(after)
            if number is None:
                out.append("1.25" if part == .25 else words[i])
            else:
                out.append(f"{number + part:g}"); i += 1
        else:
            out.append(words[i])
        i += 1
    return out


_FRACTION_WORDS = {**_FRACTIONS, **_PARTS}
_ALL_WORDS = _KNOWN.keys() | _NUMBERS.keys() | _NAMES.keys() | _FRACTION_WORDS.keys()
_SPELLED = _by_sound(_KNOWN, _NUMBERS, _NAMES, _FRACTION_WORDS)
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _tokens(text: str):
    """[(concept or NAME or number, english or original word)] and whether a Hindi or Marathi word was there."""
    found, native = [], False
    spoken = re.findall(r"[ऀ-ॿ]+|[a-z0-9%'&.+-]+", text.casefold())
    words = _with_fractions(spoken); native = any(_DEVANAGARI.search(w) for w in spoken) and words != spoken or len(words) != len(spoken)
    for raw in words:
        raw = raw.strip(".-'।")
        if not raw:
            continue
        word = _plain(raw)
        digits = word.translate(_DIGITS).rstrip("%")
        if _NUMBER.fullmatch(digits):
            found.append(("NUMBER", digits))
        elif word in _NAMES:
            found.append(("NAME", _NAMES[word])); native = native or bool(_DEVANAGARI.search(raw))
            continue
        elif word in _KNOWN:
            concept = _KNOWN[word]
            number = _NUMBERS.get(word)
            found.append((concept, str(number) if concept == "_" and number else raw))
        elif word in _NUMBERS:
            found.append(("NUMBER", str(_NUMBERS[word])))
        else:
            found.append(("NAME", raw))
            continue
        native = native or bool(_DEVANAGARI.search(raw)) or (not digits.isdigit() and raw not in _ALSO_ENGLISH)
    return found, native


def to_english(text: str) -> str | None:
    """The English command a Hindi or Marathi sentence means, else None."""
    value = str(text or "").strip()
    if not value or len(value) > 160:
        return None
    tokens, native = _tokens(value)
    if not native or len(tokens) > 14:
        return None
    concepts = [c for c, _ in tokens if c != "_"]
    has = set(concepts)
    if not has or "NOT" in has:
        return None
    if "TELL" in has:
        if "SONG" not in has:
            return None
        tokens = [("PLAY", w) if c == "TELL" else (c, w) for c, w in tokens]
        has = has - {"TELL"} | {"PLAY"}
    if has & {"SONG"} and any(w in _ANY for _, w in tokens):
        return None  # "some nice song": a choice for the model, not a title
    names = [w for c, w in tokens if c == "NAME"]
    number = next((w for c, w in tokens if c == "NUMBER"), None)
    only = lambda *allowed: has <= set(allowed)

    # ---- timers: "दो मिनट" - the number may be a word that otherwise says nothing ("दो" is also "please do")
    if "TIMER" in has or has & {"MINUTE", "SECOND", "HOUR"} and has & {"PLAY", "ON"} and not has & {"SONG"}:
        unit = next((u for u in ("SECOND", "MINUTE", "HOUR") if u in has), None)
        if unit is None or names or not only("TIMER", "MINUTE", "SECOND", "HOUR", "NUMBER", "HALF", "PLAY", "ON", "OPEN", "MORE"):
            return None
        at = next(i for i, (c, _) in enumerate(tokens) if c == unit)
        before = tokens[at - 1] if at else ("", "")
        amount = before[1] if before[0] in ("NUMBER", "_") and _NUMBER.fullmatch(before[1]) else None
        if before[0] == "HALF" and unit == "HOUR":
            amount, unit = "30", "MINUTE"
        if not amount:
            return None
        if "." in amount:  # 2.5 minutes are 150 seconds
            if unit == "SECOND":
                return None
            whole = float(amount) * 60
            if whole != int(whole):
                return None
            amount, unit = str(int(whole)), {"HOUR": "MINUTE", "MINUTE": "SECOND"}[unit]
        return f"set a timer for {amount} {unit.lower()}{'' if amount == '1' else 's'}"

    if names or number and not has & {"VOLUME", "BRIGHTNESS"}:
        pass
    elif "VOLUME" in has and only("VOLUME", "LESS", "MORE", "CLOSE", "ON", "FULL", "NUMBER", "PLAY", "SONG", "STOP"):
        if number:
            return f"set volume to {number}"
        return "volume down" if "LESS" in has else "max volume" if "FULL" in has else "volume up" if "MORE" in has else "mute" if has & {"CLOSE", "STOP"} else "unmute" if "ON" in has else None
    elif "BRIGHTNESS" in has and only("BRIGHTNESS", "LESS", "MORE", "FULL", "NUMBER", "SCREEN"):
        if number:
            return f"set brightness to {number}"
        return "brightness down" if "LESS" in has else "set brightness to 100" if "FULL" in has else "brightness up" if "MORE" in has else None
    elif "SCREENSHOT" in has and only("SCREENSHOT", "TAKE", "SCREEN"):
        return "take a screenshot"
    elif has & {"NEXT", "PREVIOUS"} and only("NEXT", "PREVIOUS", "SONG", "PLAY"):
        return "next song" if "NEXT" in has else "previous song"
    elif "SONG" in has and only("SONG", "CLOSE", "STOP", "ON", "PLAY", "RESUME", "MORE", "LESS"):
        if has & {"MORE", "LESS"}:
            return "volume down" if "LESS" in has else "volume up"
        if has & {"CLOSE", "STOP"}:
            return "pause the music" if "STOP" in has else "stop the music"
        return "resume the music" if has & {"RESUME", "ON"} else None  # "गाना बजाओ": which song is asked the normal way
    elif has == {"HOWMUCH", "OCLOCK"} or has == {"WHAT", "TIME"} or has == {"TIME", "HOWMUCH"} or has == {"WHAT", "OCLOCK"}:
        return "what time is it"
    elif "DATE" in has and only("DATE", "TODAY", "WHAT", "HOWMUCH", "DAY") or has == {"TODAY", "WHAT", "DAY"} or has == {"TODAY", "DAY", "WHAT"}:
        return "what's the date"
    elif "BATTERY" in has and only("BATTERY", "HOWMUCH", "WHAT", "SHOW"):
        return "how much battery is left"
    elif "WEATHER" in has and only("WEATHER", "HOW", "TODAY", "WHAT", "SHOW"):
        return "what's the weather"
    elif has == {"LOCK"} or "LOCK" in has and only("LOCK", "PC", "SCREEN"):
        return "lock the pc"
    elif "SHUTDOWN" in has and only("SHUTDOWN", "PC") or has == {"PC", "CLOSE"}:
        return "shut down the pc"
    elif "RESTART" in has and only("RESTART", "PC"):
        return "restart the pc"
    elif "SETTINGS" in has and only("SETTINGS", "OPEN", "SHOW"):
        return "open settings"

    if not names:
        return None
    # ---- a name with one verb: open, close, play
    rest = has - {"NAME", "NUMBER"}
    if "SETTINGS" in rest and rest <= {"SETTINGS", "OPEN", "SHOW"}:
        return f"open {' '.join(names)} settings"
    if rest == {"ON"} or rest == {"CLOSE"}:
        if names[0] in ("wifi", "bluetooth"):
            return f"turn {'on' if rest == {'ON'} else 'off'} {names[0]}"
    if rest <= {"OPEN", "SHOW", "FOLDER"} and "OPEN" in rest or rest == {"SHOW", "FOLDER"}:
        name = " ".join(w for c, w in tokens if c in ("NAME", "NUMBER"))
        if "FOLDER" in rest or name in _FOLDERS:
            return f"open my {name} folder" if name in _FOLDERS else f"open {_latin(name)} folder"
        return f"open {_latin(name)}"
    if rest == {"CLOSE"} and len(names) <= 3:
        return f"close {_latin(' '.join(names))}"
    if rest and rest <= {"PLAY", "SONG"} and "PLAY" in rest:
        # "यूट्यूब पर केसरिया बजाओ": the words that name the song, in their order.
        site = next((n for n in names if n in ("youtube", "spotify")), "")
        words = [w for c, w in tokens if c in ("NAME", "NUMBER") and w != site]
        if not words:
            return f"open {site}" if site and "SONG" not in rest else None
        query = _latin(" ".join(words))
        if "SONG" in rest and any(w in ("गाने", "गाणी", "gaane", "gane") for c, w in tokens if c == "SONG"):
            query += " songs"
        return f"play {query}" + (f" on {site}" if site else "")
    return None


def _latin(text: str) -> str:
    if not _DEVANAGARI.search(text):
        return text
    from live_voice import romanize_devanagari
    return " ".join(_NAMES.get(_plain(w)) or (romanize_devanagari(w) if _DEVANAGARI.search(w) else w) for w in text.split())


def command_text(text: str) -> str:
    """What the English command rules should read for this sentence."""
    from live_voice import romanize_devanagari
    done = to_english(text)
    if not done and any(c == "TIMER" for c, _ in _tokens(str(text or ""))[0]):
        return text  # a timer that was not fully understood is never the title of a song
    return done or (romanize_devanagari(text) if _DEVANAGARI.search(str(text or "")) else text)
