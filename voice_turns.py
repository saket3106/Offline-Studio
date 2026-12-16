"""Live Voice: the small habits of a natural conversation. Each has its own switch in the config ("off" = as before).

  voice_thinking_pause - a sentence that is clearly not finished ("set a timer for ...") gets a longer pause
  voice_one_moment     - says "One moment" when an answer takes long to start
  voice_heard_only     - after an interruption the model remembers only the part of its answer that was heard
"""
from __future__ import annotations

import hashlib
import re

from PySide6.QtCore import QTimer

HOLD_MS = 1700           # the whole silence an unfinished sentence may have (the usual one is 700 ms)
ONE_MOMENT_MS = 1700     # since the sentence was sent; an answer normally starts in well under a second
ONE_MOMENT = {"hi": "एक पल।", "mr": "एक क्षण."}


def on(cfg, name) -> bool:
    return str((cfg or {}).get(name, "on")).strip().lower() != "off"


# ---------------------------------------------------------------- thinking pauses

# Words no sentence ends with. Left out on purpose: in, on, off, up, that, it, so, is, like ("turn it on", "I think so").
_OPEN_END = re.compile(
    r"(?:^|[\s,])(?:and|or|but|because|the|a|an|of|for|with|from|my|your|our|their|if|when|whether|than|into|between|about the|to the|to|um+|uh+|hmm+|er+|"
    r"और|या|लेकिन|क्योंकि|कि|का|की|के|मेरा|मेरी|मेरे|अगर|जब|आणि|किंवा|पण|कारण|माझा|माझी|माझे|जर|जेव्हा)$", re.I)
_MAY_END = re.compile(r"\b(?:want|need|like|love|have|has|had|going|supposed|used|able|how|where|waiting|looking|searching|made|what|who|this is|that is|it|that|this|you|they) (?:to|for|of|with|from)$", re.I)


def unfinished(text) -> bool:
    """True when the words so far cannot be a whole sentence: "remind me to", "open the", "I was thinking and ..."."""
    value = str(text or "").strip()
    if not value or value.endswith(("?", "!", "।")):
        return False
    if value.endswith(("...", "…", ",", "-", "—")):
        return True
    words = value.rstrip(".").strip()
    if _MAY_END.search(words) and not re.search(r"\b(?:want|need|like|love|have|has|had|going|supposed|used|able) to$", words, re.I):
        return False  # "what is it for", "who is it from"
    if re.search(r"\b(?:want|like|love|have|need) to$", words, re.I) and re.match(r"(?:if|when|because|yes|no|i don'?t|do i|you don'?t)\b", words, re.I):
        return False  # "I don't want to"
    return bool(_OPEN_END.search(words))


_BREAK = re.compile(r"(?:\.{1,3}|…)\s+(?=\S)")
_ORDER_PAUSE = re.compile(r"^((?:please )?(?:(?:open|close|launch|start|quit|search|switch to)(?=[,.…])|play(?=,|\.\.|…)))(?:,|\.{1,3}|…)\s+(?=\S)", re.I)


def mend(text, cfg=None) -> str:
    """A pause makes Whisper end the sentence too early: "Search YouTube for. Guitar lessons." is one sentence again."""
    if not on(cfg, "voice_thinking_pause"):
        return text
    value = _ORDER_PAUSE.sub(r"\1 ", str(text or "").strip())
    if value.count(".") + value.count("…") > 6:
        return value  # a long dictation, not a command
    out, start = "", 0
    for found in _BREAK.finditer(value):
        part = value[start:found.start()]
        out += part + (" " if unfinished(part) and not part.endswith(",") else found.group())
        start = found.end()
    return out + value[start:]


def hold_open(App, backend, spec, text, cfg) -> bool:
    """The person paused in the middle of a sentence: ask the page to wait longer before it ends the turn."""
    if not backend.voice_recording or spec.get("turn") != backend.voice_turn_id or not on(cfg, "voice_thinking_pause") or not unfinished(text):
        return False
    backend.emit_frontend({"type": "voiceHold", "turnId": spec["turn"], "ms": HOLD_MS})
    record = backend.voice_profiles.get(spec["turn"])
    if record is not None:
        record["heldOpen"] = record.get("heldOpen", 0) + 1
    return True


# ---------------------------------------------------------------- only what was heard

_WORD = re.compile("(?:[^\\W_]|[\u0900-\u0963\u0970-\u097f])+")  # vowel signs belong to the word


