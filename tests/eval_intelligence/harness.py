"""Runs one eval case through the app's own routing code and inspects what it made.

Nothing here re-implements a routing rule. The case goes through, in the app's order:
  1. the page's checks before a chat turn: assistant actions (assistant_actions.detect, pc_control.quick_command) and the
     Agent router (router.agent_route; a workspace is assumed, so a wrong 'agent' is caught);
  2. App.send and App.route themselves, on a stub that records where the turn ends instead of starting a worker;
  3. for a file: CreateDocumentWorker.run with a scripted model, then the same permission check document_done applies;
  4. for an attached document: DocumentWorker.run with a scripted model (where it would load the model, the worker's own
     is_edit decision is read from its frame);
and then reopens every file made (docx, pdf, pptx, xlsx) to check what is in it.
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pymupdf

FIX = None  # fixtures folder, made once per run


class Reached(Exception):
    """The worker got as far as loading the chat model."""


# ---------------------------------------------------------------- fixtures
def make_fixtures(folder: Path) -> dict:
    from docx import Document
    from pptx import Presentation
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    f = {}
    doc = pymupdf.open(); page = doc.new_page()
    page.insert_text((60, 80), "Quartely Sales Reprot", fontsize=18)
    page.insert_text((60, 120), "Revenue grew 12% in Q3 across the North and South regions.", fontsize=11)
    page.insert_text((60, 140), "Contact: Ravi Kumar, ravi@example.com, Phone 98450 12345.", fontsize=11)
    f["report.pdf"] = folder / "report.pdf"; doc.save(f["report.pdf"]); doc.close()
    form = pymupdf.open(); page = form.new_page(width=595, height=842)
    page.insert_text((50, 60), "KYC Application Form", fontsize=16)
    def add(kind, name, label, y, **extra):
        page.insert_text((50, y + 14), label, fontsize=11)
        w = pymupdf.Widget(); w.field_type = kind; w.field_name = name
        w.rect = pymupdf.Rect(220, y, 220 + extra.pop("width", 250), y + 20)
        for k, v in extra.items():
            setattr(w, k, v)
        page.add_widget(w)
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "FullName", "Full name:", 100)
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "PAN", "PAN number:", 140)
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "City", "City:", 180)
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "DOB", "Date of birth (DD/MM/YYYY):", 220)
    add(pymupdf.PDF_WIDGET_TYPE_TEXT, "Mobile", "Mobile number:", 260)
    add(pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "Declaration", "I declare the above is true", 300, width=20)
    f["kyc_form.pdf"] = folder / "kyc_form.pdf"; form.save(f["kyc_form.pdf"]); form.close()
    d = Document(); d.add_heading("Project Proposel", 1); d.add_paragraph("We propose a new billing system for the clinic.")
    d.add_paragraph("Budget: Rs 4,50,000. Timeline: 3 months."); f["proposal.docx"] = folder / "proposal.docx"; d.save(f["proposal.docx"])
    (folder / "sales.csv").write_text("Month,Region,Sales\nJan,North,120000\nFeb,North,135000\nMar,North,150000\n"
                                      "Jan,South,90000\nFeb,South,99000\nMar,South,118000\n", encoding="utf-8")
    f["sales.csv"] = folder / "sales.csv"
    import xlsxwriter
    f["budget.xlsx"] = folder / "budget.xlsx"; book = xlsxwriter.Workbook(str(f["budget.xlsx"])); ws = book.add_worksheet("Budget")
    for r, row in enumerate((["Item", "Amount"], ["Rent", 25000], ["Food", 12000], ["Travel", 4000])):
        ws.write_row(r, 0, row)
    book.close()
    p = Presentation(); s = p.slides.add_slide(p.slide_layouts[1]); s.shapes.title.text = "Roadmap 2026"
    s.placeholders[1].text = "Launch app\nHire two engineers"; f["roadmap.pptx"] = folder / "roadmap.pptx"; p.save(f["roadmap.pptx"])
    Image.new("RGB", (640, 480), (40, 120, 200)).save(folder / "photo.jpg"); f["photo.jpg"] = folder / "photo.jpg"
    Image.new("RGB", (512, 512), (200, 160, 60)).save(folder / "generated_dog.png"); f["generated_dog.png"] = folder / "generated_dog.png"
    (folder / "meeting.mp3").write_bytes(b"ID3" + b"\0" * 64); f["meeting.mp3"] = folder / "meeting.mp3"
    return {k: str(v) for k, v in f.items()}


# ---------------------------------------------------------------- scripted model
class ScriptedEngine:
    def __init__(self, replies):
        self.replies, self.calls = list(replies or []), []
        self.runtime = SimpleNamespace(ready=False)
        self.cfg = {}

    @staticmethod
    def _worker_frame():
        frame = sys._getframe(2)
        while frame is not None and "is_edit" not in frame.f_code.co_varnames:
            frame = frame.f_back
        return frame

    def ensure_chat(self, *args, **kw):
        frame = self._worker_frame()
        if frame is None:  # a file being written: the scripted model answers
            return "Scripted"
        raise Reached(json.dumps({"reached": True, "is_edit": bool(frame.f_locals.get("is_edit"))}))

    def chat_completion(self, messages, **kw):
        self.calls.append(messages)
        if not self.replies:
            frame = self._worker_frame()
            raise Reached(json.dumps({"reached": True, "is_edit": bool(frame and frame.f_locals.get("is_edit"))}))
        return self.replies.pop(0)

    def __getattr__(self, name):  # any other way of reaching the model (streaming, vision) ends the run the same way
        if name.startswith("__"):
            raise AttributeError(name)
        def reached(*a, **k):
            frame = self._worker_frame()
            raise Reached(json.dumps({"reached": True, "is_edit": bool(frame and frame.f_locals.get("is_edit")), "via": name}))
        return reached


DEFAULT_REPLY = {
    ".docx": "# {t}\n\nA short introduction.\n\n## Details\n\n- First point\n- Second point\n\n## Closing\n\nThank you.\n",
    ".pdf": "# {t}\n\nA short introduction.\n\n## Details\n\n- First point\n- Second point\n",
    ".md": "# {t}\n\nText.\n",
    ".txt": "{t}\n\nText.\n",
    ".xlsx": "# {t}\n\n## Data\n| Item | Amount |\n|---|---|\n| A | 100 |\n| B | 200 |\n",
    ".csv": "| Item | Amount |\n|---|---|\n| A | 100 |\n| B | 200 |\n",
    ".pptx": "# {t}\n\n## Overview\n- Point one\n- Point two\n\n## Next steps\n- Step one\n- Step two\n",
}


# ---------------------------------------------------------------- stub app
class _Rec:
    def __init__(self):
        self.outcome = None

    def set(self, label, **info):
        if self.outcome is None:
            self.outcome = dict(label=label, **info)


class Store:
    def __init__(self, rows):
        self.rows = [tuple(r) + ({},) * (4 - len(r)) for r in rows]
        self.lock = threading.RLock()
        self.replacement_response = None
        self.retry_task_results = {}

    def messages(self, chat):
        return list(self.rows)

    def add(self, chat, role, content, attachment="", metrics=None, **kw):
        self.rows.append((role, content, attachment, metrics or {}))

    def title(self, *a):
        pass

    def temporary_ids(self):
        return set()

    def get_chat_model(self, *a):
        return ""


def _stub_class():
    import app
    rec_attr = "_rec"

    class Stub:
        send = app.App.send
        route = app.App.route
        previous_answer_for = app.App.previous_answer_for

        def __init__(self, rows):
            self._rec = _Rec(); self.store = Store(rows); self.current = "chat1"
            self.frontend_bridge = None; self.busy = False; self.studio_overrides = None; self.composer = None
            self.attachment = ""; self.attach = SimpleNamespace(setToolTip=lambda *a: None)
            self.memory = SimpleNamespace(explicit_save=lambda *a: None); self.title = None
            self.voice_mode_active = False; self.engines = SimpleNamespace(runtime=SimpleNamespace(ready=False), cfg={})
            self.unsure = False

        # plumbing
        def new_chat(self): pass
        def bubble(self, *a, **k): return None
        def refresh_history(self): pass
        def push_messages(self): pass
        def set_busy(self, *a): pass
        def emit_frontend(self, *a): pass
        def store_notice(self, *a): pass

        # where a turn ends
        def answer(self, text, document_unavailable=False, memory_packet=None):
            self._rec.set("chat", document_unavailable=document_unavailable)
        def recording(self, text, att): self._rec.set("audio")
        def document(self, text, path, replacement="", event_id=""): self._rec.set("document", path=path, replacement=replacement)
        def create_document(self, text, ext, extra=(), source=""): self._rec.set("create", ext=ext, extra=list(extra or ()), source=source)
        def quick_reply(self, text, message, why=""): self._rec.set("chat", detail="asked or refused: " + why)
        def image(self, action, text, att, **kw):
            self._rec.set({"generate_image": "image", "edit_image": "image:edit", "enhance_image": "image:upscale",
                           "resize_image": "image:resize"}.get(action, "image:" + action))
        def analyze(self, text, att): self._rec.set("image:edit" if getattr(self, "_forced_image_action", None) else "image:describe")
        def _flux_photo_edit(self, *a): self._rec.set("image:edit")
        def prepare_fast_recolor(self, *a): self._rec.set("image:edit")
        def prepare_crop(self, *a): self._rec.set("image:crop")
        def _classify_image_turn(self, *a):
            self.unsure = True
            return False

    return Stub


_STUB = None


def stub(rows):
    global _STUB
    if _STUB is None:
        _STUB = _stub_class()
    return _STUB(rows)


# ---------------------------------------------------------------- one case
def _resolve(value, fixtures):
    if isinstance(value, str) and value in fixtures:
        return fixtures[value]
    return value


def front_checks(text, has_files):
    """The page's own checks before a chat turn (main.jsx: assistantPlan, then routeMessage)."""
    import assistant_actions as aa
    import pc_control
    from router import agent_route
    if not has_files:
        try:
            intent = aa.detect(text)
        except Exception:
            intent = None
        if intent:
            return "pc", intent.get("kind")
        try:
            if pc_control.quick_command(text):
                return "pc", "quick"
        except Exception:
            pass
    route = agent_route(text, has_files)
    if route == "agent":
        return "agent", "rules"
    return None, route


