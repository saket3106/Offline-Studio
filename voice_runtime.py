"""Local Kokoro CPU synthesis and bounded Qt playback. No network access."""

import hashlib
import html
import unicodedata

import json

import os

import re

import sys

import time

import uuid

import wave

from pathlib import Path


PREVIEW_TEXT = "Hello! I'm Offline Studio. I can read your answers aloud with a natural voice."

SPEEDS = (.75, 1., 1.25, 1.5, 1.75, 2.)


# Bounded audio cache configuration

MAX_CACHE_FILES = 200
PARTIAL_MAX_AGE_SECONDS = 600  # abandoned synthesis temp files from a killed worker

MAX_CACHE_BYTES = 50 * 1024 * 1024  # 50 MB

TARGET_CACHE_BYTES = 35 * 1024 * 1024  # 35 MB


def sanitize_spoken_text(text):
    """Sanitize text before passing to speech: strip code blocks, tables, file paths, and URLs."""
    text = str(text or '')
    # Replace fenced code blocks with code block omitted
    text = re.sub(r'```[^\n]*\n.*?```', ' code block omitted ', text, flags=re.S)
    text = re.sub(r'```.*?```', ' code block omitted ', text, flags=re.S)
    # Strip image/link markdown syntax before stripping URLs so labels are preserved
    text = re.sub(r'!\[([^]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'\[([^]]+)\]\([^)]*\)', r'\1', text)
    # Strip markdown table lines
    text = re.sub(r'(?m)(?:^[ \t]*\|[^\n]*(?:\n|$))+', '\nThe table is available in the chat.\n', text)
    # Citation marks ("828 metres [1][2].") are for the eye; the line under a drawing too.
    text = re.sub(r'(?m)^\*Diagram based on (?:\[\d{1,2}\])+\*$', '', text)
    text = re.sub(r'[ \t]+(?:\[\d{1,2}\])+(?=[.,;:!?)।*_]*(?:\s|$))', '', text)
    # Strip URLs
    text = re.sub(r'https?://\S+', '', text)
    # Strip absolute Windows/POSIX file paths
    text = re.sub(r'\b[A-Za-z]:\\[^\s"\'<>]+', '', text)
    text = re.sub(r'(?:/[a-zA-Z0-9_\-\.]+){3,}', '', text)
    # Strip markdown headers, blockquotes, list markers
    text = re.sub(r'(?m)^\s*(?:#{1,6}\s*|>\s*|[-*+]\s+)', '', text)
    # A heading the stream glued to the previous sentence ("…and voice. ### Chat") was read as "hash hash hash".
    text = re.sub(r'(?:(?<=\s)|(?<=[.!?:]))#{1,6}\s+', '. ' , text)
    text = re.sub(r'([.!?])?\s*\. (?=\S)', lambda m: (m.group(1) or '.') + ' ', text)
    text = re.sub(r'<[^>]+>', '', text)
    # Live Voice 2026-11-30: the calculator's "Calculation: 2 + 2 = 4" was read out with its label. Say the sum
    # as a person would; operators are spoken only between spaced numbers, so "2025-26" or "a-b" stay as they are.
    text = re.sub(r'(?m)^\s*Calculation:\s*', '', text)
    spoken = {'+': 'plus', '-': 'minus', '−': 'minus', '*': 'times', '×': 'times', '/': 'divided by', '÷': 'divided by', '=': 'equals'}
    text = re.sub(r'(?<=[\d)]) ([-+*/=×÷−]) (?=[-\d(])', lambda m: f' {spoken[m.group(1)]} ', text)
    text = re.sub(r'[*_`~]+', '', text)
    return normalize_speech_text(text.strip())


def normalize_speech_text(text):

    """Clean markdown, strip emojis, and expand common acronyms and units for natural pronunciation."""

    text = str(text or '')

    text = unicodedata.normalize('NFC', html.unescape(text))
    text = re.sub(r'[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]', '', text)
    text = re.sub(r'\bG HUB\b', 'G Hub', text, flags=re.I)
    # Strip emojis (Unicode ranges for emoticons, symbols, pictographs)

    emoji_pattern = re.compile('[\U00010000-\U0010ffff]', flags=re.UNICODE)

    text = emoji_pattern.sub('', text)
    # Common spoken abbreviations

    text = re.sub(r'\be\.g\.,?\s*', 'for example, ', text, flags=re.I)

    text = re.sub(r'\bi\.e\.,?\s*', 'that is, ', text, flags=re.I)

    text = re.sub(r'\betc\.', 'etcetera', text, flags=re.I)

    text = re.sub(r'\bvs\.\s*', 'versus ', text, flags=re.I)

    text = re.sub(r'\bvs\b', 'versus', text, flags=re.I)

    text = re.sub(r'\bw/\b', 'with', text, flags=re.I)

    text = re.sub(r'\bw/o\b', 'without', text, flags=re.I)
    # Currency ($50 -> 50 dollars)

    text = re.sub(r'\$(\d+(?:\.\d+)?)', r'\1 dollars', text)
    # Decimals: 1.5 -> 1 point 5 (prevents improper sentence splitting on decimal point)

    text = re.sub(r'(\d+)\.(\d+)', r'\1 point \2', text)
    # Units (after numbers)

    text = re.sub(r'(\d+)\s*(?:GB|gigabytes?)\b', r'\1 gigabytes', text, flags=re.I)

    text = re.sub(r'(\d+)\s*(?:MB|megabytes?)\b', r'\1 megabytes', text, flags=re.I)

    text = re.sub(r'(\d+)\s*(?:KB|kilobytes?)\b', r'\1 kilobytes', text, flags=re.I)

    text = re.sub(r'(\d+)\s*ms\b', r'\1 milliseconds', text, flags=re.I)

    text = re.sub(r'(\d+)\s*%', r'\1 percent', text)

    text = re.sub(r'(\d+)\s*°C\b', r'\1 degrees Celsius', text)

    text = re.sub(r'(\d+)\s*°F\b', r'\1 degrees Fahrenheit', text)
    # Hardware & architecture terms

    text = re.sub(r'\bCPU\b', 'C P U', text)

    text = re.sub(r'\bGPU\b', 'G P U', text)

    text = re.sub(r'\bVRAM\b', 'V-RAM', text)

    text = re.sub(r'(?<![vV]-)\bRAM\b', 'ram', text)
    # Clean redundant whitespace

    text = re.sub(r'\s+', ' ', text).strip()

    return text


def cache_key_for(text, voice, speed, model_version="v1.0"):

    """Deterministic hash key for content-addressable audio caching."""

    cleaned = text.strip().lower()

    raw = f"{model_version}:{voice}:{float(speed):.2f}:{cleaned}".encode('utf-8')

    return hashlib.sha256(raw).hexdigest()[:24]


def wav_duration_ms(path):

    """Fast WAV header reader for exact audio duration in milliseconds."""

    try:

        with wave.open(str(path), 'rb') as w:

            frames = w.getnframes()

            rate = w.getframerate()

            return round((frames * 1000.0) / max(1, rate), 2)

    except Exception:

        return 0.0


def prune_voice_cache(cache_dir, max_bytes=MAX_CACHE_BYTES, target_bytes=TARGET_CACHE_BYTES, max_files=MAX_CACHE_FILES, protected=()):

    """Evict oldest audio cache entries to keep disk usage strictly bounded."""

    try:

        cache_dir = Path(cache_dir)

        if not cache_dir.is_dir():

            return

        files = []

        protected = {str(Path(p).resolve()) for p in protected}

        total_size = 0

        for entry in cache_dir.iterdir():

            if not entry.is_file():

                continue

            # Keep standalone voice previews permanently

            if entry.name.startswith("preview-") and not entry.name.startswith("preview-chunk-"):

                continue

            if entry.suffix.lower() == ".partial":
                try:
                    if time.time() - entry.stat().st_mtime > PARTIAL_MAX_AGE_SECONDS:
                        entry.unlink(missing_ok=True)
                except OSError:
                    pass
                continue
            if entry.suffix.lower() == ".wav":

                try:

                    stat = entry.stat()

                    files.append((stat.st_mtime, stat.st_size, entry))

                    total_size += stat.st_size

                except OSError:

                    pass

        if total_size > max_bytes or len(files) > max_files:

            files.sort(key=lambda x: x[0])  # Oldest first

            remaining = len(files)

            for _, size, path in files:

                if str(path.resolve()) in protected:

                    continue

                try:

                    path.unlink(missing_ok=True)

                    total_size -= size

                    remaining -= 1

                    if total_size <= target_bytes and remaining <= int(max_files * 0.75):

                        break

                except OSError:

                    pass

    except Exception:

        pass


# Hindi and Marathi: Kokoro v1.0 ships Hindi voices (hf_alpha, hf_beta, hm_omega, hm_psi) and the
# bundled eSpeak NG has hi/mr dictionaries. Measured 2026-11-08: Devanagari phonemized as en-us came out
# as "(hi)nəmˈʌsteː(enus)" and was read as noise; with hi/mr it is "nəmˈʌsteː" / "nˌəmskˈaːɾ".
_DEVANAGARI = re.compile(r'[\u0900-\u097F]')
_MARATHI_MARKERS = re.compile(r'(?:ळ|आहे|आहेत|नाही|मी|तुम्ही|आम्ही|काय|आणि|किंवा|मला|तुला|आपण|च्या|ची|चे|होते|करतो|करते|झाले)(?=$|[\s,.?!।])')
_HINDI_MARKERS = re.compile(r'(?:है|हैं|और|नहीं|मैं|आप|क्या|का|की|के|था|थी|हूँ|हूं|रहा|रही|करता|करती|लेकिन)(?=$|[\s,.?!।])')
INDIC_VOICES = {'hf_alpha', 'hf_beta', 'hm_omega', 'hm_psi'}

