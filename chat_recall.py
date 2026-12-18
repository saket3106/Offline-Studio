"""What the person said in an earlier chat, for a question about their own affairs ("When does my flight leave?").

Before 2026-12-18 earlier chats were searched only when the question said so ("what did we decide ...", "in our last
chat"), so a plain question about something already told got "I don't know". This adds at most three of the person's own
sentences, with their dates, and only when they match what is asked; every other message gets nothing. No model.
- Only the person's own statements: never the assistant's words, questions, orders, pasted documents or secrets.
- A chat of another project is never used; inside a project its own chats come before the chats outside any project.
- The newest statement wins: an older one about the same thing is left out; one that ran out ("this week") says so.
- Excluded, deleted and Temporary chats are not in the index this reads."""
from __future__ import annotations

import datetime
import re
import threading

from memory_manager import is_sensitive
from memory_service import _CONCEPT, _CONCEPTS, _NOT_ABOUT_ME, _PERSONAL, _plain, _WORD, concepts, ends, subject, words

LIMIT, LONGEST_MESSAGE, LONGEST_SENTENCE = 3, 2000, 320
_QUESTION = re.compile(r"\?|^\W*(?:and |so |ok |hey |please )*(?:what|which|who|whom|whose|when|where|how|did|do|does|is|are|was|were|have|has|tell me|remind me)\b|क्या|कब|कौन|कहाँ|कहां|कितन|कसा|कोण|कुठ|कधी|काय|किती", re.I)
_ORDER = re.compile(r"^\W*(?:please |kindly |now |then |also |and |ok(?:ay)?,? )*(?:write|make|create|generate|give|show|tell|explain|summari[sz]e|translate|compare|find|search|list|help|suggest|recommend|fix|rewrite|shorten|draft|plan|calculate|convert|"
                    r"can|could|would|should|do|does|did|is|are|what|which|who|when|where|why|how|imagine|pretend|suppose|act|if)\b", re.I)
_CHANGE = re.compile(r"\b(?:actually|now|instead|moved|changed?|switched|postponed|rescheduled|correction|no longer|not any ?more|cancelled|canceled)\b", re.I)
# A question about the past; any other one is about now, and what has ended is no answer to it.
_PAST = re.compile(r"\b(?:did|was|were|had|last|ago|back then|used to|earlier|before)\b", re.I)
# Words of the question that say nothing about its subject.
_VAGUE = frozenset("did said say told mention mentioned decide decided choose chose chosen pick picked set plan planned use used using own currently current again exactly date day number kind type long old much right".split())


def _stem(word) -> str:
    for end in ("ing", "ed", "es", "s"):
        if len(word) > len(end) + 3 and word.endswith(end):
            return word[:-len(end)].rstrip("e")
    return word.rstrip("e") if len(word) > 3 else word


def _needs(query) -> tuple[list, int]:
    """What the question is about: [stem, accepted stems] for each word that carries its subject, and how many of them
    a sentence must have. The kind of thing asked for ("which city") is often not said."""
    kind = re.search(r"\b(?:which|what)\s+(?:kind of |type of |main )?([a-z]{3,})\s+(?!is\b|are\b|was\b|were\b)", str(query), re.I)
    kind = next(iter(words(kind[1])), "") if kind else ""
    asked = {w for w in words(query) if w not in _VAGUE}
    needs = []
    for word in sorted(asked):
        accepted = {word}
        for group, name in _CONCEPT.get(word, ()):
            accepted.update(_CONCEPTS[group][name].split())
        needs.append([_stem(word), {_stem(w) for w in accepted}])
    return needs, len(needs) - (kind in asked and len(needs) > 1)


def _meets(have, accepted) -> bool:
    return any(h in accepted or (len(h) > 4 and any(len(n) > 4 and (h.startswith(n) or n.startswith(h)) for n in accepted)) for h in have)


def _sentences(text):
    for part in re.split(r"(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bNo\.)(?<!\bMrs\.)(?<=[.!?।])\s+|\n+", text):
        part = " ".join(part.split()).strip(" -*•\"'")
        if 8 <= len(part) <= LONGEST_SENTENCE and not part.endswith("?") and not _ORDER.match(part):
            yield part


def _allowed(con, query, project) -> tuple[str, list]:
    """Which chats may be read, as SQL: none of another project unless the question names that project."""
    named = [pid for pid, name in con.execute("SELECT id,name FROM assistant_projects") if len(str(name)) > 2 and re.search(r"(?<!\w)" + re.escape(str(name)) + r"(?!\w)", query, re.I)]
    ids = [project] if project else named
    inside = "h.chat_id IN (SELECT chat_id FROM assistant_project_chats WHERE project_id IN (" + ",".join("?" * len(ids)) + "))" if ids else ""
    outside = "h.chat_id NOT IN (SELECT chat_id FROM assistant_project_chats)"
    return (f"({outside} OR {inside})" if inside else outside), ids