def run_case(case, out_dir: Path, fixtures: dict) -> dict:
    import app
    text = case["prompt"]
    files = [_resolve(a, fixtures) for a in (case.get("att") or [])]
    rows = []
    for row in case.get("history") or []:
        role, content, *rest = row
        att = _resolve(rest[0], fixtures) if rest else ""
        rows.append((role, content, att))
    result = {"id": case["id"], "cat": case["cat"], "prompt": text}
    front, how = front_checks(text, bool(files))
    if front:
        result.update(label=front, detail=how)
        return result
    s = stub(rows)
    s.store.add("chat1", "user", text, files[0] if files else "")  # send() adds it; route reads rows[-11:-1] after it
    s.store.rows.pop()
    with patch.object(app, "DATA_DIR", out_dir):
        try:
            app.App.send(s, text_override=text, attachments_override=json.dumps(files))
        except Exception as exc:
            result.update(label="error", detail=f"route: {type(exc).__name__}: {exc}"[:300])
            return result
        rec = s._rec.outcome or {"label": "none"}
        result["unsure"] = s.unsure
        if rec["label"] == "create":
            return _create(case, s, rec["ext"], out_dir, result, rec.get("extra") or [], rec.get("source") or "")
        if rec["label"] == "document":
            return _document(case, s, rec["path"], rec.get("replacement", ""), out_dir, result)
        result["label"] = rec["label"]
        return result


