"""Projects: their files, what a chat in the project is told about it, and delete with a way back (2.0 plan R13, 2026-12-16).

A file belongs to a project through a link (`project_files`), so one file can be in several projects and is indexed once.
Nothing here ever touches the file itself: removing it from a project or deleting the project removes links only.
Isolation: a project chat reads the files of its own project, any other chat only files that belong to no project."""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

TRASH_DAYS = 30
READABLE = {".pdf", ".docx", ".txt", ".md", ".pptx", ".xlsx", ".csv", ".html", ".htm", ".rtf"}
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
# Which documents a project's search may read: its own ones and the ones linked to it. Two parameters: project, project.
VISIBLE = '(coalesce(k.project_id,"")=? OR d.id IN (SELECT document_id FROM project_files WHERE project_id=?))'

# "what does my report say", "according to the notes", "in the files": the user points at saved files.
_POINTS = re.compile(r"\b(?:according to|based on|from|in|using|check|search|read|look (?:at|in|through)|what (?:do|does)|which of)\b[^?.!]{0,40}\b(?:(?:project|saved|my|our|these|the|attached|uploaded)\s+)+(?:[\w-]+\s+){0,2}(?:files?|documents?|docs?|pdfs?|reports?|notes|papers?|contracts?|policy|policies|manuals?|slides|knowledge(?: base)?)\b"
                     r"|\b(?:project|saved|my|our) (?:files|documents|docs|pdfs|knowledge(?: base)?)\b|फ़?ाइल(?:ों)? में|दस्तावेज़|फाईल(?:मध्ये|ींमध्ये)", re.I)
_TALK = re.compile(r"^\W*(?:hi|hello|hey|thanks?|thank you|ok(?:ay)?|yes|no|great|nice|cool|bye|good (?:morning|night|evening))\b.{0,20}$", re.I | re.S)

# Everything a project owns in the database, in the order it is put back. (table, column with the project)
_OWNED = (("assistant_projects", "id"), ("assistant_project_chats", "project_id"), ("assistant_notes", "project_id"),
          ("project_files", "project_id"), ("project_research", "project_id"), ("studio_memories", "project_id"))


def create_tables(con):
    """Also called by the knowledge index, which may open first."""
    con.execute("CREATE TABLE IF NOT EXISTS project_files(project_id TEXT, path TEXT, document_id TEXT DEFAULT '', added REAL, PRIMARY KEY(project_id,path))")
    con.execute("CREATE TABLE IF NOT EXISTS project_research(project_id TEXT, run_id TEXT, added REAL, PRIMARY KEY(project_id,run_id))")
    con.execute("CREATE TABLE IF NOT EXISTS project_trash(id TEXT PRIMARY KEY, data TEXT, deleted REAL)")