def _sync(recall):
    try:
        recall.sync()
    except Exception:  # closing, or the database is busy: the next question tries again
        pass


def wanted(query) -> bool:
    """A question about the person's own affairs, or one that names someone or something ("When does Rohan arrive?")."""
    query = str(query or "").strip()
    if not 6 <= len(query) <= 300 or not _QUESTION.search(query):
        return False
    return bool(_PERSONAL.search(_NOT_ABOUT_ME.sub(" ", query)) or re.search(r"(?<=[a-z,] )[A-Z][a-z]+", query))


def recall_statements(recall, query, chat="", project="", newer_than=0.0) -> list[dict]:
    """[{text, said, chat, title, message, over}], best and newest first; empty when nothing matches what is asked."""
    if not wanted(query) or not recall.enabled():
        return []
    needs, enough = _needs(query)
    if not needs:
        return []
    personal = bool(_PERSONAL.search(_NOT_ABOUT_ME.sub(" ", query)))
    terms = list(dict.fromkeys([stem for stem, _ in needs] + sorted(set().union(*(accepted for _, accepted in needs)))))[:150]
    match = " OR ".join('"' + w.replace('"', "") + '"*' for w in terms)
    with recall.lock:
        pending = recall.con.execute("SELECT count(*) FROM history_dirty WHERE chat_id<>?", (chat or "",)).fetchone()[0]
    if 0 < pending <= 4:
        recall.sync()
    elif pending:  # after an import: this answer does not wait for hundreds of chats
        threading.Thread(target=_sync, args=(recall,), name="history-index", daemon=True).start()
    with recall.lock:
        scope, args = _allowed(recall.con, query, project)
        rows = recall.con.execute(
            "SELECT h.message_id,h.chat_id,h.created,h.body,c.title,(SELECT project_id FROM assistant_project_chats p WHERE p.chat_id=h.chat_id) FROM history_fts f JOIN history_entries h ON h.message_id=f.rowid "
            "JOIN chats c ON c.id=h.chat_id WHERE history_fts MATCH ? AND h.role='user' AND h.chat_id<>? AND h.created>? AND length(h.body)<=? AND " + scope +
            " AND h.chat_id NOT IN (SELECT chat_id FROM chat_trash) AND h.chat_id NOT IN (SELECT chat_id FROM history_exclusions) ORDER BY bm25(history_fts) LIMIT 300",
            [match, chat or "", float(newer_than), LONGEST_MESSAGE, *args]).fetchall()
    found, past = [], bool(_PAST.search(query))
    for message, where, said, text, title, owner in rows:
        for sentence in _sentences(text):
            have = {_stem(w) for w in _WORD.findall(_plain(sentence))}
            met = sum(_meets(have, accepted) for _, accepted in needs)
            share = met / len(needs)
            mine = bool(_PERSONAL.search(sentence))
            # One word short is fine when the question's own word is there ("rent" in "How much rent do I pay?"), a related one is not.
            least = len(needs) if not personal else enough if enough < 2 or not any(_meets(have, {stem}) for stem, _ in needs) else max(1, round(enough * .67))
            if met < least or not (mine or _CHANGE.search(sentence) or owner) or is_sensitive(sentence):
                continue
            over = bool((until := ends(sentence, said)) and until < datetime.datetime.now().timestamp())
            if over and not past:
                continue
            found.append({"text": sentence, "said": said or 0, "chat": where, "title": title or "", "message": message, "share": share, "own": bool(project and owner == project), "mine": mine,
                          "over": over})
    if not found:
        return []
    best = max(item["share"] for item in found)
    found = [item for item in found if item["share"] >= best - .01]
    if any(item["own"] for item in found):
        found = [item for item in found if item["own"]]
    found.sort(key=lambda item: -item["said"])
    kept, subjects, seen = [], set(), set()
    for item in found:
        topic, same = subject(item["text"]), frozenset(words(item["text"]))
        if same in seen or topic and topic in subjects:
            continue
        seen.add(same); subjects.add(topic or id(item)); kept.append(item)
        if len(kept) == LIMIT:
            break
    return kept


def statements_note(items) -> str:
    """The sentences as data for the newest message; the rule about them is USE_RULE."""
    if not items:
        return ""
    day = lambda item: datetime.datetime.fromtimestamp(item["said"]).strftime("%d %B %Y").lstrip("0")
    return "\n".join(f"- Written on {day(item)}{' (this has ended since)' if item['over'] else ''}: {item['text']}" for item in items)


USE_RULE = ("The context holds sentences the user wrote in earlier chats, newest first. If they answer the question, answer from them; where they disagree, the newest is right. "
            "Give a date as the user wrote it: never add a year they did not write. The day a sentence was written is not the day of the event. "
            "If they do not answer it, say you do not have that information. Never guess a personal detail.")
