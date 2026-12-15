"""Questions that go on about a document already attached in the chat ("And Pune?", "How much may Joel spend?").

Until 2026-12-16 a document answer received only the system prompt and the current question, and a follow-up without a
word like "document" went to plain chat without the file. Pure functions: no Qt and no model; app.py decides when to
call them, and `about_document` runs outside the window's thread because the first reading of a long file takes seconds.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

RECENT_ROWS = 8  # a document counts as the chat's subject while one of the last messages attached it or was answered from it
_STOP = frozenset('a an the is are was were be been am i me my mine we us our you your it its this that these those to of in on at for with and or but not no nor '
                  'do does did done can could would should will shall may might must what which who whom whose how why when where there here about from by as if then '
                  'than so too very just also only please tell give show say says know want need get got let make made much many more most less least some any all each '
                  'one ones thing things ok okay thanks thank hi hello yes now again new old good he she him her his they them their have has had into out up down over'.split())
# Points back at what was just said. "it" and "that" alone are enough right after an answer from the document.
_POINTS_BACK = re.compile(r"\b(?:there|that|those|these|it|its|they|them|their|he|she|him|her|his|both|the (?:other|others|same|second|first|third|last|former|latter|two|rest)|which (?:one|of)|"
                          r"which (?:has|have|is|was|pays|costs)|who else|what else|anything else|any other)\b", re.I)
# These name something from the answer itself, so they need no word in common with the document.
_POINTS_AT = re.compile(r"\b(?:the (?:other|others|same|second|first|third|last|former|latter|two|rest)|which (?:one|of (?:the|these|those|them))|(?:work|live|go|be|is|are|was|were|happens?) there|who else|what else)\b", re.I)
_CLOCK = re.compile(r"^\W*(?:what(?:'s| is)? (?:the )?(?:time|date|day)(?: is (?:it|today))?|what time is it|how(?:'s| is) the weather)\b", re.I)
_CONTINUES = re.compile(r"^\W*(?:and|also|what about|how about|same for|or|but|aur|aani|और|आणि|तो|मग)\b|^\W*(?:why|when|where|who|how (?:much|many|long|often)|since when|which page|source)\s*\?*\s*$", re.I)
# The last answer in another form, or new writing: the conversation is enough, the file is not needed.
_REWRITE = re.compile(r"^\W*(?:(?:please|now|ok(?:ay)?|then|can you|could you)\W+)*(?:put|rewrite|rephrase|reword|shorten|translate|say|make|turn|format|write|draft|compose|create|generate|draw|paint|edit|change|replace|remove|delete|add|"
                      r"insert|convert|export|save|remind|set|open|play|run)\b", re.I)
_SMALL_TALK = re.compile(r"^\W*(?:thanks?(?: you)?|thank you|ok(?:ay)?|great|nice|cool|perfect|good|hi|hello|hey|bye|got it|i see|no|yes)\b[\w\s,']{0,20}[.!]*\s*$", re.I)


def _words(text):
    """Content words in any script, with the plainest English endings removed."""
    out = []
    for word in re.findall(r'[^\W\d_][^\W_]*', str(text or '').casefold()):
        if len(word) < 3 or word in _STOP: continue
        out.append(re.sub(r'(?:ies|es|s|ed|ing)$', '', word) if word.isascii() and len(word) > 5 else word.rstrip('s') if word.isascii() and len(word) > 3 else word)
    return out


def _metrics(row):
    value = row[3] if len(row) > 3 else None
    if isinstance(value, dict): return value
    try: return json.loads(value) if value else {}
    except (TypeError, ValueError): return {}


def active_documents(rows, attachments, is_document):
    """The documents this chat is about, the main one first; [] when the talk has moved on.

    rows: stored messages before the current one. attachments(text) -> paths of one message. is_document(path) -> bool."""
    rows = [row for row in rows or [] if isinstance(row, (tuple, list)) and len(row) > 2]
    for distance, row in enumerate(reversed(rows)):
        files = [p for p in attachments(row[2]) if Path(p).is_file()] if row[0] == 'user' else []
        documents = [p for p in files if is_document(p)]
        if documents: return documents
        if files: return []  # a newer picture or recording is the subject now
        if distance >= RECENT_ROWS and not any('document_total_ms' in _metrics(r) for r in rows[-RECENT_ROWS:]): return []
    return []


def about_document(text, rows, content):
    """(yes, why): does this message ask about the document? `rows`: earlier messages; `content`: the document's text."""
    text = str(text or '').strip()
    if not text or not content or _SMALL_TALK.match(text) or _CLOCK.match(text): return False, 'small talk'
    if _REWRITE.match(text): return False, 'rewrites or creates'
    if '```' in text or len(text) > 600: return False, 'brings its own material'
    last = next((row for row in reversed(rows or []) if row[0] == 'assistant'), None)
    asked = next((row for row in reversed(rows or []) if row[0] == 'user'), None)
    just_read = bool(last and 'document_total_ms' in _metrics(last)) or bool(asked and asked[2])
    document = set(_words(content))
    words = list(dict.fromkeys(_words(text)))
    found = [word for word in words if word in document]
    if just_read and len(text) < 160 and (_CONTINUES.search(text) or _POINTS_BACK.search(text)):
        # "And what is the capital of France?" continues the talk, not the document: none of its own words is in there.
        if not words or found or _POINTS_AT.search(text) or len(words) == 1 and not re.search(r'\b[A-Z][a-z]{2,}', text[1:]): return True, 'continues the last question'
    if len(words) >= 1 and len(found) / len(words) >= .6 and (len(found) >= 2 or _names(text) & document): return True, 'asks for something the document names'
    return False, 'other subject'


def _names(text):
    """Words written as names inside the sentence ("Joel"), folded like the document's words."""
    return {word for match in re.finditer(r'(?<=[\w,] )[A-Z][^\W\d_]{2,}', str(text)) for word in _words(match[0])}


def search_queries(text, rows):
    """What to look up: the question, and the question together with what it continues ("And Pune?" + "Who manages Nagpur?")."""
    asked = [str(row[1] or '') for row in rows or [] if row[0] == 'user'][-2:]
    if not asked: return [text]
    if not (_CONTINUES.search(text) or _POINTS_BACK.search(text) or len(_words(text)) < 2): return [text]
    answer = next((str(row[1] or '') for row in reversed(rows) if row[0] == 'assistant'), '')
    return [f'{text} {asked[-1][:300]}', f'{text} {answer[:300]}', *([f'{text} {asked[0][:300]}'] if len(asked) > 1 else [])]


def history_messages(rows, budget_tokens, count, visible=lambda row: str(row[1] or ''), longest=2400):
    """The recent conversation for the model, oldest first, at most `budget_tokens`; long answers keep their beginning."""
    from memory_manager import token_stable_history_window
    turns = []
    for row in rows or []:
        text = visible(row).strip() if row[0] in ('user', 'assistant') else ''
        if text: turns.append((row[0], text if len(text) <= longest else text[:longest].rsplit(' ', 1)[0] + ' […]'))
    kept = token_stable_history_window(turns, budget_tokens, lambda row: count(row[1]) + 4, max_messages=16)
    while kept and kept[0][0] != 'user': kept = kept[1:]
    return [{'role': role, 'content': text} for role, text in kept]
