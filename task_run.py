"""One short record of a job, the same for chat and the Agent: goal, steps, what was found, what is open, state.

The chat loop and the Agent loop stay separate programs (chat needs speed, the Agent needs checks). They share this
record so a request with several parts is worked through part by part, and an answer can say what was left out.
No model is asked here: the parts come from the user's own words, the state from the calls that were really made.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

STATES = ("working", "done", "partial")
MIN_PARTS = 3      # shorter requests need no list
MAX_PARTS = 8
_LIST_ITEM = re.compile(r"(?m)^\s*(?:\d{1,2}[.)]|[-*•])\s+(.+)$")
_VERB = (r"(?:create|make|write|add|read|open|find|list|count|check|compare|rename|move|copy|delete|remove|sort|organi[sz]e|"
         r"fix|edit|change|update|replace|run|test|build|install|save|export|convert|merge|split|extract|summari[sz]e|explain|"
         r"tell|show|calculate|translate|search|look|review|draft|send|put|report)")
_BREAK = re.compile(rf"\s*(?:;|\.(?=\s)|\n|,?\s+(?:and\s+)?then\b,?|,\s*(?:and\s+|also\s+|finally\s+)?(?={_VERB}\b)|\s+and\s+(?:also\s+|finally\s+)?(?={_VERB}\b))\s*", re.I)
_FILE = re.compile(r"\b[\w-]+\.[a-z]{1,5}\d?\b", re.I)
_WORD = re.compile(r"\w{3,}", re.UNICODE)
_COMMON = {"the", "and", "for", "with", "from", "into", "that", "this", "each", "all", "any", "them", "then", "also", "please",
           "file", "files", "folder", "make", "create", "write", "find", "list", "tell", "show", "save", "called", "named", "what",
           "which", "how", "are", "was", "has", "have", "its", "their", "about", "every", "new", "one", "put", "run", "read"}


def _words(text) -> set:
    found = {word for word in (match.casefold() for match in _WORD.findall(re.sub(r"[_./\\\\-]", " ", str(text or "")))) if not re.fullmatch(_VERB, word)}
    return {word[:-1] if len(word) > 3 and word.endswith("s") else word for word in found} - _COMMON


def split_parts(text) -> list:
    """The separate things a request asks for, in its own order and words; [] when it is one thing or two."""
    text = re.sub(r"```.*?```", " ", str(text or ""), flags=re.S).strip()
    items = [item.strip() for item in _LIST_ITEM.findall(text)]
    if len(items) < MIN_PARTS:
        # A piece without a verb of its own ("the dates and the names") belongs to the one before it.
        items = []
        for piece in (piece.strip(" .,") for piece in _BREAK.split(text)):
            if not piece:
                continue
            if items and not re.match(rf"(?:please\s+|also\s+|finally\s+)?{_VERB}\b", piece, re.I):
                items[-1] += ", " + piece
            else:
                items.append(piece)
        items = [item for item in items if re.match(rf"(?:please\s+|also\s+|finally\s+|can you\s+|could you\s+)?{_VERB}\b", item, re.I)]
    return [item[:200] for item in items[:MAX_PARTS]] if len(items) >= MIN_PARTS else []


@dataclass
class TaskRun:
    goal: str
    steps: list = field(default_factory=list)      # {'text', 'state': 'open' | 'done'}
    evidence: list = field(default_factory=list)   # {'tool', 'ok', 'words'}
    open: list = field(default_factory=list)       # what stayed open, in plain words
    state: str = "working"

    @classmethod
    def of(cls, request):
        return cls(str(request or "").strip()[:400], [{"text": part, "state": "open"} for part in split_parts(request)])

    def note(self, tool, arguments, result, ok=True):
        """A call that was really made. Only its words are kept, never the content itself."""
        text = str(arguments)[:2000] + " " + str(result)[:4000]
        self.evidence.append({"tool": str(tool), "ok": bool(ok), "words": _words(text) if ok else set(), "files": {name.casefold() for name in _FILE.findall(str(arguments)[:2000])} if ok else set()})

    def checklist(self) -> str:
        if not self.steps:
            return ""
        return ("\n\n[Parts of this request, in order]\n" + "\n".join(f"{number}. {step['text']}" for number, step in enumerate(self.steps, 1))
                + "\nWork through every part. The final answer says for each part what was done, or why it could not be done.")

    def finish(self, answer) -> list:
        """The parts that neither the answer nor any completed call touches. A word check: good enough to ask once more, not
        to tell the user that something was not done; `unmade` is the stricter list for that."""
        seen = _words(answer).union(*(row["words"] for row in self.evidence))
        for step in self.steps:
            own = _words(step["text"])
            missing = [name for name in self._files(step["text"]) if name not in self._touched()]
            step["state"] = "open" if missing or own and not own & seen else "done"
        self.open = [step["text"] for step in self.steps if step["state"] == "open"]
        self.state = "partial" if self.open else "done"
        return self.open

    @staticmethod
    def _files(text) -> list:
        return [name.casefold() for name in _FILE.findall(text)]

    def _touched(self) -> set:
        return set().union(*(row["files"] for row in self.evidence))

    def unmade(self) -> list:
        """Parts that name a file no completed call ever used."""
        return [step["text"] for step in self.steps if any(name not in self._touched() for name in self._files(step["text"]))]

    def summary(self) -> dict:
        """What is stored with the answer: no file content, no results."""
        return {"steps": [dict(step) for step in self.steps], "open": list(self.open), "state": self.state,
                "calls": len(self.evidence), "failed": sum(not row["ok"] for row in self.evidence)}


_NEXT = {
    "invalid_arguments": "Correct the argument named above and call the tool once more with the changed arguments.",
    "timeout": "Do not send the same call again. Use a smaller request or another tool, or answer with what you have and say what is missing.",
    "denied": "This is not allowed here. Do not call it again; use another way, or say plainly what could not be done.",
    "unavailable": "This tool cannot be used now. Use another tool, or say plainly what could not be done.",
}


def next_step(status) -> str:
    """What to do after a call that did not work: one changed try, then another tool, then an honest partial answer."""
    if status in (None, "", "success", "partial", "approval_required"):
        return ""
    return _NEXT.get(status, "Try once with changed arguments or another tool. If that does not work either, answer with what you have and say what is missing.")
