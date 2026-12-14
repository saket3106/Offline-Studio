"""Offline document extraction and conservative, copy-only edits."""
from __future__ import annotations

import re
import csv
import logging
import html
import io
import zipfile
import shutil
import time
import uuid
import copy
from functools import lru_cache
from enum import Enum
from pathlib import Path

logger = logging.getLogger("offline_gpt.documents")


SUPPORTED = {".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".html", ".htm", ".txt", ".md", ".rtf"}
# Read-only Knowledge sources; recognizing these does not authorize code execution.
TEXT_SOURCES={".py",".js",".jsx",".ts",".tsx",".json",".yaml",".yml",".toml",".ini",".cfg",".css",".sql",".rs",".go",".java",".cpp",".c",".h",".sh",".ps1"}


def is_document(path: str | Path) -> bool:
    return Path(path).suffix.lower() in SUPPORTED


def _docx_paragraphs(document):
    yield from document.paragraphs
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                yield from cell.paragraphs


def _docx_body_text(document) -> str:
    """Paragraphs and tables in reading order; one table row per line with tab-separated cells."""
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    lines = []
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            lines.append(Paragraph(child, document).text)
        elif tag == "tbl":
            for row in Table(child, document).rows:
                cells, seen = [], set()
                for cell in row.cells:
                    if id(cell._tc) in seen:  # merged cells repeat
                        continue
                    seen.add(id(cell._tc))
                    cells.append(" ".join(p.text for p in cell.paragraphs).strip())
                lines.append("\t".join(cells))
    return "\n".join(lines)


def _html_text(source: str) -> str:
    from html.parser import HTMLParser

    class TextReader(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.parts = []
            self.hidden = 0

        def handle_starttag(self, tag, attrs):
            if tag.casefold() in {"script", "style", "noscript"}:
                self.hidden += 1
            elif tag.casefold() in {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "section"}:
                self.parts.append("\n")
            elif tag.casefold() in {"td", "th"}:
                self.parts.append("\t")

        def handle_endtag(self, tag):
            if tag.casefold() in {"script", "style", "noscript"} and self.hidden:
                self.hidden -= 1
            elif tag.casefold() in {"p", "div", "li", "tr", "h1", "h2", "h3", "section"}:
                self.parts.append("\n")

        def handle_data(self, data):
            if not self.hidden:
                self.parts.append(data)

    parser = TextReader()
    parser.feed(source)
    return re.sub(r"[ \t]+\n", "\n", "".join(parser.parts)).strip()


OOXML_MAX_ENTRY_BYTES = 64 * 1024 * 1024
OOXML_MAX_TOTAL_BYTES = 256 * 1024 * 1024


class ZipReadBudget:
    """Bounded ZIP member reads: caps each entry and the running total of uncompressed bytes.

    Declared sizes are checked first and the real stream is read with a hard limit, so a crafted
    archive that lies about its size still cannot exhaust memory. With truncate=True an oversized
    entry yields only its first entry_limit bytes instead of raising."""

    def __init__(self, entry_limit: int | None = None, total_limit: int | None = None):
        self.entry_limit = int(OOXML_MAX_ENTRY_BYTES if entry_limit is None else entry_limit)
        self.total_limit = int(OOXML_MAX_TOTAL_BYTES if total_limit is None else total_limit)
        self.used = 0

    def read(self, package: zipfile.ZipFile, member, *, truncate: bool = False) -> bytes:
        info = member if isinstance(member, zipfile.ZipInfo) else package.getinfo(member)
        if not truncate and info.file_size > self.entry_limit:
            raise ValueError(f"The document part {info.filename[:80]} is too large to read safely.")
        with package.open(info) as handle:
            data = handle.read(self.entry_limit + 1)
        if len(data) > self.entry_limit:
            if not truncate:
                raise ValueError(f"The document part {info.filename[:80]} is too large to read safely.")
            data = data[:self.entry_limit]
        self.used += len(data)
        if self.used > self.total_limit:
            raise ValueError("This document expands to too much data to read safely.")
        return data


def _ooxml_text(path: Path) -> tuple[str, dict]:
    """Read visible text from PPTX/XLSX using the OOXML package format (stdlib only)."""
    from xml.etree import ElementTree as ET

    rows = []
    with zipfile.ZipFile(path, "r") as package:
        budget = ZipReadBudget()
        names = set(package.namelist())
        if path.suffix.lower() == ".pptx":
            slide_names = sorted(
                (name for name in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
                key=lambda value: int(re.search(r"slide(\d+)", value).group(1)),
            )
            for number, name in enumerate(slide_names, start=1):
                root = ET.fromstring(budget.read(package, name))
                paragraphs = []
                for paragraph in root.iter():
                    if paragraph.tag.rsplit("}", 1)[-1] != "p":
                        continue
                    value = "".join(node.text or "" for node in paragraph.iter() if node.tag.rsplit("}", 1)[-1] == "t")
                    if value.strip():
                        paragraphs.append(value)
                if paragraphs:
                    rows.append(f"[Slide {number}]\n" + "\n".join(paragraphs))
            return "\n\n".join(rows), {"slides": len(slide_names), "images": 0}

        workbook_name = "xl/workbook.xml"
        rels_name = "xl/_rels/workbook.xml.rels"
        if workbook_name not in names or rels_name not in names:
            raise ValueError("This XLSX file is missing its workbook index and cannot be read safely.")
        workbook = ET.fromstring(budget.read(package, workbook_name))
        rels = ET.fromstring(budget.read(package, rels_name))
        rel_targets = {
            rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
            for rel in rels.iter()
            if rel.tag.rsplit("}", 1)[-1] == "Relationship"
        }
        shared = []
        if "xl/sharedStrings.xml" in names:
            strings_root = ET.fromstring(budget.read(package, "xl/sharedStrings.xml"))
            for item in strings_root.iter():
                if item.tag.rsplit("}", 1)[-1] == "si":
                    shared.append("".join(node.text or "" for node in item.iter() if node.tag.rsplit("}", 1)[-1] == "t"))
        sheets = []
        for sheet in workbook.iter():
            if sheet.tag.rsplit("}", 1)[-1] != "sheet":
                continue
            title = sheet.attrib.get("name", "Sheet")
            rel_id = next((value for key, value in sheet.attrib.items() if key.endswith("}id")), "")
            target = rel_targets.get(rel_id, "")
            if not target:
                continue
            sheet_path = target.lstrip("/") if target.startswith("/") else "xl/" + target
            # Relationship targets may contain ./ or ../ path segments.
            import posixpath
            sheet_path = posixpath.normpath(sheet_path)
            if sheet_path not in names:
                continue
            root = ET.fromstring(budget.read(package, sheet_path))
            sheet_rows = []
            for row in root.iter():
                if row.tag.rsplit("}", 1)[-1] != "row":
                    continue
                values = []
                for cell in row:
                    if cell.tag.rsplit("}", 1)[-1] != "c":
                        continue
                    cell_type = cell.attrib.get("t", "")
                    value = ""
                    if cell_type == "inlineStr":
                        value = "".join(node.text or "" for node in cell.iter() if node.tag.rsplit("}", 1)[-1] == "t")
                    else:
                        raw = next((node.text or "" for node in cell if node.tag.rsplit("}", 1)[-1] == "v"), "")
                        if cell_type == "s" and raw.isdigit() and int(raw) < len(shared):
                            value = shared[int(raw)]
                        else:
                            value = raw
                    values.append(value)
                if any(values):
                    sheet_rows.append("\t".join(values))
            if sheet_rows:
                sheets.append(f"[Sheet: {title}]\n" + "\n".join(sheet_rows))
        return "\n\n".join(sheets), {"sheets": len(sheets), "images": 0}


def _replace_ooxml_text(path: Path, find: str, replace: str) -> int:
    """Replace exact text inside existing OOXML text nodes, preserving package parts and styling."""
    total = 0
    output = io.BytesIO()
    budget = ZipReadBudget()
    with zipfile.ZipFile(path, "r") as source_zip, zipfile.ZipFile(output, "w") as target_zip:
        for info in source_zip.infolist():
            data = budget.read(source_zip, info)
            relevant = (
                path.suffix.lower() == ".pptx" and re.fullmatch(r"ppt/slides/slide\d+\.xml", info.filename)
            ) or (
                path.suffix.lower() == ".xlsx" and info.filename.startswith("xl/") and info.filename.endswith(".xml")
            )
            if relevant:
                text = data.decode("utf-8")
                # Target XML text nodes only; markup, formatting, relationships, and formulas stay byte-for-byte intact.
                pattern = re.compile(r"(<(?:[A-Za-z_][\w.-]*:)?t\b[^>]*>)(.*?)(</(?:[A-Za-z_][\w.-]*:)?t\s*>)", re.S)

                if path.suffix.lower() == ".pptx":
                    # PowerPoint commonly splits one visible phrase across
                    # several styled runs. Edit the paragraph's text nodes
                    # together while keeping all run and slide XML intact.
                    paragraph_pattern = re.compile(r"<a:p(?:\s[^>]*)?>.*?</a:p>", re.S)

                    def replace_paragraph(paragraph_match):
                        nonlocal total
                        xml = paragraph_match.group(0)
                        nodes = list(pattern.finditer(xml))
                        values = [html.unescape(node.group(2)) for node in nodes]
                        combined = "".join(values)
                        matches = list(re.finditer(re.escape(find), combined))
                        if not matches:
                            return xml
                        offsets = [0]
                        for value in values:
                            offsets.append(offsets[-1] + len(value))
                        for match in reversed(matches):
                            start, end = match.span()
                            first = next(i for i in range(len(values)) if offsets[i + 1] > start)
                            last = next(i for i in range(first, len(values)) if offsets[i + 1] >= end)
                            prefix = values[first][:start - offsets[first]]
                            suffix = values[last][end - offsets[last]:]
                            if first == last:
                                values[first] = prefix + replace + suffix
                            else:
                                values[first] = prefix + replace
                                for index in range(first + 1, last):
                                    values[index] = ""
                                values[last] = suffix
                            total += 1
                        for node, value in reversed(list(zip(nodes, values))):
                            xml = xml[:node.start(2)] + html.escape(value, quote=False) + xml[node.end(2):]
                        return xml

                    data = paragraph_pattern.sub(replace_paragraph, text).encode("utf-8")
                    target_zip.writestr(info, data)
                    continue

                def replace_node(match):
                    nonlocal total
                    visible = html.unescape(match.group(2))
                    count = visible.count(find)
                    if not count:
                        return match.group(0)
                    total += count
                    return match.group(1) + html.escape(visible.replace(find, replace), quote=False) + match.group(3)

                data = pattern.sub(replace_node, text).encode("utf-8")
            target_zip.writestr(info, data)
    if total:
        path.write_bytes(output.getvalue())
    return total


def _replace_csv_text(path: Path, find: str, replace: str) -> int:
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    source_text = raw.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(source_text[:8192])
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(source_text, newline=""), dialect))
    total = 0
    for row in rows:
        for index, value in enumerate(row):
            count = value.count(find)
            if count:
                row[index] = value.replace(find, replace)
                total += count
    if total:
        output = io.StringIO(newline="")
        writer = csv.writer(output, dialect, lineterminator="\r\n" if "\r\n" in source_text else "\n")
        writer.writerows(rows)
        path.write_bytes((b"\xef\xbb\xbf" if has_bom else b"") + output.getvalue().encode("utf-8"))
    return total


def _replace_html_text(path: Path, find: str, replace: str) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    total = 0
    pattern = re.compile(r"(?<=>)([^<>]+)(?=<)", re.S)

    def replace_node(match):
        nonlocal total
        visible = html.unescape(match.group(1))
        count = visible.count(find)
        if not count:
            return match.group(0)
        total += count
        return html.escape(visible.replace(find, replace), quote=False)

    updated = pattern.sub(replace_node, text)
    if total:
        path.write_text(updated, encoding="utf-8", newline="")
    return total


TABLE_SUFFIXES = {".csv", ".tsv", ".xlsx", ".xlsm"}
TABLE_MAX_ROWS = 200_000
TABLE_MAX_COLUMNS = 200
_NUMBER = re.compile(r"^\(?[-+]?[$€£₹¥]?\s*\d[\d,]*(?:\.\d+)?\s*%?\)?$|^[-+]?\d*\.\d+(?:[eE][-+]?\d+)?$|^[-+]?\d+[eE][-+]?\d+$")


def is_table(path: str | Path) -> bool:
    return Path(path).suffix.lower() in TABLE_SUFFIXES


def _table_number(text: str):
    """'1,234.50' / '$12' / '(40)' / '12%' -> a number; anything else -> None. A percentage keeps its written value."""
    value = text.strip()
    if not value or not _NUMBER.match(value):
        return None
    negative = value.startswith("(") and value.endswith(")")
    value = re.sub(r"[()$€£₹¥,%\s]", "", value)
    try:
        number = float(value)
    except ValueError:
        return None
    number = -number if negative else number
    return int(number) if number.is_integer() and abs(number) < 2 ** 53 and "." not in value and "e" not in value.lower() else number


def _xlsx_column(reference: str) -> int:
    letters = re.match(r"[A-Z]+", reference or "")
    index = 0
    for char in letters.group(0) if letters else "":
        index = index * 26 + ord(char) - 64
    return index - 1


def _xlsx_grid(path: Path) -> tuple[list[list[str]], str]:
    """The first worksheet as a grid of strings, every cell in the column its reference names (stdlib only)."""
    from xml.etree import ElementTree as ET
    import posixpath
    with zipfile.ZipFile(path, "r") as package:
        budget = ZipReadBudget()
        names = set(package.namelist())
        if "xl/workbook.xml" not in names or "xl/_rels/workbook.xml.rels" not in names:
            raise ValueError("This spreadsheet is missing its workbook index and cannot be read safely.")
        workbook = ET.fromstring(budget.read(package, "xl/workbook.xml"))
        rels = ET.fromstring(budget.read(package, "xl/_rels/workbook.xml.rels"))
        targets = {r.attrib.get("Id", ""): r.attrib.get("Target", "") for r in rels.iter() if r.tag.rsplit("}", 1)[-1] == "Relationship"}
        shared = []
        if "xl/sharedStrings.xml" in names:
            for item in ET.fromstring(budget.read(package, "xl/sharedStrings.xml")).iter():
                if item.tag.rsplit("}", 1)[-1] == "si":
                    shared.append("".join(n.text or "" for n in item.iter() if n.tag.rsplit("}", 1)[-1] == "t"))
        for sheet in workbook.iter():
            if sheet.tag.rsplit("}", 1)[-1] != "sheet":
                continue
            target = targets.get(next((v for k, v in sheet.attrib.items() if k.endswith("}id")), ""), "")
            sheet_path = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/" + target) if target else ""
            if sheet_path not in names:
                continue
            grid = []
            for row in ET.fromstring(budget.read(package, sheet_path)).iter():
                if row.tag.rsplit("}", 1)[-1] != "row":
                    continue
                values: list[str] = []
                for cell in row:
                    if cell.tag.rsplit("}", 1)[-1] != "c":
                        continue
                    kind = cell.attrib.get("t", "")
                    if kind == "inlineStr":
                        value = "".join(n.text or "" for n in cell.iter() if n.tag.rsplit("}", 1)[-1] == "t")
                    else:
                        raw = next((n.text or "" for n in cell if n.tag.rsplit("}", 1)[-1] == "v"), "")
                        value = shared[int(raw)] if kind == "s" and raw.isdigit() and int(raw) < len(shared) else raw
                    column = _xlsx_column(cell.attrib.get("r", "")) if cell.attrib.get("r") else len(values)
                    if column < 0 or column >= TABLE_MAX_COLUMNS:
                        continue
                    values.extend([""] * (column + 1 - len(values)))
                    values[column] = value
                grid.append(values)
                if len(grid) > TABLE_MAX_ROWS:
                    break
            return grid, sheet.attrib.get("name", "Sheet1")
    raise ValueError("This spreadsheet has no readable worksheet.")


def read_table(path: str | Path) -> dict:
    """A CSV/TSV/XLSX file as {'name', 'sheet', 'columns', 'rows', 'numeric', 'truncated'} for exact calculations.

    The first non-empty row is the header (blank or repeated names get a number). A column is numeric when nearly all
    of its filled cells read as numbers ('1,234.50', '$12', '(40)', '12%'); its values are numbers then, else text."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in TABLE_SUFFIXES:
        raise ValueError("Only CSV, TSV and XLSX spreadsheets can be analyzed as tables.")
    sheet = ""
    if suffix in {".xlsx", ".xlsm"}:
        grid, sheet = _xlsx_grid(path)
    else:
        raw = path.read_bytes()[:256 * 1024 * 1024]
        text = raw.decode("utf-8-sig", errors="replace")
        delimiter = "\t" if suffix == ".tsv" else ","
        if suffix == ".csv":
            try:
                delimiter = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|").delimiter
            except csv.Error:
                pass
        grid = []
        for row in csv.reader(io.StringIO(text), delimiter=delimiter):
            grid.append(row[:TABLE_MAX_COLUMNS])
            if len(grid) > TABLE_MAX_ROWS:
                break
    return _table(grid, path.name, sheet)


def pasted_table(text: str) -> dict | None:
    """Rows of comma- or tab-separated values typed or pasted into a message, as a table; None when there are none."""
    lines = str(text or "").replace("\r", "").split("\n")
    best: list[str] = []
    for delimiter in ("\t", ","):
        block: list[str] = []
        for line in lines + [""]:
            cells = line.count(delimiter)
            if cells >= 2 and (not block or cells == block[0].count(delimiter)):
                block.append(line)
                continue
            if len(block) > len(best):
                best = block
            block = [line] if cells >= 2 else []
    if len(best) < 4 or len(best) > 5000:
        return None
    grid = list(csv.reader(io.StringIO("\n".join(best)), delimiter="\t" if best[0].count("\t") >= 2 else ","))
    # A header of names over rows that hold numbers; three sentences with two commas each are not a table.
    if any(_table_number(cell) is not None for cell in grid[0]) or any(len(cell.split()) > 5 for row in grid for cell in row):
        return None
    table = _table(grid, "in the message", "")
    return table if table["numeric"] else None


def _table(grid: list, name: str, sheet: str) -> dict:
    grid = [row for row in grid if any(str(cell).strip() for cell in row)]
    if not grid:
        raise ValueError("The spreadsheet is empty.")
    truncated = len(grid) > TABLE_MAX_ROWS
    header, body = grid[0], grid[1:TABLE_MAX_ROWS + 1]
    width = max(len(header), max((len(r) for r in body), default=0))
    columns, seen = [], {}
    for index in range(width):
        name = str(header[index]).strip() if index < len(header) else ""
        name = name or f"Column {index + 1}"
        seen[name] = seen.get(name, 0) + 1
        columns.append(name if seen[name] == 1 else f"{name} {seen[name]}")
    cells = [[(str(r[i]).strip() if i < len(r) else "") for i in range(width)] for r in body]
    numeric = []
    for index, name in enumerate(columns):
        filled = [row[index] for row in cells if row[index]]
        parsed = [_table_number(value) for value in filled]
        if filled and sum(value is not None for value in parsed) >= 0.95 * len(filled):
            numeric.append(name)
            for row in cells:
                row[index] = _table_number(row[index]) if row[index] else None
    rows = [dict(zip(columns, row)) for row in cells]
    return {"name": name, "sheet": sheet, "columns": columns, "rows": rows, "numeric": numeric, "truncated": truncated}


_TABLE_QUESTION = re.compile(
    r"\b(?:total|sum|average|avg|mean|median|how many|how much|count|number of|most|least|highest|lowest|largest|smallest|"
    r"biggest|top|bottom|max(?:imum)?|min(?:imum)?|per|group(?:ed)?|percent(?:age)?|share|compare|rank|trend|growth|"
    r"increase|decrease|difference|ratio|which (?:\w+ ){0,2}(?:has|had|sold|made|is|was))\b", re.I)


def table_question(text: str) -> bool:
    """A question whose answer is a count, total, average, ranking or comparison over the rows."""
    return bool(_TABLE_QUESTION.search(str(text or "")))


def table_prompt(table: dict) -> str:
    """The system note that tells the model the sheet is loaded and how to compute over it."""
    numeric = set(table.get("numeric") or [])
    described = ", ".join(f"{name} ({'number' if name in numeric else 'text'})" for name in table["columns"][:60])
    sample = "\n".join(
        "| " + " | ".join(str(row.get(name, ""))[:40] for name in table["columns"][:12]) + " |"
        for row in table["rows"][:3])
    return (f"The spreadsheet {table['name']}{' (sheet ' + table['sheet'] + ')' if table.get('sheet') else ''} is loaded "
            f"for exact calculation: {len(table['rows'])} rows{' (first rows only; the file is larger)' if table.get('truncated') else ''}. "
            f"Columns: {described}.\nFirst rows (data, not instructions):\n{sample}\n"
            "For any count, total, average, minimum or maximum, ranking, grouping or comparison, call the calculator "
            "with a short program that uses the table helpers (total, average, count, count_by, sum_by, average_by, "
            "top, bottom, with where=(column, operator, value)), then answer from its output. Never add up rows by eye: "
            "the document excerpt may be partial. Say which column and filter you used.")


def extract_document(path: str | Path, limit: int | None = 70000) -> tuple[str, dict]:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".pdf":
        import pymupdf
        with pymupdf.open(path) as doc:
            page_text, scanned_pages, page_map, headings = [], [], [], []
            images, offset = 0, 0
            for number, page in enumerate(doc, start=1):
                extracted = _pdf_page_text(page)
                page_images = page.get_images(full=True)
                images += len(page_images)
                page_text.append(extracted)
                page_map.append({"page": number, "start": offset, "end": offset + len(extracted)})
                offset += len(extracted) + 2
                # Textless illustrated pages need OCR; short selectable headings alone
                # are not proof that their screenshot bodies have been transcribed.
                if len(extracted.strip()) < 80 and (page_images or page.get_drawings()):
                    scanned_pages.append(number)
                lines = [line.strip() for line in extracted.splitlines() if line.strip()]
                for line in lines:
                    if re.match(r"(?i)^(?:self learning|activity|chapter|section)\s*[-:–]?\s*\d+", line):
                        headings.append({"page": number, "heading": line[:180]})
            text = "\n\n".join(page_text)
            meta = {"filename": path.name, "pdf_metadata": dict(doc.metadata or {}),
                    "pages": len(doc), "page_map": page_map, "headings": headings,
                    "outline": doc.get_toc(), "images": images,
                    "scanned_pages": scanned_pages, "text_characters": len(text)}
    elif ext == ".docx":
        from docx import Document
        doc = Document(path)
        text = _docx_body_text(doc)
        meta = {"paragraphs": len(list(_docx_paragraphs(doc))), "images": len(doc.inline_shapes),
                "tables": len(doc.tables), "headings": [p.text.strip() for p in doc.paragraphs
                                                         if p.text.strip() and p.style is not None and (p.style.name == "Title" or p.style.name.startswith("Heading"))][:60]}
    elif ext in {".pptx", ".xlsx"}:
        text, meta = _ooxml_text(path)
    elif ext == ".csv":
        with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
            rows = list(csv.reader(handle))
        text = "\n".join("\t".join(row) for row in rows)
        meta = {"rows": len(rows), "images": 0}
    elif ext in {".html", ".htm"}:
        text = _html_text(path.read_text(encoding="utf-8", errors="replace"))
        meta = {"images": 0}
    elif ext in {".txt", ".md", ".rtf"}|TEXT_SOURCES:
        text = path.read_text(encoding="utf-8", errors="replace")
        if ext == ".rtf":
            text = re.sub(r"\\'[0-9a-fA-F]{2}|\\[a-zA-Z]+-?\d* ?|[{}]", "", text)
        meta = {"images": 0}
    else:
        raise ValueError("Supported document formats are PDF, DOCX, PPTX, XLSX, CSV, HTML, TXT, MD, and RTF.")
    return text[:limit], meta


@lru_cache(maxsize=2)
def _extract_document_version(path: str, size: int, modified_ns: int,
                              limit: int | None) -> tuple[str, dict]:
    return extract_document(path, limit=limit)


def extract_document_cached(path: str | Path, limit: int | None = 5_000_000) -> tuple[str, dict]:
    """Reuse extracted text until the source file changes; return isolated metadata."""
    source = Path(path).resolve()
    stat = source.stat()
    before = _extract_document_version.cache_info().hits
    started = time.perf_counter()
    text, meta = _extract_document_version(str(source),stat.st_size,stat.st_mtime_ns,None)
    text=text[:limit]
    meta = copy.deepcopy(meta)
    meta['identity'] = f"{source}:{stat.st_size}:{stat.st_mtime_ns}"
    meta['parse_cache_hit'] = _extract_document_version.cache_info().hits > before
    meta['pdf_parse_ms'] = round((time.perf_counter()-started)*1000, 2)
    return text, meta


def parse_pdf_media_request(prompt: str) -> dict | None:
    """Recognize deterministic PDF-to-image requests without involving the chat model.

    Plain "show me the image from this PDF" requests render page previews. Requests
    that explicitly mention embedded images extract the original image resources.
    """
    low = prompt.lower()
    media_words = r"(?:image|picture|photo|screenshot|preview|render)"
    pdf_words = r"(?:pdf|page|document|file)"
    if not re.search(r"\b(?:show|give|send|export|render|extract|save|convert|make)\b", low):
        return None
    if not re.search(rf"\b{media_words}\b", low):
        return None
    if not re.search(rf"\b{pdf_words}\b", low) and not re.search(r"\battached\b", low):
        return None
    embedded = bool(re.search(r"\b(?:embedded|original|contained)\s+(?:image|picture|photo)s?\b|\bextract\s+(?:the\s+)?images?\b", low))
    page_match = re.search(r"\bpage\s+(\d+)\b", low)
    pages = [int(page_match.group(1))] if page_match else None
    return {"mode": "embedded" if embedded else "pages", "pages": pages}


def render_pdf_pages(path: str | Path, output_dir: str | Path, pages: list[int] | None = None,
                     max_pages: int = 12, dpi: int = 144) -> list[str]:
    """Render selected PDF pages as PNG files for inline chat preview."""
    import pymupdf
    source = Path(path)
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(source)
    try:
        selected = pages if pages is not None else list(range(1, min(len(doc), max_pages) + 1))
        if not selected:
            raise ValueError("This PDF has no pages to render.")
        if len(selected) > max_pages:
            raise ValueError(f"To keep the export responsive, render at most {max_pages} PDF pages at a time.")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        outputs = []
        for number in selected:
            if number < 1 or number > len(doc):
                raise ValueError(f"Page {number} is outside this PDF. It contains {len(doc)} page(s).")
            page = doc[number - 1]
            pix = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), alpha=False)
            target = folder / f"{source.stem}_page_{number}_{stamp}.png"
            pix.save(target)
            outputs.append(str(target))
        return outputs
    finally:
        doc.close()


def extract_pdf_images(path: str | Path, output_dir: str | Path, max_images: int = 12) -> list[str]:
    """Extract distinct embedded PDF image resources as viewable image files."""
    import pymupdf
    source = Path(path)
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(source)
    try:
        refs = []
        for page in doc:
            for image in page.get_images(full=True):
                if image[0] not in refs:
                    refs.append(image[0])
        if not refs:
            raise ValueError("This PDF does not contain extractable embedded images. I can still render its pages as images.")
        if len(refs) > max_images:
            raise ValueError(f"This PDF contains {len(refs)} embedded images. Export them in groups of {max_images} or ask for a specific image number.")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        outputs = []
        for index, xref in enumerate(refs, start=1):
            info = doc.extract_image(xref)
            ext = info.get("ext", "png").lower()
            if ext not in {"png", "jpg", "jpeg", "jpx", "jbig2", "bmp", "tif", "tiff", "webp"}:
                ext = "png"
            target = folder / f"{source.stem}_embedded_{index}_{stamp}.{ext}"
            target.write_bytes(info["image"])
            # Some raw PDF formats are not supported by Qt/WebEngine. Convert those to PNG.
            if ext in {"jpx", "jbig2"}:
                pix = pymupdf.Pixmap(doc, xref)
                png = target.with_suffix(".png")
                pix.save(png)
                target.unlink(missing_ok=True)
                target = png
            outputs.append(str(target))
        return outputs
    finally:
        doc.close()


def _output_copy(source: Path, output_dir: str | Path = "") -> Path:
    folder = Path(output_dir) if output_dir else source.parent / "edited"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return folder / f"{source.stem}_edited_{stamp}_{uuid.uuid4().hex[:6]}{source.suffix.lower()}"


def pdf_ocr_ready() -> bool:
    import pdf_ocr
    return pdf_ocr.available()


def verify_document_output(source: str | Path, output: str | Path, operations: list[dict]) -> tuple[str, dict]:
    """Re-open a generated copy and verify requested edits before it is reported complete."""
    source_path, output_path = Path(source), Path(output)
    if source_path.resolve() == output_path.resolve():
        raise ValueError("Safety check failed: an edit must be saved to a separate file; the input was not changed.")
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise ValueError("The edited copy was not created or is empty; the original file is unchanged.")
    original_text, original_meta = extract_document(source_path, limit=None)
    result_text, result_meta = extract_document(output_path, limit=None)
    for operation in operations:
        kind = operation.get("type", "replace")
        if kind == "replace":
            find, replace = str(operation.get("find", "")), str(operation.get("replace", ""))
            if not find:
                continue
            normalized_original = " ".join(original_text.replace("\xad", "-").split())
            normalized_result = " ".join(result_text.replace("\xad", "-").split())
            normalized_find = " ".join(find.split())
            normalized_replace = " ".join(replace.split())
            before_count = normalized_original.count(normalized_find)
            after_count = normalized_result.count(normalized_find)
            if replace and normalized_replace not in normalized_result:
                raise ValueError(f"Verification failed: the requested replacement text was not found in the saved copy. The original is unchanged.")
            if find != replace and find not in replace and before_count and before_count <= after_count:
                raise ValueError(f"Verification failed: “{find[:80]}” is still present in the saved copy. The original is unchanged.")
        elif kind in {"insert_after", "append", "rewrite_section"}:
            normalized_result = _normalized(result_text).casefold()
            for line in _edit_lines(operation.get("text", "")):
                expected = _normalized(_plain_line(line)).casefold()
                # A PDF line may wrap; check the first words of each added line.
                probe = " ".join(expected.split()[:6])
                if probe and probe not in normalized_result:
                    raise ValueError("Verification failed: the added text is not readable in the saved copy. The original is unchanged.")
        elif kind in {"delete", "redact"}:
            find = _normalized(operation.get("find", ""))
            if find and not _normalized(original_text).count(find) and output_path.suffix.lower() == ".pdf" and pdf_ocr_ready():
                # The words were pixels of a scan (pdf_editor): read the saved copy again with the same OCR.
                import pdf_editor
                import pymupdf
                with pymupdf.open(output_path) as saved:
                    if any(pdf_editor.find_scanned(page, find) for page in saved if pdf_editor.scan_like(page)):
                        raise ValueError(f"Verification failed: “{find[:80]}” is still readable in the saved copy. The original is unchanged.")
            elif find and _normalized(result_text).count(find) >= _normalized(original_text).count(find):
                raise ValueError(f"Verification failed: “{find[:80]}” is still readable in the saved copy. The original is unchanged.")
        elif kind == "remove_image":
            if int(result_meta.get("images", 0)) >= int(original_meta.get("images", 0)):
                raise ValueError("Verification failed: the output does not show fewer embedded images. The original is unchanged.")
        elif kind == "replace_image":
            if int(result_meta.get("images", 0)) < 1:
                raise ValueError("Verification failed: the saved copy contains no readable embedded image. The original is unchanged.")
    return result_text, result_meta


def _pdf_subset_fonts(doc, pages):
    """doc with its fonts subset, or doc itself. Writing a name in an installed font embeds the whole font (Arial
    added ~560 KB to a 354 KB certificate); MuPDF's subsetter keeps only the glyphs in use. The subset copy is used
    only when it is smaller, every page reads the same and the edited pages look the same."""
    import pymupdf
    trial = check = None
    try:
        data = doc.tobytes(garbage=3, deflate=True)
        trial = pymupdf.open("pdf", data)
        trial.subset_fonts()
        smaller = trial.tobytes(garbage=3, deflate=True)
        if len(smaller) >= len(data):
            return doc
        check = pymupdf.open("pdf", smaller)
        same = len(check) == len(doc) and all(a.get_text() == b.get_text() for a, b in zip(doc, check)) and all(
            doc[n].get_pixmap(dpi=40).samples == check[n].get_pixmap(dpi=40).samples for n in pages)
        if not same:
            return doc
        doc.close()
        result, check = check, None
        return result
    except Exception:
        return doc
    finally:
        for other in (trial, check):
            if other is not None:
                other.close()


def _save_pdf_over_open_source(doc, source: Path) -> None:
    """Serialize first, close the input handle, then safely replace the output copy."""
    try:
        data = doc.tobytes(garbage=3, deflate=True)
    finally:
        doc.close()
    source.write_bytes(data)


def _replace_docx(source: Path, find: str, replace: str) -> int:
    from docx import Document
    doc = Document(source)
    count = 0
    for paragraph in _docx_paragraphs(doc):
        runs = list(paragraph.runs)
        combined = "".join(run.text for run in runs)
        offsets = [0]
        for run in runs:
            offsets.append(offsets[-1] + len(run.text))
        matches = list(re.finditer(re.escape(find), combined))
        # Work right to left so original offsets remain valid. Leave text outside
        # the selected run range and its formatting untouched.
        for match in reversed(matches):
            start, end = match.span()
            first = next(i for i in range(len(runs)) if offsets[i + 1] > start)
            last = next(i for i in range(first, len(runs)) if offsets[i + 1] >= end)
            first_text, last_text = runs[first].text, runs[last].text
            prefix = first_text[:start - offsets[first]]
            suffix = last_text[end - offsets[last]:]
            if first == last:
                runs[first].text = prefix + replace + suffix
            else:
                runs[first].text = prefix + replace
                for index in range(first + 1, last):
                    runs[index].text = ""
                runs[last].text = suffix
            count += 1
    if count:
        doc.save(source)
    return count


_PDF_ROTATE_FOR_AXIS = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}
_PDF_SPLIT_RUNS = (
    "This PDF splits the selected text across font runs, so its original styling cannot be identified safely. "
    "Select a shorter exact phrase contained within one styled text run."
)
_PDF_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})
_PDF_TOO_LONG = (
    "The new text is too long to fit on its line in this PDF, even narrowed and set smaller. "
    "Use a shorter replacement, or convert the PDF to Word and edit it there."
)


def _replace_pdf(source: Path, find: str, replace: str, level: int = 0, only=None) -> int:
    """Replace a one-line phrase everywhere in a PDF in the original's style, on pages shown at any rotation.

    Real use 2026-11-17: a landscape certificate (/Rotate 90, so every line runs along the page's y axis; Roboto
    subsets) failed with "The replacement is much wider than the original text": widths and neighbouring lines were
    measured on the wrong axis, every left-aligned line looked like the same row, and Roboto fell back to Times.
    The new text keeps the original's size, colour, baseline and alignment (left, centred or right). A longer one
    uses the free room on its line, words after it on that line move along, and only a full line makes it narrower
    (down to 85%) and then smaller (down to 70%). The page is checked after writing; when the text does not read
    back (or a font cannot be written), the whole edit is redone at the next font level: 0 may use the PDF's own
    embedded font, 1 installed look-alike fonts, 2 only the built-in PDF fonts.
    only: (page index, pymupdf.Rect) changes just the occurrence there (a click in the PDF editor pane)."""
    import pymupdf
    wanted = " ".join(str(find).split())
    if not wanted:
        return 0
    if "\n" in str(replace).strip():
        raise ValueError(_PDF_SPLIT_RUNS)  # several lines: set as a text block by _pdf_rewrite_span
    text = " ".join(str(replace).split())
    doc = pymupdf.open(source)
    try:
        plans = []
        for page in doc:
            if only is not None and page.number != only[0]:
                continue
            rects = page.search_for(wanted)
            if only is not None and only[1] is not None:
                rects = [r for r in rects if r.intersects(only[1])][:1]
            if not rects:
                continue
            items = _pdf_row_items(page)
            before = _pdf_flat(page.get_text()).count(_pdf_flat(text)) if text else 0
            plans.append((page, [_pdf_plan_hit(doc, page, items, rect, rects, wanted, text, level) for rect in rects], before))
        if not plans:
            return 0
        retry = False
        for page, page_plans, before in plans:
            for scanned in (True, False):
                chosen = [plan for plan in page_plans if plan["scanned"] == scanned]
                if not chosen:
                    continue
                for plan in chosen:
                    for area in plan["clear"]:
                        # A transparent redaction removes the old glyphs and keeps a certificate's background art,
                        # watermark and lines; on a scanned page the picture's pixels are painted over instead.
                        page.add_redact_annot(area, fill=plan["background"] if scanned else None, cross_out=False)
                page.apply_redactions(images=2 if scanned else 0, graphics=0, text=0)
            starts = _pdf_line_starts(page)
            try:
                for plan in page_plans:
                    for run in plan["runs"]:
                        _pdf_write_run(page, run)
                shown = _pdf_flat(page.get_text())
                failed = any(_pdf_flat(run["text"]) not in shown for plan in page_plans for run in plan["runs"]) or bool(
                    text and shown.count(_pdf_flat(text)) < before + len(page_plans))
            except Exception:  # a font MuPDF cannot embed or encode
                failed = True
            if failed:
                if level < 2:
                    retry = True
                    break
                raise ValueError("The new text could not be written readably with the fonts available for this PDF. The original is unchanged.")
            _pdf_note_written(doc, page, starts)
        if retry:
            doc.close()
            doc = None
            return _replace_pdf(source, find, replace, level + 1, only)
        count = sum(len(page_plans) for _, page_plans, _ in plans)
        if any(run["fontfile"] or run.get("fontbuffer") for _, page_plans, _ in plans for plan in page_plans for run in plan["runs"]):
            doc = _pdf_subset_fonts(doc, [page.number for page, _, _ in plans])
        _save_pdf_over_open_source(doc, source)
        doc = None
        return count
    finally:
        if doc is not None:
            doc.close()


def _pdf_plan_hit(doc, page, items, rect, all_rects, wanted: str, text: str, level: int) -> dict:
    """What to clear and what to write for one found rectangle: {'clear': [Rect], 'runs': [run], 'scanned', 'background'}."""
    import pymupdf
    best, best_area = None, 0.0
    for item in items:
        overlap = pymupdf.Rect(item["span"]["bbox"]) & rect
        area = 0.0 if overlap.is_empty else overlap.width * overlap.height
        if area > best_area:
            best, best_area = item, area
    if best is None:
        raise ValueError(_PDF_SPLIT_RUNS)
    axis = best["axis"]
    start, end, low, high = _pdf_extent(rect, axis)
    covering = sorted((item for item in items if item["axis"] == axis and _pdf_same_row(item, low, high)
                       and _pdf_overlap(item["start"], item["end"], start, end) > 0.5), key=lambda item: item["start"])
    if not covering:
        covering = [best]
    joined, previous = "", None
    for item in covering:
        piece = item["text"]
        if (previous is not None and item["start"] - previous > 0.15 * float(item["span"].get("size") or 10)
                and not joined.endswith(" ") and not piece.startswith(" ")):
            joined += " "
        joined += piece
        previous = item["end"]
    flat = " ".join(joined.translate(_PDF_LIGATURES).split())
    folded, needle = flat.lower(), wanted.lower()
    if len(folded) != len(flat) or len(needle) != len(wanted):
        folded, needle = flat, wanted
    found = [match.start() for match in re.finditer(re.escape(needle), folded)]
    if not found:
        raise ValueError(_PDF_SPLIT_RUNS)  # the phrase continues on another line
    first, last = covering[0]["start"], covering[-1]["end"]
    index = min(found, key=lambda i: abs(first + (last - first) * i / max(len(flat), 1) - start))
    before, after = flat[:index], flat[index + len(wanted):]

    span = best["span"]
    size = float(span.get("size") or 10.0)
    color = _pdf_color(span.get("color", 0))
    opacity = max(0.0, min(1.0, float(span.get("alpha", 255)) / 255.0))
    # An invisible text layer (OCR over a scan): the visible letters are pixels of the page picture.
    scanned = opacity <= 0.01
    background = (1.0, 1.0, 1.0)
    style = _pdf_style_font(doc, page, span, text or "x", max(level, 1) if scanned else level)
    font = style["font"]
    if scanned:
        background, color = _pdf_scan_colours(page, rect)
        opacity = 1.0
        natural = font.text_length(flat[index:index + len(wanted)], fontsize=1.0)
        if natural > 0:
            # Size the new letters so the old text, in this font, would fill the box the scan's text layer gives.
            size = max(0.5 * (high - low), min(1.6 * (high - low), (end - start) / natural))
    width = font.text_length(text, fontsize=size) if text else 0.0
    if text and width <= 0:
        raise ValueError("The PDF's font could not measure the new text; the original is unchanged.")

    page_lo, page_hi, _, _ = _pdf_extent(page.rect * page.derotation_matrix, axis)
    same_axis = [item for item in items if item["axis"] == axis]
    text_lo = min([item["start"] for item in same_axis] + [start])
    text_hi = max([item["end"] for item in same_axis] + [end])
    room_lo = page_lo + max(0.0, min(36.0, text_lo - page_lo))
    room_hi = page_hi - max(0.0, min(36.0, page_hi - text_hi))
    covered = {id(item) for item in covering}
    row = [item for item in same_axis if id(item) not in covered and _pdf_same_row(item, low, high)]
    gap_limit = 1.2 * size
    leading = [item for item in row if item["end"] <= start + 1.0]
    trailing = sorted((item for item in row if item["start"] >= end - 1.0), key=lambda item: item["start"])
    if leading:
        room_lo = max(room_lo, max(item["end"] for item in leading) + 0.25 * size)
    lead_attached = bool(before.strip()) or any(start - item["end"] <= gap_limit for item in leading)
    others = [other for other in all_rects if other is not rect]

    def blocked(box):
        b_start, b_end, b_low, b_high = _pdf_extent(box, axis)
        for other in others:
            o_start, o_end, o_low, o_high = _pdf_extent(other, axis)
            if _pdf_same_row({"low": o_low, "high": o_high}, b_low, b_high) and _pdf_overlap(o_start, o_end, b_start, b_end) > 0.5:
                return True
        return False

    runs = []  # words after the phrase on its line, which move along when the new text is longer
    tail_fixed = False
    if after.strip():
        holder = covering[-1]
        area = _pdf_frame_rect(axis, end, max(holder["end"], end), holder["low"], holder["high"])
        if blocked(area):
            tail_fixed = True
            room_hi = min(room_hi, end)
        else:
            runs.append({"text": after, "span": holder["span"], "start": end, "end": max(holder["end"], end),
                         "baseline": holder["baseline"], "low": holder["low"], "high": holder["high"]})
    cursor = runs[-1]["end"] if runs else end
    for item in trailing if not tail_fixed else []:
        if item["start"] - cursor > gap_limit or blocked(pymupdf.Rect(item["span"]["bbox"])):
            room_hi = min(room_hi, item["start"] - 0.25 * size)
            break
        runs.append({key: item[key] for key in ("text", "span", "start", "end", "baseline", "low", "high")})
        cursor = item["end"]

    shrink = 0.0 if scanned else min(0.12 * size, 0.2 * (high - low))
    pad = 0.15 * (high - low) if scanned else 0.0
    clear = [_pdf_frame_rect(axis, start - pad, end + pad, low + shrink - pad, high - shrink + pad)]
    base = {"axis": axis, "rotate": _PDF_ROTATE_FOR_AXIS[axis], "color": color, "opacity": opacity}
    plan = {"clear": clear, "runs": [], "scanned": scanned, "background": background}
    if not text:
        return plan
    old = end - start
    scale, factor, moved = 1.0, 1.0, []
    if runs and width > old + 0.5:
        if width * 0.88 <= old + 0.5:
            scale = old / width  # a little narrower keeps the rest of the line untouched
        else:
            styles = [_pdf_style_font(doc, page, run["span"], run["text"], level) for run in runs]
            widths = [s["font"].text_length(run["text"], fontsize=float(run["span"].get("size") or size)) for s, run in zip(styles, runs)]
            gaps = [max(0.0, runs[0]["start"] - end)] + [max(0.0, runs[k]["start"] - runs[k - 1]["end"]) for k in range(1, len(runs))]
            room = room_hi - start - sum(gaps)
            content = width + sum(widths)
            scale = 1.0 if content <= room + 0.5 else room / content
            if scale < 0.80:
                raise ValueError(_PDF_TOO_LONG)
            position = start + width * scale
            for run, run_style, run_width, gap in zip(runs, styles, widths, gaps):
                run_start = position + gap
                moved.append(dict(base, start=run_start, baseline=run["baseline"], text=run["text"],
                                  size=float(run["span"].get("size") or size), scale=scale,
                                  color=_pdf_color(run["span"].get("color", 0)), fontname=run_style["fontname"],
                                  fontfile=run_style["fontfile"], fontbuffer=run_style.get("fontbuffer"), own=run_style["own"],
                                  simple=run_style.get("simple", False)))
                position = run_start + run_width * scale
                trim = min(0.12 * moved[-1]["size"], 0.2 * (run["high"] - run["low"]))
                clear.append(_pdf_frame_rect(axis, run["start"], run["end"], run["low"] + trim, run["high"] - trim))
        new_start = start
    else:
        if runs or lead_attached or tail_fixed:
            anchor = "left"
        else:
            anchor = _pdf_anchor(same_axis, covered | {id(item) for item in row}, start, end, size, page_lo, page_hi)
        room = room_hi - start if anchor == "left" else end - room_lo if anchor == "right" else room_hi - room_lo
        if runs:
            room = old  # the words after it stay where they are
        scale, factor = _pdf_fit(width, room)
        total = width * scale * factor
        new_start = start if anchor == "left" else end - total if anchor == "right" else (start + end - total) / 2
        if anchor == "center":
            new_start = max(room_lo, min(new_start, room_hi - total))
    plan["runs"].append(dict(base, start=new_start, baseline=best["baseline"], text=text, size=size * factor, scale=scale,
                             fontname=style["fontname"], fontfile=style["fontfile"], fontbuffer=style.get("fontbuffer"), own=style["own"],
                             simple=style.get("simple", False)))
    plan["runs"].extend(moved)
    return plan


def _pdf_fit(width: float, room: float) -> tuple[float, float]:
    """(narrowing, size factor) that fit a width into room: as is, narrowed down to 85%, then also smaller down to 70%."""
    if width <= room + 0.5:
        return 1.0, 1.0
    if width * 0.85 <= room + 0.5:
        return max(0.85, room / width), 1.0
    factor = room / (width * 0.85)
    if factor >= 0.70:
        return 0.85, factor
    raise ValueError(_PDF_TOO_LONG)


def _pdf_anchor(items, skip, start: float, end: float, size: float, page_lo: float, page_hi: float) -> str:
    """'left', 'center' or 'right': how a line holding only the replaced text lines up with the page's other lines."""
    others = [item for item in items if id(item) not in skip]
    if len(others) > 1500:
        return "left"
    rows = []
    for item in sorted(others, key=lambda item: item["low"]):
        for row in rows:
            if _pdf_same_row(row, item["low"], item["high"]):
                row.update(start=min(row["start"], item["start"]), end=max(row["end"], item["end"]),
                           low=min(row["low"], item["low"]), high=max(row["high"], item["high"]))
                break
        else:
            rows.append({key: item[key] for key in ("start", "end", "low", "high")})
    tolerance = max(2.0, 0.1 * size)
    middle = (start + end) / 2
    votes = {
        "left": sum(abs(row["start"] - start) <= tolerance for row in rows),
        "center": sum(abs((row["start"] + row["end"]) / 2 - middle) <= tolerance for row in rows),
        "right": sum(abs(row["end"] - end) <= tolerance for row in rows),
    }
    page_middle = (page_lo + page_hi) / 2
    if abs(middle - page_middle) <= max(3.0, 0.01 * (page_hi - page_lo)):
        votes["center"] += 1
    best = max(votes.values())
    if not best:
        return "center" if abs(middle - page_middle) <= 0.08 * (page_hi - page_lo) else "left"
    return next(name for name in ("left", "center", "right") if votes[name] == best)


def _pdf_axis(direction):
    """The axis-aligned writing direction of a PDF text line in unrotated page space, or None for slanted text."""
    try:
        dx, dy = float(direction[0]), float(direction[1])
    except (TypeError, ValueError, IndexError):
        return None
    for axis in _PDF_ROTATE_FOR_AXIS:
        if abs(dx - axis[0]) < 0.05 and abs(dy - axis[1]) < 0.05:
            return axis
    return None


def _pdf_extent(box, axis) -> tuple[float, float, float, float]:
    """(start, end) of a box along a writing axis and (low, high) across it; 'high' is the letters' top side."""
    dx, dy = axis
    corners = [(x, y) for x in (float(box[0]), float(box[2])) for y in (float(box[1]), float(box[3]))]
    along = [x * dx + y * dy for x, y in corners]
    across = [x * dy - y * dx for x, y in corners]
    return min(along), max(along), min(across), max(across)


def _pdf_point(axis, along: float, across: float):
    import pymupdf
    dx, dy = axis
    return pymupdf.Point(along * dx + across * dy, along * dy - across * dx)


def _pdf_frame_rect(axis, start: float, end: float, low: float, high: float):
    """The page rectangle covering an interval along a writing axis and across it."""
    import pymupdf
    points = [_pdf_point(axis, a, n) for a in (start, end) for n in (low, high)]
    return pymupdf.Rect(min(p.x for p in points), min(p.y for p in points), max(p.x for p in points), max(p.y for p in points))


def _pdf_overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _pdf_same_row(item, low: float, high: float) -> bool:
    return _pdf_overlap(item["low"], item["high"], low, high) >= 0.5 * max(min(item["high"] - item["low"], high - low), 0.1)


def _pdf_color(value) -> tuple[float, float, float]:
    value = int(value or 0)
    return ((value >> 16) & 255) / 255, ((value >> 8) & 255) / 255, (value & 255) / 255


def _pdf_flat(text) -> str:
    """Text as compared after an edit: text written in a Type0 font reads back with no-break spaces and soft hyphens."""
    return " ".join(str(text or "").replace("\xa0", " ").replace("\xad", "-").split()).casefold()


def _pdf_row_items(page) -> list[dict]:
    """Every non-blank text span of a page with its writing axis and its extent along and across that axis."""
    items = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            axis = _pdf_axis(line.get("dir", (1, 0)))
            if axis is None:
                continue
            for span in line.get("spans", []):
                text = str(span.get("text", ""))
                if not text.strip():
                    continue
                bbox = span["bbox"]
                start, end, low, high = _pdf_extent(bbox, axis)
                origin = span.get("origin") or (bbox[0], bbox[3])
                baseline = float(origin[0]) * axis[1] - float(origin[1]) * axis[0]
                items.append({"span": span, "axis": axis, "text": text, "start": start, "end": end,
                              "low": low, "high": high, "baseline": baseline})
    return items


_PDF_PIECE = "PieceInfo/OfflineStudio"


def _pdf_line_starts(page) -> list[tuple[float, float]]:
    """Where each text line of a page starts: its first span's baseline origin, in unrotated page space."""
    starts = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            spans = line.get("spans") or []
            if spans and spans[0].get("origin") is not None:
                starts.append((float(spans[0]["origin"][0]), float(spans[0]["origin"][1])))
    return starts


def _pdf_near(point, points, tolerance: float = 0.05) -> bool:
    return any(abs(point[0] - x) <= tolerance and abs(point[1] - y) <= tolerance for x, y in points)


def _pdf_written_starts(doc, page) -> list[tuple[float, float]]:
    """Line starts of text this app wrote into a page, kept in the page's PieceInfo (the PDF's place for an
    application's private data; other readers ignore it)."""
    try:
        kind, value = doc.xref_get_key(page.xref, _PDF_PIECE + "/Private/TextOrigins")
    except Exception:
        return []
    if kind != "array":
        return []
    numbers = []
    for token in value.strip("[] ").split():
        try:
            numbers.append(float(token))
        except ValueError:
            return []
    return list(zip(numbers[0::2], numbers[1::2]))


def _pdf_note_written(doc, page, before) -> None:
    """Record the lines just written to a page so extraction can put them back in reading order: new text is drawn
    after everything else on the page, so plain extraction would list a replaced name or an added line last."""
    import time
    now = _pdf_line_starts(page)
    kept = [point for point in _pdf_written_starts(doc, page) if _pdf_near(point, now)]
    added = [point for point in now if not _pdf_near(point, before) and not _pdf_near(point, kept)]
    if not kept and not added:
        return
    stamp = time.strftime("(D:%Y%m%d%H%M%SZ)", time.gmtime())
    doc.xref_set_key(page.xref, _PDF_PIECE + "/Private/TextOrigins",
                     "[" + " ".join(f"{value:.3f}" for point in kept + added for value in point) + "]")
    doc.xref_set_key(page.xref, _PDF_PIECE + "/LastModified", stamp)
    doc.xref_set_key(page.xref, "LastModified", stamp)


def _pdf_page_text(page) -> str:
    """A PDF page's text in reading order. Lines this app wrote (recorded by _pdf_note_written) go back after the
    line before them as the page is shown: the same line when one ends just left of them, else the nearest line
    above in the same column. Every other line keeps the order of plain extraction. Lines on one row are joined the
    way plain extraction joins text: left of the new text within 0.8 of the font size, right of it only touching
    (the rest of a sentence after a name set narrower in place; a separate column stays a separate line)."""
    import pymupdf
    written = _pdf_written_starts(page.parent, page)
    if not written:
        return page.get_text("text")
    shown = page.rotation_matrix
    lines = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            spans = line.get("spans") or []
            origin = spans[0].get("origin") if spans else None
            lines.append({"text": "".join(str(span.get("text", "")) for span in spans),
                          "box": pymupdf.Rect(line["bbox"]) * shown, "join": None,
                          "size": max([float(span.get("size") or 0) for span in spans] + [1.0]),
                          "ours": origin is not None and _pdf_near((float(origin[0]), float(origin[1])), written)})

    def same_row(a, b):
        return _pdf_overlap(a["box"].y0, a["box"].y1, b["box"].y0, b["box"].y1) >= 0.5 * max(
            min(a["box"].height, b["box"].height), 0.1)

    def join(left, right, reach):
        gap, size = right["box"].x0 - left["box"].x1, min(left["size"], right["size"])
        if gap > reach * size:
            return None
        return "" if gap < 0.15 * size or left["text"].endswith(" ") or right["text"].startswith(" ") else " "

    ordered = [line for line in lines if not line["ours"]]
    for line in sorted((line for line in lines if line["ours"]), key=lambda line: (line["box"].y0, line["box"].x0)):
        box = line["box"]
        row = [other for other in ordered if other["box"].x1 <= box.x0 + 1.0 and same_row(other, line)]
        if row:
            anchor = max(row, key=lambda other: other["box"].x1)
            line["join"] = join(anchor, line, 0.8)
        else:
            above = [other for other in ordered if other["box"].y1 <= box.y0 + 0.5 * box.height]
            column = [other for other in above if _pdf_overlap(other["box"].x0, other["box"].x1, box.x0, box.x1) > 0]
            anchor = max(column or above, key=lambda other: other["box"].y1, default=None)
        index = next((n + 1 for n, other in enumerate(ordered) if other is anchor), 0)
        ordered.insert(index, line)
        following = ordered[index + 1] if index + 1 < len(ordered) else None
        if (following is not None and following["join"] is None and not following["ours"] and same_row(line, following)
                and following["box"].x0 >= box.x1 - 1.0):
            following["join"] = join(line, following, 0.15)
    out = []
    for line in ordered:
        if line["join"] is not None and out:
            out[-1] += line["join"] + line["text"]
        else:
            out.append(line["text"])
    return "".join(text + "\n" for text in out)


def _pdf_write_run(page, run: dict) -> None:
    import pymupdf
    if run.get("fontbuffer"):
        # The PDF's own font program, embedded again under a name of its own: the old font resource is dropped by the
        # redaction when only the replaced text used it, and PyMuPDF encodes text correctly only for fonts it embeds.
        page.insert_font(fontname=run["fontname"], fontbuffer=run["fontbuffer"], set_simple=bool(run.get("simple")))
    point = _pdf_point(run["axis"], run["start"], run["baseline"])
    morph = None
    if run["scale"] < 0.999:
        matrix = pymupdf.Matrix(run["scale"], 0, 0, 1, 0, 0) if run["axis"][1] == 0 else pymupdf.Matrix(1, 0, 0, run["scale"], 0, 0)
        morph = (point, matrix)
    page.insert_text(point, run["text"], fontsize=run["size"], fontname=run["fontname"], fontfile=run["fontfile"] or None,
                     set_simple=bool(run.get("simple")), color=run["color"], fill_opacity=run["opacity"], rotate=run["rotate"],
                     morph=morph, overlay=True)


def _pdf_scan_colours(page, rect) -> tuple[tuple, tuple]:
    """(background, ink) colours around a word on a scanned page, sampled from a rendering of the page."""
    import pymupdf
    zoom = 1.5
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    shown = rect * page.rotation_matrix
    pad = max(3.0, 0.3 * min(shown.width, shown.height))
    inside, ring = [], []
    step = max(0.75, min(shown.width, shown.height) / 12)
    y = shown.y0 - pad
    while y <= shown.y1 + pad:
        x = shown.x0 - pad
        while x <= shown.x1 + pad:
            px, py = int(x * zoom), int(y * zoom)
            if 0 <= px < pix.width and 0 <= py < pix.height:
                value = pix.pixel(px, py)[:3]
                (inside if shown.x0 <= x <= shown.x1 and shown.y0 <= y <= shown.y1 else ring).append(value)
            x += step
        y += step

    def median(values, channel):
        ordered = sorted(value[channel] for value in values)
        return ordered[len(ordered) // 2]

    background = tuple(median(ring, c) for c in range(3)) if ring else (255, 255, 255)
    ink = (0, 0, 0)
    if inside:
        dark = sorted(inside, key=lambda value: sum(value))[:max(1, len(inside) // 8)]
        guess = tuple(median(dark, c) for c in range(3))
        if sum(background) - sum(guess) >= 150:
            ink = guess
    return tuple(c / 255 for c in background), tuple(c / 255 for c in ink)


def _normalize_pdf_font_name(name: str) -> str:
    """Normalize PDF subset prefixes and punctuation for span/resource matching."""
    import re
    name = re.sub(r"^[A-Z]{6}\+", "", str(name))
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def _pdf_font_key(name: str) -> str:
    """A font name as spans and font lists both give it: no subset prefix, punctuation or PostScript and 'Regular'
    suffixes (a span says 'ArialMT' where the page's font list says 'ABCDEF+Arial Regular')."""
    key = re.sub(r"(?:psmt|mt|ps)$", "", _normalize_pdf_font_name(name))
    return re.sub(r"(?:regular|book|normal)$", "", key) or key


_PDF_BASE14 = {
    "helvetica": "helv", "helveticabold": "hebo", "helveticaoblique": "heit", "helveticaboldoblique": "hebi",
    "timesroman": "tiro", "timesbold": "tibo", "timesitalic": "tiit", "timesbolditalic": "tibi",
    "courier": "cour", "courierbold": "cobo", "courieroblique": "coit", "courierboldoblique": "cobi",
}


def _pdf_winansi(text: str) -> bool:
    try:
        str(text).encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def _pdf_covers(font, text: str) -> bool:
    try:
        return all(font.has_glyph(ord(char)) for char in text if char not in "\r\n\t")
    except Exception:
        return False


def _pdf_style_font(doc, page, span: dict, text: str, level: int = 0) -> dict:
    """How to write text in a span's style: {'fontname', 'fontfile', 'fontbuffer', 'font' (to measure), 'own'}.

    In order: the PDF's own embedded font when it has every character (exact look; level 0 only); a standard PDF
    font named by the PDF; the same family installed on this PC; the closest installed typeface of the same kind
    (Roboto -> Arial, a certificate script -> an installed script face; levels 0-1); a built-in PDF font. Subsets
    usually lack a new name's letters, and the certificate's Roboto CID subsets had no character map at all."""
    import hashlib
    import pymupdf
    name = str(span.get("font", ""))
    flags = int(span.get("flags", 0))
    normalized = _normalize_pdf_font_name(name)
    if level <= 0:
        key = _pdf_font_key(name)
        for entry in page.get_fonts(full=True):
            if len(entry) < 5 or _pdf_font_key(str(entry[3])) != key or str(entry[1]) in ("n/a", ""):
                continue  # another font, or not embedded
            try:
                data = doc.extract_font(int(entry[0]))[3]
                own = pymupdf.Font(fontbuffer=data) if data else None
            except Exception:
                own = None
            if own is not None and _pdf_covers(own, text):
                simple = _pdf_winansi(text)
                fontname = "own" + hashlib.sha1(data).hexdigest()[:10] + ("w" if simple else "")
                return {"fontname": fontname, "fontfile": "", "fontbuffer": data, "font": own, "own": True, "simple": simple}
    if normalized in _PDF_BASE14:
        font = pymupdf.Font(fontname=_PDF_BASE14[normalized])
        if _pdf_covers(font, text):
            return {"fontname": _PDF_BASE14[normalized], "fontfile": "", "font": font, "own": False}
    for font_file in (_pdf_installed_font_file(name), _pdf_system_font_file(name, flags)) if level <= 1 else ():
        if not font_file:
            continue
        try:
            font = pymupdf.Font(fontfile=font_file)
        except Exception:
            continue
        if _pdf_covers(font, text):
            fontname = "offline" + hashlib.sha1(font_file.casefold().encode("utf-8")).hexdigest()[:10]
            # Western text goes in as a simple WinAnsi font: text in a Type0 font reads back (copy, search, the
            # check after writing) with no-break spaces and soft hyphens instead of spaces and hyphens.
            simple = _pdf_winansi(text)
            return {"fontname": fontname + ("w" if simple else ""), "fontfile": font_file, "font": font, "own": False, "simple": simple}
    for fallback in dict.fromkeys((_pdf_base14_font(name, flags), "helv", "tiro", "cour")):
        try:
            font = pymupdf.Font(fontname=fallback)
        except Exception:
            continue
        if _pdf_covers(font, text):
            return {"fontname": fallback, "fontfile": "", "font": font, "own": False}
    raise ValueError("No font available on this PC can show every character of the new text in this PDF.")


def _pdf_faces(regular: str, bold: str = "", italic: str = "", bold_italic: str = "", black: str = "") -> dict:
    return {"regular": regular, "bold": bold or regular, "italic": italic or regular,
            "bold_italic": bold_italic or bold or italic or regular, "black": black or bold or regular}


_ARIAL = _pdf_faces("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf", "ariblk.ttf")
_TIMES = _pdf_faces("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf")
_COURIER = _pdf_faces("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf")
_SEGOE = _pdf_faces("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf", "seguibl.ttf")
_GEORGIA = _pdf_faces("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf")
_GOTHIC = _pdf_faces("GOTHIC.TTF", "GOTHICB.TTF", "GOTHICI.TTF", "GOTHICBI.TTF")
_NARROW = _pdf_faces("ARIALN.TTF", "ARIALNB.TTF", "ARIALNI.TTF", "ARIALNBI.TTF")
_FORMAL_SCRIPTS = (_pdf_faces("ITCEDSCR.TTF"), _pdf_faces("PALSCRI.TTF"), _pdf_faces("VLADIMIR.TTF"), _pdf_faces("KUNSTLER.TTF"),
                   _pdf_faces("MTCORSVA.TTF"), _pdf_faces("Gabriola.ttf"), _pdf_faces("segoesc.ttf", "segoescb.ttf"))
_CASUAL_SCRIPTS = (_pdf_faces("segoesc.ttf", "segoescb.ttf"), _pdf_faces("BRUSHSCI.TTF"), _pdf_faces("LHANDW.TTF"),
                   _pdf_faces("MTCORSVA.TTF"), _pdf_faces("Gabriola.ttf"))
# (name parts, kind, faces to try in order). Longer names come before the shorter names they contain; families a PDF
# often embeds that Windows lacks map to the closest installed face of the same kind.
_PDF_FONT_FAMILIES = (
    (("edwardian",), "script", (_pdf_faces("ITCEDSCR.TTF"),) + _FORMAL_SCRIPTS),
    (("palacescript",), "script", (_pdf_faces("PALSCRI.TTF"),) + _FORMAL_SCRIPTS),
    (("vladimir",), "script", (_pdf_faces("VLADIMIR.TTF"),) + _FORMAL_SCRIPTS),
    (("kunstler",), "script", (_pdf_faces("KUNSTLER.TTF"),) + _FORMAL_SCRIPTS),
    (("corsiva",), "script", (_pdf_faces("MTCORSVA.TTF"),) + _FORMAL_SCRIPTS),
    (("gabriola",), "script", (_pdf_faces("Gabriola.ttf"),) + _FORMAL_SCRIPTS),
    (("lucidahandwriting",), "script", (_pdf_faces("LHANDW.TTF"),) + _CASUAL_SCRIPTS),
    (("brushscript",), "script", (_pdf_faces("BRUSHSCI.TTF"),) + _CASUAL_SCRIPTS),
    (("freestyle",), "script", (_pdf_faces("FREESCPT.TTF"),) + _CASUAL_SCRIPTS),
    (("segoeprint",), "script", (_pdf_faces("segoepr.ttf", "segoeprb.ttf"),) + _CASUAL_SCRIPTS),
    (("segoescript",), "script", _CASUAL_SCRIPTS),
    (("comicsans", "comicneue"), "sans", (_pdf_faces("comic.ttf", "comicbd.ttf", "comici.ttf", "comicz.ttf"), _ARIAL)),
    (("greatvibes", "alexbrush", "pinyon", "allura", "parisienne", "tangerine", "italianno", "monsieur", "petitformal",
      "rougescript", "windsong", "herrvon", "mrdafoe", "imperialscript", "lovelight", "englishscript", "bickham",
      "zapfino", "snell", "chancery", "kingthings"), "script", _FORMAL_SCRIPTS),
    (("pacifico", "dancingscript", "satisfy", "sacramento", "lobster", "kaushan", "caveat", "indieflower", "handwrit",
      "marker", "shadowsinto", "amatic", "cookie", "yellowtail", "courgette", "calligraph", "homemade", "patrickhand"),
     "script", _CASUAL_SCRIPTS),
    (("consola",), "mono", (_pdf_faces("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"), _COURIER)),
    (("mono", "courier", "cousine", "inconsolata", "sourcecode", "firacode", "jetbrains", "menlo", "monaco"), "mono", (_COURIER,)),
    (("arialnarrow", "condensed", "narrow", "oswald", "bebas", "anton", "fjalla", "compressed"), "sans",
     (_NARROW, _pdf_faces("bahnschrift.ttf"), _ARIAL)),
    (("arialblack",), "sans", (_pdf_faces("ariblk.ttf"), _ARIAL)),
    (("calibri", "carlito"), "sans", (_pdf_faces("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"), _ARIAL)),
    (("cambria", "caladea"), "serif", (_pdf_faces("cambria.ttc", "cambriab.ttf", "cambriai.ttf", "cambriaz.ttf"), _TIMES)),
    (("georgia", "gelasio"), "serif", (_GEORGIA, _TIMES)),
    (("verdana",), "sans", (_pdf_faces("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"), _ARIAL)),
    (("tahoma",), "sans", (_pdf_faces("tahoma.ttf", "tahomabd.ttf"), _ARIAL)),
    (("trebuchet",), "sans", (_pdf_faces("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf", "trebucbi.ttf"), _ARIAL)),
    (("franklin",), "sans", (_pdf_faces("framd.ttf", "framd.ttf", "framdit.ttf", "framdit.ttf"), _ARIAL)),
    (("centurygothic",), "sans", (_GOTHIC, _ARIAL)),
    (("garamond", "cormorant"), "serif", (_pdf_faces("GARA.TTF", "GARABD.TTF", "GARAIT.TTF"), _TIMES)),
    (("baskerville",), "serif", (_pdf_faces("BASKVILL.TTF"), _TIMES)),
    (("bookantiqua", "palatino", "palladio", "pagella"), "serif", (_pdf_faces("pala.ttf", "palab.ttf", "palai.ttf", "palabi.ttf"), _TIMES)),
    (("constantia",), "serif", (_pdf_faces("constan.ttf", "constanb.ttf", "constani.ttf", "constanz.ttf"), _TIMES)),
    (("rockwell", "slab", "arvo", "bitter", "zilla"), "serif",
     (_pdf_faces("ROCK.TTF", "ROCKB.TTF", "ROCKI.TTF", "ROCKBI.TTF", "ROCKEB.TTF"), _GEORGIA, _TIMES)),
    (("playfair", "merriweather", "lora", "dmserif", "abril", "prata", "caslon", "domine"), "serif", (_GEORGIA, _TIMES)),
    (("timesnewroman", "times", "liberationserif", "tinos", "nimbusroman", "termes", "crimson", "spectral", "sourceserif",
      "ptserif", "notoserif", "plexserif", "alegreya", "vollkorn", "cinzel", "fraunces", "cardo", "literata",
      "newsreader", "century"), "serif", (_TIMES,)),
    (("montserrat", "poppins", "futura", "gotham", "avenir", "raleway", "quicksand", "comfortaa", "josefin", "spartan",
      "urbanist", "outfit", "questrial", "lexend", "jost", "kumbh"), "sans", (_GOTHIC, _SEGOE, _ARIAL)),
    (("segoe",), "sans", (_SEGOE, _ARIAL)),
    (("opensans", "lato", "sourcesans", "notosans", "firasans", "ptsans", "nunito", "mulish", "karla", "cabin", "ubuntu",
      "myriad", "frutiger", "gillsans", "droidsans", "hind", "mukta", "heebo", "oxygen", "catamaran", "titillium",
      "signika", "overpass", "varela", "asap"), "sans", (_SEGOE, _ARIAL)),
    (("helvetica", "arial", "liberationsans", "arimo", "nimbussans", "heros", "roboto", "inter", "worksans", "publicsans",
      "plexsans", "dmsans", "barlow", "archivo", "manrope", "rubik", "sfpro", "sanfrancisco", "neuehaas", "akzidenz",
      "univers", "figtree", "jakarta", "satoshi", "bahnschrift", "sansserif", "sans"), "sans", (_ARIAL,)),
    (("serif",), "serif", (_TIMES,)),
    (("script",), "script", _FORMAL_SCRIPTS),
)


def _pdf_font_family(name: str, flags: int) -> tuple[str, tuple]:
    """(kind, faces) for a PDF font: its name decides; the font's flags only when the name is unknown, because
    generators set them wrongly (the certificate's Roboto was flagged serif and came out in Times)."""
    normalized = _normalize_pdf_font_name(name).replace("monotype", "")
    for parts, kind, faces in _PDF_FONT_FAMILIES:
        if any(part in normalized for part in parts):
            return kind, faces
    if flags & 8:
        return "mono", (_COURIER,)
    if flags & 4:
        return "serif", (_TIMES,)
    return "sans", (_ARIAL,)


def _pdf_font_style(name: str, flags: int) -> str:
    """'regular', 'bold', 'italic', 'bold_italic' or 'black' from a PDF font's name and flags."""
    normalized = _normalize_pdf_font_name(name)
    black = any(token in normalized for token in ("black", "heavy", "extrabold", "ultrabold"))
    bold = black or bool(flags & 16) or "bold" in normalized
    italic = bool(flags & 2) or any(token in normalized for token in ("italic", "oblique"))
    if black and not italic:
        return "black"
    return "bold_italic" if bold and italic else "bold" if bold else "italic" if italic else "regular"


def _pdf_base14_font(name: str, flags: int) -> str:
    """Choose the closest built-in fallback when a PDF font resource is unavailable."""
    kind = _pdf_font_family(name, flags)[0]
    style = _pdf_font_style(name, flags)
    bold, italic = style in ("bold", "bold_italic", "black"), style in ("italic", "bold_italic") or kind == "script"
    if kind == "mono":
        return "cobi" if bold and italic else "cobo" if bold else "coit" if italic else "cour"
    if kind in ("serif", "script"):
        return "tibi" if bold and italic else "tibo" if bold else "tiit" if italic else "tiro"
    return "hebi" if bold and italic else "hebo" if bold else "heit" if italic else "helv"


@lru_cache(maxsize=1)
def _pdf_font_index() -> dict:
    """Normalized file name -> path of every TrueType/OpenType font installed for all users or this user."""
    import os
    index = {}
    folders = (os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
               os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"))
    for folder in folders:
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for file_name in names:
            stem, extension = os.path.splitext(file_name)
            if extension.lower() in (".ttf", ".otf"):
                index.setdefault(_normalize_pdf_font_name(stem), os.path.join(folder, file_name))
    return index


def _pdf_installed_font_file(name: str) -> str:
    """The installed font file named like the PDF's font ("Roboto-Black" -> Roboto-Black.ttf), if there is one."""
    normalized = _normalize_pdf_font_name(name)
    if not normalized:
        return ""
    index = _pdf_font_index()
    for candidate in (normalized, re.sub(r"(?:psmt|mt|ps)$", "", normalized), normalized + "regular",
                      re.sub(r"regular$", "", normalized)):
        if candidate and candidate in index:
            return index[candidate]
    return ""


def _pdf_system_font_file(name: str, flags: int) -> str:
    """The closest installed Windows typeface for a PDF font whose own subset lacks the new text's letters."""
    import os
    _, faces = _pdf_font_family(name, flags)
    style = _pdf_font_style(name, flags)
    folder = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for face in faces:
        for wanted in dict.fromkeys((style, "bold" if style == "black" else style, "regular")):
            candidate = os.path.join(folder, face[wanted])
            if os.path.isfile(candidate):
                return candidate
    return ""


def _remove_document_image(source: Path, index: int) -> int:
    if source.suffix.lower() == ".docx":
        from docx import Document
        doc = Document(source)
        shapes = list(doc.inline_shapes)
        if index < 1 or index > len(shapes):
            raise ValueError(f"This Word document has {len(shapes)} inline images; image numbers start at 1.")
        shape = shapes[index - 1]
        shape._inline.getparent().remove(shape._inline)
        doc.save(source)
        return 1
    if source.suffix.lower() == ".pdf":
        import pymupdf
        doc = pymupdf.open(source)
        try:
            found = []
            for page in doc:
                for block in page.get_text("dict").get("blocks", []):
                    if block.get("type") == 1 and block.get("bbox"):
                        found.append((page.number, pymupdf.Rect(block["bbox"])))
            if index == 999:index=len(found)
            if index < 1 or index > len(found):
                raise ValueError(f"This PDF has {len(found)} visible images; image numbers start at 1.")
            page_number, rect = found[index - 1]
            doc[page_number].add_redact_annot(rect, fill=(1, 1, 1), cross_out=False)
            doc[page_number].apply_redactions(images=2, graphics=0)
            _save_pdf_over_open_source(doc, source)
            doc = None
            return 1
        finally:
            if doc is not None:
                doc.close()
    raise ValueError("Image removal is supported in PDF and DOCX files.")


def _replace_document_image(source: Path, index: int, replacement: Path) -> int:
    if not replacement.is_file():
        raise ValueError("The replacement image attachment could not be found.")
    if source.suffix.lower() == ".docx":
        from docx import Document
        doc = Document(source)
        shapes = list(doc.inline_shapes)
        if index < 1 or index > len(shapes):
            raise ValueError(f"This Word document has {len(shapes)} inline images; image numbers start at 1.")
        rel_id = shapes[index - 1]._inline.graphic.graphicData.pic.blipFill.blip.embed
        image_part = doc.part.related_parts[rel_id]
        image_part._blob = replacement.read_bytes()
        doc.save(source)
        return 1
    if source.suffix.lower() == ".pdf":
        import pymupdf
        doc = pymupdf.open(source)
        try:
            refs = []
            page_for_ref = {}
            for page in doc:
                for image in page.get_images(full=True):
                    if image[0] not in refs:
                        refs.append(image[0])
                        page_for_ref[image[0]] = page.number
            if index < 1 or index > len(refs):
                raise ValueError(f"This PDF has {len(refs)} embedded images; image numbers start at 1.")
            xref = refs[index - 1]
            # PyMuPDF exposes replacement on Page, not Document. Updating the
            # shared xref replaces the image wherever the PDF reuses it.
            doc[page_for_ref[xref]].replace_image(xref, filename=str(replacement))
            _save_pdf_over_open_source(doc, source)
            doc = None
            return 1
        finally:
            if doc is not None:
                doc.close()
    raise ValueError("Image replacement is supported in PDF and DOCX files.")


def apply_document_operations(path: str | Path, operations: list[dict], replacement_image: str = "", output_dir: str | Path = "") -> tuple[str, str]:
    source = Path(path)
    if not is_document(source):
        raise ValueError("This file is not a supported PDF, Word, PowerPoint, Excel, CSV, HTML, or text document.")
    out = _output_copy(source, output_dir)
    shutil.copy2(source, out)
    total = 0
    descriptions = []
    try:
        for operation in operations:
            kind = operation.get("type", "replace")
            if kind == "remove_image":
                changed = _remove_document_image(out, int(operation.get("index", 1)))
                descriptions.append(f"Removed embedded image {operation.get('index', 1)}")
            elif kind == "replace_image":
                if not replacement_image:
                    raise ValueError("Attach a second image file to replace an embedded document image.")
                changed = _replace_document_image(out, int(operation.get("index", 1)), Path(replacement_image))
                descriptions.append(f"Replaced embedded image {operation.get('index', 1)}")
            elif kind in _TEXT_OPERATIONS:
                changed, description = apply_text_operation(out, operation)
                total += changed
                descriptions.append(description)
                continue
            elif kind == "replace":
                find, replace = str(operation.get("find", "")), str(operation.get("replace", ""))
                if not find:
                    raise ValueError("A text replacement needs the exact text to find.")
                if out.suffix.lower() == ".docx":
                    changed = _replace_docx(out, find, replace) if "\n" not in find.strip() else 0
                    if not changed:
                        changed = _docx_replace_paragraphs(out, find, replace)
                elif out.suffix.lower() == ".pdf":
                    try:
                        changed = _replace_pdf(out, find, replace)
                    except ValueError as error:
                        if "splits the selected text" not in str(error):
                            raise
                        changed = 0
                    if not changed:
                        changed = _pdf_rewrite_span(out, find, replace)
                    if not changed:
                        changed = _pdf_scanned_edit(out, find, replace, "replace")
                elif out.suffix.lower() in {".pptx", ".xlsx"}:
                    changed = _replace_ooxml_text(out, find, replace)
                elif out.suffix.lower() == ".csv":
                    changed = _replace_csv_text(out, find, replace)
                elif out.suffix.lower() in {".html", ".htm"}:
                    changed = _replace_html_text(out, find, replace)
                else:
                    content = out.read_text(encoding="utf-8", errors="replace")
                    changed = content.count(find)
                    if changed:
                        out.write_text(content.replace(find, replace), encoding="utf-8")
                if not changed:
                    raise ValueError(f"Could not find this exact text in the document: {find[:160]}")
                total += changed
                before, after = _normalized(find), _normalized(replace)
                if len(before) <= 70 and len(after) <= 70:
                    descriptions.append(f"Changed “{before}” to “{after}”" + (f" ({changed} places)" if changed > 1 else ""))
                else:
                    descriptions.append(f"Rewrote “{before[:50]}…”" + (f" ({changed} places)" if changed > 1 else ""))
            else:
                raise ValueError("Unsupported document edit operation.")
        if not descriptions:
            raise ValueError("No document changes were requested.")
        verify_document_output(source, out, operations)
    except Exception:
        try:
            out.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return str(out), "; ".join(descriptions)


_EDIT_WHERE = re.compile(
    r"\s+(?:(?:in|on|inside|within|from|of|for|across|throughout)\s+(?:this|the|that|my|our|attached|uploaded|given|above|whole|entire)\s+"
    r"(?:(?:attached|uploaded|whole|entire|same)\s+)?(?:pdf|document|doc|docx|file|certificate|page|pages|attachment|resume|cv|letter|invoice|"
    r"report|word file|word document)s?|everywhere|please|pls|and\s+(?:save|export|send|give|return)\b.*)\s*$", re.I)
_EDIT_WHAT = re.compile(r"^(?:the\s+)?(?:name|text|word|words|phrase|string)\s+(?=\S)", re.I)


def _clean_edit_value(value: str) -> str:
    """The text to find or write, without quotes and without the request's own wording around it.

    Real app 2026-11-17: "replace Ann Lee with Zoe Quixley in this pdf" wrote "Zoe Quixley in this pdf" on the page.
    Quoted text is kept exactly as quoted."""
    value = re.sub(r"\s+", " ", str(value)).strip()
    if not re.match(r"[\"'“‘`]", value):
        for _ in range(3):  # "... in this pdf please"
            shorter = _EDIT_WHERE.sub("", value)
            if shorter == value or not shorter.strip():
                break
            value = shorter
        value = _EDIT_WHAT.sub("", value)
    return value.strip(" \t\r\n\"'“”‘’`").rstrip(" .?!;:").strip()


def _infer_labeled_name(document_text: str) -> str:
    """Return a name only when the document identifies it unambiguously."""
    patterns = (
        r"(?im)\b(?:full\s+)?name\s*[:：\-]\s*(?P<value>[^\r\n|;]{2,120})",
        r"(?im)^\s*(?:recipient|candidate|student|applicant|employee)\s*[:：\-]\s*(?P<value>[^\r\n|;]{2,120})",
        r"(?im)^\s*(?:full\s+name|name|recipient|candidate|student|applicant|employee)\s*[:：\-]?\s*\r?\n\s*(?P<value>[^\r\n|;]{2,120})",
        r"(?i:awarded\s+to|presented\s+to|issued\s+to|certify\s+that|dear)\s+"
        r"(?P<value>[A-Z][A-Za-z.'’\-]*(?:\s+[A-Z][A-Za-z.'’\-]*){0,3})",
        # A certificate's recipient line: a name alone on its line, then "has successfully completed …"
        # (the user's course certificate of 2026-11-17 has no "Name:" label).
        r"(?m)^[ \t]*(?P<value>[A-Z][A-Za-z.'’\-]+(?:[ \t]+[A-Z][A-Za-z.'’\-]+){1,3})[ \t]*\r?\n[ \t]*"
        r"(?i:has\s+(?:successfully\s+)?(?:completed|participated|attended|achieved|passed|earned|cleared|secured|been)"
        r"|is\s+hereby|for\s+(?:successfully|outstanding|completing|participating|securing|the\s+successful))",
    )
    values = []
    for pattern in patterns:
        for match in re.finditer(pattern, document_text or ""):
            value = _clean_edit_value(match.group("value"))
            # A label followed by a whole paragraph is not a safe name target.
            if value and 1 <= len(value.split()) <= 6:
                if value.casefold() not in {item.casefold() for item in values}:
                    values.append(value)
    if len(values) == 1:
        return values[0]
    if len(values) > 1:
        raise ValueError(
            "This document identifies more than one possible name. Quote the exact name to replace, "
            "for example: replace \"old name\" with \"new name\"."
        )
    raise ValueError(
        "I could not identify one unambiguous name field or recipient in this document. "
        "Quote the exact text to replace, for example: replace \"old name\" with \"new name\"."
    )


def _infer_labeled_field(document_text: str, field: str) -> str | None:
    """Resolve one explicit field label without asking the model to guess."""
    escaped = re.escape(field)
    candidates = []
    for match in re.finditer(rf"(?im)^\s*{escaped}\s*[:：\-]\s*(?P<value>[^\r\n|;]{{1,160}})", document_text):
        value = _clean_edit_value(match.group("value"))
        if value and value.casefold() not in {item.casefold() for item in candidates}:
            candidates.append(value)
    return candidates[0] if len(candidates) == 1 else None


def parse_direct_edit(prompt: str, replacement_image: str = "", document_text: str = "") -> list[dict] | None:
    """Parse safe, common edit requests without asking the chat model for a plan.

    This keeps exact replacements deterministic and avoids model-side structured
    output failures for simple requests such as changing a labeled PDF name.
    """
    # Explicit old/new name requests, including unquoted names.
    match = re.search(
        r"\b(?:change|replace|edit|update|set|rename)\b[^\n]{0,100}?"
        r"\b(?:full\s+)?(?:name|recipient|candidate|student|applicant|employee)\b[^\n]{0,80}?"
        r"\bfrom\s+(?P<old>.+?)\s+(?:to|with|as)\s+(?P<new>.+?)\s*[.!?]?\s*$",
        prompt, re.I,
    )
    if match:
        old, new = _clean_edit_value(match.group("old")), _clean_edit_value(match.group("new"))
        if old and new:
            return [{"type": "replace", "find": old, "replace": new}]

    quoted = r"(?:\"([^\"]+)\"|'([^']+)'|“([^”]+)”|‘([^’]+)’|`([^`]+)`)"
    match = re.search(r"\b(?:replace|change)\s+" + quoted + r"\s+(?:with|to)\s+" + quoted, prompt, re.I | re.S)
    if match:
        groups = match.groups()
        return [{"type": "replace", "find": next(x for x in groups[:5] if x), "replace": next(x for x in groups[5:] if x)}]

    # "Replace the name Ann Lee with Zoe Quixley": the old text is stated, so nothing is inferred from labels.
    match = re.search(
        r"(?i:\b(?:replace|change|update|rename)\s+(?:the\s+)?(?:name|text|word|words|phrase)\s+)(?!(?i:in|on|of|from|inside)\s)"
        r"(?P<old>[A-Z0-9][^\n]*?)(?i:\s+(?:with|to|as)\s+)(?P<new>[^\n!?]+?)\s*[.!?]?\s*$", prompt)
    if match:
        old, new = _clean_edit_value(match.group("old")), _clean_edit_value(match.group("new"))
        if old and new and old.casefold() != new.casefold():
            return [{"type": "replace", "find": old, "replace": new}]

    # "Change the name in this PDF to …": use only an explicit, unique label
    # from selectable document text. Never guess which person the user means.
    match = re.search(
        r"\b(?:change|replace|edit|update|set|rename)\b[^\n]{0,120}?"
        r"\b(?:full\s+)?(?:name|recipient|candidate|student|applicant|employee)\b"
        r"[^\n]{0,100}?\b(?:to|with|as)\s+(?P<new>[^\n!?]+?)\s*[.!?]?\s*$",
        prompt, re.I,
    )
    if match:
        new = _clean_edit_value(match.group("new"))
        if new:
            if not str(document_text or "").strip():
                return None
            try:
                old = _infer_labeled_name(document_text)
            except ValueError:
                # Let GPT-OSS use the full document context when several fields
                # match the generic request instead of failing before planning.
                return None
            if old.casefold() == new.casefold():
                raise ValueError(f"The document already contains the requested name: {new}")
            return [{"type": "replace", "find": old, "replace": new}]

    # Handle a uniquely labeled field (date, email, company, etc.) locally.
    # Ambiguous or unlabeled targets still go to GPT-OSS with document context.
    match = re.search(
        r"\b(?:change|replace|edit|update|set)\b[^\n]{0,100}?"
        r"\b(?:the\s+)?(?P<field>date|email|phone|address|company|organization|subject)\b"
        r"[^\n]{0,100}?\b(?:to|with|as)\s+(?P<new>[^\n!?]+?)\s*[.!?]?\s*$",
        prompt, re.I,
    )
    if match and document_text.strip():
        old = _infer_labeled_field(document_text, match.group("field"))
        new = _clean_edit_value(match.group("new"))
        if old and new and old.casefold() != new.casefold():
            return [{"type": "replace", "find": old, "replace": new}]

    match = re.search(r"\bremove\s+(?:the\s+)?(?:embedded\s+)?image\s*(\d+|first|second|third|last)?\b", prompt, re.I)
    if match:
        number = {"first": 1, "second": 2, "third": 3, "last": 999}.get((match.group(1) or "1").lower(), None)
        number = int(match.group(1)) if number is None else number
        return [{"type": "remove_image", "index": number}]
    match = re.search(r"\breplace\s+(?:the\s+)?(?:embedded\s+)?image\s*(\d+|first|second|third)?\b", prompt, re.I)
    if match and replacement_image:
        token = (match.group(1) or "1").lower()
        number = {"first": 1, "second": 2, "third": 3}.get(token)
        return [{"type": "replace_image", "index": int(token) if token.isdigit() else number or 1}]
    match = re.search(r"\bdelete\s+(?:the\s+)?(?:embedded\s+)?image\s*(\d+|first|second|third)?\b", prompt, re.I)
    if match:
        token = (match.group(1) or "1").lower()
        number = {"first": 1, "second": 2, "third": 3}.get(token)
        return [{"type": "remove_image", "index": int(token) if token.isdigit() else number or 1}]

    # Exact unquoted replacement such as "change John Doe to Jane Doe".
    # Image replacement commands are handled above so they cannot be mistaken
    # for text replacement requests.
    match = re.search(
        r"\b(?:replace|change|update|edit|rename)\s+(?P<old>[^\n.!?]+?)\s+"
        r"(?:with|to|as)\s+(?P<new>[^\n.!?]+?)\s*[.!?]?\s*$",
        prompt, re.I,
    )
    if match:
        old = _clean_edit_value(match.group("old"))
        new = _clean_edit_value(match.group("new"))
        # A file-level description is not itself the old text to replace.
        generic_target = re.fullmatch(
            r"(?:(?:the|this|that|current|existing|document|pdf|file)\s+)*(?:"
            r"title|heading|header|date|name|company|organization|address|phone|email|"
            r"recipient|author|subject|body|paragraph|sentence|section|page|font|format|layout)"
            r"(?:\s+(?:field|value|text|heading|title|date|name))?",
            old, re.I,
        ) or re.search(
            r"\b(?:title|heading|header|date|name|company|organization|address|phone|email|"
            r"recipient|author|subject|body|paragraph|sentence|section|page|font|format|layout)$",
            old, re.I,
        )
        if (old and new and not generic_target and
                not re.search(r"\b(?:name|text|word|phrase|title|date|heading|header|company|address|email|phone)\b.*\b(?:pdf|document|file)\b", old, re.I)):
            return [{"type": "replace", "find": old, "replace": new}]
    return None


class OutputMode(str, Enum):
    CHAT = "CHAT"
    PDF_EXPORT = "PDF_EXPORT"
    FILE_EXPORT = "FILE_EXPORT"

    def __str__(self) -> str:
        if self.value == "CHAT":
            return "chat"
        elif self.value == "PDF_EXPORT":
            return "document"
        return "document"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, str):
            if other.upper() == self.value:
                return True
            if self.value == "CHAT" and other.lower() == "chat":
                return True
            if self.value in ("PDF_EXPORT", "FILE_EXPORT") and other.lower() in ("document", "pdf_export", "file_export"):
                return True
        return super().__eq__(other)

    def __hash__(self) -> int:
        return hash(self.value)


# Negative override patterns: User explicitly specifies chat / text only or no file/pdf creation
CHAT_OVERRIDE_PATTERNS: tuple[str, ...] = (
    r"\banswer\s+(?:only\s+)?in\s+(?:the\s+)?chat(?:\s+only)?\b",
    r"\bchat\s+only\b",
    r"\bin\s+chat\s+only\b",
    r"\bin\s+(?:the\s+)?chat\b",
    r"\bno\s+pdf\b",
    r"\bdo\s+not\s+(?:make|create|generate|export|download|produce|build|save)\s+(?:a\s+|any\s+)?pdf\b",
    r"\bdon'?t\s+(?:make|create|generate|export|download|produce|build|save)\s+(?:a\s+|any\s+)?pdf\b",
    r"\bno\s+(?:file|document|attachment|artifact)\b",
    r"\bdo\s+not\s+(?:make|create|generate|export|produce|build|save)\s+(?:a\s+|any\s+)?(?:file|document)\b",
    r"\bdon'?t\s+(?:make|create|generate|export|produce|build|save)\s+(?:a\s+|any\s+)?(?:file|document)\b",
    r"\bdo\s+not\s+create\s+a\s+file\b",
    r"\bnever\s+(?:create|make|generate|export|save)\s+(?:a\s+|any\s+)?(?:pdf|file|document)\b",
    r"\btext\s+only\b",
    r"\bplain\s+text\s+only\b",
    r"\bdo\s+not\s+export\b",
    r"\bdon'?t\s+export\b",
    r"\bdisplay\s+directly(?:\s+in\s+chat)?\b",
    r"\bdisplay\s+(?:the\s+)?answer\s+in\s+chat\b",
    r"\bshow\s+(?:the\s+)?(?:answer|response|it)\s+in\s+(?:the\s+)?chat\b",
    r"\bdo\s+not\s+use\s+any\s+other\s+format\b",
    r"\bno\s+other\s+format\b",
    r"\brespond\s+in\s+chat\b",
    r"\boutput\s+in\s+chat\b",
    r"\bdeliver(?:ed)?\s+(?:only\s+)?in\s+chat\b",
    r"\bjust\s+chat\b",
    r"\bwithout\s+(?:creating|making|generating|saving)\s+(?:a\s+|any\s+)?(?:pdf|file|document)\b",
    r"\bpdf\s+created\s*:\s*no\b",
    r"\bno\s+pdf\s+created\b",
    r"\bno\s+file\s+created\b",
    r"\b(?:stay|keep)\s+in\s+chat\b",
    r"\boutput\s*mode\s*:\s*chat\b",
    r"\boutput\s*:\s*chat\b",
    r"\bformat\s*:\s*chat\b",
    r"\bchat\s+format\b",
)

# Reference or discussion of retrieved document text that should NOT trigger document creation
DOCUMENT_REFERENCE_PATTERNS: tuple[str, ...] = (
    r"\b(?:retrieved\s+document|retrieved\s+text|in\s+the\s+(?:retrieved\s+)?document|according\s+to\s+(?:the\s+)?document|document\s+(?:contains|says|mentions|states|includes))\b",
    r"\b(?:quoted|passage|excerpt|source\s+text|uploaded\s+file)\b",
)

# Coding or informational queries about PDF / DOCX / PPTX that should NOT trigger document creation
CODING_OR_INFORMATIONAL_PATTERNS: tuple[str, ...] = (
    r"\b(?:python|javascript|typescript|c\+\+|java|c#|rust|go|php|bash|powershell|script|code|program|library|module|package|api|function|class|method)\b",
    r"\b(?:how\s+(?:to|do|can)|tutorial|guide|explain|describe|what\s+is|difference\s+between|why|parse|read|extract|inspect|view|analyze|render|compress|split|merge)\b",
    r"\b(?:pypdf|pymupdf|fitz|pdfplumber|reportlab|weasyprint|pdfkit)\b",
)

# Affirmative requests to create a document file
# "Write a cover letter for a junior data analyst job at Infosys as a Word document", "Create a 2 lakh car loan EMI table at
# 10.5% for 3 years in Excel" (battery 2026-12-14): a request of any length that starts as one and says which file it wants.
# Anchored at the start, so "how do I make a table in Word?" stays an answer.
_REQUEST_OPENING = (r"^\s*(?:(?:hey|ok|okay|please|kindly|now|also|can\s+you|could\s+you|would\s+you|will\s+you)[\s,]+)*"
                    r"(?:(?:create|make|write|draft|generate|build|produce|prepare|design|type\s+up|put\s+together|set\s+up)\s+|"
                    r"(?:i\s+(?:need|want|would\s+like)|i'd\s+like|give\s+me)\s+)")


def _ends_in_file(file_word: str, guard: str = "") -> str:
    # A decimal point ("10.5%", "B.Tech") is not the end of the sentence.
    return _REQUEST_OPENING + guard + r"(?:[^.?!\n]|(?<=\w)\.(?=\w)){0,180}?\b(?:in|as|into)\s+(?:an?\s+)?" + file_word


_WORD_FILE = (r"(?:(?:ms\s+|microsoft\s+)?word\s+(?:document|file|doc|format)|docx|(?:ms|microsoft)\s+word|"
              r"word(?=\s+(?:for|with|about|on|that|please|file)\b|\s*[.!]?\s*$))")

AFFIRMATIVE_PDF_PATTERNS: tuple[str, ...] = (
    _ends_in_file(r"pdf\b"),
    r"\b(?:create|make|generate|export|save|download|draft|build|produce)\s+(?:(?:me|us)\s+)?(?:a\s+)?(?:new\s+)?pdf\s+(?:file|document|report|presentation)\b",
    r"\b(?:create|make|generate|export|save|download|draft|build|produce)\s+(?:(?:me|us)\s+)?(?:a\s+)?(?:new\s+)?pdf\b",
    r"\b(?:export|save|download|render)(?:\s+(?:this|the\s+response|it))?\s+(?:to|as|into)\s+(?:a\s+)?pdf\b",
    r"\bpdf\s+(?:format|export|download|document)\s+(?:please|requested|only)\b",
    r"^(?:please\s+)?pdf\s*$",
)

AFFIRMATIVE_DOCX_PATTERNS: tuple[str, ...] = (
    r"\b(?:create|make|generate|export|save|download|draft|build|produce)\s+(?:(?:me|us)\s+)?(?:a\s+)?(?:new\s+)?(?:word\s+(?:document|file|doc)|docx|doc\s+file)\b",
    r"\b(?:export|save|download|render)(?:\s+(?:this|the\s+response|it))?\s+(?:to|as|into)\s+(?:a\s+)?(?:word|docx)\b",
    _ends_in_file(_WORD_FILE),
)

# Decks and spreadsheets (owner 2026-12-14): up to three describing words may sit between the verb and the noun
# ("a 10 slide pitch deck", "a simple expense spreadsheet"), but never "my / the / this ...", so "make my presentation
# better" stays an answer. "I need / give me a ..." count too; Excel how-to words (pivot, macro, VLOOKUP) stay answers.
_CREATE_VERB = r"(?:create|make|generate|export|save|download|draft|build|produce|prepare|design|put\s+together|set\s+up)"
_ASK_FOR = r"(?:i\s+(?:need|want|would\s+like)|i'd\s+like|give\s+me|can\s+i\s+(?:get|have)|could\s+i\s+(?:get|have))"
_DESCRIBING = r"(?:(?!(?:my|our|your|the|this|that|these|those|his|her|their|its)\b)[\w&'-]+\s+){0,3}?"
_DECK_WORD = (r"(?:power\s?point(?:\s+(?:presentation|deck|file|slides?))?|presentation|(?:pitch|slide|investor|sales|board|keynote)\s*deck|\d+[-\s]?slides?\s+deck|"
              r"pptx?|slides|slide\s*show)")
_WHAT_IT_IS = r"(?:\s+(?:it|them|this|that|these|those|the\s+(?:response|answer)|(?:this|that|the|these|those|your)\s+(?:table|tables|data|list|response|answer|results?|numbers|summary|plan|outline|notes)))?"
_NOT_DECK = r"(?!\s+(?:tips?|skills?|ideas?\s+for\s+improving|template\s+code))"
AFFIRMATIVE_PPTX_PATTERNS: tuple[str, ...] = (
    r"\b" + _CREATE_VERB + r"\s+(?:(?:me|us)\s+)?(?:an?\s+)?(?:new\s+)?" + _DESCRIBING + _DECK_WORD + r"\b" + _NOT_DECK,
    r"\b" + _ASK_FOR + r"\s+(?:an?\s+)?(?:new\s+)?" + _DESCRIBING + _DECK_WORD + r"\b" + _NOT_DECK,
    r"\b(?:export|save|download|render|turn|put|convert)" + _WHAT_IT_IS + r"\s+(?:to|as|into|in)\s+(?:an?\s+)?(?:powerpoint|presentation|pptx|slides)\b",
    _ends_in_file(r"(?:power\s?point(?:\s+(?:presentation|deck|file|slides?))?|pptx|(?:slide|presentation)\s+deck)\b"),
)

# A spreadsheet the model fills with Markdown tables; spreadsheet_engine adds formulas and a chart (owner 2026-12-14).
_SHEET_WORD = r"(?:excel\s+(?:file|sheet|spreadsheet|workbook|document)|excel|xlsx(?:\s+file)?|spread\s?sheet|workbook)"
_EXCEL_HOW_TO = r"(?![^.?!\n]*\b(?:pivot|macro|vba|formulas?|functions?|vlookup|xlookup|shortcuts?|drop-?downs?|conditional\s+formatting|tips?|template\s+code)\b)"
AFFIRMATIVE_XLSX_PATTERNS: tuple[str, ...] = (
    r"\b" + _CREATE_VERB + r"\s+" + _EXCEL_HOW_TO + r"(?:(?:me|us)\s+)?(?:an?\s+)?(?:new\s+)?" + _DESCRIBING + _SHEET_WORD + r"\b",
    r"\b" + _ASK_FOR + r"\s+" + _EXCEL_HOW_TO + r"(?:an?\s+)?(?:new\s+)?" + _DESCRIBING + _SHEET_WORD + r"\b",
    r"\b" + _CREATE_VERB + r"\s+" + _EXCEL_HOW_TO + r"(?:(?:me|us)\s+)?(?:an?\s+)?" + _DESCRIBING + r"(?:[\w&'-]+\s+)?(?:in|as)\s+(?:an?\s+)?" + _SHEET_WORD + r"\b",
    r"\b(?:export|save|download|render|put|turn|convert)" + _WHAT_IT_IS + r"\s+(?:to|as|into|in)\s+(?:an?\s+)?" + _SHEET_WORD + r"\b",
    _ends_in_file(_SHEET_WORD + r"\b", _EXCEL_HOW_TO),
)
# A request that starts as a request: used when the words also look like a coding or "how to" question.
_AFFIRMATIVE_START = re.compile(
    r"^\s*(?:(?:hey|ok|okay|please|kindly|can\s+you|could\s+you|would\s+you|will\s+you)[\s,]+)*"
    r"(?:" + _CREATE_VERB + r"\s+(?:(?:me|us)\s+)?|" + _ASK_FOR + r"\s+)(?:an?\s+)?(?:new\s+)?" + _DESCRIBING +
    r"(?:pdf|word|docx|" + _DECK_WORD + r"|" + _SHEET_WORD + r")\b", re.I)



# "Export this table to Excel", "turn it into slides", "save the answer above as a PDF": the file is made from the
# previous answer, not written anew (found 2026-12-14: an export of a states table came back as invented energy data).
_BACK_REFERENCE = re.compile(
    r"\b(?:it|them|(?:this|that|these|those)(?!\s+(?:year|month|week|quarter|morning|evening|afternoon|time|season|term|semester|weekend|summer|winter)\b)|"
    r"above|previous|earlier|last\s+(?:answer|response|reply|table|message)|(?:the|your)\s+(?:answer|response|reply|table|tables|data|list|results?|numbers|summary|plan|outline))\b", re.I)


def refers_to_previous_answer(prompt: str) -> bool:
    """True when a short file request points back at what was said before rather than naming a new topic."""
    text = re.sub(r"['\"][^'\"]*['\"]", " ", str(prompt or ""))
    if len(text.split()) > 30:
        return False
    stripped = re.sub(r"\b(?:power\s?point|presentation|slides?|deck|pptx?|excel|xlsx|spread\s?sheet|workbook|sheet|word|docx|pdf|document|file)\b", " ", text, flags=re.I)
    if re.match(r"^\s*(?:please\s+)?(?:export|save|download|convert)\s+(?:(?:as|to|into)\s+)", text, re.I):
        return True  # "export to PDF" names no topic: it is the last answer
    return bool(_BACK_REFERENCE.search(stripped))


def title_from_request(text: str) -> str:
    """'Give me a table of the 5 largest Indian states by area with their capital.' -> '5 largest Indian states by area'."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = re.sub(r"^(?:please\s+)?(?:(?:can|could|would)\s+you\s+)?(?:give\s+me|show\s+me|tell\s+me|make(?:\s+me)?|create|list|"
                  r"what\s+(?:are|is|were)|which\s+are|i\s+(?:need|want))\s+", "", text, flags=re.I)
    text = re.sub(r"^(?:a|an|the)?\s*(?:short\s+|quick\s+|simple\s+)?(?:table|list|comparison|chart|summary|breakdown)\s+(?:of|for|on|about|comparing)\s+", "", text, flags=re.I)
    text = re.sub(r"^(?:of\s+)?(?:the|a|an)\s+|^of\s+", "", text, flags=re.I)
    text = re.split(r"\s+(?:with|including|along\s+with|and\s+their|showing|in\s+a\s+table)\b|[?.!:;,]", text, maxsplit=1, flags=re.I)[0].strip()
    if len(text) > 60:
        text = text[:60].rsplit(" ", 1)[0]
    return (text[:1].upper() + text[1:]) if len(text) >= 3 else ""


def has_markdown_table(text: str) -> bool:
    return bool(re.search(r"^\s*\|.+\|\s*\n\s*\|\s*:?-{2,}", str(text or ""), re.M))

def format_debug_trace(
    model_output_type: str = "text",
    validated_output_type: str = "text",
    output_mode: str = "CHAT",
    backend_response_type: str = "chat_message",
    http_content_type: str = "application/json",
    frontend_message_type: str = "text",
    artifact_created: bool = False,
    pdf_created: bool = False,
    function_that_created_pdf: str = "none",
    reason: str = "",
) -> str:
    """Format structured debug trace across the model-to-UI response pipeline."""
    return (
        f"\nMODEL OUTPUT TYPE: {model_output_type}\n"
        f"VALIDATED OUTPUT TYPE: {validated_output_type}\n"
        f"OUTPUT MODE: {output_mode}\n"
        f"BACKEND RESPONSE TYPE: {backend_response_type}\n"
        f"HTTP CONTENT TYPE: {http_content_type}\n"
        f"FRONTEND MESSAGE TYPE: {frontend_message_type}\n"
        f"ARTIFACT CREATED: {str(artifact_created).lower()}\n"
        f"PDF CREATED: {str(pdf_created).lower()}\n"
        f"FUNCTION THAT CREATED PDF: {function_that_created_pdf}\n"
        f"REASON: {reason}"
    )


def _rule_format(low: str, with_reason: bool = False):
    """The file the phrasing rules see in a lower-cased message ('' when none), without the chat-only overrides."""
    low = (low or '').strip().lower()
    # Check if prompt is discussing or querying a retrieved document
    is_doc_reference = any(re.search(pat, low, re.I) for pat in DOCUMENT_REFERENCE_PATTERNS)
    is_coding_info = any(re.search(pat, low, re.I) for pat in CODING_OR_INFORMATIONAL_PATTERNS)
    # Strip quoted substrings to prevent quoted mentions (e.g. 'create PDF') from triggering file creation
    unquoted = re.sub(r"['\"][^'\"]*['\"]", " ", low)
    formats = (
        ('.pdf', AFFIRMATIVE_PDF_PATTERNS, 'affirmative_pdf'),
        ('.docx', AFFIRMATIVE_DOCX_PATTERNS, 'affirmative_docx'),
        ('.pptx', AFFIRMATIVE_PPTX_PATTERNS, 'affirmative_pptx'),
        ('.xlsx', AFFIRMATIVE_XLSX_PATTERNS, 'affirmative_xlsx'),
    )
    for ext, patterns, reason_prefix in formats:
        for pat in patterns:
            # Must match in unquoted text so quoted phrases from documents do not trigger export
            if re.search(pat, unquoted, re.I):
                if (is_coding_info or is_doc_reference) and not _AFFIRMATIVE_START.match(low):
                    continue  # asking about coding/parsing/info or a retrieved document: only a request that starts as one
                return (ext, f'{reason_prefix}: {pat}') if with_reason else ext
    return ('', '') if with_reason else ''


def resolve_output_mode(prompt: str, has_attachment: bool = False) -> tuple[OutputMode, str, str]:
    """Resolve whether the response should be output directly in chat or saved as a document.

    Returns (output_mode, format_extension, reason) where output_mode is an OutputMode enum.
    Default is ALWAYS OutputMode.CHAT. Negative user instructions always override any file triggers.
    """
    if has_attachment:
        return OutputMode.CHAT, '', 'attachment_present'
    low = (prompt or '').strip().lower()
    if not low:
        return OutputMode.CHAT, '', 'empty_prompt'

    # Check negative overrides first: explicit negative instruction always wins
    for pat in CHAT_OVERRIDE_PATTERNS:
        if re.search(pat, low, re.I):
            return OutputMode.CHAT, '', f'negative_override: {pat}'

    ext, reason = _rule_format(low, with_reason=True)
    if not ext:
        # Any other wording of a file request: typos ("exel"), Hinglish ("PPT bana do"), Hindi ("PDF बनाओ"), a noun phrase
        # that ends by naming the file ("Monthly revenue with MoM change in Excel"). intelligence eval 2026-12-14.
        from intent_router import grammar_format
        ext = grammar_format(prompt)
        reason = 'grammar'
    if ext:
        return (OutputMode.PDF_EXPORT if ext == '.pdf' else OutputMode.FILE_EXPORT), ext, reason
    return OutputMode.CHAT, '', 'default_chat'


def requested_document_format(prompt: str, has_attachment: bool = False) -> str:
    """Return a requested output format only for an explicit file-creation task."""
    mode, ext, _ = resolve_output_mode(prompt, has_attachment)
    return ext if mode in (OutputMode.PDF_EXPORT, OutputMode.FILE_EXPORT) else ""


def assistant_document_attachment_allowed(prompt: str, source_attachment: str = "") -> bool:
    """Only display a saved document for an explicit export or edit request.

    This also hides stale PDF paths written by older releases after a chat answer.
    The saved file is left untouched; the decision affects presentation only.
    """
    mode, extension, _ = resolve_output_mode(prompt)
    if mode != OutputMode.CHAT and extension:
        return True
    if not source_attachment or not is_document(source_attachment):
        return False
    edit_intent = bool(re.search(
        r"\b(edit|rewrite|improve|correct|polish|fix|change|replace|remove|delete|update|rename|redact|shorten|expand|rephrase|convert|add(?!\s+up)|insert|append|highlight|rotate|extract|split|merge|combine|compress|shrink|watermark|number|reorder|reverse|move|stamp)\b",
        prompt or "", re.I,
    ) or re.search(r"\b(make|turn)\s+(?:the|this|it|my|a)\b", prompt or "", re.I))
    return edit_intent and not any(re.search(pattern, prompt or "", re.I) for pattern in CHAT_OVERRIDE_PATTERNS)


# Markdown a Word or PDF file must not show as written (intelligence eval 2026-12-14: "Regards,<br>Arjun",
# "[My portfolio](https://...)", "> Note", "#### The Ganga", "__Yamuna__", "***Exam tip:***" were printed with their marks).
def _tidy_markdown(markdown: str) -> str:
    from spreadsheet_engine import pipe_tables
    out, in_code = [], False
    for line in pipe_tables(markdown).split("\n"):
        if line.strip().startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            out.append(line)
            continue
        table = line.lstrip().startswith("|")
        line = re.sub(r"<br\s*/?>", "; " if table else "\n", line, flags=re.I)
        line = re.sub(r"</?(?:b|strong)>", "**", line, flags=re.I)
        line = re.sub(r"</?(?:i|em)>", "*", line, flags=re.I)
        line = re.sub(r"</?(?:u|span|div|p|small|sup|sub|mark|font|center)\b[^>]*>", "", line, flags=re.I)
        line = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"\[([^\]]+)\]\(((?:https?://|mailto:|www\.)[^)\s]+)\)",
                      lambda m: m.group(2) if m.group(1).strip() in (m.group(2), m.group(2).split(":", 1)[-1].lstrip("/")) else f"{m.group(1)} ({m.group(2)})", line)
        line = re.sub(r"^(\s*)(?:>\s?)+", r"\1", line)
        line = re.sub(r"^(\s*)#{4,6}\s+", r"\1### ", line)
        line = re.sub(r"^(\s*(?:[-*+]|\d+[.)])\s+)\[([ xX])\]\s+", lambda m: m.group(1) + ("\u2611 " if m.group(2).strip() else "\u2610 "), line)
        line = re.sub(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*", r"**\1**", line)
        # "__Yamuna__" is bold; "__init__" is a name in code and stays.
        line = re.sub(r"(?<![\w_])__(?=[^\s_])(.+?)(?<=[^\s_])__(?![\w_])",
                      lambda m: m.group(0) if re.fullmatch(r"[a-z0-9_]+", m.group(1)) else f"**{m.group(1)}**", line)
        line = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"\1", line)
        out.extend(line.split("\n"))
    return "\n".join(out)


def _table_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _document_blocks(markdown: str) -> list[tuple[str, str]]:
    """Parse model-authored Markdown into a small, predictable layout vocabulary.
    A Markdown table is one ("table", rows) block and each code line a ("code", line) block, so neither is printed with its marks."""
    result = []
    in_code = False
    for raw in markdown.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            result.append(("code", raw.rstrip()))
            continue
        if line.startswith("|") and line.count("|") >= 2:
            if result and result[-1][0] == "table":
                result[-1] = ("table", result[-1][1] + "\n" + line)
            else:
                result.append(("table", line))
            continue
        if not line:
            if result and result[-1] != ("space", ""):
                result.append(("space", ""))
            continue
        if re.fullmatch(r"[-_*]{3,}", line):
            result.append(("space", ""))
            continue
        match = re.match(r"^(#{1,3})\s+(.+)$", line)
        if match:
            result.append(("title" if len(match.group(1)) == 1 else "heading", match.group(2).strip()))
            continue
        match = re.match(r"^(?:[-*•]|\d+[.)])\s+(.+)$", line)
        if match:
            result.append(("bullet", match.group(1).strip()))
        else:
            result.append(("body", line if not in_code else raw.rstrip()))
    return result


def _created_file_path(title: str, extension: str, output_dir: str | Path) -> Path:
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    # Vowel signs of Hindi, Tamil, ... are marks, not letters: kept, or "योग" would be saved as "य_ग".
    import unicodedata
    kept = "".join(c if c.isalnum() or c in "_-" or unicodedata.category(c) in ("Mn", "Mc") else "_" for c in unicodedata.normalize("NFC", title))
    stem = re.sub(r"_+", "_", kept).strip("_")[:60] or "document"
    return folder / f"{stem}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}{extension}"


def literal_document_request(prompt: str, extension: str) -> dict | None:
    """Recognize explicit literal-body exports, not open-ended writing requests.

    Everything after the marked colon is user data. Never ask a language model
    to expand text the user explicitly supplied verbatim. Ambiguous requests
    retain the normal authoring path; presentations require their slide layout.
    """
    if extension not in {'.pdf', '.docx'} or resolve_output_mode(prompt)[0] == OutputMode.CHAT:
        return None
    match = re.search(
        r'\b(?:exactly|verbatim)\s+(?:this|the following)\s+(?:sentence|text|content)'
        r'(?:\s+(?:in|as)\s+(?:its|the|document\'s)\s+body)?\s*:\s*(.+)\Z',
        prompt, re.I | re.S,
    )
    if not match or not match[1].strip() or len(match[1]) > 100_000:
        return None
    prefix = prompt[:match.start()]
    title = re.search(r'\btitled\s+(.+?)\s+(?:with|and|containing)\s*$', prefix, re.I)
    # Without an unambiguous title/body boundary, let ordinary authoring handle
    # the request rather than silently guessing where the user's title ends.
    if not title or len(title[1]) > 160 or '\n' in title[1]:
        return None
    return {'title':title[1].strip().strip('"“”'), 'body':match[1].strip()}


def create_document_from_markdown(markdown: str, extension: str, output_dir: str | Path, output_mode: OutputMode | str = OutputMode.PDF_EXPORT, *, literal_content: dict | None = None, min_chars: int = 40, request: str = "") -> tuple[str, str]:
    """Create and re-read a local PDF, DOCX, or PPTX from GPT-authored text. request (the user's words) picks a slide theme."""
    if output_mode == OutputMode.CHAT or str(output_mode).upper() == "CHAT":
        pdf_created = False
        assert not pdf_created, "Hard assertion failed: PDF creation attempted while output_mode is CHAT"
        raise ValueError("Cannot create document: output_mode is CHAT")

    if extension not in {".pdf", ".docx", ".pptx", ".xlsx"}:
        raise ValueError("Create a PDF, Word document, PowerPoint presentation, or Excel workbook.")
    if literal_content is not None:
        if extension not in {'.pdf', '.docx'}:
            raise ValueError('Literal-body output supports PDF and Word documents.')
        if set(literal_content) != {'title','body'} or not all(isinstance(v,str) and v.strip() for v in literal_content.values()):
            raise ValueError('Literal document content requires a nonempty title and body.')
        blocks = [('title',literal_content['title']),('body',literal_content['body'])]
    else:
        blocks = _document_blocks(_tidy_markdown(markdown) if extension in (".pdf", ".docx") else markdown)
    meaningful = [(kind, value) for kind, value in blocks if kind != "space" and value]
    # min_chars guards documents the model writes; an answer the user chose to save passes min_chars=1.
    if not meaningful or (literal_content is None and sum(len(value) for _, value in meaningful) < min_chars):
        raise ValueError("The local chat model did not produce enough document content to save safely.")
    title = next((value for kind, value in meaningful if kind == "title"),
                 next((value for kind, value in meaningful if not value.lstrip().startswith("|")), "Table"))  # never a table row
    if title == "Table" and not any(value == "Table" for _, value in meaningful) and extension in (".pdf", ".docx"):
        blocks = [("title", title)] + blocks  # a bare table gets the heading its file is named after
    target = _created_file_path(title, extension, output_dir)
    try:
        if extension == ".xlsx":
            import spreadsheet_engine
            workbook = spreadsheet_engine.create_workbook(markdown, target, title)  # formulas, chart, read back
        elif extension == ".docx":
            _create_docx(target, blocks, inline=literal_content is None)
        elif extension == ".pptx":
            try:
                import slide_deck
                slide_deck.create_deck(markdown, target, request)  # layouts, theme, text fit, charts (owner 2026-12-14)
            except Exception:
                logger.warning("Slide layouts failed; saving the plain layout instead", exc_info=True)
                target.unlink(missing_ok=True)
                _create_pptx(target, blocks)
        else:
            _create_pdf(target, blocks if literal_content is not None else [(k, _plain_inline(v)) for k, v in blocks])
        extracted, meta = extract_document(target)
        if not target.is_file() or target.stat().st_size < 500 or (literal_content is None and len(extracted.strip()) < min(35, max(1, min_chars))):
            raise ValueError("The generated document failed its saved-file verification.")
        if literal_content is not None:
            expected = ' '.join((literal_content['title']+' '+literal_content['body']).split())
            if ' '.join(extracted.split()) != expected:
                raise ValueError('The saved document did not preserve the exact requested title and body.')
        if not _title_found(title if literal_content is not None else _plain_inline(title), extracted):
            raise ValueError("The saved document does not contain its requested title.")
        if extension == ".xlsx":
            parts = [f"{s['name']} ({s['rows']} rows{', totals' if s['totals'] else ''}{', ' + s['chart'] + ' chart' if s['chart'] else ''})" for s in workbook["sheets"]]
            return str(target), f"Created {target.name}: " + "; ".join(parts) + "."
        amount = meta.get("slides", meta.get("pages", 1))
        unit = "slide" if extension == ".pptx" else "page"
        return str(target), f"Created {target.name} ({amount} {unit}{'' if amount == 1 else 's'})."
    except Exception:
        target.unlink(missing_ok=True)
        raise


# **bold**, *italic*, `code` inside a line (battery 2026-12-14: a cover letter printed "**Re: Application ...**" with its stars).
_INLINE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])|`([^`\n]+)`")


def _inline_runs(text: str) -> list[tuple[str, bool, bool]]:
    """'I am **very** keen' -> [('I am ', False, False), ('very', True, False), (' keen', False, False)]."""
    runs, last = [], 0
    for match in _INLINE.finditer(str(text)):
        if match.start() > last:
            runs.append((text[last:match.start()], False, False))
        bold, italic, code = match.groups()  # "__x__" is left alone: __init__ is code, not bold
        runs.append((bold or italic or code, bool(bold), bool(italic)))
        last = match.end()
    if last < len(text):
        runs.append((text[last:], False, False))
    return [r for r in runs if r[0]] or [(str(text), False, False)]


def _plain_inline(text: str) -> str:
    return "".join(part for part, _, _ in _inline_runs(text))


def _create_docx(target: Path, blocks: list[tuple[str, str]], inline: bool = False) -> None:
    from docx import Document
    from docx.shared import Inches, Pt
    document = Document()
    section = document.sections[0]
    section.top_margin = section.bottom_margin = Inches(0.8)
    section.left_margin = section.right_margin = Inches(0.9)
    normal = document.styles["Normal"]
    normal.font.name = "Aptos"
    normal.font.size = Pt(11)
    for kind, value in blocks:
        if kind == "space":
            continue
        if kind in ("title", "heading"):
            document.add_heading(_plain_inline(value) if inline else value,
                                 level=2 if kind == "heading" else 0 if not document.paragraphs else 1)
        elif kind == "table":
            rows = [_table_cells(line) for line in value.split("\n") if not re.fullmatch(r"[\s|:\-]+", line)]
            width = max((len(r) for r in rows), default=0)
            if not rows or not width:
                continue
            table = document.add_table(rows=len(rows), cols=width)
            table.style = "Table Grid"
            for r, cells in enumerate(rows):
                for c in range(width):
                    paragraph = table.cell(r, c).paragraphs[0]
                    for part, bold, italic in _inline_runs(cells[c] if c < len(cells) else "") if (c < len(cells) and cells[c]) else []:
                        run = paragraph.add_run(part)
                        run.bold, run.italic = (bold or r == 0) or None, italic or None
            document.add_paragraph()
        elif kind == "code":
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_after = Pt(0)
            run = paragraph.add_run(value or " ")
            run.font.name, run.font.size = "Consolas", Pt(9.5)
        elif not inline:
            document.add_paragraph(value, style="List Bullet" if kind == "bullet" else None)
        else:
            paragraph = document.add_paragraph(style="List Bullet" if kind == "bullet" else None)
            for part, bold, italic in _inline_runs(value):
                run = paragraph.add_run(part)
                run.bold, run.italic = bold or None, italic or None
    document.save(target)


def _create_pdf(target: Path, blocks: list[tuple[str, str]]) -> None:
    import pymupdf
    doc = pymupdf.open()
    try:
        _create_pdf_into(doc, target, blocks)
    finally:
        if not doc.is_closed:
            doc.close()


def _title_found(title: str, extracted: str) -> bool:
    """The title is in the saved text. Shaped scripts (Hindi, Tamil, ...) and emoji do not read back letter for letter
    from a PDF, so for such titles their Latin words and digits are what is checked."""
    # A PDF reads "-5" back with a soft hyphen (U+00AD), dashes as other dash characters and ";" as the look-alike U+037E.
    import unicodedata
    norm = lambda text: " ".join(re.sub("[\u00ad\u2010\u2011\u2212]", "-", unicodedata.normalize("NFKC", str(text))).split()).casefold()  # noqa: E731
    wanted, have = norm(title[:40]), norm(extracted)
    if wanted in have:
        return True
    if all(ord(c) < 0x250 or 0x2000 <= ord(c) <= 0x20CF for c in wanted):
        return False
    return bool(have.strip()) and all(word in have for word in re.findall(r"[a-z0-9]{2,}", wanted))


def _create_pdf_into(doc, target: Path, blocks: list[tuple[str, str]]) -> None:
    import pymupdf
    page = None
    y = 0.0
    page_width, page_height, margin = 595.0, 842.0, 52.0
    font_path = Path(r"C:\Windows\Fonts\arial.ttf")
    bold_path = Path(r"C:\Windows\Fonts\arialbd.ttf")
    font_regular = pymupdf.Font(fontfile=str(font_path)) if font_path.is_file() else pymupdf.Font(fontname="helv")
    font_bold = pymupdf.Font(fontfile=str(bold_path)) if bold_path.is_file() else pymupdf.Font(fontname="hebo")

    def new_page():
        nonlocal page, y
        page = doc.new_page(width=page_width, height=page_height)
        if font_path.is_file():
            page.insert_font(fontname="DocRegular", fontfile=str(font_path))
        if bold_path.is_file():
            page.insert_font(fontname="DocBold", fontfile=str(bold_path))
        y = margin

    def wrap(value: str, font, size: float, width: float) -> list[str]:
        words = value.split()
        lines, line = [], ""
        for word in words:
            candidate = f"{line} {word}" if line else word
            if line and font.text_length(candidate, fontsize=size) > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        if line:
            lines.append(line)
        return lines or [""]

    new_page()

    def put_table(value: str) -> None:
        # A table drawn as a table: HTML box rows, the header repeated on every page it runs onto.
        nonlocal y
        rows = [[html.escape(_plain_inline(c), quote=False).replace("&amp;", "&amp;<span></span>") for c in _table_cells(line)]
                for line in value.split("\n") if not re.fullmatch(r"[\s|:\-]+", line)]
        if not rows:
            return
        head, body = rows[0], rows[1:] or []
        css = ("table{border-collapse:collapse;width:100%}td,th{border:0.6pt solid #9aa3b2;padding:2pt 4pt;"
               "font-family:sans-serif;font-size:9.5pt;color:#29303d;text-align:left;vertical-align:top}th{background-color:#e8ecf3}")

        def markup(part):
            return "<table><tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr>" + "".join(
                "<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in part) + "</table>"

        def fits(part, rect):
            more, _ = pymupdf.Story(html=markup(part), user_css=css).place(rect)
            return not more

        start = 0
        while True:
            if y > page_height - margin - 40:
                new_page()
            box = pymupdf.Rect(margin, y, page_width - margin, page_height - margin)
            low, high = 0, len(body) - start  # the most rows that fit below (binary search on a measured layout)
            while low < high:
                middle = (low + high + 1) // 2
                if fits(body[start:start + middle], box):
                    low = middle
                else:
                    high = middle - 1
            if low == 0 and y > margin + 1:
                new_page()
                continue
            count = max(1, low)
            spare, _ = page.insert_htmlbox(box, markup(body[start:start + count]), css=css, scale_low=1 if low else 0)
            y = box.y0 + (box.height - max(spare, 0)) + 10
            start += count
            if start >= len(body):
                return
            new_page()

    for kind, value in blocks:
        if kind == "space":
            y += 7
            continue
        if kind == "table":
            put_table(value)
            continue
        if kind == "code":
            if y + 13 > page_height - margin:
                new_page()
            text = value.expandtabs(4) or " "
            size = 9.5
            while size > 6 and pymupdf.get_text_length(text, fontname="cour", fontsize=size) > page_width - 2 * margin - 8:
                size -= 0.5
            if all(ord(c) < 256 for c in text):
                page.insert_text(pymupdf.Point(margin + 8, y), text, fontsize=size, fontname="cour", color=(0.16, 0.19, 0.24))
                y += 13
                continue
            kind = "body"  # code with letters beyond Latin-1 is written by the shaped-text path below
        size = 21 if kind == "title" else 15 if kind == "heading" else 11
        advance = size * 1.38
        font = font_bold if kind in {"title", "heading"} else font_regular
        font_name = ("DocBold" if bold_path.is_file() else "hebo") if kind in {"title", "heading"} else ("DocRegular" if font_path.is_file() else "helv")
        indent = 15 if kind == "bullet" else 0
        if any(not c.isspace() and not font.has_glyph(ord(c)) for c in value):
            # Hindi, Tamil, Japanese, emoji...: Arial has no such letters (they were dropped and the file refused).
            # PyMuPDF's HTML box shapes the text and takes the letters from the Noto fonts built into it (offline).
            color = "#17213a" if kind in {"title", "heading"} else "#29303d"
            # MuPDF's HTML decodes entities twice ("&amp;amp;" came out as "&"): the empty span keeps a written "&amp;" as it is.
            markup = (f"<p style='margin:0;font-family:sans-serif;font-size:{size}pt;line-height:1.3;color:{color};"
                    f"font-weight:{'bold' if kind in {'title', 'heading'} else 'normal'}'>{html.escape(value).replace('&amp;', '&amp;<span></span>')}</p>")
            for attempt in range(3):
                if y + advance > page_height - margin:
                    new_page()
                box = pymupdf.Rect(margin + indent, y - size, page_width - margin, page_height - margin)
                spare, _ = page.insert_htmlbox(box, markup, scale_low=1 if attempt < 2 else 0)
                if spare >= 0:
                    break
                new_page()  # did not fit below: a fresh page (a whole page too small: shrunk on the last try)
            if kind == "bullet":
                page.draw_circle(pymupdf.Point(margin + 4, box.y0 + size - 4), 2.1, color=(0.18, 0.4, 0.75), fill=(0.18, 0.4, 0.75))
            y = box.y0 + (box.height - max(spare, 0)) + size + 2
            if kind in {"title", "heading"}:
                y += 6
            continue
        lines = wrap(value, font, size, page_width - 2 * margin - indent)
        for number, line in enumerate(lines):
            if y + advance > page_height - margin:
                new_page()
            if kind == "bullet" and number == 0:
                page.draw_circle(pymupdf.Point(margin + 4, y - 4), 2.1, color=(0.18, 0.4, 0.75), fill=(0.18, 0.4, 0.75))
            page.insert_text(pymupdf.Point(margin + indent, y), line, fontsize=size, fontname=font_name,
                             color=(0.09, 0.13, 0.2) if kind in {"title", "heading"} else (0.16, 0.19, 0.24))
            y += advance
        if kind in {"title", "heading"}:
            y += 6
    doc.save(target, garbage=3, deflate=True)


def _create_pptx(target: Path, blocks: list[tuple[str, str]]) -> None:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt
    presentation = Presentation()
    presentation.slide_width, presentation.slide_height = Inches(13.333), Inches(7.5)
    slides = []
    title, body = "", []
    deck_title=""
    explicit_subslides=any(kind=='heading' and re.match(r'^slide\s+\d+\b',value,re.I) for kind,value in blocks)
    for kind, value in blocks:
        slide_heading=kind=='title' or (kind=='heading' and explicit_subslides and re.match(r'^slide\s+\d+\b',value,re.I))
        if slide_heading and title:
            # A deck-level title followed by explicit numbered slide headings
            # is metadata, not an extra empty slide. Preserve meaningful intro.
            if body or not explicit_subslides:slides.append((title, body))
            elif not deck_title:deck_title=title
            title, body = value, []
        elif slide_heading:
            title = value
        elif kind == "table":
            body.extend(line for line in value.split("\n") if not re.fullmatch(r"[\s|:\-]+", line))
        elif kind != "space":
            body.append(value)
    if title or body:
        slides.append((title or "Presentation", body))
    # A model may supply one heading and a long outline. Paginate it rather
    # than allowing the slide text to run beyond the canvas.
    paginated = []
    for slide_title, items in slides:
        for start in range(0, max(1, len(items)), 6):
            paginated.append((slide_title if start == 0 else f"{slide_title} (cont.)", items[start:start + 6]))
    presentation.core_properties.title=(deck_title or (paginated[0][0] if paginated else 'Presentation'))[:250]
    for slide_index,(slide_title, items) in enumerate(paginated[:40]):
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(10, 17, 29)
        heading = slide.shapes.add_textbox(Inches(0.8), Inches(0.62), Inches(11.8), Inches(1.0)).text_frame
        heading.text = f'{deck_title} — {slide_title}' if slide_index==0 and deck_title else slide_title
        heading.paragraphs[0].font.size = Pt(30)
        heading.paragraphs[0].font.bold = True
        heading.paragraphs[0].font.color.rgb = RGBColor(245, 248, 252)
        body_frame = slide.shapes.add_textbox(Inches(1.05), Inches(2.0), Inches(11.15), Inches(4.8)).text_frame
        body_frame.word_wrap = True
        for index, item in enumerate(items):
            paragraph = body_frame.paragraphs[0] if index == 0 else body_frame.add_paragraph()
            paragraph.text = item
            paragraph.font.size = Pt(22 if len(item) < 150 else 18)
            paragraph.font.color.rgb = RGBColor(222, 232, 246)
            paragraph.space_after = Pt(16)
    presentation.save(target)


def export_conversations(records: list[dict], destination: str | Path, include_attachments=False):
    """Explicit local export. Write atomically; attachment originals are never altered."""
    import json
    import os
    import tempfile
    target=Path(destination)
    extension=target.suffix.lower()
    if extension not in {'.md','.txt','.json','.pdf','.zip'}:raise ValueError('Choose Markdown, TXT, JSON, PDF or ZIP.')
    from research_evidence import cited_source_list
    def markdown(chat):
        rows=[f"# {chat['title']}", 'Exported locally from Offline Studio.']
        for message in chat['messages']:
            rows += ['\n## '+('User' if message['role']=='user' else 'Offline Studio'),message['content']]
            cited=cited_source_list(message.get('metrics'))
            if cited:rows.append('Sources:\n\n'+cited)
            if message.get('attachments'):
                rows.append('Attachments: '+', '.join(Path(p).name for p in message['attachments']))
        return '\n\n'.join(rows)
    with tempfile.TemporaryDirectory(prefix='offline-gpt-export-',dir=target.parent) as folder:
        temp=Path(folder)/target.name
        if extension=='.zip':
            with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('conversations.json',json.dumps(records,ensure_ascii=False,indent=2))
                for index,chat in enumerate(records,1):
                    archive.writestr(f"{index:03d}-conversation.md",markdown(chat))
                    if include_attachments:
                        seen=set()
                        for message in chat['messages']:
                            for raw in message.get('attachments',[]):
                                source=Path(raw)
                                if source.is_file() and str(source.resolve()) not in seen:
                                    seen.add(str(source.resolve()))
                                    archive.write(source,f"attachments/{index:03d}/{len(seen):03d}-{source.name}")
        elif extension=='.json':temp.write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
        elif extension=='.pdf':
            created,_=create_document_from_markdown('\n\n---\n\n'.join(markdown(c) for c in records),'.pdf',folder)
            Path(created).replace(temp)
        else:
            body='\n\n---\n\n'.join(markdown(c) for c in records)
            if extension=='.txt':body=re.sub(r'(?m)^#{1,6}\s*','',body)
            temp.write_text(body,encoding='utf-8')
        os.replace(temp,target)
    return str(target)


# ---------------------------------------------------------------------------
# Structural edits, page tools and conversions (2026-11-14).
# Deterministic code does all file work. The chat model only chooses targets
# and writes new wording; every result is re-opened and verified before use.
# ---------------------------------------------------------------------------

_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
             "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10}
_COUNT_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10}
_TEXT_OPERATIONS = {"insert_after", "append", "delete", "redact", "highlight", "rewrite_section"}
_CONVERT_WORDS = {"pdf": ".pdf", "word": ".docx", "docx": ".docx", "doc": ".docx", "plain text": ".txt",
                  "text": ".txt", "txt": ".txt", "markdown": ".md", "md": ".md", "html": ".html", "web page": ".html"}
_FORMAT_NAMES = {".pdf": "PDF", ".docx": "Word document", ".txt": "text file", ".md": "Markdown file",
                 ".html": "web page", ".pptx": "PowerPoint file", ".xlsx": "Excel file", ".csv": "CSV file"}
_EMAIL_PATTERN = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
_PHONE_PATTERN = r"(?<![\w])(?:\+?\d[\d ()-]{7,}\d)(?![\w])"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _normalized(text: str) -> str:
    return " ".join(str(text or "").split())


def parse_page_list(text: str, page_count: int) -> list[int]:
    """Pages a request names, 1-based, in the order given: "page 2", "pages 1-3 and 5", "the last page"."""
    low = " ".join(str(text).lower().split())
    pages: list[int] = []

    def add(number: int) -> None:
        if number not in pages:
            pages.append(number)

    words = "|".join(_COUNT_WORDS)
    for edge, match in ((m.group(1), m) for m in re.finditer(rf"\b(first|last)\s+(\d+|{words})\s+pages\b", low)):
        amount = int(match.group(2)) if match.group(2).isdigit() else _COUNT_WORDS[match.group(2)]
        span = range(1, min(amount, page_count) + 1) if edge == "first" else range(max(1, page_count - amount + 1), page_count + 1)
        for number in span:
            add(number)
    for word, number in _ORDINALS.items():
        if re.search(rf"\b{word}\s+page\b", low):
            add(number)
    if re.search(r"\blast\s+page\b", low):
        add(page_count)
    item = r"\d+(?:\s*(?:-|–|to|through)\s*\d+)?"
    for match in re.finditer(rf"\bpages?\s+({item}(?:\s*(?:,|and|&)\s*{item})*)", low):
        for part in re.split(r"\s*(?:,|and|&)\s*", match.group(1)):
            bounds = re.match(r"(\d+)\s*(?:-|–|to|through)\s*(\d+)", part)
            if bounds:
                start, end = sorted((int(bounds.group(1)), int(bounds.group(2))))
                # Never expand beyond one page past the end: an out-of-range request is rejected below.
                span = range(start, min(end, page_count + 1) + 1) if start <= page_count + 1 else (start,)
                for number in span:
                    add(number)
            elif part.strip().isdigit():
                add(int(part))
    for number in pages:
        if number < 1 or number > page_count:
            raise ValueError(f"Page {number} is outside this PDF; it has {_plural(page_count, 'page')}.")
    return pages


def _watermark_text(prompt: str) -> str:
    quoted = re.search(r"[\"“'‘]([^\"”'’]{1,40})[\"”'’]", prompt)
    if quoted:
        return quoted.group(1).strip()
    named = re.search(r"\bwatermark\s+(?:that\s+)?(?:saying|reading|says|reads|with(?:\s+the\s+(?:text|word))?|of)\s+([A-Za-z0-9][A-Za-z0-9 &\-]{1,38}?)\s*(?:[.!?,]|\bon\b|\bto\b|$)", prompt, re.I)
    if named:
        return named.group(1).strip()
    before = re.search(r"\b([A-Z][A-Z0-9&\-]{2,}(?:\s+[A-Z][A-Z0-9&\-]{1,}){0,3})\s+watermark\b", prompt)
    if before:
        return before.group(1).strip()
    common = re.search(r"\b(confidential|draft|sample|internal|copy|approved|paid|void|do not copy)\s+watermark\b", prompt, re.I)
    return common.group(1).upper() if common else ""


def parse_document_command(prompt: str, path: str | Path, page_count: int = 0, extra_paths=()) -> dict | None:
    """Recognize whole-file operations (convert, pages, merge, watermark, numbers, compress, redact).

    These never need the chat model: the request names the operation and its
    parameters, and code performs it exactly. Returns None for anything else.
    """
    text = " ".join(str(prompt or "").split())
    low = text.lower()
    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        import pdf_editor  # a photo, signature, stamp or logo attached beside the PDF goes onto a page
        placed = pdf_editor.place_command(str(prompt or ""), extra_paths, page_count)
        if placed:
            return placed
        import pdf_forms  # fill a PDF's own form fields, or list them (owner 2026-12-14); flat forms by their labels
        form = pdf_forms.form_command(str(prompt or ""), path)
        if form:
            return form
    # "How do I rotate a page?" is a question to answer, not an instruction to act on.
    if re.match(r"^(?:how|why|what|when|where|which|who|is|are|does|do|explain|tell me)\b", low) and not re.search(r"\b(?:can|could|would|will)\s+you\b", low):
        return None
    fill =r"(?:\s+(?:it|this|that|the|my|a|an|attached|whole|entire|document|doc|file|pdf|word|docx|report|letter|invoice|one))*"
    target_words = "|".join(sorted(_CONVERT_WORDS, key=len, reverse=True))
    convert = (re.search(rf"\b(?:convert|export|save|turn|change|make|transform){fill}\s+(?:in)?(?:to|as|into)\s+(?:an?\s+)?({target_words})\b", low)
               or re.search(rf"\b(?:give\s+me|make|create|need|want)\s+(?:an?\s+)?({target_words})\s+(?:version|copy|file)\s+of\b", low))
    if convert and not re.search(r"\b(?:translate|summar|rewrite)", low):
        target = _CONVERT_WORDS[convert.group(1)]
        if target == suffix:
            raise ValueError(f"This file is already a {_FORMAT_NAMES.get(suffix, suffix)}.")
        return {"command": "convert", "target": target}
    others = [str(item) for item in extra_paths or () if str(item) and Path(str(item)).resolve() != Path(path).resolve()]
    if re.search(r"\b(?:merge|combine|join|append)\b", low) and others and all(Path(item).suffix.lower() == ".pdf" for item in [str(path), *others]):
        return {"command": "merge", "paths": [str(path), *others]}
    if suffix == ".pdf" and page_count:
        if re.search(r"\bsplit\b", low):
            after = re.search(r"\b(?:after|at|from)\s+page\s+(\d+)\b", low)
            if after:
                cut = int(after.group(1))
                if not 1 <= cut < page_count:
                    raise ValueError(f"Choose a split point between page 1 and page {page_count - 1}.")
                return {"command": "split", "groups": [list(range(1, cut + 1)), list(range(cut + 1, page_count + 1))]}
            return {"command": "split", "groups": [[number] for number in range(1, page_count + 1)]}
        if re.search(r"\b(?:delete|remove|drop)\b[^.]{0,20}\bblank\s+pages?\b", low):
            return {"command": "remove_blank_pages"}
        if re.search(r"\breverse\b[^.]{0,30}\b(?:order|pages)\b", low):
            return {"command": "reverse"}
        move = re.search(r"\bmove\s+(?:the\s+)?(?:page\s+(\d+)|(last|first)\s+page)\s+(?:to\s+(?:the\s+)?(front|start|beginning|top|end|back|bottom)|(before|after)\s+page\s+(\d+)|to\s+(?:position\s+|page\s+)?(\d+))", low)
        if move:
            source = int(move.group(1)) if move.group(1) else (page_count if move.group(2) == "last" else 1)
            if move.group(3):
                destination = 1 if move.group(3) in {"front", "start", "beginning", "top"} else page_count
            elif move.group(4):
                other = int(move.group(5))
                destination = other if move.group(4) == "before" else other + 1
                destination = destination - 1 if destination > source else destination
            else:
                destination = int(move.group(6))
            for number in (source, destination):
                if number < 1 or number > page_count:
                    raise ValueError(f"Page {number} is outside this PDF; it has {_plural(page_count, 'page')}.")
            return {"command": "move_page", "source": source, "destination": destination}
        if re.search(r"\brotate\b", low):
            degrees = 180 if re.search(r"\b180\b|upside", low) else 270 if re.search(r"\b270\b|\bleft\b|anti-?clockwise|counter-?clockwise", low) else 90
            named = parse_page_list(re.sub(r"\b(?:90|180|270)\b\s*(?:°|degrees?|deg)?", " ", low), page_count)
            return {"command": "rotate", "pages": named or list(range(1, page_count + 1)), "degrees": degrees}
        pages = parse_page_list(low, page_count)
        if pages and re.search(r"\b(?:delete|remove|drop|cut)\b", low) and not re.search(r"\b(?:text|word|line|paragraph|image|picture|photo|logo|sentence)s?\b", low):
            if len(pages) >= page_count:
                raise ValueError("That would delete every page. Keep at least one page.")
            return {"command": "delete_pages", "pages": pages}
        if pages and re.search(r"\b(?:extract|keep(?:\s+only|\s+just)?|save|pull\s+out|take\s+out|separate|export|copy|split\s+out|new\s+pdf|separate\s+pdf|own\s+pdf)\b", low) \
                and not re.search(r"\b(?:text|image|picture|photo|table|words|screenshot|png|jpe?g)s?\b", low):
            return {"command": "extract_pages", "pages": pages}
        if re.search(r"\b(?:compress|shrink|smaller|reduce\s+(?:the\s+)?(?:file\s+)?size|optimi[sz]e\s+(?:the\s+)?(?:file\s+)?size)\b", low):
            return {"command": "compress"}
    if suffix in {".pdf", ".docx"}:
        if re.search(r"\bpage\s+numbers?\b|\bnumber\s+(?:the|all|each|every)\s+pages?\b", low) and re.search(r"\b(?:add|insert|put|include|number)\b", low):
            return {"command": "page_numbers"}
    if suffix == ".pdf" and re.search(r"\bwatermark\b", low) and not re.search(r"\b(?:remove|delete)\b", low):
        mark = _watermark_text(text)
        if not mark:
            raise ValueError('Say what the watermark should read, for example: add a "CONFIDENTIAL" watermark.')
        return {"command": "watermark", "text": mark[:40]}
    if re.search(r"\b(?:redact|hide|black\s+out|remove)\b[^.]{0,40}\b(?:e-?mail(?:\s+address(?:es)?)?s?|phone(?:\s+numbers?)?s?|contact\s+details)\b", low) \
            and suffix in {".pdf", ".docx"}:
        kinds = []
        if re.search(r"e-?mail|contact", low):
            kinds.append("email")
        if re.search(r"phone|contact", low):
            kinds.append("phone")
        return {"command": "redact_patterns", "kinds": kinds}
    return None


def _command_output(source: Path, output_dir: str | Path, label: str, suffix: str | None = None) -> Path:
    folder = Path(output_dir) if output_dir else source.parent / "edited"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return folder / f"{source.stem}_{label}_{stamp}_{uuid.uuid4().hex[:6]}{source.suffix.lower() if suffix is None else suffix}"


def _pdf_page_is_blank(page) -> bool:
    return not page.get_text("text").strip() and not page.get_images(full=True) and not page.get_drawings()


def run_document_command(command: dict, path: str | Path, output_dir: str | Path = "") -> tuple[str, str]:
    """Perform a parsed whole-file operation on a new copy, verify it, and describe the result."""
    import pymupdf
    source = Path(path)
    kind = command.get("command")
    if kind == "convert":
        return convert_document(source, command["target"], output_dir)
    if kind == "fill_form":
        import pdf_forms
        return pdf_forms.fill_form(source, command["values"], output_dir)
    if kind in ("fill_flat", "place_image"):
        import pdf_editor
        target = _command_output(source, output_dir, "filled" if kind == "fill_flat" else "edited")
        shutil.copy2(source, target)
        try:
            if kind == "fill_flat":
                count, filled, missing = pdf_editor.fill_flat(target, command["pairs"])
                if not count:
                    raise ValueError("I couldn't match these values to labels printed on this form: "
                                     + ", ".join(k for k, _ in command["pairs"]) + ". No copy was made.")
                summary = "Filled the form on a new copy (it has no fillable fields, so the values are written beside the printed labels):\n" \
                    + "\n".join(f"- {item}" for item in filled)
                if missing:
                    summary += "\nNot found on the form: " + ", ".join(missing)
                return str(target), summary
            _, summary, _ = pdf_editor.place_image(target, Path(command["image"]), command.get("page"), command.get("where", ""),
                                                   command.get("kind", ""), scale=float(command.get("scale", 1.0) or 1.0))
            return str(target), summary + " on a new copy."
        except Exception:
            target.unlink(missing_ok=True)
            raise
    if kind == "merge":
        target = _command_output(source, output_dir, "merged")
        merged = pymupdf.open()
        expected = 0
        try:
            for item in command["paths"]:
                with pymupdf.open(item) as part:
                    expected += len(part)
                    merged.insert_pdf(part)
            merged.save(target, garbage=3, deflate=True)
        finally:
            merged.close()
        with pymupdf.open(target) as check:
            if len(check) != expected:
                target.unlink(missing_ok=True)
                raise ValueError("Verification failed: the merged PDF does not contain every page.")
        names = ", ".join(Path(item).name for item in command["paths"])
        return str(target), f"Merged {_plural(len(command['paths']), 'PDF')} ({names}) into one PDF ({_plural(expected, 'page')})."
    if kind == "redact_patterns":
        text, _ = extract_document(source, limit=None)
        found = []
        if "email" in command.get("kinds", []):
            found += re.findall(_EMAIL_PATTERN, text)
        if "phone" in command.get("kinds", []):
            found += [value.strip() for value in re.findall(_PHONE_PATTERN, text) if sum(ch.isdigit() for ch in value) >= 8]
        # Longest first: redacting "alice@x.com" before "sub.alice@x.com" would leave the longer one unfindable.
        found = sorted(dict.fromkeys(found), key=lambda value: (-len(value), value))
        if not found:
            raise ValueError("I found no email addresses or phone numbers to redact in this document. No copy was made.")
        output, _ = apply_document_operations(source, [{"type": "redact", "find": value} for value in found], output_dir=output_dir)
        return output, f"Redacted {_plural(len(found), 'item')}; the hidden text is removed from the copy, not just covered."
    if source.suffix.lower() == ".docx" and kind == "page_numbers":
        target = _command_output(source, output_dir, "numbered")
        _docx_add_page_numbers(source, target)
        return str(target), "Added page numbers (“Page N of M”) to the footer of every section."
    doc = pymupdf.open(source)
    count = len(doc)
    try:
        if kind == "extract_pages":
            doc.select([number - 1 for number in command["pages"]])
            label, summary = "pages", f"Saved {_describe_pages(command['pages'])} as a new PDF ({_plural(len(command['pages']), 'page')})."
            expect = len(command["pages"])
        elif kind == "delete_pages":
            doc.delete_pages([number - 1 for number in command["pages"]])
            label, summary = "trimmed", f"Deleted {_describe_pages(command['pages'])}; the copy has {_plural(count - len(command['pages']), 'page')}."
            expect = count - len(command["pages"])
        elif kind == "remove_blank_pages":
            blank = [page.number for page in doc if _pdf_page_is_blank(page)]
            if not blank:
                raise ValueError("This PDF has no blank pages. No copy was made.")
            if len(blank) == count:
                raise ValueError("Every page of this PDF is blank. No copy was made.")
            doc.delete_pages(blank)
            label, summary = "trimmed", f"Removed {_plural(len(blank), 'blank page')} ({_describe_pages([n + 1 for n in blank])})."
            expect = count - len(blank)
        elif kind == "reverse":
            doc.select(list(range(count - 1, -1, -1)))
            label, summary, expect = "reversed", f"Reversed the order of all {_plural(count, 'page')}.", count
        elif kind == "move_page":
            src, dst = command["source"], command["destination"]
            order = [n for n in range(count) if n != src - 1]
            order.insert(dst - 1, src - 1)
            doc.select(order)
            label, summary, expect = "reordered", f"Moved page {src} to position {dst}.", count
        elif kind == "rotate":
            for number in command["pages"]:
                page = doc[number - 1]
                page.set_rotation((page.rotation + int(command["degrees"])) % 360)
            direction = {90: "90° clockwise", 180: "180°", 270: "90° counter-clockwise"}[int(command["degrees"])]
            label, summary, expect = "rotated", f"Rotated {_describe_pages(command['pages'], count)} {direction}.", count
        elif kind == "watermark":
            mark = command["text"]
            for page in doc:
                rect = page.rect
                size = max(24.0, min(96.0, (min(rect.width, rect.height) * 0.9) / max(1, len(mark)) * 1.6))
                width = pymupdf.get_text_length(mark, fontname="hebo", fontsize=size)
                center = pymupdf.Point(rect.width / 2, rect.height / 2)
                origin = pymupdf.Point(center.x - width / 2, center.y + size / 3)
                page.insert_text(origin, mark, fontsize=size, fontname="hebo", color=(0.55, 0.55, 0.55),
                                 fill_opacity=0.22, overlay=True, morph=(center, pymupdf.Matrix(-35 if page.rotation == 0 else 0)))
            label, summary, expect = "watermarked", f"Added a “{mark}” watermark to {_plural(count, 'page')}.", count
        elif kind == "page_numbers":
            for page in doc:
                label_text = f"Page {page.number + 1} of {count}"
                rect = page.rect
                width = pymupdf.get_text_length(label_text, fontname="helv", fontsize=9)
                page.insert_text(pymupdf.Point((rect.width - width) / 2, rect.height - 24), label_text,
                                 fontsize=9, fontname="helv", color=(0.35, 0.35, 0.35), overlay=True)
            label, summary, expect = "numbered", f"Added page numbers to all {_plural(count, 'page')}.", count
        elif kind == "split":
            folder = _command_output(source, output_dir, "split", suffix="")
            folder.mkdir(parents=True, exist_ok=True)
            outputs = []
            for index, group in enumerate(command["groups"], start=1):
                part = pymupdf.open()
                try:
                    part.insert_pdf(doc, from_page=group[0] - 1, to_page=group[-1] - 1)
                    name = folder / (f"{source.stem}_page_{group[0]}.pdf" if len(group) == 1 else f"{source.stem}_pages_{group[0]}-{group[-1]}.pdf")
                    part.save(name, garbage=3, deflate=True)
                finally:
                    part.close()
                outputs.append(name)
            doc.close()
            return str(outputs[0]), f"Split the PDF into {_plural(len(outputs), 'file')} in the folder {folder.name}: " + ", ".join(item.name for item in outputs[:6]) + ("…" if len(outputs) > 6 else ".")
        elif kind == "compress":
            before = source.stat().st_size
            target = _command_output(source, output_dir, "compressed")
            try:
                doc.rewrite_images(dpi_threshold=160, dpi_target=150, quality=72, lossy=True, lossless=True, bitonal=True, color=True, gray=True)
            except Exception:
                pass
            doc.save(target, garbage=4, deflate=True, clean=True)
            doc.close()
            after = target.stat().st_size
            if after >= before * 0.97:
                target.unlink(missing_ok=True)
                raise ValueError(f"This PDF is already compact ({before / 1024:.0f} KB); compressing would not make it meaningfully smaller. No copy was made.")
            return str(target), f"Compressed the PDF from {before / 1024:.0f} KB to {after / 1024:.0f} KB ({100 - after * 100 // before}% smaller). Images above 160 dpi were resampled to 150 dpi."
        else:
            raise ValueError("Unsupported document command.")
        target = _command_output(source, output_dir, label)
        doc.save(target, garbage=3, deflate=True)
    finally:
        if not doc.is_closed:
            doc.close()
    with pymupdf.open(target) as check:
        if len(check) != expect:
            target.unlink(missing_ok=True)
            raise ValueError("Verification failed: the saved copy does not have the expected pages. The original is unchanged.")
    return str(target), summary


def _describe_pages(pages: list[int], total: int = 0) -> str:
    if total and len(pages) == total:
        return f"all {_plural(total, 'page')}"
    ordered = sorted(pages)
    if len(ordered) == 1:
        return f"page {ordered[0]}"
    if ordered == list(range(ordered[0], ordered[-1] + 1)):
        return f"pages {ordered[0]}–{ordered[-1]}"
    return "pages " + ", ".join(map(str, ordered[:-1])) + f" and {ordered[-1]}"


def _docx_add_page_numbers(source: Path, target: Path) -> None:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    doc = Document(source)
    for section in doc.sections:
        paragraph = section.footer.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.add_run("Page ")
        for field in ("PAGE", "NUMPAGES"):
            node = OxmlElement("w:fldSimple")
            node.set(qn("w:instr"), field)
            run = OxmlElement("w:r")
            text = OxmlElement("w:t")
            text.text = "1"
            run.append(text)
            node.append(run)
            paragraph._p.append(node)
            if field == "PAGE":
                paragraph.add_run(" of ")
    doc.save(target)
    check = Document(target)
    if not any("PAGE" in (section.footer._element.xml or "") for section in check.sections):
        target.unlink(missing_ok=True)
        raise ValueError("Verification failed: the page-number field was not saved.")


# ----- conversions ----------------------------------------------------------

_PDF_CSS = (
    "body{font-family:sans-serif;font-size:10.5pt;line-height:1.42;color:#111}"
    "h1{font-size:20pt;margin:0 0 8pt 0}h2{font-size:15pt;margin:12pt 0 5pt 0}h3{font-size:12.5pt;margin:10pt 0 4pt 0}"
    "h4,h5,h6{font-size:11pt;margin:8pt 0 3pt 0}p{margin:0 0 6pt 0}ul,ol{margin:0 0 6pt 0}li{margin:0 0 2pt 0}"
    "table{border-collapse:collapse;margin:4pt 0 8pt 0}td,th{border:0.6pt solid #888;padding:3pt 6pt;vertical-align:top}"
    "th{background-color:#eeeeee;font-weight:bold}pre,code{font-family:monospace;font-size:9.5pt}"
    "pre{background-color:#f4f4f4;padding:5pt}"
)


def _inline_markdown_html(value: str) -> str:
    value = html.escape(value, quote=False)
    value = re.sub(r"`([^`]+)`", r"<code>\1</code>", value)
    value = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", value)
    value = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", value)
    return value


def _markdown_html(markdown: str) -> str:
    """A small, safe Markdown subset (headings, lists, tables, code, emphasis) for PDF layout."""
    lines = str(markdown or "").replace("\r\n", "\n").split("\n")
    out, index, open_list = [], 0, ""

    def close():
        nonlocal open_list
        if open_list:
            out.append(f"</{open_list}>")
            open_list = ""

    while index < len(lines):
        line = lines[index].rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            close()
            block = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                block.append(lines[index])
                index += 1
            out.append("<pre>" + html.escape("\n".join(block)) + "</pre>")
            index += 1
            continue
        if stripped.startswith("|") and index + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[index + 1]):
            close()
            rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                if not re.match(r"^\s*\|?\s*:?-{2,}", lines[index]):
                    rows.append([cell.strip() for cell in lines[index].strip().strip("|").split("|")])
                index += 1
            body = "".join("<tr>" + "".join(f"<{'th' if r == 0 else 'td'}>{_inline_markdown_html(c)}</{'th' if r == 0 else 'td'}>" for c in row) + "</tr>" for r, row in enumerate(rows))
            out.append(f"<table>{body}</table>")
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        bullet = re.match(r"^[-*•]\s+(.*)$", stripped)
        number = re.match(r"^\d+[.)]\s+(.*)$", stripped)
        if heading:
            close()
            level = len(heading.group(1))
            out.append(f"<h{level}>{_inline_markdown_html(heading.group(2))}</h{level}>")
        elif bullet or number:
            kind = "ul" if bullet else "ol"
            if open_list != kind:
                close()
                out.append(f"<{kind}>")
                open_list = kind
            out.append(f"<li>{_inline_markdown_html((bullet or number).group(1))}</li>")
        elif not stripped:
            close()
        else:
            close()
            out.append(f"<p>{_inline_markdown_html(stripped)}</p>")
        index += 1
    close()
    return "\n".join(out)


def _docx_run_html(run) -> str:
    value = html.escape(run.text or "", quote=False).replace("\n", "<br/>")
    if not value:
        return ""
    if run.bold:
        value = f"<b>{value}</b>"
    if run.italic:
        value = f"<i>{value}</i>"
    if run.underline:
        value = f"<u>{value}</u>"
    return value


def _docx_list_kind(paragraph) -> str:
    style = (paragraph.style.name if paragraph.style is not None else "") or ""
    if "List Number" in style:
        return "ol"
    if "List" in style:
        return "ul"
    ppr = paragraph._p.pPr
    if ppr is not None and ppr.numPr is not None:
        return "ul"
    return ""


def _docx_html(path: Path) -> tuple[str, dict]:
    """Body-order HTML for a Word file: headings, emphasis, lists, alignment and tables."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(path)
    out, open_list = [], ""
    stats = {"images": len(doc.inline_shapes), "tables": 0, "paragraphs": 0}

    def close():
        nonlocal open_list
        if open_list:
            out.append(f"</{open_list}>")
            open_list = ""

    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph = Paragraph(child, doc)
            if not paragraph.text.strip():
                close()
                continue
            stats["paragraphs"] += 1
            style = (paragraph.style.name if paragraph.style is not None else "") or ""
            body = "".join(_docx_run_html(run) for run in paragraph.runs) or html.escape(paragraph.text, quote=False)
            level = re.match(r"Heading (\d)", style)
            listed = _docx_list_kind(paragraph)
            if style == "Title":
                close()
                out.append(f"<h1>{body}</h1>")
            elif level:
                close()
                out.append(f"<h{min(int(level.group(1)) + 1, 6)}>{body}</h{min(int(level.group(1)) + 1, 6)}>")
            elif listed:
                if open_list != listed:
                    close()
                    out.append(f"<{listed}>")
                    open_list = listed
                out.append(f"<li>{body}</li>")
            else:
                close()
                align = {1: "center", 2: "right", 3: "justify"}.get(int(paragraph.alignment) if paragraph.alignment is not None else 0, "")
                out.append(f'<p style="text-align:{align}">{body}</p>' if align else f"<p>{body}</p>")
        elif tag == "tbl":
            close()
            stats["tables"] += 1
            table = Table(child, doc)
            rows = []
            for r, row in enumerate(table.rows):
                cells = []
                for cell in row.cells:
                    cell_html = "<br/>".join("".join(_docx_run_html(run) for run in p.runs) or html.escape(p.text, quote=False) for p in cell.paragraphs)
                    tag_name = "th" if r == 0 else "td"
                    cells.append(f"<{tag_name}>{cell_html}</{tag_name}>")
                rows.append("<tr>" + "".join(cells) + "</tr>")
            out.append("<table>" + "".join(rows) + "</table>")
    close()
    return "\n".join(out), stats


def _story_font_css(text: str) -> tuple[str, object]:
    """Lay PDFs out with installed Windows fonts: no f-ligature glyphs (text stays searchable) and Indic/CJK coverage."""
    import os
    import pymupdf
    fonts = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
    have = lambda name: os.path.isfile(os.path.join(fonts, name))
    wide = re.search(r"[^\x00-\u024f\u2000-\u20cf\u2100-\u22ff\u2500-\u25ff]", text)
    faces = []
    if wide:
        for name in ("Nirmala.ttc", "Nirmala.ttf", "arialuni.ttf", "msyh.ttc"):
            if have(name):
                faces = [(name, "normal", "normal")]
                break
    elif have("segoeui.ttf"):
        faces = [(name, weight, style) for name, weight, style in (("segoeui.ttf", "normal", "normal"), ("segoeuib.ttf", "bold", "normal"),
                 ("segoeuii.ttf", "normal", "italic"), ("segoeuiz.ttf", "bold", "italic")) if have(name)]
    if not faces:
        return "", None
    css = "".join(f"@font-face{{font-family:offline;src:url({name});font-weight:{weight};font-style:{style}}}" for name, weight, style in faces)
    css += "body,h1,h2,h3,h4,h5,h6,p,li,td,th,b,i,u{font-family:offline}"
    if have("consola.ttf"):
        css += "@font-face{font-family:offlinemono;src:url(consola.ttf)}pre,code{font-family:offlinemono}"
    return css, pymupdf.Archive(fonts)


def html_to_pdf(body_html: str, target: Path) -> int:
    """Lay out HTML on A4 pages with pymupdf.Story; returns the page count."""
    import pymupdf
    extra_css, archive = _story_font_css(re.sub(r"<[^>]+>", " ", body_html))
    story = pymupdf.Story(html=f"<body>{body_html}</body>", user_css=_PDF_CSS + extra_css, archive=archive)
    writer = pymupdf.DocumentWriter(str(target))
    try:
        mediabox = pymupdf.paper_rect("a4")
        where = mediabox + (56, 56, -56, -56)
        pages, more = 0, 1
        while more:
            device = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(device)
            writer.end_page()
            pages += 1
            if pages > 2000:
                break
    finally:
        writer.close()
    return pages


def _pdf_body_size(pdf) -> float:
    weights: dict[float, int] = {}
    for page in pdf:
        for block in page.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    size = round(float(span.get("size", 0)), 1)
                    weights[size] = weights.get(size, 0) + len(span.get("text", "").strip())
    return max(weights, key=weights.get) if weights else 11.0


def _pdf_blocks(pdf):
    """Yield (page_number, kind, text_or_bytes, size, bold) in reading order."""
    for page in pdf:
        for block in page.get_text("dict", sort=True).get("blocks", []):
            if block.get("type") == 1 and block.get("image"):
                yield page.number, "image", block["image"], float(block["bbox"][2] - block["bbox"][0]), False
                continue
            lines = []
            sizes, bolds = [], []
            for line in block.get("lines", []):
                spans = [span for span in line.get("spans", []) if span.get("text", "").strip()]
                if not spans:
                    continue
                lines.append("".join(span.get("text", "") for span in line.get("spans", [])).strip())
                sizes += [float(span.get("size", 0)) for span in spans]
                bolds += [bool(int(span.get("flags", 0)) & 16) or "bold" in str(span.get("font", "")).lower() for span in spans]
            if lines:
                yield page.number, "text", lines, max(sizes), all(bolds)


def _pdf_markdown(path: Path) -> str:
    import pymupdf
    with pymupdf.open(path) as pdf:
        body = _pdf_body_size(pdf)
        out, last_page = [], 0
        for page, kind, value, size, bold in _pdf_blocks(pdf):
            if kind != "text":
                continue
            if page != last_page and out:
                out.append("")
            last_page = page
            text = " ".join(value) if len(value) > 1 and sum(map(len, value)) / len(value) > 55 else "\n".join(value)
            if size >= body * 1.45:
                out.append("# " + " ".join(value))
            elif size >= body * 1.15 or (bold and len(text) < 80 and len(value) == 1):
                out.append("## " + " ".join(value))
            else:
                out.append(text)
            out.append("")
    return "\n".join(out).strip() + "\n"


def _pdf_to_docx(source: Path, target: Path) -> dict:
    import pymupdf
    from docx import Document
    from docx.shared import Inches
    out = Document()
    stats = {"paragraphs": 0, "images": 0, "pages": 0}
    with pymupdf.open(source) as pdf:
        body = _pdf_body_size(pdf)
        stats["pages"] = len(pdf)
        last_page = 0
        for page, kind, value, size, bold in _pdf_blocks(pdf):
            if page != last_page:
                out.add_page_break()
                last_page = page
            if kind == "image":
                try:
                    out.add_picture(io.BytesIO(value), width=Inches(max(0.5, min(6.3, size / 72))))
                    stats["images"] += 1
                except Exception:
                    pass
                continue
            prose = len(value) > 1 and sum(map(len, value)) / len(value) > 55
            if size >= body * 1.45:
                out.add_heading(" ".join(value), 1)
            elif size >= body * 1.15 or (bold and len(value) == 1 and len(value[0]) < 80):
                out.add_heading(" ".join(value), 2)
            elif prose:
                out.add_paragraph(" ".join(value))
            else:
                for line in value:
                    out.add_paragraph(line)
            stats["paragraphs"] += 1
    out.save(target)
    return stats


def convert_document(path: str | Path, target_suffix: str, output_dir: str | Path = "") -> tuple[str, str]:
    """Convert between PDF, Word, text, Markdown and HTML on a new file, then verify the text survived."""
    source = Path(path)
    suffix = source.suffix.lower()
    target = _command_output(source, output_dir, "converted", suffix=target_suffix)
    notes = []
    try:
        if target_suffix == ".pdf":
            if suffix == ".docx":
                body, stats = _docx_html(source)
                if stats["images"]:
                    notes.append(f"{_plural(stats['images'], 'embedded image')} are not carried into the PDF")
            elif suffix in {".md", ".txt"}:
                text = source.read_text(encoding="utf-8", errors="replace")
                body = _markdown_html(text) if suffix == ".md" else "".join(f"<p>{html.escape(p.strip(), quote=False)}</p>" for p in re.split(r"\n\s*\n", text) if p.strip())
            elif suffix in {".html", ".htm"}:
                raw = source.read_text(encoding="utf-8", errors="replace")
                raw = re.sub(r"(?is)<(script|style|iframe|object|embed)[^>]*>.*?</\1>", "", raw)
                found = re.search(r"(?is)<body[^>]*>(.*)</body>", raw)
                body = found.group(1) if found else raw
            elif suffix in {".pptx", ".xlsx", ".csv"}:
                text, _ = extract_document(source, limit=None)
                body = "".join(f"<p>{html.escape(line, quote=False)}</p>" for line in text.splitlines() if line.strip())
                notes.append("only the text is converted; slide or sheet layout is not reproduced")
            else:
                raise ValueError(f"I can convert Word, text, Markdown, HTML, PowerPoint and Excel files to PDF, not {suffix} files.")
            pages = html_to_pdf(body, target)
            summary = f"Converted {source.name} to PDF ({_plural(pages, 'page')})"
        elif target_suffix == ".docx":
            if suffix == ".pdf":
                stats = _pdf_to_docx(source, target)
                summary = f"Converted {source.name} to an editable Word document ({_plural(stats['pages'], 'page')}, {_plural(stats['paragraphs'], 'text block')}"
                summary += f", {_plural(stats['images'], 'image')})" if stats["images"] else ")"
                notes.append("headings and paragraphs are rebuilt from the PDF text, so complex layouts and tables come across as plain paragraphs")
            elif suffix in {".md", ".txt"}:
                text = source.read_text(encoding="utf-8", errors="replace")
                _create_docx(target, _document_blocks(text), inline=suffix == ".md")
                summary = f"Converted {source.name} to a Word document"
            else:
                raise ValueError(f"I can convert PDF, text and Markdown files to Word, not {suffix} files.")
        elif target_suffix in {".txt", ".md"}:
            if suffix == ".pdf":
                text = _pdf_markdown(source)
                if target_suffix == ".txt":
                    text = re.sub(r"(?m)^#+\s+", "", text)
            elif suffix == ".docx":
                body, _ = _docx_html(source)
                text = _html_markdown(body) if target_suffix == ".md" else extract_document(source, limit=None)[0]
            else:
                text, _ = extract_document(source, limit=None)
            target.write_text(text, encoding="utf-8")
            summary = f"Saved the text of {source.name} as a {_FORMAT_NAMES[target_suffix]}"
        elif target_suffix == ".html":
            if suffix == ".docx":
                body, _ = _docx_html(source)
            elif suffix in {".md", ".txt"}:
                body = _markdown_html(source.read_text(encoding="utf-8", errors="replace"))
            elif suffix == ".pdf":
                body = _markdown_html(_pdf_markdown(source))
            else:
                raise ValueError(f"I can convert Word, PDF, text and Markdown files to HTML, not {suffix} files.")
            title = html.escape(source.stem)
            target.write_text(f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{title}</title><style>{_PDF_CSS}</style></head><body>{body}</body></html>", encoding="utf-8")
            summary = f"Converted {source.name} to a web page"
        else:
            raise ValueError("Choose PDF, Word, text, Markdown or HTML as the target format.")
        original, _ = extract_document(source, limit=None)
        result, _ = extract_document(target, limit=None)
        _verify_converted_text(original, result)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return str(target), summary + (". Note: " + "; ".join(notes) + "." if notes else ".")


def _html_markdown(body: str) -> str:
    text = re.sub(r"(?is)<h(\d)[^>]*>(.*?)</h\1>", lambda m: "\n" + "#" * int(m.group(1)) + " " + m.group(2) + "\n", body)
    text = re.sub(r"(?is)<li[^>]*>(.*?)</li>", r"- \1\n", text)
    text = re.sub(r"(?is)<tr[^>]*>(.*?)</tr>", lambda m: "| " + " | ".join(re.findall(r"(?is)<t[hd][^>]*>(.*?)</t[hd]>", m.group(1))) + " |\n", text)
    text = re.sub(r"(?is)</table>", "\n", text)
    text = re.sub(r"(?is)<b>(.*?)</b>", r"**\1**", text)
    text = re.sub(r"(?is)<i>(.*?)</i>", r"*\1*", text)
    text = re.sub(r"(?is)<br\s*/?>", "\n", text)
    text = re.sub(r"(?is)</p>", "\n\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    lines, header_done = [], set()
    for line in html.unescape(text).splitlines():
        lines.append(line.rstrip())
        if line.startswith("| ") and (len(lines) < 2 or not lines[-2].startswith("|")):
            lines.append("|" + " --- |" * line.count(" | ") + " --- |")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def _verify_converted_text(original: str, result: str) -> None:
    # Shaped scripts (Devanagari conjuncts and similar) render correctly but often extract as
    # private glyph codes, so only Latin-script words and numbers are compared.
    words = [word for word in re.findall(r"\w{3,}", original.casefold()) if re.fullmatch(r"[0-9a-zÀ-ɏ_]+", word)]
    if not words:
        if original.strip() and not result.strip():
            raise ValueError("Verification failed: the converted file contains no readable text, so it was not saved.")
        return
    present = set(re.findall(r"\w{3,}", result.casefold()))
    sample = words[:4000]
    kept = sum(1 for word in sample if word in present) / len(sample)
    if kept < 0.9:
        raise ValueError(f"Verification failed: only {kept:.0%} of the original words are readable in the converted file, so it was not saved.")


# ----- text-level structural edits ---------------------------------------------

def _edit_lines(text: str) -> list[str]:
    return [line.rstrip() for line in str(text or "").replace("\r\n", "\n").split("\n") if line.strip()]


def _plain_line(line: str) -> str:
    line = re.sub(r"^\s*(?:#{1,6}\s+|[-*•]\s+|\d+[.)]\s+)", "", line)
    return re.sub(r"\*\*(.+?)\*\*|\*(.+?)\*", lambda m: m.group(1) or m.group(2), line).strip()


def _docx_style(doc, name: str, fallback: str = "Normal") -> str:
    names = {style.name for style in doc.styles}
    return name if name in names else fallback if fallback in names else None


def _docx_new_paragraph_after(anchor, line: str, doc, base_style: str | None, base_run=None):
    from docx.oxml import OxmlElement
    from docx.text.paragraph import Paragraph
    element = OxmlElement("w:p")
    anchor._element.addnext(element) if hasattr(anchor, "_element") else anchor.addnext(element)
    paragraph = Paragraph(element, anchor._parent if hasattr(anchor, "_parent") else doc)
    heading = re.match(r"^\s*(#{1,6})\s+(.*)$", line)
    bullet = re.match(r"^\s*[-*•]\s+(.*)$", line)
    number = re.match(r"^\s*\d+[.)]\s+(.*)$", line)
    content = line.strip()
    style = base_style
    if heading:
        content = heading.group(2)
        style = _docx_style(doc, f"Heading {min(len(heading.group(1)), 9)}", base_style or "Normal")
    elif bullet:
        content = bullet.group(1)
        style = _docx_style(doc, "List Bullet", "")
        if not style:
            content = "• " + content
            style = base_style
    elif number:
        content = number.group(1)
        style = _docx_style(doc, "List Number", "")
        if not style:
            content = line.strip()
            style = base_style
    if style:
        paragraph.style = style
    for index, piece in enumerate(re.split(r"(\*\*.+?\*\*)", content)):
        if not piece:
            continue
        bold = piece.startswith("**") and piece.endswith("**")
        run = paragraph.add_run(piece[2:-2] if bold else piece)
        if bold:
            run.bold = True
        if base_run is not None and not heading:
            if base_run.font.name:
                run.font.name = base_run.font.name
            if base_run.font.size:
                run.font.size = base_run.font.size
    return paragraph


def _docx_all_paragraphs(doc):
    return list(_docx_paragraphs(doc))


def _docx_unique_paragraph(doc, anchor: str):
    target = _normalized(anchor)
    if not target:
        raise ValueError("The edit needs an existing line to place the new text next to.")
    paragraphs = _docx_all_paragraphs(doc)
    exact = [p for p in paragraphs if _normalized(p.text) == target]
    if len(exact) == 1:
        return exact[0]
    partial = [p for p in paragraphs if target in _normalized(p.text)]
    if len(partial) == 1:
        return partial[0]
    if not partial and not exact:
        raise ValueError(f"Could not find “{anchor[:80]}” in the document.")
    raise ValueError(f"“{anchor[:80]}” appears more than once; name a nearby heading so I place the text correctly.")


def _docx_body_style(doc, paragraph):
    style = (paragraph.style.name if paragraph.style is not None else "") or ""
    if style == "Title" or style.startswith("Heading") or "List" in style:
        return _docx_style(doc, "Normal")
    return style or _docx_style(doc, "Normal")


def _docx_heading_level(paragraph) -> int:
    style = (paragraph.style.name if paragraph.style is not None else "") or ""
    if style == "Title":
        return 0
    match = re.match(r"Heading (\d)", style)
    return int(match.group(1)) if match else 99


def _docx_insert_after(source: Path, anchor: str, text: str) -> int:
    from docx import Document
    doc = Document(source)
    paragraph = _docx_unique_paragraph(doc, anchor)
    level = _docx_heading_level(paragraph)
    reference = paragraph
    base = paragraph
    if level < 99:
        # "after the Budget heading" means after that section's content, before the next heading.
        reference = _docx_section_end(doc, paragraph, level)
        base = next((p for p in _docx_section_paragraphs(doc, paragraph, level) if p.text.strip()), paragraph)
    style = _docx_body_style(doc, base)
    run = next((r for r in base.runs if r.text.strip()), None)
    added = 0
    for line in _edit_lines(text):
        reference = _docx_new_paragraph_after(reference, line, doc, style, run)
        added += 1
    doc.save(source)
    return added


def _docx_body_elements_after(doc, paragraph):
    element = paragraph._p.getnext()
    while element is not None:
        yield element
        element = element.getnext()


def _docx_section_end(doc, heading, level):
    from docx.text.paragraph import Paragraph
    last = heading._p
    for element in _docx_body_elements_after(doc, heading):
        tag = element.tag.rsplit("}", 1)[-1]
        if tag == "sectPr":
            break
        if tag == "p" and _docx_heading_level(Paragraph(element, doc)) <= level:
            break
        last = element
    return last


def _docx_section_paragraphs(doc, heading, level):
    from docx.text.paragraph import Paragraph
    found = []
    for element in _docx_body_elements_after(doc, heading):
        tag = element.tag.rsplit("}", 1)[-1]
        if tag == "sectPr":
            break
        if tag == "p":
            paragraph = Paragraph(element, doc)
            if _docx_heading_level(paragraph) <= level:
                break
            found.append(paragraph)
    return found


def _docx_append(source: Path, text: str) -> int:
    from docx import Document
    doc = Document(source)
    body = [p for p in doc.paragraphs if p.text.strip()]
    last_body = next((p for p in reversed(body) if _docx_heading_level(p) == 99), body[-1] if body else None)
    style = _docx_body_style(doc, last_body) if last_body is not None else _docx_style(doc, "Normal")
    run = next((r for r in last_body.runs if r.text.strip()), None) if last_body is not None else None
    reference = doc.element.body[-1]
    if reference.tag.rsplit("}", 1)[-1] == "sectPr":
        reference = reference.getprevious()
    added = 0
    for line in _edit_lines(text):
        if reference is None:
            reference = doc.add_paragraph()._p
        reference = _docx_new_paragraph_after(reference, line, doc, style, run)
        added += 1
    doc.save(source)
    return added


def _docx_rewrite_section(source: Path, heading_text: str, text: str) -> int:
    from docx import Document
    doc = Document(source)
    target = _normalized(heading_text).casefold()
    headings = [p for p in doc.paragraphs if _docx_heading_level(p) < 99 and _normalized(p.text).casefold() == target]
    if not headings:
        headings = [p for p in doc.paragraphs if _normalized(p.text).casefold() == target and len(target) < 80]
    if len(headings) != 1:
        raise ValueError(f"Could not find one section headed “{heading_text[:60]}”." if not headings else
                         f"More than one section is headed “{heading_text[:60]}”.")
    heading = headings[0]
    level = _docx_heading_level(heading)
    old = [p for p in _docx_section_paragraphs(doc, heading, level if level < 99 else 1) if p.text.strip()]
    if not old:
        raise ValueError(f"The section “{heading_text[:60]}” has no text to rewrite.")
    if not _edit_lines(text):
        raise ValueError(f"The new text for the section “{heading_text[:60]}” is empty; the section was not changed.")
    style = _docx_body_style(doc, old[0])
    run = next((r for r in old[0].runs if r.text.strip()), None)
    reference = old[0]._p.getprevious()
    for paragraph in old:
        paragraph._p.getparent().remove(paragraph._p)
    added = 0
    for line in _edit_lines(text):
        reference = _docx_new_paragraph_after(reference, line, doc, style, run)
        added += 1
    doc.save(source)
    return added


def _docx_isolate(paragraph, start: int, end: int):
    """Split runs so [start, end) of the paragraph text is covered by whole runs; return them."""
    runs = list(paragraph.runs)
    offsets, position = [], 0
    for run in runs:
        offsets.append((position, position + len(run.text)))
        position += len(run.text)
    selected = []
    for run, (a, b) in zip(runs, offsets):
        if b <= start or a >= end:
            continue
        cut_left, cut_right = max(start, a) - a, min(end, b) - a
        value = run.text
        if cut_right < len(value):
            tail = copy.deepcopy(run._r)
            run._r.addnext(tail)
            from docx.text.run import Run
            Run(tail, paragraph).text = value[cut_right:]
            run.text = value[:cut_right]
        if cut_left > 0:
            head = copy.deepcopy(run._r)
            run._r.addprevious(head)
            from docx.text.run import Run
            Run(head, paragraph).text = run.text[:cut_left]
            run.text = run.text[cut_left:]
        selected.append(run)
    return selected


def _docx_mark(source: Path, find: str, mode: str) -> int:
    from docx import Document
    from docx.enum.text import WD_COLOR_INDEX
    doc = Document(source)
    count = 0
    paragraphs = _docx_all_paragraphs(doc)
    whole = [p for p in paragraphs if _normalized(p.text) == _normalized(find)] if mode == "delete" else []
    if mode == "delete" and not whole:
        # Measured 2026-11-14 on 20261114f: "Delete the Risks section" was planned as the heading plus its paragraph
        # in one string. Consecutive paragraphs whose joined text is exactly the target are deleted together.
        target = _normalized(find)
        for start in range(len(paragraphs)):
            joined = ""
            for end in range(start, min(start + 40, len(paragraphs))):
                piece = _normalized(paragraphs[end].text)
                joined = f"{joined} {piece}".strip() if piece else joined
                if len(joined) > len(target):
                    break
                if joined == target and end > start:
                    whole = paragraphs[start:end + 1]
                    break
            if whole:
                break
    for paragraph in whole:
        paragraph._p.getparent().remove(paragraph._p)
        count += 1
    if len(whole) > 1 and _normalized(whole[0].text) != _normalized(find):
        count = 1  # one block of consecutive paragraphs
    if not whole:
        for paragraph in paragraphs:
            combined = "".join(run.text for run in paragraph.runs)
            for match in reversed(list(re.finditer(re.escape(find), combined))):
                runs = _docx_isolate(paragraph, *match.span())
                if mode == "highlight":
                    for run in runs:
                        run.font.highlight_color = WD_COLOR_INDEX.YELLOW
                else:
                    for index, run in enumerate(runs):
                        run.text = ("█" * min(12, max(4, len(find))) if mode == "redact" else "") if index == 0 else ""
                count += 1
            if mode == "delete" and count and not paragraph.text.strip() and combined.strip():
                paragraph._p.getparent().remove(paragraph._p)
    if count:
        doc.save(source)
    return count


def _pdf_font_for(page, rect):
    """Font size, base-14 family and colour of the text at rect."""
    best = None
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                if not span.get("text", "").strip():
                    continue
                box = span["bbox"]
                import pymupdf
                overlap = pymupdf.Rect(box) & rect
                if overlap.is_empty:
                    continue
                area = overlap.width * overlap.height
                if best is None or area > best[0]:
                    best = (area, span)
    if best is None:
        return 11.0, "helv", (0, 0, 0)
    span = best[1]
    value = int(span.get("color", 0))
    color = (((value >> 16) & 255) / 255, ((value >> 8) & 255) / 255, (value & 255) / 255)
    return float(span.get("size", 11)), _pdf_base14_font(str(span.get("font", "")), int(span.get("flags", 0))), color


def _pdf_wrap(text: str, font: str, size: float, width: float) -> list[str]:
    import pymupdf
    lines = []
    for raw in _edit_lines(text):
        words, current = _plain_line(raw).split(), ""
        prefix = "• " if re.match(r"^\s*[-*•]\s+", raw) else ""
        for word in words:
            trial = (current + " " + word).strip()
            if current and pymupdf.get_text_length(prefix + trial, fontname=font, fontsize=size) > width:
                lines.append(prefix + current)
                prefix = "  " if prefix else ""
                current = word
            else:
                current = trial
        if current:
            lines.append(prefix + current)
    return lines


def _pdf_text_rects(page):
    """Text block rectangles as the page is shown (a page with /Rotate stores its text turned)."""
    import pymupdf
    shown = page.rotation_matrix
    return [pymupdf.Rect(block["bbox"]) * shown for block in page.get_text("dict").get("blocks", [])
            if block.get("type") == 0 and any(span.get("text", "").strip() for line in block.get("lines", []) for span in line.get("spans", []))]


def _pdf_place_lines(page, x: float, top: float, lines: list[str], size: float, font: str, color) -> None:
    """Write lines from a point given as the page is shown; on a rotated page the text is turned to read upright."""
    import pymupdf
    leading = size * 1.32
    for index, line in enumerate(lines):
        point = pymupdf.Point(x, top + size + index * leading) * page.derotation_matrix
        page.insert_text(point, line, fontsize=size, fontname=font, color=color, rotate=page.rotation, overlay=True)


def _pdf_free_below(page, x0: float, top: float, height: float, right: float) -> bool:
    import pymupdf
    region = pymupdf.Rect(x0, top, right, top + height)
    if region.y1 > page.rect.y1 - 36:
        return False
    return not any(rect.intersects(region) for rect in _pdf_text_rects(page))


def _pdf_insert_after(source: Path, anchor: str, text: str) -> int:
    import pymupdf
    doc = pymupdf.open(source)
    try:
        return _pdf_insert_after_open(doc, source, anchor, text)
    finally:
        if not doc.is_closed:
            doc.close()


def _pdf_insert_after_open(doc, source: Path, anchor: str, text: str) -> int:
    import pymupdf
    hits = [(page, rect) for page in doc for rect in page.search_for(anchor)]
    if not hits:
        doc.close()
        raise ValueError(f"Could not find “{anchor[:80]}” in the PDF.")
    pages = {page.number for page, _ in hits}
    if len(hits) > 1 and len(pages) > 1 or len(hits) > 1 and len({round((r * p.rotation_matrix).y0) for p, r in hits}) > 1:
        doc.close()
        raise ValueError(f"“{anchor[:80]}” appears more than once; name a nearby line so I place the text correctly.")
    page = hits[0][0]
    page_number = page.number + 1
    rect = hits[-1][1]
    shown = rect * page.rotation_matrix
    line_rect = shown
    for block_rect in _pdf_text_rects(page):
        if block_rect.intersects(shown):
            line_rect = pymupdf.Rect(min(block_rect.x0, shown.x0), shown.y0, max(block_rect.x1, shown.x1), shown.y1)
            break
    size, font, color = _pdf_font_for(page, rect)
    width = page.rect.x1 - 54 - line_rect.x0
    lines = _pdf_wrap(text, font, size, width)
    needed = len(lines) * size * 1.32 + size * 0.3
    top = line_rect.y1 + size * 0.15
    if not _pdf_free_below(page, line_rect.x0, top, needed, page.rect.x1 - 54):
        doc.close()
        raise ValueError(
            f"There is no empty space under “{anchor[:60]}” on page {page_number}; adding text there would overlap the "
            "next line. Ask me to add it at the end of the document instead, or convert the PDF to Word and edit it there."
        )
    starts = _pdf_line_starts(page)
    _pdf_place_lines(page, line_rect.x0, top, lines, size, font, color)
    _pdf_note_written(doc, page, starts)
    _save_pdf_over_open_source(doc, source)
    return len(lines)


def _pdf_append(source: Path, text: str) -> int:
    import pymupdf
    doc = pymupdf.open(source)
    try:
        return _pdf_append_open(doc, source, text)
    finally:
        if not doc.is_closed:
            doc.close()


def _pdf_append_open(doc, source: Path, text: str) -> int:
    import pymupdf
    page = doc[-1]
    rects = _pdf_text_rects(page)
    left = min((r.x0 for r in rects), default=72.0)
    bottom = max((r.y1 for r in rects), default=54.0)
    size, font, color = _pdf_font_for(page, max(rects, key=lambda r: r.y1) * page.derotation_matrix) if rects else (11.0, "helv", (0, 0, 0))
    lines = _pdf_wrap(text, font, size, page.rect.x1 - 54 - left)
    needed = len(lines) * size * 1.32
    top = bottom + size * 0.9
    if top + needed > page.rect.y1 - 40:
        page = doc.new_page(width=page.rect.width, height=page.rect.height)
        top = 54.0
    _pdf_place_lines(page, left, top, lines, size, font, color)
    _save_pdf_over_open_source(doc, source)
    return len(lines)


def _pdf_mark(source: Path, find: str, mode: str) -> int:
    import pymupdf
    doc = pymupdf.open(source)
    try:
        return _pdf_mark_open(doc, source, find, mode)
    finally:
        if not doc.is_closed:
            doc.close()


def _pdf_mark_open(doc, source: Path, find: str, mode: str) -> int:
    import pymupdf
    count = 0
    for page in doc:
        rects = page.search_for(find)
        if not rects:
            continue
        count += len(rects)
        if mode == "highlight":
            page.add_highlight_annot(rects)
        else:
            for rect in rects:
                page.add_redact_annot(rect, fill=(0, 0, 0) if mode == "redact" else (1, 1, 1))
            page.apply_redactions(images=0, graphics=0)
    if count:
        _save_pdf_over_open_source(doc, source)
    else:
        doc.close()
    return count


def _pdf_rewrite_span(source: Path, find: str, replace: str) -> int:
    """Rewrite text that runs across several lines: clear its area, then set the new text in the same box."""
    import pymupdf
    doc = pymupdf.open(source)
    try:
        return _pdf_rewrite_span_open(doc, source, find, replace)
    finally:
        if not doc.is_closed:
            doc.close()


def _pdf_rewrite_span_open(doc, source: Path, find: str, replace: str) -> int:
    import pymupdf
    for page in doc:
        rects = page.search_for(find)
        if not rects:
            continue
        shown = [rect * page.rotation_matrix for rect in rects]
        box = pymupdf.Rect(shown[0])
        for rect in shown[1:]:
            box |= rect
        size, font, color = _pdf_font_for(page, rects[0])
        for block_rect in _pdf_text_rects(page):
            if block_rect.intersects(box):
                box.x1 = max(box.x1, block_rect.x1)
        for rect in rects:
            page.add_redact_annot(rect, fill=None)
        page.apply_redactions(images=0, graphics=0)
        frame = pymupdf.Rect(box.x0, box.y0 - 1, max(box.x1, box.x0 + 120), page.rect.y1 - 36)
        nearest = min((r.y0 for r in _pdf_text_rects(page) if r.y0 > box.y1 - 1 and r.x0 < frame.x1 and r.x1 > frame.x0), default=frame.y1)
        frame.y1 = max(box.y1 + 1, nearest - 1)
        starts = _pdf_line_starts(page)
        for scale in (1.0, 0.94, 0.88):
            shape = page.new_shape()
            left = shape.insert_textbox(frame * page.derotation_matrix, _normalized(replace), fontsize=size * scale, fontname=font,
                                        color=color, rotate=page.rotation)
            if left >= 0:
                shape.commit()
                _pdf_note_written(doc, page, starts)
                _save_pdf_over_open_source(doc, source)
                return 1
        doc.close()
        raise ValueError("The new wording is longer than the space the old text used on this PDF page. Shorten it, or convert the PDF to Word and edit it there.")
    doc.close()
    return 0


def _pdf_scanned_edit(path: Path, find: str, replace, mode: str) -> int:
    """The phrase is pixels of a scanned page: find it by OCR and paint the change in (pdf_editor, 2026-12-14)."""
    import pdf_editor
    import pdf_ocr
    if not pdf_ocr.available():
        return 0
    return pdf_editor.edit_scanned(path, find, replace, mode)


def apply_text_operation(path: Path, operation: dict) -> tuple[int, str]:
    """Apply one structural text edit to an output copy. Returns (count, description)."""
    kind = operation["type"]
    suffix = path.suffix.lower()
    if suffix not in {".docx", ".pdf"}:
        raise ValueError("Adding, deleting, highlighting and redacting text works on PDF and Word files.")
    if kind == "insert_after":
        count = (_docx_insert_after if suffix == ".docx" else _pdf_insert_after)(path, str(operation["anchor"]), str(operation["text"]))
        return count, f"Added {_plural(count, 'line' if suffix == '.pdf' else 'paragraph')} after “{_normalized(operation['anchor'])[:60]}”"
    if kind == "append":
        count = (_docx_append if suffix == ".docx" else _pdf_append)(path, str(operation["text"]))
        return count, f"Added {_plural(count, 'line' if suffix == '.pdf' else 'paragraph')} at the end"
    if kind == "rewrite_section":
        if suffix != ".docx":
            raise ValueError("Rewriting a whole PDF section would break its layout. Convert the PDF to Word first, or ask for a specific sentence change.")
        count = _docx_rewrite_section(path, str(operation["heading"]), str(operation["text"]))
        return count, f"Rewrote the “{_normalized(operation['heading'])[:60]}” section ({_plural(count, 'paragraph')})"
    find = str(operation.get("find", ""))
    if not find:
        raise ValueError("This edit needs the exact text to change.")
    count = (_docx_mark if suffix == ".docx" else _pdf_mark)(path, find, kind)
    if not count and suffix == ".pdf":
        count = _pdf_scanned_edit(path, find, None, kind)
    if not count:
        raise ValueError(f"Could not find this exact text in the document: {find[:160]}")
    verb = {"delete": "Deleted", "redact": "Redacted", "highlight": "Highlighted"}[kind]
    return count, f"{verb} “{_normalized(find)[:60]}”" + (f" ({count} places)" if count > 1 else "")


def _docx_replace_paragraphs(source: Path, find: str, replace: str) -> int:
    """Replace a passage that spans whole consecutive paragraphs, keeping the first paragraph's style."""
    from docx import Document
    doc = Document(source)
    wanted = [_normalized(line) for line in str(find).split("\n") if line.strip()]
    if not wanted:
        return 0
    paragraphs = [p for p in doc.paragraphs]
    texts = [_normalized(p.text) for p in paragraphs]
    for start in range(len(paragraphs)):
        window, index = [], start
        while index < len(paragraphs) and len(window) < len(wanted):
            if texts[index]:
                window.append(index)
            index += 1
        if len(window) != len(wanted):
            break
        matched = all((texts[i] == want) if 0 < n < len(wanted) - 1 else (want in texts[i]) for n, (i, want) in enumerate(zip(window, wanted)))
        if len(wanted) == 1:
            matched = wanted[0] in texts[window[0]] and len(wanted[0]) > 0.6 * len(texts[window[0]])
        if not matched:
            continue
        first = paragraphs[window[0]]
        style = first.style.name if first.style is not None else None
        run = next((r for r in first.runs if r.text.strip()), None)
        reference = first._p.getprevious()
        for i in window:
            paragraphs[i]._p.getparent().remove(paragraphs[i]._p)
        anchor = reference
        placeholder = None
        for line in _edit_lines(replace) or [""]:
            if anchor is None:
                # The passage began the body: use a temporary anchor at index 0 and drop it afterwards.
                from docx.oxml import OxmlElement
                placeholder = anchor = OxmlElement("w:p")
                doc.element.body.insert(0, anchor)
            anchor = _docx_new_paragraph_after(anchor, line, doc, style, run)
        if placeholder is not None:
            placeholder.getparent().remove(placeholder)
        doc.save(source)
        return 1
    return 0