def _create(case, s, ext, out_dir, result, extra=(), source=""):
    import app
    from document_tools import assistant_document_attachment_allowed, title_from_request
    text = case["prompt"]
    replies = case.get("model")
    if replies is None:
        replies = [DEFAULT_REPLY.get(e, DEFAULT_REPLY[".docx"]).format(t=title_from_request(text) or "Document") for e in [ext, *extra]]
    elif isinstance(replies, str):
        replies = [replies]
    engine, out = ScriptedEngine(replies), []
    worker = app.CreateDocumentWorker("", text, ext, engine)
    worker.previous_answer = "" if source else s.previous_answer_for(text)
    worker.extra_extensions = list(extra)
    worker.source_path = source
    worker.done.connect(out.append)
    worker.failed.connect(lambda e: out.append("FAILED " + e))
    try:
        worker.run()
    except Reached:
        out.append("FAILED reached model with no scripted reply")
    result["model_calls"] = len(engine.calls)
    if not out or str(out[0]).startswith("FAILED"):
        result.update(label="error", detail=(out[0] if out else "no result")[:300], ext=ext)
        return result
    obj = json.loads(out[0])
    source = (s.store.rows[-1][2] if s.store.rows and s.store.rows[-1][0] == "user" else "") or ""
    allowed = assistant_document_attachment_allowed(text, source)
    if obj.get("kind") == "created" and allowed:
        paths = obj.get("paths") or [obj["path"]]
        if len(paths) > 1:
            result.update(label="files:" + "+".join(Path(p).suffix.lower() for p in paths), path=paths[0], paths=paths)
        else:
            result.update(label="file:" + Path(obj["path"]).suffix.lower(), path=obj["path"])
    elif obj.get("kind") == "created":
        result.update(label="chat", detail="file made but blocked by the permission check")
    else:
        result.update(label="chat", detail="worker answered: " + str(obj.get("content", ""))[:200])
    return result


