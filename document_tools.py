"""Offline document extraction and conservative, copy-only edits."""
from __future__ import annotations

import re
import csv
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


def _ooxml_text(path: Path) -> tuple[str, dict]:
    """Read visible text from PPTX/XLSX using the OOXML package format (stdlib only)."""
    from xml.etree import ElementTree as ET

    rows = []
    with zipfile.ZipFile(path, "r") as package:
        names = set(package.namelist())
        if path.suffix.lower() == ".pptx":
            slide_names = sorted(
                (name for name in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
                key=lambda value: int(re.search(r"slide(\d+)", value).group(1)),
            )
            for number, name in enumerate(slide_names, start=1):
                root = ET.fromstring(package.read(name))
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
        workbook = ET.fromstring(package.read(workbook_name))
        rels = ET.fromstring(package.read(rels_name))
        rel_targets = {
            rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
            for rel in rels.iter()
            if rel.tag.rsplit("}", 1)[-1] == "Relationship"
        }
        shared = []
        if "xl/sharedStrings.xml" in names:
            strings_root = ET.fromstring(package.read("xl/sharedStrings.xml"))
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
            root = ET.fromstring(package.read(sheet_path))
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
    with zipfile.ZipFile(path, "r") as source_zip, zipfile.ZipFile(output, "w") as target_zip:
        for info in source_zip.infolist():
            data = source_zip.read(info.filename)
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


def extract_document(path: str | Path, limit: int | None = 70000) -> tuple[str, dict]:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".pdf":
        import pymupdf
        with pymupdf.open(path) as doc:
            page_text, scanned_pages, page_map, headings = [], [], [], []
            images, offset = 0, 0
            for number, page in enumerate(doc, start=1):
                extracted = page.get_text("text")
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


def verify_document_output(source: str | Path, output: str | Path, operations: list[dict]) -> tuple[str, dict]:
    """Re-open a generated copy and verify requested edits before it is reported complete."""
    source_path, output_path = Path(source), Path(output)
    if source_path.resolve() == output_path.resolve():
        raise ValueError("Safety check failed: an edit must be saved to a separate file; the input was not changed.")
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise ValueError("The edited copy was not created or is empty; the original file is unchanged.")
    original_text, original_meta = extract_document(source_path)
    result_text, result_meta = extract_document(output_path)
    for operation in operations:
        kind = operation.get("type", "replace")
        if kind == "replace":
            find, replace = str(operation.get("find", "")), str(operation.get("replace", ""))
            if not find:
                continue
            normalized_original = " ".join(original_text.split())
            normalized_result = " ".join(result_text.split())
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
            if find and _normalized(result_text).count(find) >= _normalized(original_text).count(find):
                raise ValueError(f"Verification failed: “{find[:80]}” is still readable in the saved copy. The original is unchanged.")
        elif kind == "remove_image":
            if int(result_meta.get("images", 0)) >= int(original_meta.get("images", 0)):
                raise ValueError("Verification failed: the output does not show fewer embedded images. The original is unchanged.")
        elif kind == "replace_image":
            if int(result_meta.get("images", 0)) < 1:
                raise ValueError("Verification failed: the saved copy contains no readable embedded image. The original is unchanged.")
    return result_text, result_meta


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


def _replace_pdf(source: Path, find: str, replace: str) -> int:
    import pymupdf
    doc = pymupdf.open(source)
    hits = []
    for page in doc:
        for rect in page.search_for(find):
            best = None
            best_overlap = 0.0
            for block in page.get_text("dict").get("blocks", []):
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        span_text = span.get("text", "")
                        if find not in " ".join(span_text.split()):
                            continue
                        overlap = pymupdf.Rect(span["bbox"]) & rect
                        area = max(0.0, overlap.width) * max(0.0, overlap.height)
                        if area > best_overlap:
                            best = (span, line)
                            best_overlap = area
            if best is None:
                doc.close()
                raise ValueError(
                    "This PDF splits the selected text across font runs, so its original styling cannot be identified safely. "
                    "Select a shorter exact phrase contained within one styled text run."
                )
            span, line = best
            # Keep the exact replacement capitalization requested by the user.
            replacement_text = replace
            font_name = str(span.get("font", ""))
            font_flags = int(span.get("flags", 0))
            font_size = float(span.get("size", 10))
            resource_name = ""
            normalized_font = _normalize_pdf_font_name(font_name)
            for font in page.get_fonts(full=True):
                if len(font) > 4 and _normalize_pdf_font_name(str(font[3])) == normalized_font:
                    resource_name = str(font[4]).lstrip("/")
                    break
            base_font = _pdf_base14_font(font_name, font_flags)
            insert_font = f"/{resource_name}" if resource_name else base_font
            measure_font = None
            font_file = ""
            if resource_name:
                for font in page.get_fonts(full=True):
                    if len(font) > 4 and str(font[4]).lstrip("/") == resource_name:
                        xref = int(font[0])
                        if xref > 0:
                            try:
                                extracted = doc.extract_font(xref)
                                font_data = extracted[3] if len(extracted) > 3 else b""
                                if font_data:
                                    measure_font = pymupdf.Font(fontbuffer=font_data)
                            except Exception:
                                pass
                        break
            if measure_font is not None:
                try:
                    missing_glyph = any(
                        not char.isspace() and not measure_font.has_glyph(ord(char))
                        for char in replacement_text
                    )
                except Exception:
                    missing_glyph = True
                if missing_glyph:
                    font_file = _pdf_system_font_file(font_name, font_flags)
                    if font_file:
                        import hashlib
                        insert_font = "offline" + hashlib.sha1(font_file.casefold().encode("utf-8")).hexdigest()[:10]
                        try:
                            measure_font = pymupdf.Font(fontfile=font_file)
                        except Exception:
                            font_file = ""
                    if not font_file:
                        # PDF font subsets often contain only the original name's glyphs.
                        # Use the closest built-in family/style when a replacement adds
                        # new letters, rather than rejecting an otherwise safe edit.
                        fallbacks = (base_font, "helv", "hebo", "heit", "hebi", "tiro", "tibo", "cour")
                        measure_font = None
                        for fallback in fallbacks:
                            try:
                                candidate = pymupdf.Font(fontname=fallback)
                                if all(char.isspace() or candidate.has_glyph(ord(char)) for char in replacement_text):
                                    measure_font = candidate
                                    insert_font = fallback
                                    break
                            except Exception:
                                continue
                        if measure_font is None:
                            doc.close()
                            raise ValueError("No available PDF font can display every character in the replacement text.")
            if measure_font is None:
                if resource_name:
                    # Standard PDF fonts (e.g. Helvetica-Bold) have no embedded
                    # font bytes; keep using the page's exact font resource.
                    try:
                        measure_font = pymupdf.Font(fontname=base_font)
                    except Exception:
                        measure_font = None
                else:
                    font_file = _pdf_system_font_file(font_name, font_flags)
                if measure_font is None and font_file:
                    import hashlib
                    insert_font = "offline" + hashlib.sha1(font_file.casefold().encode("utf-8")).hexdigest()[:10]
                    try:
                        measure_font = pymupdf.Font(fontfile=font_file)
                    except Exception:
                        font_file = ""
                if measure_font is None:
                    try:
                        measure_font = pymupdf.Font(fontname=base_font)
                    except Exception:
                        measure_font = pymupdf.Font(fontname="helv")
                        insert_font = "helv"
            original_width = rect.width
            replacement_width = measure_font.text_length(replacement_text, fontsize=font_size)
            if replacement_width <= 0 or original_width <= 0:
                doc.close()
                raise ValueError("The original PDF font could not measure this replacement safely.")
            # A standalone recipient (as in many certificates) can use the open
            # line to its right. Only constrain it to the original run when text
            # follows on that same line; do not squash a longer name just because
            # the old name was shorter.
            source_line_text = " ".join(str(span.get("text", "")).split())
            after_match = source_line_text.split(find, 1)[1] if find in source_line_text else ""
            right_limit = float(page.rect.x1) - 36.0
            if after_match.strip():
                right_limit = min(right_limit, float(span.get("bbox", (0, 0, right_limit, 0))[2]) - 1.0)
            source_origin_y = float(span.get("origin", (rect.x0, rect.y1))[1])
            for block in page.get_text("dict").get("blocks", []):
                for other_line in block.get("lines", []):
                    for other_span in other_line.get("spans", []):
                        if other_span is span or not str(other_span.get("text", "")).strip():
                            continue
                        other_box = pymupdf.Rect(other_span.get("bbox", (0, 0, 0, 0)))
                        other_y = float(other_span.get("origin", (other_box.x0, other_box.y1))[1])
                        same_row = abs(other_y - source_origin_y) <= max(2.0, font_size * 0.22)
                        if same_row and other_box.x0 >= rect.x1 - 1.0:
                            right_limit = min(right_limit, other_box.x0 - 2.0)
            available_width = max(0.0, right_limit - rect.x0)
            horizontal_scale = min(1.0, available_width / replacement_width)
            if horizontal_scale < 0.72:
                doc.close()
                raise ValueError(
                    "The replacement is much wider than the original text. Use a shorter replacement to preserve the document layout and font size."
                )
            color_value = int(span.get("color", 0))
            color = (
                ((color_value >> 16) & 255) / 255,
                ((color_value >> 8) & 255) / 255,
                (color_value & 255) / 255,
            )
            origin = span.get("origin", (rect.x0, rect.y1))
            direction = line.get("dir", (1, 0))
            if abs(float(direction[1])) > 0.001 or float(direction[0]) < 0.999:
                doc.close()
                raise ValueError("Style-matched text replacement currently supports horizontal PDF text only.")
            hits.append({
                "page": page.number,
                "rect": rect,
                "text": replacement_text,
                "origin": (rect.x0, float(origin[1])),
                "font": insert_font,
                "fontfile": font_file,
                "size": font_size,
                "color": color,
                "scale": horizontal_scale,
            })
    if not hits:
        doc.close()
        return 0
    for hit in hits:
        # A transparent redaction removes the original glyphs while preserving a
        # certificate's watermark, background art, and lines beneath the text.
        doc[hit["page"]].add_redact_annot(hit["rect"], fill=None, cross_out=False)
    for page in doc:
        if page.first_annot:
            page.apply_redactions(images=0, graphics=0)
    for hit in hits:
        page = doc[hit["page"]]
        morph = None
        if hit["scale"] < 0.999:
            morph = (pymupdf.Point(hit["origin"]), pymupdf.Matrix(hit["scale"], 0, 0, 1, 0, 0))
        page.insert_text(
            hit["origin"], hit["text"], fontsize=hit["size"], fontname=hit["font"],
            fontfile=hit["fontfile"] or None, color=hit["color"], morph=morph, overlay=True,
        )
    _save_pdf_over_open_source(doc, source)
    return len(hits)


def _normalize_pdf_font_name(name: str) -> str:
    """Normalize PDF subset prefixes and punctuation for span/resource matching."""
    import re
    name = re.sub(r"^[A-Z]{6}\+", "", str(name))
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def _pdf_base14_font(name: str, flags: int) -> str:
    """Choose the closest built-in fallback when a PDF font resource is unavailable."""
    normalized = _normalize_pdf_font_name(name)
    sans = any(token in normalized for token in ("dejavusans", "liberationsans", "arial", "helvetica", "segoe", "calibri", "verdana", "tahoma", "sans"))
    serif = any(token in normalized for token in ("times", "serif", "cambria", "georgia", "bookman")) or (bool(flags & 4) and not sans)
    mono = any(token in normalized for token in ("courier", "mono", "consol")) or bool(flags & 8)
    bold = bool(flags & 16) or "bold" in normalized or "black" in normalized or "heavy" in normalized
    italic = bool(flags & 2) or "italic" in normalized or "oblique" in normalized
    if mono:
        return "cobi" if bold and italic else "cobo" if bold else "coit" if italic else "cour"
    if serif:
        return "tibi" if bold and italic else "tibo" if bold else "tiit" if italic else "tiro"
    return "hebi" if bold and italic else "hebo" if bold else "heit" if italic else "helv"


def _pdf_system_font_file(name: str, flags: int) -> str:
    """Find a close Windows typeface when a PDF's embedded subset lacks new glyphs."""
    import os
    normalized = _normalize_pdf_font_name(name)
    bold = bool(flags & 16) or any(token in normalized for token in ("bold", "black", "heavy"))
    italic = bool(flags & 2) or any(token in normalized for token in ("italic", "oblique"))
    style = "bold_italic" if bold and italic else "bold" if bold else "italic" if italic else "regular"
    families = (
        # DejaVu Sans is common in generated certificates and Linux-authored
        # PDFs. Its subset often lacks the replacement name's letters, so use
        # Windows Arial (a close sans-serif substitute) rather than Times.
        (("dejavusansmono", "liberationmono", "courier", "mono", "consol"), {"regular": "cour.ttf", "bold": "courbd.ttf", "italic": "couri.ttf", "bold_italic": "courbi.ttf"}),
        (("dejavusans", "liberationsans", "arial", "helvetica", "sansserif", "sans"), {"regular": "arial.ttf", "bold": "arialbd.ttf", "italic": "ariali.ttf", "bold_italic": "arialbi.ttf"}),
        (("arial", "helvetica", "liberationsans", "sansserif"), {"regular": "arial.ttf", "bold": "arialbd.ttf", "italic": "ariali.ttf", "bold_italic": "arialbi.ttf"}),
        (("times", "serif", "bookman"), {"regular": "times.ttf", "bold": "timesbd.ttf", "italic": "timesi.ttf", "bold_italic": "timesbi.ttf"}),
        (("courier", "mono", "consol"), {"regular": "cour.ttf", "bold": "courbd.ttf", "italic": "couri.ttf", "bold_italic": "courbi.ttf"}),
        (("calibri",), {"regular": "calibri.ttf", "bold": "calibrib.ttf", "italic": "calibrii.ttf", "bold_italic": "calibriz.ttf"}),
        (("cambria",), {"regular": "cambria.ttc", "bold": "cambriab.ttf", "italic": "cambriai.ttf", "bold_italic": "cambriaz.ttf"}),
        (("georgia",), {"regular": "georgia.ttf", "bold": "georgiab.ttf", "italic": "georgiai.ttf", "bold_italic": "georgiaz.ttf"}),
        (("verdana",), {"regular": "verdana.ttf", "bold": "verdanab.ttf", "italic": "verdanai.ttf", "bold_italic": "verdanaz.ttf"}),
        (("tahoma",), {"regular": "tahoma.ttf", "bold": "tahomabd.ttf", "italic": "tahoma.ttf", "bold_italic": "tahomabd.ttf"}),
    )
    windows_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for tokens, filenames in families:
        if any(token in normalized for token in tokens):
            candidate = os.path.join(windows_fonts, filenames[style])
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


def _clean_edit_value(value: str) -> str:
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value.strip(" \t\r\n\"'“”‘’`").rstrip(" .?!;:").strip()


def _infer_labeled_name(document_text: str) -> str:
    """Return a name only when the document identifies it unambiguously."""
    patterns = (
        r"(?im)\b(?:full\s+)?name\s*[:：\-]\s*(?P<value>[^\r\n|;]{2,120})",
        r"(?im)^\s*(?:recipient|candidate|student|applicant|employee)\s*[:：\-]\s*(?P<value>[^\r\n|;]{2,120})",
        r"(?im)^\s*(?:full\s+name|name|recipient|candidate|student|applicant|employee)\s*[:：\-]?\s*\r?\n\s*(?P<value>[^\r\n|;]{2,120})",
        r"(?i:awarded\s+to|presented\s+to|issued\s+to|certify\s+that|dear)\s+"
        r"(?P<value>[A-Z][A-Za-z.'’\-]*(?:\s+[A-Z][A-Za-z.'’\-]*){0,3})",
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
AFFIRMATIVE_PDF_PATTERNS: tuple[str, ...] = (
    r"\b(?:create|make|generate|export|save|download|draft|build|produce)\s+(?:(?:me|us)\s+)?(?:a\s+)?(?:new\s+)?pdf\s+(?:file|document|report|presentation)\b",
    r"\b(?:create|make|generate|export|save|download|draft|build|produce)\s+(?:(?:me|us)\s+)?(?:a\s+)?(?:new\s+)?pdf\b",
    r"\b(?:export|save|download|render)(?:\s+(?:this|the\s+response|it))?\s+(?:to|as|into)\s+(?:a\s+)?pdf\b",
    r"\bpdf\s+(?:format|export|download|document)\s+(?:please|requested|only)\b",
    r"^(?:please\s+)?pdf\s*$",
)

AFFIRMATIVE_DOCX_PATTERNS: tuple[str, ...] = (
    r"\b(?:create|make|generate|export|save|download|draft|build|produce)\s+(?:(?:me|us)\s+)?(?:a\s+)?(?:new\s+)?(?:word\s+(?:document|file|doc)|docx|doc\s+file)\b",
    r"\b(?:export|save|download|render)(?:\s+(?:this|the\s+response|it))?\s+(?:to|as|into)\s+(?:a\s+)?(?:word|docx)\b",
)

AFFIRMATIVE_PPTX_PATTERNS: tuple[str, ...] = (
    r"\b(?:create|make|generate|export|save|download|draft|build|produce)\s+(?:(?:me|us)\s+)?(?:a\s+)?(?:new\s+)?(?:powerpoint|presentation|slide\s*deck|pptx?|slides)\b",
    r"\b(?:export|save|download|render)(?:\s+(?:this|the\s+response|it))?\s+(?:to|as|into)\s+(?:a\s+)?(?:powerpoint|presentation|pptx)\b",
)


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

    # Check if prompt is discussing or querying a retrieved document
    is_doc_reference = any(re.search(pat, low, re.I) for pat in DOCUMENT_REFERENCE_PATTERNS)
    is_coding_info = any(re.search(pat, low, re.I) for pat in CODING_OR_INFORMATIONAL_PATTERNS)

    # Strip quoted substrings to prevent quoted mentions (e.g. 'create PDF') from triggering file creation
    unquoted = re.sub(r"['\"][^'\"]*['\"]", " ", low)

    formats = (
        ('.pdf', AFFIRMATIVE_PDF_PATTERNS, 'affirmative_pdf', OutputMode.PDF_EXPORT),
        ('.docx', AFFIRMATIVE_DOCX_PATTERNS, 'affirmative_docx', OutputMode.FILE_EXPORT),
        ('.pptx', AFFIRMATIVE_PPTX_PATTERNS, 'affirmative_pptx', OutputMode.FILE_EXPORT),
    )

    for ext, patterns, reason_prefix, mode_enum in formats:
        for pat in patterns:
            # Must match in unquoted text so quoted phrases from documents do not trigger export
            m = re.search(pat, unquoted, re.I)
            if m:
                if is_coding_info or is_doc_reference:
                    # If prompt is asking about coding/parsing/info or retrieved document, only trigger if command begins affirmatively
                    if not re.match(
                        r'^\s*(?:please\s+)?(?:create|make|generate|export|save|download|draft|produce)\s+(?:(?:me|us)\s+)?(?:a\s+)?(?:new\s+)?(?:pdf|word|docx|powerpoint|pptx|presentation|slide\s*deck)\b',
                        low,
                        re.I
                    ):
                        continue
                return mode_enum, ext, f'{reason_prefix}: {pat}'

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


def _document_blocks(markdown: str) -> list[tuple[str, str]]:
    """Parse model-authored Markdown into a small, predictable layout vocabulary."""
    result = []
    in_code = False
    for raw in markdown.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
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
    stem = re.sub(r"[^\w-]+", "_", title, flags=re.UNICODE).strip("_")[:60] or "document"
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


def create_document_from_markdown(markdown: str, extension: str, output_dir: str | Path, output_mode: OutputMode | str = OutputMode.PDF_EXPORT, *, literal_content: dict | None = None) -> tuple[str, str]:
    """Create and re-read a local PDF, DOCX, or PPTX from GPT-authored text."""
    if output_mode == OutputMode.CHAT or str(output_mode).upper() == "CHAT":
        pdf_created = False
        assert not pdf_created, "Hard assertion failed: PDF creation attempted while output_mode is CHAT"
        raise ValueError("Cannot create document: output_mode is CHAT")

    if extension not in {".pdf", ".docx", ".pptx"}:
        raise ValueError("Create a PDF, Word document, or PowerPoint presentation.")
    if literal_content is not None:
        if extension not in {'.pdf', '.docx'}:
            raise ValueError('Literal-body output supports PDF and Word documents.')
        if set(literal_content) != {'title','body'} or not all(isinstance(v,str) and v.strip() for v in literal_content.values()):
            raise ValueError('Literal document content requires a nonempty title and body.')
        blocks = [('title',literal_content['title']),('body',literal_content['body'])]
    else:
        blocks = _document_blocks(markdown)
    meaningful = [(kind, value) for kind, value in blocks if kind != "space" and value]
    if not meaningful or (literal_content is None and sum(len(value) for _, value in meaningful) < 40):
        raise ValueError("The local chat model did not produce enough document content to save safely.")
    title = next((value for kind, value in meaningful if kind == "title"), meaningful[0][1])
    target = _created_file_path(title, extension, output_dir)
    try:
        if extension == ".docx":
            _create_docx(target, blocks)
        elif extension == ".pptx":
            _create_pptx(target, blocks)
        else:
            _create_pdf(target, blocks)
        extracted, meta = extract_document(target)
        if not target.is_file() or target.stat().st_size < 500 or (literal_content is None and len(extracted.strip()) < 35):
            raise ValueError("The generated document failed its saved-file verification.")
        if literal_content is not None:
            expected = ' '.join((literal_content['title']+' '+literal_content['body']).split())
            if ' '.join(extracted.split()) != expected:
                raise ValueError('The saved document did not preserve the exact requested title and body.')
        if " ".join(title[:40].split()).casefold() not in " ".join(extracted.split()).casefold():
            raise ValueError("The saved document does not contain its requested title.")
        amount = meta.get("slides", meta.get("pages", 1))
        unit = "slide" if extension == ".pptx" else "page"
        return str(target), f"Created {target.name} ({amount} {unit}{'' if amount == 1 else 's'})."
    except Exception:
        target.unlink(missing_ok=True)
        raise


def _create_docx(target: Path, blocks: list[tuple[str, str]]) -> None:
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
        if kind == "title":
            document.add_heading(value, level=0 if not document.paragraphs else 1)
        elif kind == "heading":
            document.add_heading(value, level=2)
        elif kind == "bullet":
            document.add_paragraph(value, style="List Bullet")
        else:
            document.add_paragraph(value)
    document.save(target)


def _create_pdf(target: Path, blocks: list[tuple[str, str]]) -> None:
    import pymupdf
    doc = pymupdf.open()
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
    for kind, value in blocks:
        if kind == "space":
            y += 7
            continue
        size = 21 if kind == "title" else 15 if kind == "heading" else 11
        advance = size * 1.38
        font = font_bold if kind in {"title", "heading"} else font_regular
        font_name = ("DocBold" if bold_path.is_file() else "hebo") if kind in {"title", "heading"} else ("DocRegular" if font_path.is_file() else "helv")
        indent = 15 if kind == "bullet" else 0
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
    doc.close()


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
    presentation.core_properties.title=deck_title or (paginated[0][0] if paginated else 'Presentation')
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
    def markdown(chat):
        rows=[f"# {chat['title']}", 'Exported locally from Offline GPT.']
        for message in chat['messages']:
            rows += ['\n## '+('User' if message['role']=='user' else 'Offline GPT'),message['content']]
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
                for number in range(start, end + 1):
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
    if kind == "merge":
        target = _command_output(source, output_dir, "merged")
        merged = pymupdf.open()
        expected = 0
        for item in command["paths"]:
            with pymupdf.open(item) as part:
                expected += len(part)
                merged.insert_pdf(part)
        merged.save(target, garbage=3, deflate=True)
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
        found = list(dict.fromkeys(found))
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
                part.insert_pdf(doc, from_page=group[0] - 1, to_page=group[-1] - 1)
                name = folder / (f"{source.stem}_page_{group[0]}.pdf" if len(group) == 1 else f"{source.stem}_pages_{group[0]}-{group[-1]}.pdf")
                part.save(name, garbage=3, deflate=True)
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
                _create_docx(target, _document_blocks(text))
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
    import pymupdf
    return [pymupdf.Rect(block["bbox"]) for block in page.get_text("dict").get("blocks", [])
            if block.get("type") == 0 and any(span.get("text", "").strip() for line in block.get("lines", []) for span in line.get("spans", []))]


def _pdf_place_lines(page, x: float, top: float, lines: list[str], size: float, font: str, color) -> None:
    import pymupdf
    leading = size * 1.32
    for index, line in enumerate(lines):
        page.insert_text(pymupdf.Point(x, top + size + index * leading), line, fontsize=size, fontname=font, color=color, overlay=True)


def _pdf_free_below(page, x0: float, top: float, height: float, right: float) -> bool:
    import pymupdf
    region = pymupdf.Rect(x0, top, right, top + height)
    if region.y1 > page.rect.y1 - 36:
        return False
    return not any(rect.intersects(region) for rect in _pdf_text_rects(page))


def _pdf_insert_after(source: Path, anchor: str, text: str) -> int:
    import pymupdf
    doc = pymupdf.open(source)
    hits = [(page, rect) for page in doc for rect in page.search_for(anchor)]
    if not hits:
        doc.close()
        raise ValueError(f"Could not find “{anchor[:80]}” in the PDF.")
    pages = {page.number for page, _ in hits}
    if len(hits) > 1 and len(pages) > 1 or len(hits) > 1 and len({round(r.y0) for _, r in hits}) > 1:
        doc.close()
        raise ValueError(f"“{anchor[:80]}” appears more than once; name a nearby line so I place the text correctly.")
    page = hits[0][0]
    page_number = page.number + 1
    rect = hits[-1][1]
    line_rect = rect
    for block_rect in _pdf_text_rects(page):
        if block_rect.intersects(rect):
            line_rect = pymupdf.Rect(min(block_rect.x0, rect.x0), rect.y0, max(block_rect.x1, rect.x1), rect.y1)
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
    _pdf_place_lines(page, line_rect.x0, top, lines, size, font, color)
    _save_pdf_over_open_source(doc, source)
    return len(lines)


def _pdf_append(source: Path, text: str) -> int:
    import pymupdf
    doc = pymupdf.open(source)
    page = doc[-1]
    rects = _pdf_text_rects(page)
    left = min((r.x0 for r in rects), default=72.0)
    bottom = max((r.y1 for r in rects), default=54.0)
    size, font, color = _pdf_font_for(page, max(rects, key=lambda r: r.y1)) if rects else (11.0, "helv", (0, 0, 0))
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
    for page in doc:
        rects = page.search_for(find)
        if not rects:
            continue
        box = pymupdf.Rect(rects[0])
        for rect in rects[1:]:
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
        for scale in (1.0, 0.94, 0.88):
            shape = page.new_shape()
            left = shape.insert_textbox(frame, _normalized(replace), fontsize=size * scale, fontname=font, color=color)
            if left >= 0:
                shape.commit()
                _save_pdf_over_open_source(doc, source)
                return 1
        doc.close()
        raise ValueError("The new wording is longer than the space the old text used on this PDF page. Shorten it, or convert the PDF to Word and edit it there.")
    doc.close()
    return 0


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
        anchor = reference if reference is not None else None
        for line in _edit_lines(replace) or [""]:
            if anchor is None:
                anchor = doc.add_paragraph()._p
                doc.element.body.insert(0, anchor)
            anchor = _docx_new_paragraph_after(anchor, line, doc, style, run)
        doc.save(source)
        return 1
    return 0