class ProjectSpace:
    def __init__(self, con, lock=None):
        self.con, self.lock = con, lock or threading.RLock()
        self._texts = {}
        with self.lock, self.con:
            create_tables(self.con)

    # -------------------------------------------------------------- files
    def _has(self, table):
        return bool(self.con.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone())

    def _known(self, project):
        if not project or not self.con.execute("SELECT 1 FROM assistant_projects WHERE id=?", (project,)).fetchone():
            raise ValueError("Project not found.")

    def attach(self, project, path, index=None):
        """Link a file. index(path) -> document id, for files whose text can be searched; a file that cannot be read
        is linked all the same and the reason is returned."""
        target = Path(str(path or "")).expanduser()
        if not target.is_file():
            raise ValueError("File not found.")
        target = target.resolve()
        with self.lock:
            self._known(project)
        document, reason = "", ""
        if target.suffix.lower() in READABLE and index is not None:
            with self.lock:
                fresh = not self.con.execute("SELECT 1 FROM workspace_documents WHERE path=?", (str(target),)).fetchone()
            try:
                document = index(str(target))
            except Exception as exc:
                reason = str(exc)[:200]
            if document and fresh and self._has("studio_knowledge"):
                # New in the index: it belongs to this project, so no other chat reads it.
                with self.lock, self.con:
                    self.con.execute('INSERT INTO studio_knowledge(document_id,project_id,kind,title,metadata) VALUES(?,?,?,?,?) ON CONFLICT(document_id) DO NOTHING',
                                     (document, project, "document", target.name, "{}"))
        with self.lock, self.con:
            self._known(project)
            self.con.execute("INSERT INTO project_files VALUES(?,?,?,?) ON CONFLICT(project_id,path) DO UPDATE SET document_id=excluded.document_id",
                             (project, str(target), document, time.time()))
        return {"attached": True, "path": str(target), "searchable": bool(document), "reason": reason}

    def detach(self, project, path):
        with self.lock, self.con:
            row = self.con.execute("SELECT document_id FROM project_files WHERE project_id=? AND path=?", (project, str(path))).fetchone()
            self.con.execute("DELETE FROM project_files WHERE project_id=? AND path=?", (project, str(path)))
            if row and row[0]:
                self._release(row[0], project)
        return {"detached": bool(row), "originalFilePreserved": True}

    def _release(self, document, project):
        """The project no longer has this document: another project that links it becomes its home, else nobody reads it."""
        if not self._has("studio_knowledge"):
            return
        other = self.con.execute("SELECT project_id FROM project_files WHERE document_id=? AND project_id<>? ORDER BY added", (document, project)).fetchone()
        self.con.execute("UPDATE studio_knowledge SET project_id=? WHERE document_id=? AND project_id=?", (other[0] if other else "removed:" + project, document, project))

    def files(self, project):
        with self.lock:
            rows = self.con.execute("SELECT path,document_id,added FROM project_files WHERE project_id=? ORDER BY added, rowid", (project,)).fetchall()
        return [{"path": path, "name": Path(path).name, "searchable": bool(document), "missing": not Path(path).is_file(), "added": added} for path, document, added in rows]

    def document_ids(self, project):
        """The indexed documents a chat may read: those of its project, or those of no project."""
        with self.lock:
            if not self._has("workspace_documents"):
                return []
            joined = " FROM workspace_documents d LEFT JOIN studio_knowledge k ON k.document_id=d.id WHERE " if self._has("studio_knowledge") else ""
            if not joined:
                return [row[0] for row in self.con.execute("SELECT id FROM workspace_documents")] if not project else \
                       [row[0] for row in self.con.execute("SELECT document_id FROM project_files WHERE project_id=? AND document_id<>''", (project,))]
            rows = self.con.execute("SELECT d.id" + joined + VISIBLE + " AND (k.expires IS NULL OR k.expires>?)", (project or "", project or "", time.time())).fetchall()
        return [row[0] for row in rows]

    # ----------------------------------------------------- text of the files for a question
    def _text(self, document):
        """(name, text, metadata) of an indexed document, put together from its passages; kept for the next question."""
        with self.lock:
            row = self.con.execute("SELECT path,hash,metadata FROM workspace_documents WHERE id=?", (document,)).fetchone()
            if not row:
                return None
            if (document, row[1]) in self._texts:
                return self._texts[(document, row[1])]
            parts = self.con.execute('SELECT page,section,start,"end",text FROM document_chunks WHERE document_id=? ORDER BY start', (document,)).fetchall()
        body, pages, headings, end = [], {}, [], 0
        for page, section, start, stop, text in parts:
            if stop <= end:
                continue
            if start > end:
                body.append("\n" * min(2, start - end) + " " * max(0, start - end - 2))
                end = start
            body.append(text[end - start:])
            end = stop
            if page:
                first, _ = pages.get(page, (start, stop))
                pages[page] = (first, stop)
            if section and (not headings or headings[-1]["heading"] != section):
                headings.append({"page": page or 0, "heading": section})
        meta = {"filename": Path(row[0]).name}
        if pages:
            meta.update(pages=json.loads(row[2] or "{}").get("pages") or max(pages), page_map=[{"page": page, "start": a, "end": b} for page, (a, b) in sorted(pages.items())], headings=headings)
        found = (Path(row[0]).name, "".join(body), meta)
        self._texts[(document, row[1])] = found
        while len(self._texts) > 12:
            self._texts.pop(next(iter(self._texts)))
        return found

    def evidence(self, project, question, room=6000):
        """What the project's files say about this question: {'text','files'}, or {} when the question is not about them.

        Without a project only a question that points at saved files is answered from them. No model call; the passages
        are chosen by rag_engine.document_evidence, the same way as for an attached file."""
        from evidence_engine import stem, subject_words
        question = str(question or "")
        if len(question) < 8 or _TALK.match(question):
            return {}
        documents = self.document_ids(project)
        if not documents:
            return {}
        pointed = bool(_POINTS.search(question))
        words = {word for word in subject_words(question) if len(word) > 2}
        named = [doc for doc in documents if self._named(doc, question)]
        if not project and not pointed and not named:
            return {}
        ranked = self._ranked(documents, words, stem)
        need = 1 if pointed or named else max(2, -(-len(words) * 3 // 5))
        chosen = named or [doc for doc, hits in ranked if hits >= need]
        if not chosen and pointed and project:
            chosen = documents[:3]  # "summarise the project files": nothing to search for
        texts = [text for text in (self._text(doc) for doc in chosen[:3]) if text and text[1].strip()]
        if not texts:
            return {}
        from rag_engine import document_evidence
        seen = {}
        text = document_evidence(texts, question, room, seen)
        return {"text": text, "files": [name for name, _, _ in texts], "coverage": seen.get("document_coverage") or []} if text else {}

    def _named(self, document, question):
        with self.lock:
            row = self.con.execute("SELECT path FROM workspace_documents WHERE id=?", (document,)).fetchone()
        stem = re.sub(r"[_\-.]+", " ", Path(row[0]).stem).casefold().strip() if row else ""
        return len(stem) > 4 and stem in re.sub(r"[_\-.]+", " ", question).casefold()

    def _ranked(self, documents, words, stem):
        """Documents with the number of the question's words their best passage has. The full-text index narrows it down."""
        if not words or not self._has("studio_chunks_fts"):
            return []
        allowed, best = set(documents), {}
        query = " OR ".join('"' + word.replace('"', '""') + '"' + ("*" if word.isascii() and len(word) > 3 else "") for word in sorted(words)[:24])
        with self.lock:
            try:
                rows = self.con.execute("SELECT document_id,text FROM studio_chunks_fts WHERE studio_chunks_fts MATCH ? ORDER BY bm25(studio_chunks_fts) LIMIT 60", (query,)).fetchall()
            except Exception:
                return []
        wanted = {stem(word) for word in words}
        for document, text in rows:
            if document in allowed:
                hits = len(wanted & {stem(word) for word in re.findall(r"[^\W_]+", text.casefold())})
                best[document] = max(best.get(document, 0), hits)
        return sorted(best.items(), key=lambda pair: -pair[1])

    # -------------------------------------------------------------- what a chat is told
    def brief(self, project, chat="", summaries=True):
        """The project in a few lines: instructions, decisions, open work, files, what its other chats were about."""
        with self.lock:
            row = self.con.execute("SELECT name,instructions FROM assistant_projects WHERE id=?", (project,)).fetchone()
            if not row:
                return ""
            notes = self.con.execute("SELECT title,body,state FROM assistant_notes WHERE project_id=? ORDER BY created DESC LIMIT 12", (project,)).fetchall()
            files = self.con.execute("SELECT path FROM project_files WHERE project_id=? ORDER BY added DESC LIMIT 8", (project,)).fetchall()
            others = self.con.execute("SELECT c.id,c.title FROM chats c JOIN assistant_project_chats p ON p.chat_id=c.id WHERE p.project_id=? AND c.id<>? "
                                      "AND c.id NOT IN (SELECT chat_id FROM chat_trash) AND c.id NOT IN (SELECT chat_id FROM history_exclusions) ORDER BY c.updated DESC LIMIT 4", (project, chat)).fetchall() if summaries else []
            talks = []
            for ident, title in others:
                said = self.con.execute("SELECT summary FROM history_episodes WHERE chat_id=? AND hidden=0 ORDER BY last_id DESC LIMIT 1", (ident,)).fetchone()
                talks.append((str(title or "").strip(), " ".join(str(said[0] if said else "").split())))
        line = lambda title, body: " ".join((title if not body or body.startswith(title[:60]) and len(title) >= len(body) else body if body.startswith(title[:60]) else title + ": " + body).split())[:220]
        is_open = {"REQUESTED", "PARTIAL", "UNRESOLVED"}
        parts = [f"Project: {row[0]}", f"Instructions: {row[1].strip()}" if str(row[1] or "").strip() else ""]
        for label, rows in (("Open work", [line(t, b) for t, b, state in notes if state in is_open]), ("Notes and decisions", [line(t, b) for t, b, state in notes if state not in is_open])):
            if rows:
                parts.append(label + ":\n" + "\n".join("- " + value for value in rows[:6]))
        if files:
            parts.append("Files: " + ", ".join(Path(path).name for path, in files))
        talks = [f"- {title}: {said[:200]}" if said else f"- {title}" for title, said in talks if title and title.casefold() not in ("new chat", "untitled chat")]
        if talks:
            parts.append("Other chats in this project:\n" + "\n".join(talks))
        return "\n".join(part for part in parts if part)

    def details(self, project):
        """What the project page shows beyond chats and notes."""
        with self.lock:
            research = self.con.execute("SELECT r.id,r.query,r.created,r.packet FROM studio_research r WHERE r.id IN (SELECT run_id FROM project_research WHERE project_id=?) OR r.project_id=? ORDER BY r.created DESC LIMIT 40",
                                        (project, project)).fetchall() if self._has("studio_research") else []
        rows = []
        for ident, query, created, packet in research:
            try:
                sources = [{"title": s.get("title") or s.get("url"), "url": s.get("url", "")} for s in json.loads(packet).get("sources", []) if s.get("url")][:8]
            except ValueError:
                sources = []
            rows.append({"id": ident, "query": query, "created": created, "sources": sources})
        return {"files": self.files(project), "research": rows, "brief": self.brief(project)}

    def keep_research(self, project, run, documents=()):
        with self.lock, self.con:
            self._known(project)
            self.con.execute("INSERT OR REPLACE INTO project_research VALUES(?,?,?)", (project, run, time.time()))
            for document in documents:
                row = self.con.execute("SELECT path FROM workspace_documents WHERE id=?", (document,)).fetchone()
                if row:
                    self.con.execute("INSERT OR IGNORE INTO project_files VALUES(?,?,?,?)", (project, row[0], document, time.time()))
        return {"saved": True, "sources": len(documents)}

    # -------------------------------------------------------------- delete with a way back
    def delete(self, project):
        """Chats and files stay. What the project itself holds can be put back for 30 days."""
        with self.lock, self.con:
            self._known(project)
            data = {}
            for table, column in _OWNED:
                if not self._has(table):
                    continue
                cursor = self.con.execute(f"SELECT * FROM {table} WHERE {column}=?", (project,))
                data[table] = {"columns": [item[0] for item in cursor.description], "rows": [list(row) for row in cursor.fetchall()]}
                self.con.execute(f"DELETE FROM {table} WHERE {column}=?", (project,))
            self.con.execute("INSERT OR REPLACE INTO project_trash VALUES(?,?,?)", (project, json.dumps(data, ensure_ascii=False), time.time()))
        return {"deleted": True, "id": project, "chatsKept": len(data["assistant_project_chats"]["rows"]), "restoreDays": TRASH_DAYS}

    def restore(self, project):
        with self.lock, self.con:
            row = self.con.execute("SELECT data FROM project_trash WHERE id=?", (project,)).fetchone()
            if not row:
                raise ValueError("This project can no longer be restored.")
            for table, kept in json.loads(row[0]).items():
                if table not in {name for name, _ in _OWNED} or not self._has(table):
                    continue
                present = {item[1] for item in self.con.execute(f"PRAGMA table_info({table})")}
                columns = [name for name in kept["columns"] if name in present]
                for values in kept["rows"]:
                    values = dict(zip(kept["columns"], values))
                    if table == "assistant_project_chats" and not self.con.execute("SELECT 1 FROM chats WHERE id=?", (values["chat_id"],)).fetchone():
                        continue
                    # A chat that joined another project meanwhile stays there.
                    self.con.execute(f"INSERT OR IGNORE INTO {table}({','.join(columns)}) VALUES({','.join('?' * len(columns))})", [values[name] for name in columns])
            self.con.execute("DELETE FROM project_trash WHERE id=?", (project,))
        return {"restored": True, "id": project}

    def trash(self):
        with self.lock:
            rows = self.con.execute("SELECT id,data,deleted FROM project_trash ORDER BY deleted DESC").fetchall()
        found = []
        for ident, data, deleted in rows:
            kept = json.loads(data).get("assistant_projects", {"columns": [], "rows": [[]]})
            found.append({"id": ident, "name": dict(zip(kept["columns"], kept["rows"][0] if kept["rows"] else [])).get("name", ""), "deleted": deleted})
        return found

    def purge(self, now=None):
        """After 30 days a deleted project is gone for good, with the search index of files only it had."""
        now = now or time.time()
        with self.lock, self.con:
            old = [row[0] for row in self.con.execute("SELECT id FROM project_trash WHERE deleted<?", (now - TRASH_DAYS * 86400,))]
            for project in old:
                if self._has("studio_knowledge"):
                    for document, in self.con.execute("SELECT document_id FROM studio_knowledge WHERE project_id IN (?,?) AND document_id NOT IN (SELECT document_id FROM project_files)", (project, "removed:" + project)).fetchall():
                        for table, column in (("collection_documents", "document_id"), ("document_chunks", "document_id"), ("workspace_documents", "id"), ("studio_knowledge", "document_id")):
                            if self._has(table):
                                self.con.execute(f"DELETE FROM {table} WHERE {column}=?", (document,))
                self.con.execute("DELETE FROM project_trash WHERE id=?", (project,))
        return len(old)