def _document(case, s, path, replacement, out_dir, result):
    import app
    engine, out = ScriptedEngine(case.get("model") or []), []
    worker = app.DocumentWorker("", case["prompt"], path, replacement, engine)
    worker.extra_paths = [f for f in getattr(s, "request_files", []) if f and f != path]
    worker.retry_task_results = {}
    worker.done.connect(out.append)
    worker.failed.connect(lambda e: out.append("FAILED " + e))
    try:
        worker.run()
    except Reached as r:
        info = json.loads(str(r))
        result.update(label="doc:edit" if info.get("is_edit") else "doc:answer", detail="model")
        return result
    if not out:
        result.update(label="error", detail="no result")
        return result
    first = str(out[0])
    reached = re.match(r'FAILED (\{"reached".*\})', first)
    if reached:
        info = json.loads(reached.group(1))
        result.update(label="doc:edit" if info.get("is_edit") else "doc:answer", detail="model")
        return result
    if first.startswith("FAILED"):
        result.update(label="doc:failed", detail=first[:300])
        return result
    obj = json.loads(first)
    if obj.get("kind") == "edited":
        result.update(label="doc:edit", path=obj.get("path"), detail=str(obj.get("content", ""))[:300])
    else:
        content = str(obj.get("content", ""))
        # Asked back (no file, no model): the reply asks for the values instead of inventing them.
        asks = re.search(r"\?|write the values|tell me|which values|what should", content, re.I)
        result.update(label="doc:ask" if asks else "doc:answer", detail=content[:300])
    return result


# ---------------------------------------------------------------- artifact inspection
def read_xlsx(path) -> list[dict]:
    """[{'name', 'rows': [[(value, formula) ...] ...], 'charts': n}] read straight from the package (the app has no openpyxl)."""
    import zipfile
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    rel = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        book = ET.fromstring(z.read("xl/workbook.xml"))
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(rel + "Relationship")}
        sheets = []
        for sh in book.find("m:sheets", ns):
            target = rels[sh.get("{%s}id" % ns["r"])].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            root = ET.fromstring(z.read(target))
            rows = []
            for row in root.iter("{%s}row" % ns["m"]):
                cells = []
                for c in row.findall("m:c", ns):
                    col = re.match(r"[A-Z]+", c.get("r")).group(0)
                    index = 0
                    for ch in col:
                        index = index * 26 + ord(ch) - 64
                    while len(cells) < index - 1:
                        cells.append((None, None))
                    f = c.find("m:f", ns); v = c.find("m:v", ns); t = c.get("t")
                    if t == "s" and v is not None:
                        value = shared[int(v.text)]
                    elif t == "inlineStr":
                        value = "".join(x.text or "" for x in c.iter("{%s}t" % ns["m"]))
                    elif v is not None and v.text is not None:
                        try:
                            value = float(v.text)
                        except ValueError:
                            value = v.text
                    else:
                        value = None
                    cells.append((value, ("=" + f.text) if f is not None and f.text else None))
                rows.append(cells)
            charts = 0
            srels = target.replace("worksheets/", "worksheets/_rels/") + ".rels"
            if srels in names:
                for r in ET.fromstring(z.read(srels)).iter(rel + "Relationship"):
                    if r.get("Type", "").endswith("/drawing"):
                        drawing = "xl/" + r.get("Target").replace("../", "")
                        drels = drawing.replace("drawings/", "drawings/_rels/") + ".rels"
                        if drels in names:
                            charts += sum(1 for x in ET.fromstring(z.read(drels)).iter(rel + "Relationship") if x.get("Type", "").endswith("/chart"))
            sheets.append({"name": sh.get("name"), "rows": rows, "charts": charts})
        return sheets