def cut_to_heard(content, heard) -> str:
    """The written answer up to the last heard word. Speech leaves out marks and code, so the last heard words are looked
    up in the text near where they should be."""
    text, said = str(content or ""), [w.casefold() for w in _WORD.findall(str(heard or ""))]
    if not said:
        return "…"
    words = [(m.group().casefold(), m.end()) for m in _WORD.finditer(text)]
    if not words or len(said) >= len(words):
        return text
    best = None
    for size in (4, 3, 2, 1):
        tail = said[-size:]
        if len(tail) < size:
            continue
        spots = [i + size - 1 for i in range(len(words) - size + 1) if [w for w, _ in words[i:i + size]] == tail]
        if spots:
            best = min(spots, key=lambda i: abs(i - (len(said) - 1)))
            break
    end = words[best if best is not None else min(len(said), len(words)) - 1][1]
    return text if end >= words[-1][1] else text[:end].rstrip() + "…"


def _key(content) -> str:
    return hashlib.sha1(str(content or "").strip().encode("utf-8", "replace")).hexdigest()


def note_interruption(backend, speech, cfg) -> None:
    """Call before the speech is stopped: how much of the answer had been spoken."""
    live = getattr(backend, "live_voice_session", None)
    if live is None or not live.active or speech is None or not on(cfg, "voice_heard_only"):
        return
    if getattr(speech, "state", "") not in ("speaking", "loading", "synthesizing") or not live.response_id or str(getattr(speech, "message_id", "")) != str(live.response_id):
        return
    spoken = str(getattr(speech, "text", ""))[:int(getattr(speech, "position", 0) or 0)]
    if re.match(r"\S", str(getattr(speech, "text", ""))[len(spoken):len(spoken) + 1] or " "):
        spoken = spoken.rpartition(" ")[0]  # the word being said when it stopped was not heard
    for words in ("One moment.", *ONE_MOMENT.values()):
        spoken = spoken.removeprefix(words)
    backend._voice_cut = {"chat": backend.current, "heard": spoken.strip()}


def heard_rows(backend, rows, voice) -> list:
    """Chat rows for the prompt of a spoken turn, with interrupted answers cut to what was heard. The chat keeps them whole."""
    cuts = getattr(backend, "_voice_cuts", None)
    if cuts is None:
        cuts = backend._voice_cuts = {}
    chat, cut = getattr(backend, "current", ""), getattr(backend, "_voice_cut", None)
    if cut and cut["chat"] == chat:
        backend._voice_cut = None
        last = next((r for r in reversed(rows) if r[0] == "assistant"), None)
        if last is not None:
            cuts.setdefault(chat, {})[_key(last[1])] = cut_to_heard(last[1], cut["heard"])
    known = cuts.get(chat)
    if not voice or not known:
        return rows
    return [(r[0], known.get(_key(r[1]), r[1]), *r[2:]) if r[0] == "assistant" else r for r in rows]


# ---------------------------------------------------------------- "One moment"

def promise_answer(backend, turn, sid, text, cfg, waited=0) -> None:
    """Called when a spoken question was sent. Says "One moment" when nothing has been spoken ONE_MOMENT_MS later."""
    if not on(cfg, "voice_one_moment"):
        return
    QTimer.singleShot(ONE_MOMENT_MS, lambda: _one_moment(backend, turn, sid, text))


def _one_moment(backend, turn, sid, text, tries=0) -> bool:
    live = getattr(backend, "live_voice_session", None)
    speech = getattr(getattr(backend, "frontend_bridge", None), "speech", None)
    if live is None or speech is None or not live.active or not live.matches(sid) or getattr(backend, "voice_turn_id", "") != turn or not backend.busy:
        return False
    ready = getattr(speech, "streaming", False) and live.response_id and str(getattr(speech, "message_id", "")) == str(live.response_id)
    if not ready:
        if tries < 60:  # still searching memory or loading: the answer's own speech has not been opened yet
            QTimer.singleShot(100, lambda: _one_moment(backend, turn, sid, text, tries + 1))
        return False
    if getattr(speech, "text", "") or getattr(speech, "chunks", None):
        return False  # the answer has begun
    from live_voice import spoken_language
    speech.push_stream_chunk(ONE_MOMENT.get(spoken_language(text), "One moment.") + "\n")
    record = backend.voice_profiles.get(turn)
    if record is not None:
        record["oneMoment"] = True
    return True