def speech_language(text, voice):
    """Return (espeak language, Kokoro voice) for a chunk; Devanagari uses Hindi voices."""
    value = str(text or '')
    voice = str(voice or 'af_heart')
    letters = sum(1 for ch in value if ch.isalpha())
    indic = len(_DEVANAGARI.findall(value))
    if letters and indic >= max(2, letters * 0.3):
        marathi = len(_MARATHI_MARKERS.findall(value)) + 2 * value.count('ळ')
        lang = 'mr' if marathi > len(_HINDI_MARKERS.findall(value)) else 'hi'
        if voice not in INDIC_VOICES:
            voice = 'hm_omega' if voice[1:2] == 'm' else 'hf_alpha'
        return lang, voice
    if voice in INDIC_VOICES:
        return 'en-us', 'af_heart'
    return ('en-gb' if voice.startswith('b') else 'en-us'), voice

# Romanized Hindi ("Tum Hi Ho", "kya haal hai", "Arijit Singh") was phonemized as English ("high", "kai-ya").
# Known words are written in Devanagari for speech only: eSpeak then gives them Hindi phonemes inside an
# English sentence, and a sentence that is mostly Hindi is spoken with a Hindi voice (speech_language).
_HINGLISH_STRONG = {
    'hai': 'है', 'hain': 'हैं', 'kya': 'क्या', 'kyaa': 'क्या', 'kaise': 'कैसे', 'kaisa': 'कैसा', 'kaisi': 'कैसी',
    'nahi': 'नहीं', 'nahin': 'नहीं', 'haan': 'हाँ', 'accha': 'अच्छा', 'achha': 'अच्छा', 'acha': 'अच्छा', 'theek': 'ठीक',
    'thik': 'ठीक', 'mera': 'मेरा', 'meri': 'मेरी', 'mere': 'मेरे', 'tera': 'तेरा', 'teri': 'तेरी', 'tere': 'तेरे',
    'aap': 'आप', 'aapka': 'आपका', 'aapki': 'आपकी', 'aapke': 'आपके', 'tum': 'तुम', 'tumhara': 'तुम्हारा', 'tumhari': 'तुम्हारी',
    'hum': 'हम', 'hamara': 'हमारा', 'humara': 'हमारा', 'dil': 'दिल', 'pyaar': 'प्यार', 'pyar': 'प्यार', 'ishq': 'इश्क़',
    'mohabbat': 'मोहब्बत', 'zindagi': 'ज़िंदगी', 'yaar': 'यार', 'sajna': 'सजना', 'kesariya': 'केसरिया', 'tujhe': 'तुझे',
    'mujhe': 'मुझे', 'raat': 'रात', 'chand': 'चाँद', 'sapna': 'सपना', 'sapne': 'सपने', 'jaana': 'जाना', 'jaan': 'जान',
    'dekho': 'देखो', 'suno': 'सुनो', 'chalo': 'चलो', 'bajao': 'बजाओ', 'gaana': 'गाना', 'gaane': 'गाने', 'chalao': 'चलाओ',
    'lagao': 'लगाओ', 'sunao': 'सुनाओ', 'bhai': 'भाई', 'karo': 'करो', 'karna': 'करना', 'raha': 'रहा', 'rahi': 'रही',
    'rahe': 'रहे', 'wala': 'वाला', 'wali': 'वाली', 'waale': 'वाले', 'aur': 'और', 'kuch': 'कुछ', 'namaste': 'नमस्ते',
    'dhanyavaad': 'धन्यवाद', 'dhanyawad': 'धन्यवाद', 'shukriya': 'शुक्रिया', 'bahut': 'बहुत', 'bohot': 'बहुत',
    'zyada': 'ज़्यादा', 'abhi': 'अभी', 'aaj': 'आज', 'phir': 'फिर', 'kahan': 'कहाँ', 'kyun': 'क्यों', 'kyon': 'क्यों',
    'kaun': 'कौन', 'maine': 'मैंने', 'tumne': 'तुमने', 'hoon': 'हूँ', 'hoga': 'होगा', 'hogi': 'होगी', 'sakta': 'सकता',
    'sakti': 'सकती', 'chahiye': 'चाहिए', 'matlab': 'मतलब', 'samajh': 'समझ', 'bolo': 'बोलो', 'batao': 'बताओ', 'ruko': 'रुको',
    'haal': 'हाल', 'mausam': 'मौसम', 'gaya': 'गया', 'gayi': 'गई', 'kiya': 'किया', 'saath': 'साथ', 'tumse': 'तुमसे',
    'mujhse': 'मुझसे', 'toh': 'तो', 'mein': 'में', 'bhi': 'भी', 'yeh': 'ये', 'woh': 'वो', 'koi': 'कोई', 'kahin': 'कहीं',
    'tujhse': 'तुझसे', 'meri': 'मेरी', 'channa': 'चन्ना', 'mahi': 'माही', 'ranjha': 'रांझा', 'kabhi': 'कभी', 'humko': 'हमको',
    'arijit': 'अरिजीत', 'singh': 'सिंह', 'aujla': 'औजला', 'diljit': 'दिलजीत', 'dosanjh': 'दोसांझ', 'badshah': 'बादशाह',
    'shreya': 'श्रेया', 'ghoshal': 'घोषाल', 'kakkar': 'कक्कड़', 'jubin': 'जुबिन', 'nautiyal': 'नौटियाल', 'mangeshkar': 'मंगेशकर',
    'kishore': 'किशोर', 'sidhu': 'सिद्धू', 'randhawa': 'रंधावा', 'dhillon': 'ढिल्लों', 'sonu': 'सोनू', 'nigam': 'निगम',
    'rahman': 'रहमान', 'anirudh': 'अनिरुद्ध', 'aslam': 'असलम', 'atif': 'आतिफ़',
}
# Also English words: spelled in Devanagari only next to a Hindi word ("Tum Hi Ho", "Main theek hoon").
_HINGLISH_AMBIGUOUS = {
    'main': 'मैं', 'hi': 'ही', 'ho': 'हो', 'to': 'तो', 'do': 'दो', 'na': 'ना', 'se': 'से', 'ki': 'की', 'ka': 'का',
    'ke': 'के', 'me': 'में', 'ek': 'एक', 'sab': 'सब', 'ji': 'जी', 'tu': 'तू', 'ye': 'ये', 'wo': 'वो', 'is': 'इस',
    'us': 'उस', 'ab': 'अब', 'jo': 'जो', 'kal': 'कल', 'din': 'दिन', 'pe': 'पे', 'par': 'पर', 'karan': 'करन', 'kumar': 'कुमार',
    'neha': 'नेहा', 'lata': 'लता', 'guru': 'गुरु', 'kar': 'कर', 'tha': 'था', 'thi': 'थी', 'kab': 'कब', 'hu': 'हूँ',
}
_LATIN_WORD = re.compile(r"[A-Za-z]+")


def hinglish_for_speech(text):
    """Romanized Hindi words in Devanagari, for the speech engine only (the shown text never changes)."""
    value = str(text or '')
    words = list(_LATIN_WORD.finditer(value))
    if not words:
        return value
    keys = [m.group(0).casefold() for m in words]
    strong = [k in _HINGLISH_STRONG for k in keys]
    if not any(strong):
        return value
    hindi = list(strong)
    for _ in range(2):  # "Tum Hi Ho": "hi" sits next to "tum", "ho" next to "hi"
        for i, key in enumerate(keys):
            if not hindi[i] and key in _HINGLISH_AMBIGUOUS and (
                    (i > 0 and hindi[i - 1]) or (i + 1 < len(keys) and hindi[i + 1])):
                hindi[i] = True
    out, last = [], 0
    for m, key, flag in zip(words, keys, hindi):
        out.append(value[last:m.start()])
        out.append(_HINGLISH_STRONG.get(key) or _HINGLISH_AMBIGUOUS.get(key) if flag else m.group(0))
        last = m.end()
    out.append(value[last:])
    return ''.join(out)


def clean_phonemes(phonemes):
    """eSpeak marks embedded foreign words with "(en)" / "(hi)" switches; Kokoro would read them."""
    return re.sub(r'\((?:[a-z]{2,3}(?:-?[a-z]{2,3})?)\)', '', str(phonemes or ''))


def speech_chunks(text, first_limit=120, limit=120):

    """Split text into natural spoken chunks:

    - First chunk is short (~50-120 chars) so playback starts rapidly (< 1-2s)

    - Prefers splitting on sentence boundaries (. ! ?) and clause boundaries (; : - — ,)

    - Groups sentences naturally up to limit for fluid speech

    - Strictly preserves every word in order: ' '.join(chunks) == ' '.join(text.split())

    - Bounded: len(chunks[0]) <= 140 and all(len(c) <= 320 for c in chunks)

    """

    raw_text = str(text or '').strip()

    if not raw_text:

        return []
    words = raw_text.split()

    if not words:

        return []
    # First, split into sentence units (. ! ? \n)

    sentences = [p.strip() for p in re.split(r'(?<=[.!?])\s+|(?<=[\u0964\u0965])\s*|\n+', raw_text) if p.strip()]

    if not sentences:

        sentences = [raw_text]
    # Sub-split long sentences at clauses (; : - — ,) if they exceed threshold

    units = []

    first_budget = first_limit

    for s in sentences:

        s_words = s.split()

        s_len = sum(len(w) for w in s_words) + len(s_words) - 1

        threshold = first_budget if first_budget > 0 else limit

        if s_len <= threshold:

            units.append(s)

            first_budget -= (s_len + 1)

        else:

            clauses = [c.strip() for c in re.split(r'(?<=[;:—–])\s+', s) if c.strip()]

            if len(clauses) > 1:

                units.extend(clauses)

            else:

                comma_clauses = [c.strip() for c in re.split(r'(?<=[,])\s+', s) if c.strip()]

                if len(comma_clauses) > 1:

                    units.extend(comma_clauses)

                else:

                    units.append(s)

            first_budget = 0
    chunks = []

    current_words = []

    current_len = 0

    cap = first_limit
    def flush():

        nonlocal current_words, current_len, cap

        if current_words:

            chunks.append(' '.join(current_words))

            current_words = []

            current_len = 0

            cap = limit
    for u in units:

        u_words = u.split()

        if not u_words:

            continue

        u_len = sum(len(w) for w in u_words) + len(u_words) - 1
        if not current_words:

            if u_len <= cap:

                current_words.extend(u_words)

                current_len = u_len

                if current_len >= 50:

                    flush()

            else:

                for w in u_words:

                    if current_words and current_len + 1 + len(w) > cap:

                        flush()

                    current_words.append(w)

                    current_len += (1 if current_len > 0 else 0) + len(w)

                    if current_len >= 50:

                        flush()

        else:

            if current_len + 1 + u_len <= cap:

                current_words.extend(u_words)

                current_len += 1 + u_len

                if current_len >= 50:

                    flush()

            else:

                flush()

                if u_len <= cap:

                    current_words.extend(u_words)

                    current_len = u_len

                    if current_len >= 50:

                        flush()

                else:

                    for w in u_words:

                        if current_words and current_len + 1 + len(w) > cap:

                            flush()

                        current_words.append(w)

                        current_len += (1 if current_len > 0 else 0) + len(w)

                        if current_len >= 50:

                            flush()
    flush()

    return chunks