# A heading mark at the start of a line (after a bullet glyph too) is a leak; "a hash symbol # and" in prose is not.
MD_LEAK = re.compile(r"\*\*|__\w|^\s*(?:[\u2022\u25aa\u2013-]\s*)?#{1,6}\s|```|`[^`\n]+`|^\s*\|?\s*:?-{3,}\s*\||^\s*-{3,}\s*$|\]\(https?:|<br\s*/?>|^\s*>\s|^\s*[-*]\s+\[[ xX]\]|(?<![\w*])\*(?!\s)[^*\n]+(?<!\s)\*(?![\w*])")


def artifact_text(path: str) -> list[str]:
    p = Path(path); ext = p.suffix.lower()
    if ext == ".docx":
        from docx import Document
        d = Document(p)
        lines = [x.text for x in d.paragraphs]
        for t in d.tables:
            for r in t.rows:
                lines += [c.text for c in r.cells]
        return lines
    if ext == ".pdf":
        with pymupdf.open(p) as d:  # the HTML-box text comes back with no-break spaces
            return [line.replace("\xa0", " ") for page in d for line in page.get_text().splitlines()]
    if ext == ".pptx":
        from pptx import Presentation
        lines = []
        for slide in Presentation(p).slides:
            for sh in slide.shapes:
                if sh.has_text_frame:
                    lines += [para.text for para in sh.text_frame.paragraphs]
                if getattr(sh, "has_table", False) and sh.has_table:
                    lines += [c.text for r in sh.table.rows for c in r.cells]
        return lines
    if ext == ".xlsx":
        return [str(v) for sh in read_xlsx(p) for row in sh["rows"] for v, f in row if v is not None]
    return p.read_text(encoding="utf-8", errors="replace").splitlines()


MONO = ("consolas", "courier", "cascadia", "lucida console", "menlo")


def artifact_code_lines(path: str) -> set[str]:
    """Lines the file itself sets in a monospace font: code panels, where '# comment' is code, not a heading."""
    p = Path(path); ext = p.suffix.lower(); out = set()
    is_mono = lambda name: bool(name) and name.lower().startswith(MONO)
    if ext == ".pptx":
        from pptx import Presentation
        for slide in Presentation(p).slides:
            for sh in slide.shapes:
                if sh.has_text_frame:
                    for para in sh.text_frame.paragraphs:
                        if is_mono(para.font.name) or (para.runs and all(is_mono(r.font.name) for r in para.runs)):
                            out.add(para.text.strip())
    elif ext == ".docx":
        from docx import Document
        for para in Document(p).paragraphs:
            if para.runs and all(is_mono(r.font.name) for r in para.runs):
                out.add(para.text.strip())
    return out


def check_artifact(path: str, check: str, case: dict) -> str | None:
    """None when the check passes, else what is wrong."""
    p = Path(path); ext = p.suffix.lower()
    name, _, arg = check.partition(":")
    if name == "no_md":
        source = "\n".join(case.get("model") if isinstance(case.get("model"), list) else [case.get("model") or ""])
        code = {l.strip() for block in re.findall(r"```[^\n]*\n(.*?)```", source, re.S) for l in block.splitlines()}
        code |= artifact_code_lines(path)
        bad = [line for line in artifact_text(path) if MD_LEAK.search(line) and line.strip() not in code]
        return f"Markdown left in the file: {bad[:3]}" if bad else None
    if name == "contains":
        text = "\n".join(artifact_text(path))
        missing = [w for w in arg.split("|") if w not in text]
        return f"missing {missing}" if missing else None
    if name == "name_has":
        return None if arg in p.name else f"file name {p.name!r} lacks {arg!r}"
    if name == "code_complete":
        # Every line of every code block the model wrote is somewhere in the deck (nothing cut off the slide).
        source = "\n".join(case["model"] if isinstance(case["model"], list) else [case["model"]])
        code = [l.strip() for block in re.findall(r"```[^\n]*\n(.*?)```", source, re.S) for l in block.splitlines() if l.strip()]
        text = {l.strip() for l in artifact_text(path)}
        missing = [l for l in code if l not in text]
        return f"{len(missing)} of {len(code)} code lines missing, e.g. {missing[:2]}" if missing else None
    if name == "chart":
        if ext == ".pptx":
            from pptx import Presentation
            n = sum(1 for s in Presentation(p).slides for sh in s.shapes if getattr(sh, "has_chart", False) and sh.has_chart)
        else:
            n = sum(sh["charts"] for sh in read_xlsx(p))
        return None if n else "no chart"
    if name == "formulas":
        # Every data cell under a header matching arg is a formula, not a number the model guessed.
        problems = []
        found = False
        for sh in read_xlsx(p):
            rows = sh["rows"]
            for hi, row in enumerate(rows[:6]):
                # A table's header row (two or more labels and nothing else), not a "Label | value" line of a summary.
                filled = [v for v, _ in row if v not in (None, "")]
                if len(filled) < 2 or not all(isinstance(v, str) for v in filled):
                    continue
                for ci, (v, _) in enumerate(row):
                    if isinstance(v, str) and re.search(arg, v.strip(), re.I):
                        found = True
                        typed, formulas = [], 0
                        for ri, below in enumerate(rows[hi + 1:], hi + 2):
                            value, formula = below[ci] if len(below) > ci else (None, None)
                            if (value is None or (isinstance(value, str) and value.strip() in ("", "-", "—"))) and not formula:
                                continue
                            if formula:
                                formulas += 1
                            else:
                                typed.append((ri, value))
                        # A running column may start from one typed value (an opening balance) when every later row is worked out.
                        if typed and not (len(typed) == 1 and typed[0][0] == hi + 2 and formulas):
                            problems += [f"{sh['name']} row {ri}: {value!r}" for ri, value in typed]
        if not found:
            return f"no column matching {arg!r}"
        return f"typed numbers, not formulas: {problems[:3]}" if problems else None
    if name == "total_formula":
        for sh in read_xlsx(p):
            for row in sh["rows"]:
                if row and isinstance(row[0][0], str) and re.match(r"\s*(grand\s+)?total\b", row[0][0], re.I):
                    cells = [(v, f) for v, f in row[1:] if v not in (None, "") or f]
                    if cells and all(f for v, f in cells):
                        return None
                    return f"total row typed: {[v for v, f in cells if not f][:3]}"
        return "no total row"
    if name == "glyphs":
        # Non-Latin text is drawn with a font that has it (no empty boxes), and kept whole in the file's text.
        if ext == ".pdf":
            with pymupdf.open(p) as d:
                for page in d:
                    for block in page.get_text("dict")["blocks"]:
                        for line in block.get("lines", []):
                            for span in line["spans"]:
                                if re.search(r"[^\x00-ɏ -⁯₠-⃏]", span["text"]):
                                    if re.match(r"(?i)(helv|helvetica|arial|times|cour)", span["font"]):
                                        return f"{span['text'][:20]!r} drawn in {span['font']}"
            return None
        text = "\n".join(artifact_text(path))
        return None if arg in text else f"{arg!r} not found whole"
    if name == "slides":
        from pptx import Presentation
        n = len(Presentation(p).slides)
        lo, _, hi = arg.partition("-")
        return None if int(lo) <= n <= int(hi or lo) else f"{n} slides"
    if name == "sheets_min":
        n = len(read_xlsx(p))
        return None if n >= int(arg) else f"{n} sheets"
    return f"unknown check {check}"


def judge(case, result) -> dict:
    expect = case["expect"]
    accepted = expect if isinstance(expect, (list, tuple)) else [expect]
    ok = result.get("label") in accepted
    problems = [] if ok else [f"routed to {result.get('label')} ({result.get('detail', '')}), expected {' or '.join(accepted)}"]
    if ok and result.get("path"):
        for check in case.get("checks", []):
            try:
                problem = check_artifact(result["path"], check, case)
            except Exception as exc:
                problem = f"{check}: {type(exc).__name__}: {exc}"
            if problem:
                problems.append(f"{check}: {problem}")
    elif ok and case.get("checks") and not result.get("path"):
        problems.append("no file to inspect")
    return {**result, "expect": accepted, "ok": not problems, "problems": problems}