def voice_catalog(asset_dir):

    # NPZ member names are available without importing/loading ONNX or NumPy.

    import zipfile

    folder = Path(asset_dir)

    if not (folder / 'model_quantized.onnx').is_file() or not (folder / 'voices-v1.0.bin').is_file():

        return []

    with zipfile.ZipFile(folder / 'voices-v1.0.bin') as archive:

        names = sorted(Path(n).stem for n in archive.namelist())

    return [{'id': n, 'name': n[3:].replace('_', ' ').title(),

             'accent': 'American English' if n[0] == 'a' else 'British English',

             'gender': 'Female' if n[1] == 'f' else 'Male',

             'label': n[3:].replace('_', ' ').title() + ' · ' + ('American' if n[0] == 'a' else 'British') + ' · ' + ('Female' if n[1] == 'f' else 'Male')}

            for n in names if re.fullmatch(r'[ab][fm]_[a-z_]+', n)]


# Owner 2026-11-30 ("fastest possible live voice"): the shipped Kokoro model is dynamically quantized, and ONNX
# Runtime has no fast CPU kernel for its ConvInteger nodes (83% of run time; RTF ~1.0 on the i7-14650HX, so a
# one-word reply took ~0.9 s to synthesize). The speech worker rewrites each quantized convolution as a float
# Conv with the same int8 weights dequantized and the original float bias, and keeps everything else. Only the
# activation rounding goes away, so the result is closer to the original float model, not further from it.
# Measured: 3x faster ("Two plus two is four." 1.47 s -> 0.47 s), same durations, transcribed identically. Done
# at the protobuf wire level, so no new dependency; any unexpected graph shape leaves that node as it was.
KOKORO_FLOAT_CONV_VERSION = 1


def _pb_varint(buf, i):
    shift = value = 0
    while True:
        b = buf[i]; i += 1
        value |= (b & 0x7F) << shift
        if b < 0x80:
            return value, i
        shift += 7


def _pb_enc_varint(v):
    out = bytearray()
    while True:
        b = v & 0x7F; v >>= 7
        if not v:
            out.append(b); return bytes(out)
        out.append(b | 0x80)


def _pb_fields(buf):
    """Protobuf message as [(field, wire type, value)]; length-delimited values stay memoryviews."""
    out = []; i = 0; n = len(buf)
    while i < n:
        key, i = _pb_varint(buf, i); f, w = key >> 3, key & 7
        if w == 0:
            v, i = _pb_varint(buf, i)
        elif w == 2:
            ln, i = _pb_varint(buf, i); v = buf[i:i + ln]; i += ln
        elif w == 5:
            v = buf[i:i + 4]; i += 4
        elif w == 1:
            v = buf[i:i + 8]; i += 8
        else:
            raise ValueError('unsupported protobuf wire type %d' % w)
        out.append((f, w, v))
    return out


def _pb_enc(fields):
    parts = []
    for f, w, v in fields:
        parts.append(_pb_enc_varint((f << 3) | w))
        if w == 0:
            parts.append(_pb_enc_varint(v))
        elif w == 2:
            v = bytes(v); parts.append(_pb_enc_varint(len(v))); parts.append(v)
        else:
            parts.append(bytes(v))
    return b''.join(parts)


def _pb_strings(fields, number):
    return [bytes(v).decode('utf-8') for f, w, v in fields if f == number and w == 2]


def _onnx_tensor(fields):
    """(name, numpy array or None) for an ONNX TensorProto with raw data or int32/float lists."""
    import numpy as np
    types = {1: np.float32, 2: np.uint8, 3: np.int8, 6: np.int32, 7: np.int64}
    dims = []; dtype = None; raw = None; name = ''; ints = []; floats = []
    for f, w, v in fields:
        if f in (1, 5):
            target = dims if f == 1 else ints
            if w == 0:
                target.append(v)
            else:
                j = 0
                while j < len(v):
                    d, j = _pb_varint(v, j); target.append(d)
        elif f == 2:
            dtype = v
        elif f == 8:
            name = bytes(v).decode('utf-8')
        elif f == 9:
            raw = bytes(v)
        elif f == 4:
            floats.extend(np.frombuffer(bytes(v), dtype='<f4').tolist())
    kind = types.get(dtype)
    if kind is None:
        return name, None
    if raw is not None:
        arr = np.frombuffer(raw, dtype=kind)
    elif dtype == 1:
        arr = np.array(floats, dtype=np.float32)
    else:
        arr = np.array(ints, dtype=np.int64).astype(kind)
    count = int(np.prod(dims)) if dims else 1
    if arr.size != count:
        return name, None
    return name, arr.reshape(dims) if dims else arr.reshape(())


def float_conv_model(model_bytes):
    """(new model bytes, number of ConvInteger chains rewritten as float Conv) for a dynamically quantized model."""
    import numpy as np
    top = _pb_fields(memoryview(model_bytes))
    gi = next(k for k, (f, _w, _v) in enumerate(top) if f == 7)
    graph = _pb_fields(top[gi][2])
    nodes = []; inits = {}; init_at = {}
    for k, (f, _w, v) in enumerate(graph):
        if f == 1:
            fs = _pb_fields(v)
            nodes.append({'pos': k, 'fs': fs, 'in': _pb_strings(fs, 1), 'out': _pb_strings(fs, 2), 'op': (_pb_strings(fs, 4) or [''])[0]})
        elif f == 5:
            name, arr = _onnx_tensor(_pb_fields(v)); inits[name] = arr; init_at[k] = name
    producer = {o: n for n in nodes for o in n['out']}
    consumers = {}
    for n in nodes:
        for name in n['in']:
            consumers.setdefault(name, []).append(n)
    graph_outputs = {(_pb_strings(_pb_fields(v), 1) or [''])[0] for f, _w, v in graph if f == 12}
    replaced = {}; dropped = set(); new_inits = []
    for n in nodes:
        if n['op'] != 'ConvInteger' or len(n['in']) < 4:
            continue
        xq, wq, _xzp, wzp = n['in'][:4]
        quant = producer.get(xq)
        if not quant or quant['op'] != 'DynamicQuantizeLinear' or inits.get(wq) is None or inits.get(wzp) is None:
            continue
        users = consumers.get(n['out'][0], []); bias = None; extra = set()
        if len(users) == 1 and users[0]['op'] == 'Add':
            # Quantized bias: Add(conv, Reshape(Cast(Floor(Div(bias, x_scale * w_scale))))). Conv takes the float bias.
            add = users[0]; other = next((i for i in add['in'] if i != n['out'][0]), None)
            chain = [producer.get(other)]
            for _ in range(3):
                chain.append(producer.get(chain[-1]['in'][0]) if chain[-1] else None)
            if [c['op'] if c else None for c in chain] != ['Reshape', 'Cast', 'Floor', 'Div'] or inits.get(chain[3]['in'][0]) is None:
                continue
            bias = chain[3]['in'][0]; extra = {add['pos']}; users = consumers.get(add['out'][0], [])
        if len(users) != 1 or users[0]['op'] != 'Cast':
            continue
        cast = users[0]; users = consumers.get(cast['out'][0], [])
        if len(users) != 1 or users[0]['op'] != 'Mul':
            continue
        mul = users[0]; scale = producer.get(next((i for i in mul['in'] if i != cast['out'][0]), None))
        if not scale or scale['op'] != 'Mul' or len(quant['out']) < 2 or quant['out'][1] not in scale['in']:
            continue
        w_scale = next((i for i in scale['in'] if inits.get(i) is not None), None)
        if w_scale is None:
            continue
        weights = inits[wq].astype(np.float32); zero = inits[wzp].astype(np.float32); step = inits[w_scale].astype(np.float32)
        per_channel = (-1,) + (1,) * (weights.ndim - 1)
        zero = zero.reshape(per_channel) if zero.size > 1 else zero
        step = step.reshape(per_channel) if step.size > 1 else step
        dense = np.ascontiguousarray((weights - zero) * step, dtype=np.float32); dense_name = wq + '_float'
        new_inits.append(_pb_enc([(1, 2, b''.join(_pb_enc_varint(d) for d in dense.shape)), (2, 0, 1), (8, 2, dense_name.encode()), (9, 2, dense.tobytes())]))
        inputs = [quant['in'][0], dense_name] + ([bias] if bias else [])
        replaced[n['pos']] = ({'in': inputs, 'out': [mul['out'][0]]}, _pb_enc([(1, 2, i.encode()) for i in inputs] + [(2, 2, mul['out'][0].encode()),
            (3, 2, ((_pb_strings(n['fs'], 3) or ['conv'])[0] + '_float').encode()), (4, 2, b'Conv')] + [x for x in n['fs'] if x[0] == 5]))
        dropped.update({cast['pos'], mul['pos']} | extra)
    if not replaced:
        return bytes(model_bytes), 0
    io = lambda n: replaced[n['pos']][0] if n['pos'] in replaced else n
    alive = [n for n in nodes if n['pos'] not in dropped]
    while True:  # drop the quantize/scale/bias nodes nothing reads any more
        used = set(graph_outputs).union(*(io(n)['in'] for n in alive))
        keep = [n for n in alive if any(o and o in used for o in io(n)['out'])]
        if len(keep) == len(alive):
            break
        alive = keep
    alive_at = {n['pos'] for n in alive}
    out = []; first_init = None
    for k, (f, w, v) in enumerate(graph):
        if f == 1:
            if k in alive_at:
                out.append((1, 2, replaced[k][1] if k in replaced else v))
            continue
        if f == 5:
            first_init = len(out) if first_init is None else first_init
            if init_at.get(k) not in used:
                continue
        out.append((f, w, v))
    at = len(out) if first_init is None else first_init
    out[at:at] = [(5, 2, t) for t in new_inits]
    top[gi] = (7, 2, _pb_enc(out))
    return _pb_enc(top), len(replaced)


def kokoro_float_conv_path(source, cache_dir):
    """The float-convolution copy of the int8 Kokoro model, built once into cache_dir; None when it cannot be made."""
    try:
        source = Path(source); stat = source.stat(); folder = Path(cache_dir)
        target = folder / f'kokoro-floatconv-v{KOKORO_FLOAT_CONV_VERSION}-{stat.st_size}-{int(stat.st_mtime)}.onnx'
        if target.is_file() and target.stat().st_size > 0:  # written whole, then renamed into place
            return target
        data, converted = float_conv_model(source.read_bytes())
        if not converted:
            return None
        folder.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + '.partial')
        partial.write_bytes(data); os.replace(partial, target)
        for old in folder.glob('kokoro-floatconv-*.onnx'):
            if old != target:
                old.unlink(missing_ok=True)
        return target
    except Exception:
        return None


def worker_main(asset_dir, cache_dir=None):

    """Dedicated offline speech worker process; reuses ONNX session across requests."""

    import socket

    def deny_network(*_args, **_kwargs):

        raise RuntimeError('Networking is disabled in the offline speech worker.')

    socket.socket.connect = deny_network

    socket.create_connection = deny_network
    # Windowed PyInstaller deliberately sets stdio to None; use inherited handles

    if sys.stdin is None or sys.stdout is None:

        import ctypes, msvcrt

        kernel = ctypes.WinDLL('kernel32', use_last_error=True)

        kernel.GetStdHandle.restype = ctypes.c_void_p

        if sys.stdin is None:

            fd = msvcrt.open_osfhandle(kernel.GetStdHandle(-10), os.O_RDONLY)

            sys.stdin = os.fdopen(fd, 'r', encoding='utf-8')

        if sys.stdout is None:

            fd = msvcrt.open_osfhandle(kernel.GetStdHandle(-11), os.O_WRONLY)

            sys.stdout = os.fdopen(fd, 'w', encoding='utf-8', buffering=1)

        if sys.stderr is None:

            sys.stderr = open(Path(asset_dir) / 'speech-worker.log', 'a', encoding='utf-8')
    import numpy as np

    import onnxruntime as ort

    ort.disable_telemetry_events()

    from kokoro_onnx import Kokoro
    import queue, threading
    from concurrent.futures import ThreadPoolExecutor

    # Owner 2026-11-29: silences between sentences in long answers. One int8 session runs at RTF ~0.85 on
    # this CPU and more threads do not help; two sessions side by side measured 3.4 s vs 5.6 s for 6.7 s of
    # audio. The controller keeps at most two requests in flight and plays results in index order.
    POOL_SIZE = 2
    session = None
    sessions = queue.Queue()
    pool_count = 0
    pool_lock = threading.Lock()
    phoneme_lock = threading.Lock()  # espeak is not documented as thread-safe
    print_lock = threading.Lock()
    executor = ThreadPoolExecutor(max_workers=POOL_SIZE)
    model_load_ms = 0
    # Owner 2026-11-30 (barge-in): stopping speech dropped the old reply's results, but its two chunks kept
    # synthesizing, so the answer to the interruption waited ~3 s for a free session. A cancel now skips the
    # stopped reply's queued chunks and aborts the ones running (ONNX Runtime RunOptions.terminate).
    import collections
    cancelled = collections.deque(maxlen=64)
    jobs = {}
    jobs_lock = threading.Lock()
    local = threading.local()
    assets = Path(asset_dir).resolve()
    output_root = Path(cache_dir).resolve() if cache_dir else (assets / 'cache').resolve()

    def cancellable(kokoro):
        original = kokoro.sess.run
        def run(output_names, inputs, run_options=None):
            job = getattr(local, 'job', None)
            if job is None:
                return original(output_names, inputs, run_options)
            options = ort.RunOptions()
            job['options'] = options
            try:
                if job['id'] in cancelled:
                    raise RuntimeError('Speech request cancelled.')
                return original(output_names, inputs, options)
            finally:
                job['options'] = None
        kokoro.sess.run = run
        return kokoro
    def cancel(request_id):
        with jobs_lock:
            cancelled.append(request_id)
            for job in jobs.values():
                options = job.get('options')
                if job['id'] == request_id and options is not None:
                    options.terminate = True
    model_lock = threading.Lock()
    fast_model = []  # [path or None] once decided; see KOKORO_FLOAT_CONV_VERSION
    def model_path():
        with model_lock:
            if not fast_model:
                fast_model.append(kokoro_float_conv_path(assets / 'model_quantized.onnx', output_root))
            return fast_model[0]
    def load_session():
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.enable_cpu_mem_arena = True
        quantized = assets / 'model_quantized.onnx'; model = model_path() or quantized
        try:
            sess = ort.InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
        except Exception:
            if model == quantized:
                raise
            with model_lock:
                fast_model[:] = [None]
            sess = ort.InferenceSession(str(quantized), sess_options=options, providers=['CPUExecutionProvider'])
        return cancellable(Kokoro.from_session(sess, str(assets / 'voices-v1.0.bin')))

    def grow_pool():
        nonlocal pool_count
        with pool_lock:
            if pool_count >= POOL_SIZE or session is None:
                return
            pool_count += 1
        try:
            sessions.put(load_session())
        except Exception:
            with pool_lock:
                pool_count -= 1

    def ensure_session():
        nonlocal session, model_load_ms, pool_count
        if session is None:
            load_started = time.perf_counter()
            session = load_session()
            model_load_ms = (time.perf_counter() - load_started) * 1000
            with pool_lock:
                pool_count = 1
            sessions.put(session)
            # The second session loads in the background so the first answer never waits for it.
            threading.Thread(target=grow_pool, daemon=True).start()

    def emit(result):
        with print_lock:
            print(json.dumps(result), flush=True)

    def synthesize(request):
        if request.get('id') in cancelled:
            return
        job = local.job = {'id': request.get('id'), 'options': None}
        with jobs_lock:
            jobs[threading.get_ident()] = job
        try:
            _synthesize(request)
        finally:
            local.job = None
            with jobs_lock:
                jobs.pop(threading.get_ident(), None)
    def _synthesize(request):
        nonlocal model_load_ms
        try:
            output = Path(request['path']).resolve()
            if not output.is_relative_to(output_root):
                raise ValueError('Speech output must stay in local voice cache.')
            started = time.perf_counter()
            request['text'] = hinglish_for_speech(request.get('text'))
            lang, request['voice'] = speech_language(request.get('text'), request.get('voice'))
            worker_session = sessions.get()
            try:
                if request.get('id') in cancelled:
                    raise RuntimeError('Speech request cancelled.')
                if request['voice'] not in worker_session.get_voices():
                    raise ValueError('This Kokoro voice is not installed.')
                phoneme_started = time.perf_counter()
                with phoneme_lock:
                    phonemes = clean_phonemes(worker_session.tokenizer.phonemize(request['text'], lang))
                phonemization_ms = (time.perf_counter() - phoneme_started) * 1000
                synthesis_started = time.perf_counter()
                audio, sr = worker_session.create(phonemes, request['voice'], speed=float(request['speed']), lang=lang, is_phonemes=True)
                inference_ms = (time.perf_counter() - synthesis_started) * 1000
            finally:
                if session is not None:  # an unload drops sessions that were busy
                    sessions.put(worker_session)
            # Very short 120-sample linear ramp avoids boundary clicks
            audio = np.asarray(audio, dtype=np.float32)
            ramp = min(120, len(audio) // 2)
            if ramp > 0:
                audio[:ramp] *= np.linspace(0, 1, ramp)
                audio[-ramp:] *= np.linspace(1, 0, ramp)
            pcm = (np.clip(audio, -1, 1) * 32767).astype('<i2')
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_name(output.name + f'.{threading.get_ident()}.partial')
            with wave.open(str(temporary), 'wb') as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(sr)
                wav.writeframes(pcm.tobytes())
            temporary.replace(output)
            load_ms, model_load_ms = model_load_ms, 0
            result = {'id': request['id'], 'index': request['index'], 'path': str(output), 'speed': request['speed'],
                      'audio_ms': round(len(audio) * 1000.0 / sr, 2),
                      'chunk_synthesis_ms': round((time.perf_counter() - started) * 1000.0, 2),
                      'phonemization_ms': round(phonemization_ms, 2), 'inference_ms': round(inference_ms, 2),
                      'tts_model_load_ms': round(load_ms, 2)}
        except Exception as exc:
            if request.get('id') in cancelled:
                return  # the controller already dropped this reply
            result = {'id': request.get('id'), 'index': request.get('index'), 'error': str(exc)}
        emit(result)

    for line in sys.stdin:
        if not line.strip():
            continue
        request = {}
        try:
            request = json.loads(line)
            action = request.get('action')
            # Warmup action
            if action == 'warmup':
                ensure_session()
                phoneme_started = time.perf_counter()
                voice = str(request.get('voice') or 'af_heart')
                with phoneme_lock:
                    session.tokenizer.phonemize('Hello.', 'en-gb' if voice.startswith('b') else 'en-us')
                result = {'id': request.get('id'), 'action': 'warmup', 'status': 'warm', 'tts_model_load_ms': round(model_load_ms, 2),
                          'phonemizer_warmup_ms': round((time.perf_counter() - phoneme_started) * 1000, 2),
                          'tts_model': 'float-conv' if fast_model and fast_model[0] else 'int8'}
                model_load_ms = 0
                emit(result)
                continue
            if action == 'cancel':
                cancel(request.get('id'))
                continue
            # Unload action under memory pressure: running syntheses finish with the session they hold.
            if action == 'unload':
                session = None
                with pool_lock:
                    pool_count = 0
                while True:
                    try:
                        sessions.get_nowait()
                    except queue.Empty:
                        break
                import gc
                gc.collect()
                emit({'id': request.get('id'), 'action': 'unload', 'status': 'unloaded'})
                continue
            ensure_session()
            executor.submit(synthesize, request)
            continue
        except Exception as exc:
            result = {'id': request.get('id'), 'error': str(exc)}
        emit(result)


_BACKGROUND_PROCESS = None


def background_process_class():
    """A QProcess-shaped worker process that is created off the UI thread (2026-12-02, diagnostics run 7adfb873:
    QProcess.start for the speech worker held the window 3.2 s while memory was low and Windows created processes
    slowly). It offers only what SpeechController uses: setProgram, setArguments, setProcessEnvironment, start, state,
    write (queued until the process exists), readAllStandardOutput/Error, kill, errorString, and the
    readyReadStandardOutput, errorOccurred and finished signals, always delivered on the owner's thread."""
    global _BACKGROUND_PROCESS
    if _BACKGROUND_PROCESS is not None:
        return _BACKGROUND_PROCESS
    import queue
    import subprocess
    import threading
    from PySide6.QtCore import QObject, Signal, QProcess

    class BackgroundProcess(QObject):
        readyReadStandardOutput = Signal()
        errorOccurred = Signal(object)
        finished = Signal(int, object)
        _relay = Signal(str, object)
        STDERR_KEEP = 65536

        def __init__(self, parent=None):
            super().__init__(parent)
            self._program, self._arguments, self._environment = '', [], None
            self._popen, self._error, self._killed = None, '', False
            self._state = QProcess.ProcessState.NotRunning
            self._out, self._err, self._lock = bytearray(), bytearray(), threading.Lock()
            self._writes = queue.Queue()
            self._relay.connect(self._on_relay)

        def setProgram(self, program):
            self._program = str(program)

        def setArguments(self, arguments):
            self._arguments = [str(argument) for argument in arguments]

        def setProcessEnvironment(self, environment):
            self._environment = {key: environment.value(key) for key in environment.keys()}

        def state(self):
            return self._state

        def errorString(self):
            return self._error or 'The local voice worker stopped.'

        def start(self):
            if self._state != QProcess.ProcessState.NotRunning or self._popen is not None:
                return
            self._state = QProcess.ProcessState.Starting
            threading.Thread(target=self._run, name='OfflineGPT-worker-start', daemon=True).start()

        def write(self, data):
            if self._state == QProcess.ProcessState.NotRunning:
                return -1
            data = bytes(data)
            self._writes.put(data)
            return len(data)

        def readAllStandardOutput(self):
            with self._lock:
                data = bytes(self._out)
                self._out.clear()
            return data

        def readAllStandardError(self):
            with self._lock:
                return bytes(self._err)

        def kill(self):
            self._killed = True
            self._writes.put(None)
            popen = self._popen
            if popen is not None and popen.poll() is None:
                try:
                    popen.kill()
                except OSError:
                    pass

        def _send(self, kind, value=None):
            try:
                self._relay.emit(kind, value)
            except RuntimeError:
                pass  # the owner deleted this object after kill(); nothing is listening

        def _run(self):
            try:
                popen = subprocess.Popen([self._program, *self._arguments], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, env=self._environment,
                                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            except Exception as exc:
                self._send('error', str(exc))
                return
            self._popen = popen
            try:  # a crashed app must not leave the voice engine running (kill-on-close job object)
                from integrated_runtime import tie_child_to_app
                tie_child_to_app(popen)
            except Exception:
                pass
            if self._killed:
                self.kill()
            self._send('started')
            pumps = [threading.Thread(target=self._pump, args=(popen.stdout, True), daemon=True),
                     threading.Thread(target=self._pump, args=(popen.stderr, False), daemon=True)]
            for pump in pumps:
                pump.start()
            threading.Thread(target=self._feed, args=(popen,), daemon=True).start()
            code = popen.wait()
            for pump in pumps:
                pump.join(5)  # every line the worker printed arrives before 'finished'
            self._writes.put(None)
            self._send('finished', code)

        def _pump(self, stream, standard_output):
            try:
                while True:
                    chunk = stream.read1(65536)
                    if not chunk:
                        return
                    with self._lock:
                        if standard_output:
                            self._out.extend(chunk)
                        else:
                            self._err.extend(chunk)
                            del self._err[:-self.STDERR_KEEP]
                    if standard_output:
                        self._send('ready')
            except (OSError, ValueError):
                return
            finally:
                try:
                    stream.close()
                except (OSError, ValueError):
                    pass

        def _feed(self, popen):
            while True:
                data = self._writes.get()
                if data is None or popen.poll() is not None:
                    break
                try:
                    popen.stdin.write(data)
                    popen.stdin.flush()
                except (OSError, ValueError):
                    break
            try:
                popen.stdin.close()
            except (OSError, ValueError):
                pass

        def _on_relay(self, kind, value):
            if kind == 'ready':
                self.readyReadStandardOutput.emit()
            elif kind == 'started':
                if self._state == QProcess.ProcessState.Starting:
                    self._state = QProcess.ProcessState.Running
            elif kind == 'error':
                self._state, self._error = QProcess.ProcessState.NotRunning, value
                self.errorOccurred.emit(QProcess.ProcessError.FailedToStart)
            elif kind == 'finished':
                self._state = QProcess.ProcessState.NotRunning
                self.finished.emit(int(value), QProcess.ExitStatus.NormalExit)

    _BACKGROUND_PROCESS = BackgroundProcess
    return BackgroundProcess


# Set by the desktop bridge: callable(payload: dict) that forwards audio to the web UI.
WEB_AUDIO_SINK = None
WEB_AUDIO_TIMEOUT_MS = 2500
ANSWER_LIMIT_MS = 30000  # a sentence takes 0.2-2 s; loading the voice on a full PC about 10


def make_controller(parent, asset_dir, config, save_config, cache_dir=None, cfg_getter=None):

    """Create Qt-based SpeechController with stream pipelining, caching, and session reuse."""

    from PySide6.QtCore import QObject, Signal, QProcess, QProcessEnvironment, QTimer, QUrl

    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
    class HybridPlayer(QObject):
        """QMediaPlayer-compatible output that plays through the web UI when it can.

        Audio played by the page goes through Chromium's echo canceller, so Live Voice can
        hear the user over the assistant (barge-in). Qt playback bypasses it: measured
        0.21-0.30 RMS of assistant audio at the microphone. Falls back to QMediaPlayer when
        the page does not start a chunk within WEB_AUDIO_TIMEOUT_MS or reports an error."""
        positionChanged = Signal('qint64')
        mediaStatusChanged = Signal(object)
        playbackStateChanged = Signal(object)
        errorOccurred = Signal(object, str)

        def __init__(self, owner):
            super().__init__(owner)
            self.qt = QMediaPlayer(self)
            self.route = 'qt'; self.source = QUrl(); self.rate = 1.0; self.seq = 0; self.error_text = ''
            self.web_failures = 0; self.state = QMediaPlayer.PlaybackState.StoppedState
            self.qt.positionChanged.connect(lambda ms: self.route == 'qt' and self.positionChanged.emit(ms))
            self.qt.mediaStatusChanged.connect(lambda status: self.route == 'qt' and self.mediaStatusChanged.emit(status))
            self.qt.playbackStateChanged.connect(lambda state: self.route == 'qt' and self.playbackStateChanged.emit(state))
            self.qt.errorOccurred.connect(lambda *args: self.route == 'qt' and self.errorOccurred.emit(args[0] if args else None, self.qt.errorString()))
            self.watchdog = QTimer(self); self.watchdog.setSingleShot(True); self.watchdog.timeout.connect(self._web_timeout)

        def setAudioOutput(self, output): self.qt.setAudioOutput(output)

        def setSource(self, url):
            self.source = QUrl(url)
            if self.source.isEmpty(): self.qt.setSource(QUrl())

        def setPlaybackRate(self, rate):
            self.rate = float(rate); self.qt.setPlaybackRate(rate)
            if self.route == 'web': self._send('rate', rate=self.rate)

        def errorString(self): return self.error_text or self.qt.errorString()

        def playbackState(self): return self.state if self.route == 'web' else self.qt.playbackState()

        def _send(self, op, **extra):
            sink = WEB_AUDIO_SINK
            if sink: sink({'type': 'speechAudio', 'op': op, 'seq': self.seq, **extra})

        def _set_state(self, state):
            if state != self.state:
                self.state = state; self.playbackStateChanged.emit(state)

        def play(self):
            if self.route == 'web' and self.state == QMediaPlayer.PlaybackState.PausedState:
                self._send('resume'); self._set_state(QMediaPlayer.PlaybackState.PlayingState); return
            if WEB_AUDIO_SINK and self.web_failures < 3 and self.source.isLocalFile():
                try:
                    import base64
                    data = base64.b64encode(Path(self.source.toLocalFile()).read_bytes()).decode('ascii')
                except OSError:
                    data = ''
                if data:
                    self.qt.stop(); self.seq += 1; self.route = 'web'; self.error_text = ''
                    self._send('play', data=data, mime='audio/wav', rate=self.rate)
                    self.watchdog.start(WEB_AUDIO_TIMEOUT_MS); return
            self._play_qt()

        def _play_qt(self):
            self.watchdog.stop()
            if self.route == 'web': self._send('stop'); self.seq += 1
            self.route = 'qt'; self.state = QMediaPlayer.PlaybackState.StoppedState
            self.qt.setSource(self.source); self.qt.setPlaybackRate(self.rate); self.qt.play()

        def pause(self):
            if self.route == 'web':
                self._send('pause'); self._set_state(QMediaPlayer.PlaybackState.PausedState)
            else: self.qt.pause()

        def stop(self):
            self.watchdog.stop()
            if self.route == 'web':
                self._send('stop'); self.seq += 1; self.route = 'qt'
                self._set_state(QMediaPlayer.PlaybackState.StoppedState)
            self.state = QMediaPlayer.PlaybackState.StoppedState
            self.qt.stop()

        def _web_timeout(self):
            if self.route == 'web' and self.state != QMediaPlayer.PlaybackState.PlayingState:
                self.web_failures += 1; self.error_text = ''; self._play_qt()

        def on_web(self, seq, kind, value=0):
            if int(seq) != self.seq or self.route != 'web': return False
            if kind == 'started':
                self.watchdog.stop(); self.web_failures = 0; self._set_state(QMediaPlayer.PlaybackState.PlayingState)
            elif kind == 'position':
                self.positionChanged.emit(int(value))
            elif kind == 'ended':
                self.watchdog.stop(); self._set_state(QMediaPlayer.PlaybackState.StoppedState)
                self.mediaStatusChanged.emit(QMediaPlayer.MediaStatus.EndOfMedia)
            elif kind == 'error':
                self.web_failures += 1; self._play_qt()
            return True
    class SpeechController(QObject):

        changed = Signal(dict)
        def __init__(self):

            super().__init__(parent)

            self.assets = Path(asset_dir)
            self.cache_dir = Path(cache_dir).resolve() if cache_dir else (self.assets / 'cache').resolve()

            self.catalog = voice_catalog(self.assets)

            self.cfg = config

            self.save_config = save_config
            self._cfg_getter = cfg_getter

            self.provider = self.cfg.get('speech_engine', 'kokoro' if self.catalog else 'sapi')

            self.voice = self.cfg.get('kokoro_voice', 'af_heart')

            self.speed = float(self.cfg.get('speech_speed', 1))

            self.state = 'ready'

            self.message_id = ''

            self.text = ''

            self.position = 0

            self.error = ''

            self.sapi = None

            self.process = None

            self.buffer = b''

            self.ready = []

            self.current = None

            self.inflight = 0
            self.requests = {}; self.recovered_for = ''
            # A worker that hangs sends nothing: without this clock "Preparing voice…" stayed for ever.
            self.answer_clock = QTimer(self); self.answer_clock.setSingleShot(True); self.answer_clock.setInterval(ANSWER_LIMIT_MS)
            self.answer_clock.timeout.connect(self._no_answer)
            self.chunks = []
            self.next_index = 0
            self.next_play = 0
            self.token = ''

            self.started = 0

            self.first_audio = False

            self.metrics = {}

            self.last_request = None

            self.paused = False

            self.preview = False
            # Media player setup

            self.player = HybridPlayer(self)

            self.output = QAudioOutput(self)

            self.player.setAudioOutput(self.output)

            self.player.positionChanged.connect(self._position)

            self.player.mediaStatusChanged.connect(self._media_status)

            self.player.playbackStateChanged.connect(self._playback_state_changed)

            self.player.errorOccurred.connect(lambda *_: self._fail(self.player.errorString()))
            # Idle timer: 5 minutes before safely unloading warm worker

            self.idle = QTimer(self)

            self.idle.setSingleShot(True)

            self.idle.timeout.connect(self._release)

            self.pressure_timer=QTimer(self);self.pressure_timer.setInterval(2000)

            self.pressure_timer.timeout.connect(self._memory_pressure);self.pressure_timer.start()
            if self.provider == 'sapi':

                self._sapi()
        def _memory_pressure(self):

            if not self.process:return

            from integrated_runtime import physical_memory_status

            memory=physical_memory_status();available=memory.get('available')

            if available is not None and available<192*1024**2:

                if self.token:self._fail('Speech stopped because available memory is critically low. Retry after memory is available.')

                self._release()
        def _sapi(self):

            if self.sapi:

                return

            from PySide6.QtTextToSpeech import QTextToSpeech

            self.sapi = QTextToSpeech('sapi', self)

            self.sapi.stateChanged.connect(lambda state: self._sapi_state(state))

            self.sapi.sayingWord.connect(lambda word, utterance, start, length: self._sapi_position(start + length))

            if not self.sapi.availableVoices():

                raise RuntimeError('No offline Windows voice is available.')

            for voice in self.sapi.availableVoices():

                if voice.name() == self.cfg.get('speech_voice'):

                    self.sapi.setVoice(voice)

                    break
        def _sapi_state(self, state):

            self.state = state.name.lower()
            if self.state == 'error':
                try:
                    detail = self.sapi.errorString()
                except Exception:
                    detail = ''
                self.error = str(detail or 'Windows speech failed.')

            self.emit()
        def _sapi_position(self, position):

            self.position = position

            self.emit()
        def snapshot(self):

            catalog = self.catalog if self.provider == 'kokoro' else [{'id': v.name(), 'label': v.name()} for v in self.sapi.availableVoices()] if self.sapi else []

            return {

                'state': self.state,

                'messageId': self.message_id,

                'operationId':self.token,

                'engine': 'Kokoro-82M · local CPU' if self.provider == 'kokoro' else 'Windows SAPI (offline)',

                'provider': self.provider,

                'position': self.position,

                'length': len(self.text),

                'progressAvailable': True,

                'progressKind': 'audio_duration_estimate' if self.provider == 'kokoro' else 'word_events',

                'pauseAvailable': True,

                'voices': [v['id'] for v in catalog],

                'voiceOptions': catalog,

                'voice': self.voice if self.provider == 'kokoro' else self.sapi.voice().name() if self.sapi else '',

                'defaultVoice': self.cfg.get('kokoro_voice', 'af_heart') if self.provider == 'kokoro' else self.cfg.get('speech_voice', ''),

                'speed': self.speed,

                'rate': (self.speed - 1) / 1.25,

                'error': self.error,

                'metrics': dict(self.metrics),

                'kokoroInstalled': bool(self.catalog)

            }
        def emit(self):

            self.changed.emit(self.snapshot())
        def _persist_voice_config(self):
            """Save only the voice keys on top of the freshest config, never a stale snapshot."""
            getter = self._cfg_getter
            fresh = None
            if getter is not None:
                try:
                    fresh = getter()
                except Exception:
                    fresh = None
            if not isinstance(fresh, dict):
                self.save_config(self.cfg)
                return
            merged = dict(fresh)
            for key in ('speech_engine', 'speech_speed', 'kokoro_voice', 'speech_voice'):
                if key in self.cfg:
                    merged[key] = self.cfg[key]
            self.save_config(merged)

        def settings(self, values):

            if set(values) == {'speed'}:

                speed = float(values['speed'])

                if speed not in SPEEDS:

                    raise ValueError('Choose one of the supported speech speeds.')

                self.speed = speed

                self.cfg['speech_speed'] = speed

                self._persist_voice_config()

                if self.current:

                    self.player.setPlaybackRate(speed / float(self.current.get('speed', 1)))

                if self.provider == 'sapi' and self.sapi:

                    self.sapi.setRate(max(-.8, min(.8, (speed - 1) / 1.25)))

                self.emit()

                return
            self.stop()

            provider = values.get('provider', self.provider)

            if provider not in {'kokoro', 'sapi'}:

                raise ValueError('Unknown voice engine.')

            if provider == 'kokoro' and not self.catalog:

                raise ValueError('Install compatible Kokoro v1.0 assets first.')

            voice = values.get('voice', self.voice)

            if provider == 'kokoro' and voice not in {v['id'] for v in self.catalog}:

                raise ValueError('Selected Kokoro voice is not installed.')

            speed = float(values.get('speed', self.speed))

            if speed not in SPEEDS:

                raise ValueError('Choose one of the supported speech speeds.')
            self.provider = provider

            self.speed = speed

            if provider == 'kokoro':

                self.voice = voice

                self.cfg['kokoro_voice'] = voice

            else:

                self._sapi()

                if 'voice' in values:

                    match = next((v for v in self.sapi.availableVoices() if v.name() == voice), None)

                    if match is None:

                        raise ValueError('Selected Windows voice is unavailable.')

                    self.sapi.setVoice(match)

                    self.cfg['speech_voice'] = voice

            self.cfg.update(speech_engine=provider, speech_speed=speed)

            self._persist_voice_config()

            self.emit()
        def warmup(self):
            """Initialize once, with an acknowledged result and recoverable failure."""
            if self.provider != 'kokoro' or not self.catalog:return
            if getattr(self,'warmup_id',''):return
            self.warmup_id=str(uuid.uuid4());self.error='';self.state='warming';self.emit()
            try:
                self._start_worker()
                request={'action':'warmup','id':self.warmup_id,'voice':self.cfg.get('kokoro_voice','af_heart')}
                if self.process.write((json.dumps(request)+'\n').encode())<0:
                    raise RuntimeError('Could not queue local speech preparation.')
            except Exception as exc:
                self.warmup_id='';self._fail(str(exc))
        def keep_phrases(self, phrases):
            """Make short replies that are said often before they are needed, so they play at once from the cache."""
            self.keep_id = ''; self.keep = []
            if self.cfg.get('speech_engine', 'kokoro' if self.catalog else 'sapi') != 'kokoro' or not self.catalog: return
            for phrase in phrases:
                for chunk in speech_chunks(normalize_speech_text(phrase), first_limit=120, limit=120):
                    if chunk not in self.keep: self.keep.append(chunk)
            self._keep_next()
        def _keep_next(self):
            """One at a time and only while nothing is spoken: a real reply never waits behind these."""
            if not getattr(self, 'keep', None) or self.keep_id or self.process is None: return
            if self.state != 'ready' or self.inflight:
                QTimer.singleShot(1500, self._keep_next); return
            voice, speed = self.cfg.get('kokoro_voice', 'af_heart'), self.speed
            while self.keep:
                text = self.keep.pop(0)
                path = self.cache_dir / f'preview-chunk-{cache_key_for(text, voice, speed)}.wav'
                if path.is_file() and path.stat().st_size > 44: continue
                self.keep_id = 'keep-' + str(uuid.uuid4())
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                request = {'id': self.keep_id, 'index': 0, 'text': text, 'voice': voice, 'speed': speed, 'path': str(path)}
                if self.process.write((json.dumps(request) + '\n').encode()) < 0: self.keep_id = ''; self.keep = []
                return
        def speak(self, message_id, text, preview=False):

            if not preview:

                self.provider = self.cfg.get('speech_engine', 'kokoro' if self.catalog else 'sapi')

                self.voice = self.cfg.get('kokoro_voice', 'af_heart')

            # Reset state but keep worker warm

            self.stop()

            self.idle.stop()

            self.message_id = str(message_id)

            self.text = text

            self.position = 0

            self.error = ''

            self.last_request = (self.message_id, text, preview)

            self.preview = preview
            clean_text = normalize_speech_text(text)

            if not clean_text.strip():

                raise ValueError('This response has no readable text.')
            if self.provider == 'sapi':

                self._sapi()

                self.sapi.setRate(max(-.8, min(.8, (self.speed - 1) / 1.25)))

                self.sapi.say(clean_text)

                self.emit()

                return
            if not self.catalog:

                raise ValueError('Kokoro assets are unavailable; choose Windows voice in Settings.')
            self.token = str(uuid.uuid4())

            self.state = 'loading'

            self.paused = False

            self.streaming = False

            self.streaming_finished = True

            self.stream_buffer = ''

            self.started = time.perf_counter()

            self.first_audio = False

            # Smart sentence chunking: chunk 0 is short for instant playback start

            self.chunks = speech_chunks(clean_text, first_limit=120, limit=120)
            self.next_index = 0
            self.next_play = 0
            self.inflight = 0
            self.metrics = {

                'chunk_queue_depth': 0,

                'audio_underruns': 0,

                'tts_model_load_ms': 0,

                'chunk_synthesis_ms': [],

                'chunks_cached': 0,

                'total_chunks': len(self.chunks),

                'first_chunk_chars': len(self.chunks[0]) if self.chunks else 0,

                'time_to_first_audio_ms': None

            }

            self.emit()

            QTimer.singleShot(0, self._request_next)
        def start_stream(self, message_id, voice=None, speed=None):

            """Begin a new streaming speech turn. Text chunks are pushed incrementally as LLM generates."""

            self.stop()

            self.idle.stop()

            self.message_id = str(message_id)

            self.text = ''

            self.position = 0

            self.error = ''

            self.streaming = True

            self.streaming_finished = False

            self.stream_buffer = ''

            self.last_request = None

            self.preview = False
            if voice:

                self.voice = voice

            else:

                self.voice = self.cfg.get('kokoro_voice', 'af_heart')

            if speed:

                self.speed = float(speed)

            else:

                self.speed = float(self.cfg.get('speech_speed', 1))
            self.provider = self.cfg.get('speech_engine', 'kokoro' if self.catalog else 'sapi')

            if not self.catalog and self.provider == 'kokoro':

                self.provider = 'sapi'

            if self.provider == 'sapi':

                self._sapi()
            self.token = str(uuid.uuid4())

            self.state = 'loading'

            self.paused = False

            self.started = time.perf_counter()

            self.first_audio = False

            self.chunks = []
            self.next_index = 0
            self.next_play = 0
            self.inflight = 0
            self.in_code_block = False
            self.in_table = False

            self.code_announced = False

            self.metrics = {

                'chunk_queue_depth': 0,

                'audio_underruns': 0,

                'tts_model_load_ms': 0,

                'chunk_synthesis_ms': [],

                'chunks_cached': 0,

                'total_chunks': 0,

                'first_chunk_chars': 0,

                'time_to_first_audio_ms': None,

                'streaming': True

            }

            self.emit()
        def push_stream_chunk(self, delta_text):
            """Process incremental text chunks; extract completed sentences/clauses for instant synthesis."""
            if not self.token or not getattr(self, 'streaming', False):
                return
            delta = str(delta_text or '')
            self.stream_buffer += delta
            self.text += delta

            # Sentence boundaries (. ! ? \n) or clause boundaries (; : , -) for early speech
            target_cap = 32 if not self.chunks else 80
            while True:
                buf = self.stream_buffer
                if not buf:
                    break

                # 1. Suppress raw code blocks and announce natural transition
                if getattr(self, 'in_code_block', False):
                    code_end = buf.find('```')
                    if code_end != -1:
                        self.stream_buffer = buf[code_end + 3:]
                        self.in_code_block = False
                        continue
                    else:
                        if len(buf) > 2:
                            self.stream_buffer = buf[-2:]
                        break

                code_start = buf.find('```')
                if code_start != -1:
                    pre_code = buf[:code_start].strip()
                    self.stream_buffer = buf[code_start + 3:]
                    self.in_code_block = True
                    if pre_code:
                        clean = sanitize_spoken_text(pre_code)
                        clean = re.sub(r'[*_`#~]+', '', clean).strip()
                        if clean:
                            if not self.chunks:
                                self.metrics['first_chunk_chars'] = len(clean)
                            self.chunks.append(clean)
                            self.metrics['total_chunks'] = len(self.chunks)
                            self._request_next()
                    if not getattr(self, 'code_announced', False):
                        announcement = "I've written the code for you in the chat window."
                        self.code_announced = True
                        if not self.chunks:
                            self.metrics['first_chunk_chars'] = len(announcement)
                        self.chunks.append(announcement)
                        self.metrics['total_chunks'] = len(self.chunks)
                        self._request_next()
                    continue

                # Wait for a full row before splitting. Contents remain in the written answer.
                if re.match(r'^[ \t]*\|', buf):
                    end = buf.find('\n')
                    if end < 0:
                        break
                    self.stream_buffer = buf[end + 1:]
                    if not self.in_table:
                        self.in_table = True
                        self.chunks.append("The table is available in the chat.")
                        self.metrics['total_chunks'] = len(self.chunks)
                        self._request_next()
                    continue
                if buf.strip():
                    self.in_table = False

                # 2. Extract completed sentences or clauses
                m = re.search(r'[.!?।॥](?=\s)|\n', buf)
                if not m and len(buf) >= target_cap:
                    m = re.search(r'[;:,—–](?=\s)', buf)
                    if not m:
                        # The first spoken phrase must not wait for the entire
                        # answer's period. Break only at a real word boundary.
                        m = re.match(r'(?s)^.{18,'+str(target_cap)+r'}\s',buf) or re.match(r'(?s)^.{18,}?\s',buf)
                if m:
                    idx_m = m.end()
                    raw_chunk = buf[:idx_m].strip()
                    self.stream_buffer = buf[idx_m:]
                    if raw_chunk:
                        clean = sanitize_spoken_text(raw_chunk)
                        if clean:
                            if not self.chunks:
                                self.metrics['first_chunk_chars'] = len(clean)
                            self.chunks.append(clean)
                            self.metrics['total_chunks'] = len(self.chunks)
                            self._request_next()
                else:
                    break

        def finish_stream(self):
            """Finalize the streaming speech turn. Flush any remaining text in the buffer."""
            if not self.token or not getattr(self, 'streaming', False):
                return
            self.streaming_finished = True
            rem = self.stream_buffer.strip()
            self.stream_buffer = ''
            if rem and not getattr(self, 'in_code_block', False):
                clean = '' if self.in_table and rem.startswith('|') else sanitize_spoken_text(rem)
                if clean:
                    if not self.chunks:
                        self.metrics['first_chunk_chars'] = len(clean)
                    self.chunks.append(clean)
                    self.metrics['total_chunks'] = len(self.chunks)
            if not self.chunks:
                self.stop()
            else:
                self._request_next()
                if getattr(self, 'provider', '') == 'sapi':
                    self.streaming = False
                elif not self.current and not self.ready and not self.inflight and self.next_index >= len(self.chunks):
                    self.position=len(self.text);self.streaming=False;self.state='ready'
                    self.idle.start(300000);self.emit()

        def _start_worker(self):

            if self.process and self.process.state() != QProcess.ProcessState.NotRunning:

                return

            self.process = background_process_class()(self)  # created off the UI thread; see background_process_class

            self.buffer = b''

            if getattr(sys, 'frozen', False):

                program = sys.executable

                arguments = ['--speech-worker', str(self.assets), '--speech-cache', str(self.cache_dir)]

            else:

                program = getattr(sys, '_base_executable', sys.executable)

                arguments = [str(Path(__file__).with_name('app.py')), '--speech-worker', str(self.assets), '--speech-cache', str(self.cache_dir)]

                environment = QProcessEnvironment.systemEnvironment()

                environment.insert('PYTHONPATH', os.pathsep.join(p for p in sys.path if p))

                self.process.setProcessEnvironment(environment)

            process = self.process

            process.readyReadStandardOutput.connect(lambda: self._read(process))

            process.errorOccurred.connect(lambda error: self._process_error(process))

            process.finished.connect(lambda code, *_: self._process_exit(process, code))

            process.setProgram(program)

            process.setArguments(arguments)

            process.start()
        def _speak_sapi_chunks(self):
            """Windows SAPI path for streamed chunks; never starts the Kokoro worker."""
            try:
                self._sapi()
                self.sapi.setRate(max(-.8, min(.8, (self.speed - 1) / 1.25)))
                while self.next_index < len(self.chunks):
                    text = self.chunks[self.next_index]
                    self.next_index += 1
                    queue = getattr(self.sapi, 'enqueue', None)
                    if queue is not None:
                        queue(text)
                    else:
                        self.sapi.say(text)
            except Exception as exc:
                self._fail(str(exc))
                return
            self.emit()

        def _request_next(self):

            if self.provider == 'sapi' and self.token and self.next_index < len(self.chunks):
                self._speak_sapi_chunks()
                return
            # Owner 2026-11-29: gaps mid-answer. Two chunks synthesize at once (measured 1.7x throughput);
            # playback stays in order through next_play.
            if not self.token or int(self.inflight) >= (1 if self.preview else 2) or self.next_index >= len(self.chunks):
                return

            # Keep up to 3 chunks in flight/ready to prevent audio underruns

            if len(self.ready) + (1 if self.current else 0) + int(self.inflight) >= 4:

                return
            i = self.next_index

            self.next_index += 1

            text = self.chunks[i]
            # Content-addressable cache check

            if self.preview:

                cache_name = f'preview-{self.voice}-{self.speed}.wav'

            else:

                key = cache_key_for(text, self.voice, self.speed)

                cache_name = f'preview-chunk-{key}.wav'
            cache_dir = self.cache_dir

            cache_dir.mkdir(parents=True, exist_ok=True)

            path = cache_dir / cache_name
            # Check if chunk is already cached

            if path.is_file() and path.stat().st_size > 44:

                duration = wav_duration_ms(path)

                if duration > 50:

                    self.metrics['chunks_cached'] += 1

                    chunk_res = {

                        'id': self.token,

                        'index': i,

                        'path': str(path),

                        'speed': self.speed,

                        'audio_ms': duration,

                        'chunk_synthesis_ms': 0.0,

                        'tts_model_load_ms': 0.0,

                        'cached': True

                    }

                    self._chunk(chunk_res)

                    return
            # Request synthesis from warm worker

            request = {

                'id': self.token,

                'index': i,

                'text': text,

                'voice': self.voice,

                'speed': self.speed,

                'path': str(path)

            }

            self.inflight = int(self.inflight) + 1
            try:self._start_worker()

            except Exception as exc:self._fail(str(exc));return

            if self.process.write((json.dumps(request) + '\n').encode()) < 0:
                self._fail('Could not queue local speech synthesis.')
                return
            self.requests[i] = request; self.answer_clock.start()
            self.emit()
            self._request_next()
        def _read(self, process):

            if process is not self.process:

                return

            self.buffer += bytes(process.readAllStandardOutput())

            while b'\n' in self.buffer:

                line, self.buffer = self.buffer.split(b'\n', 1)

                try:

                    result = json.loads(line)

                except ValueError:

                    continue

                if result.get('action') == 'warmup' or (getattr(self,'warmup_id','') and result.get('id') == self.warmup_id):
                    if result.get('id') != getattr(self,'warmup_id',''):continue
                    self.warmup_id=''
                    if result.get('error') or result.get('status')!='warm':
                        self._fail(result.get('error') or 'Local speech preparation failed.');return
                    if self.state=='warming':self.state='ready'
                    self.emit()
                    continue

                if getattr(self, 'keep_id', '') and result.get('id') == self.keep_id:
                    self.keep_id = ''
                    QTimer.singleShot(0, self._keep_next)
                    continue

                if result.get('id') != self.token:

                    # Ignore stale chunks from canceled or previous tokens

                    continue

                self.inflight = max(0, int(self.inflight) - 1)
                self.requests.pop(result.get('index'), None)
                if self.inflight: self.answer_clock.start()
                else: self.answer_clock.stop()
                if result.get('error'):

                    self._fail(result['error'])

                    return

                self._chunk(result)
        def _chunk(self, result):

            if result.get('id') != self.token:

                return

            self.metrics['tts_model_load_ms'] += result.get('tts_model_load_ms', 0)

            self.metrics['chunk_synthesis_ms'].append(result.get('chunk_synthesis_ms', 0))

            self.metrics.setdefault('phonemization_ms',[]).append(result.get('phonemization_ms',0))

            self.metrics.setdefault('inference_ms',[]).append(result.get('inference_ms',0))

            self.ready.append(result)
            self.ready.sort(key=lambda c: c.get('index', 0))
            self.metrics['chunk_queue_depth'] = len(self.ready)
            # Evict old cache entries if directory exceeds bound

            prune_voice_cache(self.cache_dir, protected=[c['path'] for c in self.ready] + ([self.current['path']] if self.current else []))
            can_start = bool(self.ready)

            if not self.current and not self.paused and can_start:

                self._play_next()

            self._request_next()
        def _play_next(self):

            if not self.ready or self.ready[0].get('index', 0) != getattr(self, 'next_play', 0):
                return
            self.current = self.ready.pop(0)
            self.next_play = self.current.get('index', 0) + 1
            self.state = 'speaking'

            self.player.setSource(QUrl.fromLocalFile(self.current['path']))

            self.player.setPlaybackRate(self.speed / float(self.current.get('speed', self.speed)))

            self.player.play()

            self.emit()
        def _playback_state_changed(self, state):

            if state == QMediaPlayer.PlaybackState.PlayingState and not self.first_audio and self.started > 0:

                self.first_audio = True

                self.metrics['time_to_first_audio_ms'] = round((time.perf_counter() - self.started) * 1000.0, 2)

                self.emit()

            elif state == QMediaPlayer.PlaybackState.StoppedState:

                if not self.current and not self.ready and not self.inflight and (self.next_index >= len(self.chunks) or not self.chunks):

                    if self.state in {'speaking', 'loading'}:

                        self.position = len(self.text)

                        self.state = 'ready'

                        self.streaming = False

                        self.idle.start(300000)

                        self.emit()
        def _position(self, ms):

            if not self.current or not self.token:

                return

            if ms > 0 and not self.first_audio:

                self.first_audio = True

                self.metrics['time_to_first_audio_ms'] = round((time.perf_counter() - self.started) * 1000.0, 2)

            i = self.current['index']

            fraction = min(1.0, ms / max(1.0, self.current['audio_ms']))

            self.position = min(len(self.text), sum(len(x) + 1 for x in self.chunks[:i]) + int(len(self.chunks[i]) * fraction))

            self.emit()
        def _media_status(self, status):

            if status != QMediaPlayer.MediaStatus.EndOfMedia or not self.current:

                return

            self.current = None

            if self.ready and not self.paused:

                self._play_next()

            elif not self.ready and self.next_index >= len(self.chunks) and not self.inflight and (not getattr(self, 'streaming', False) or getattr(self, 'streaming_finished', False)):

                self.position = len(self.text)

                self.state = 'ready'

                self.streaming = False

                self.idle.start(300000)  # Keep worker warm for 5 minutes of idle

                self.emit()

            elif not self.paused:

                self.state = 'loading'

                self.metrics['audio_underruns'] += 1

                self.emit()

            self._request_next()
        def control(self, action):

            if action == 'stop':

                self.stop()

            elif action == 'pause':

                self.paused = True

                self.player.pause()

                self.state = 'paused'

                if self.provider == 'sapi':

                    self.sapi.pause()

                self.emit()

            elif action == 'resume':

                self.paused = False

                if self.provider == 'sapi':

                    self.sapi.resume()

                elif self.current:

                    self.player.play()

                    self.state = 'speaking'

                else:

                    self._play_next()

                self.emit()

            elif action == 'replay' and self.last_request:

                self.speak(*self.last_request)

            else:

                raise ValueError('Unknown playback control.')
        def stop(self):

            """Immediately halt audio output and drop queued chunks while keeping worker warm in RAM."""

            self.player.stop()

            self.player.setSource(QUrl())

            if self.sapi:

                self.sapi.stop()

            self.ready = []

            self.current = None
            # Invalidating token drops any in-flight synthesis responses; the worker also stops computing them.
            if self.token and int(self.inflight) > 0:
                self._cancel_worker(self.token)
            self.token = ''
            self.inflight = 0
            self.requests = {}; self.answer_clock.stop()
            self.next_play = 0
            self.paused = False

            self.streaming = False

            self.streaming_finished = False

            self.stream_buffer = ''

            self.state = 'ready'

            # Start 5-minute warm idle timer

            self.idle.start(300000)

            self.emit()
        def _cancel_worker(self, token):
            process = getattr(self, 'process', None)
            try:
                if process is not None and process.state() != QProcess.ProcessState.NotRunning:
                    process.write((json.dumps({'action': 'cancel', 'id': token}) + '\n').encode())
            except Exception:
                pass
        def release_memory(self):

            """Unload Kokoro session under memory pressure."""

            self.stop()

            self.idle.stop()

            self._release()
        def _release(self):

            """Terminate worker process to free RAM."""

            if self.process:

                process = self.process
                self.warmup_id = ''
                if self.state == 'warming':
                    self.state = 'ready'

                self.process = None

                process.finished.connect(process.deleteLater)

                process.kill()
        def _process_error(self, process):

            if process is self.process and (self.token or getattr(self,'warmup_id','')):

                self._fail(process.errorString())
        def _process_exit(self, process, code):

            if process is self.process and self._start_again(): return
            if process is self.process and ((self.token and self.inflight) or getattr(self,'warmup_id','')):

                self._fail('Local voice worker exited: ' + bytes(process.readAllStandardError()).decode('utf-8', 'replace')[-600:])
        def _start_again(self):
            """The voice worker died or hangs in the middle of a reply: once per reply a new one gets the sentences that are
            still missing, so the reply goes on where it was. A second loss is reported."""
            if not self.token or not self.requests or self.recovered_for == self.token:
                return False
            self.recovered_for = self.token
            lost, self.process, self.warmup_id = self.process, None, ''
            if lost is not None and lost.state() != QProcess.ProcessState.NotRunning:
                lost.kill()
            self.metrics['worker_restarts'] = 1
            try:
                self._start_worker()
                for index in sorted(self.requests):
                    if self.process.write((json.dumps(self.requests[index]) + '\n').encode()) < 0:
                        return False
            except Exception:
                return False
            self.answer_clock.start()
            return True
        def _no_answer(self):
            if self.token and self.inflight and not self._start_again():
                self._release()
                self._fail('The local voice did not answer. Press Read aloud to try again.')
        def _fail(self, error):

            self.stop()

            self.warmup_id = ''
            self.error = str(error)

            self.state = 'error'

            self.emit()
        def shutdown(self):

            """Clean exit when closing Offline GPT window."""

            self.stop()

            self.idle.stop()

            self._release()
    return SpeechController()
