"""Spreadsheet engine (owner 2026-12-14, super-app suite 3): Markdown tables -> a real Excel workbook.

The local model writes plain Markdown tables. Everything that has to be exact is done here: numbers are read
from the cells, totals are live SUM formulas whose results are worked out here (so every reader sees them),
a native chart is drawn from the data, and the saved file is read back and checked before it is offered.
Formulas the model writes itself are kept only when they use cell references, numbers, + - * / and
SUM/AVERAGE/MIN/MAX/ROUND/ABS; anything else is saved as plain text, never as a formula.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from pathlib import Path

MAX_SHEETS = 20
MAX_ROWS = 5000
MAX_COLUMNS = 50
SHEET_NAME_MAX = 31

_CURRENCY = "$€£₹¥"
# 1,234,567 and the Indian 12,34,567 / 5,00,000 groupings; "Rs." / "INR" are rupees.
_NUMBER = re.compile(r"^\(?([-+])?\s*([$€£₹¥]|Rs\.?|INR)?\s*(\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3}|\d+)(\.\d+)?\s*(%)?\)?$", re.I)
# Sheets of marks or scores get an Average row: adding up students' marks means nothing.
_AVERAGED = re.compile(r"\b(?:marks?|scores?|grades?|exams?|tests?|results?|ratings?|gpa|cgpa|attendance|temperatures?)\b", re.I)
_NOT_SUMMED = re.compile(r"%|\b(?:rate|ratio|avg|average|mean|median|price|margin|share|score|growth|percent(?:age)?|"
                         r"per|unit\s+cost|cost\s+per|rank|rating|age|index|balance|outstanding|opening|closing|remaining)\b", re.I)
# Columns of numbers that name things (IDs, codes, years): never added up or charted.
_LABEL_COLUMN = re.compile(r"\b(?:id|code|zip|postcode|phone|sku|year|serial)\b|^\s*(?:#|no\.?|(?:order|invoice|item|account|row)\s*(?:no\.?|number|#))\s*$", re.I)
_TOTAL_LABEL = re.compile(r"^\s*(?:grand\s+)?(?:totals?|sum|overall)\b", re.I)
_TIME_LIKE = re.compile(r"^(?:\d{4}\b|Q[1-4]\b|H[12]\b|FY\s?\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b|"
                        r"(?:week|month|day|wk)\s*\d+|\d{4}-\d{2}(?:-\d{2})?$|\d{1,2}/\d{1,2}(?:/\d{2,4})?$)", re.I)
_FORMULA_TOKENS = re.compile(r"\s*(?:(?P<range>\$?[A-Z]{1,2}\$?\d{1,5}:\$?[A-Z]{1,2}\$?\d{1,5})|(?P<ref>\$?[A-Z]{1,2}\$?\d{1,5})|"
                             r"(?P<func>SUM|AVERAGE|MIN|MAX|ROUND|ABS|PMT)(?=\s*\()|(?P<num>\d+(?:\.\d+)?)|(?P<op>[-+*/(),]))", re.I)


# ---------------------------------------------------------------- reading what the model wrote
def clean_cell(text: str) -> str:
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", str(text or ""))
    value = re.sub(r"(\*\*|__)(.+?)\1", r"\2", value)
    value = re.sub(r"(?<![\w*])([*_])(?!\s)(.+?)(?<!\s)\1(?![\w*])", r"\2", value)
    return " ".join(value.replace("`", "").split())


def parse_number(text: str) -> dict | None:
    """'$1,250.50' / '(40)' / '12%' / '-3' -> {'value', 'currency', 'percent', 'decimals'}; anything else -> None.
    A percentage becomes its fraction (12% -> 0.12) so Excel shows and calculates it as a percentage."""
    raw = str(text or "").strip()
    if not raw or re.match(r"^0\d", raw.lstrip("+-$€£₹¥ ")):  # leading zeros are codes (zip, ID), not numbers
        return None
    match = _NUMBER.match(raw)
    if not match:
        return None
    sign, currency, whole, fraction, percent = match.groups()
    if currency and currency[0] in "RrIi":
        currency = "₹"
    value = float(whole.replace(",", "") + (fraction or ""))
    if sign == "-" or (raw.startswith("(") and raw.endswith(")")):
        value = -value
    decimals = len(fraction) - 1 if fraction else 0
    if percent:
        value /= 100
    return {"value": value, "currency": currency or "", "percent": bool(percent), "decimals": decimals}


_DIVIDER_ROW = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$")


def pipe_tables(markdown: str) -> str:
    """Tables written without the outer pipes ("Category | Amount" over "--- | ---"), or with the header row put in a
    heading ("## Category | Amount ($)" over "Food | 650"), get them: Markdown allows both and the local model writes
    both (installed eval 2026-12-14: 3 of 8 expense sheets were refused as "no table"). Code is left alone."""
    lines = str(markdown or "").replace("\r\n", "\n").split("\n")
    out, in_code, i = [], False, 0
    bare = lambda s: "|" in s and not s.lstrip().startswith(("|", "#", ">", "-", "*", "+", "`")) and s.strip()
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith("```"):
            in_code = not in_code
        if in_code or not bare(line) and not (_DIVIDER_ROW.match(line) and not line.lstrip().startswith("|")):
            out.append(line)
            i += 1
            continue
        j = i
        while j < len(lines) and (bare(lines[j]) or (_DIVIDER_ROW.match(lines[j]) and not lines[j].lstrip().startswith("|"))):
            j += 1
        run = lines[i:j]
        counts = {r.strip().strip("|").count("|") for r in run if not _DIVIDER_ROW.match(r)}
        divided = any(_DIVIDER_ROW.match(r) for r in run)
        heading = re.match(r"^\s*#{1,6}\s+(.+\|.+?)\s*#*\s*$", out[-1]) if out else None
        if heading and heading.group(1).count("|") in counts and len(counts) == 1:
            out[-1] = "| " + heading.group(1).strip().strip("|").strip() + " |"
            if not divided:
                out.append("|" + "---|" * (heading.group(1).count("|") + 1))
            divided = True
        if (divided and len(run) >= 2) or (len(run) >= 3 and len(counts) == 1):
            out.extend("| " + r.strip().strip("|").strip() + " |" for r in run)
        else:
            out.extend(run)
        i = j
    return "\n".join(out)


def _table_row(line: str) -> list[str] | None:
    line = line.strip()
    if not (line.startswith("|") and line.endswith("|") and line.count("|") >= 3):
        return None
    return [clean_cell(cell) for cell in line[1:-1].split("|")]


def _is_divider(cells: list[str]) -> bool:
    return any(cells) and all(re.fullmatch(r":?-{2,}:?", cell.replace(" ", "")) for cell in cells if cell)


def sheet_name(text: str, used: set) -> str:
    name = re.sub(r"[\[\]:*?/\\]", " ", clean_cell(text)).strip(" '") or "Sheet"
    name = " ".join(name.split())[:SHEET_NAME_MAX].strip() or "Sheet"
    base, number = name, 2
    while name.casefold() in used:
        suffix = f" {number}"
        name = base[:SHEET_NAME_MAX - len(suffix)].rstrip() + suffix
        number += 1
    used.add(name.casefold())
    return name


def has_sheet_table(markdown: str) -> bool:
    """The Markdown holds something a workbook can be made from (the same reading create_workbook uses)."""
    try:
        markdown_to_workbook(markdown)
        return True
    except ValueError:
        return False


def markdown_to_workbook(markdown: str, title: str = "") -> dict:
    """{'title', 'intro', 'sheets': [{'name', 'header', 'rows', 'notes'}]} from the model's Markdown."""
    lines = pipe_tables(markdown).split("\n")
    doc_title, intro, sheets = ("" if str(title or "").lstrip().startswith("|") else clean_cell(title)), [], []
    heading, pending_rows, notes_target, label_values, in_code = "", [], None, [], False

    def flush_table():
        nonlocal pending_rows, notes_target
        # Blank rows carry nothing (and a reader skips them, which put the saved total one row off).
        rows = [r for r in pending_rows if not _is_divider(r) and any(c.strip() for c in r)]
        pending_rows = []
        if len(rows) >= 2:
            width = min(MAX_COLUMNS, max(len(r) for r in rows))
            rows = [(r + [""] * width)[:width] for r in rows]
            seen: dict = {}
            for index, name in enumerate(rows[0]):  # blank and repeated names, numbered the way read_table names them
                name = name or f"Column {index + 1}"
                seen[name.casefold()] = seen.get(name.casefold(), 0) + 1
                rows[0][index] = name if seen[name.casefold()] == 1 else f"{name} {seen[name.casefold()]}"
            # A sentence the model wrote inside the table ("Total interest paid ... is about ₹32,717.") is a note, not a row.
            prose = [r for r in rows[1:] if len(r[0].split()) >= 6 and len(r[0]) > 40 and not any(c.strip() for c in r[1:])]
            body = [r for r in rows[1:] if not any(r is p for p in prose)]
            sheets.append({"heading": heading, "header": rows[0], "rows": body[:MAX_ROWS], "notes": [r[0] for r in prose]})
            notes_target = sheets[-1]

    for line in lines:
        if line.strip().startswith("```"):
            # A table the model fenced as ```markdown (or a bare ```) is still the table (battery 2026-12-14): only a fence
            # in another language is code to leave out.
            if in_code or not re.fullmatch(r"```\s*(?:markdown|md|table|text)?\s*", line.strip(), re.I):
                in_code = not in_code
            continue
        if in_code:
            continue
        cells = _table_row(line)
        if cells is not None:
            pending_rows.append(cells)
            continue
        if pending_rows:
            flush_table()
        stripped = line.strip()
        if not stripped:
            continue
        match = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", stripped)
        if match:
            text = clean_cell(match.group(2))
            if len(match.group(1)) == 1 and (not doc_title or text.casefold() == doc_title.casefold()):
                doc_title = text
            else:
                heading, notes_target = text, None
            continue
        text = clean_cell(re.sub(r"^(?:[-*+•]|\d+[.)])\s+", "", stripped))
        if not text:
            continue
        pair = re.match(r"^([^:]{1,60}):\s+(.{1,80})$", text)
        if pair and parse_number(pair.group(2).split()[0].rstrip(",;")) is not None:
            label_values.append((heading, pair.group(1).strip(), pair.group(2).strip()))
        if notes_target is not None:
            notes_target["notes"].append(text)
        else:
            intro.append((heading, text))
    if pending_rows:
        flush_table()
    if not sheets and len(label_values) >= 2:
        # No table, but "Label: value" lines: a two-column sheet of them (the lines are not repeated as notes).
        used_text = {f"{label}: {value}" for _, label, value in label_values}
        sheets.append({"heading": label_values[0][0] or "Data", "header": ["Item", "Value"],
                       "rows": [[label, value.split()[0].rstrip(",;")] for _, label, value in label_values], "notes": []})
        intro = [(h, t) for h, t in intro if t not in used_text]
    if not sheets:
        raise ValueError("The local model did not write a table for the spreadsheet.")
    used: set = set()
    for index, sheet in enumerate(sheets[:MAX_SHEETS]):
        sheet["name"] = sheet_name(sheet.pop("heading") or (doc_title if len(sheets) == 1 else f"Sheet {index + 1}") or "Sheet 1", used)
    return {"title": doc_title or sheets[0]["name"], "intro": [t for _, t in intro], "sheets": sheets[:MAX_SHEETS]}


# ---------------------------------------------------------------- planning cells, totals and charts
def _column_letter(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def _cell_ref(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"\$?([A-Z]{1,2})\$?(\d{1,5})", text.upper())
    column = 0
    for char in match.group(1):
        column = column * 26 + ord(char) - 64
    return int(match.group(2)) - 1, column - 1


def safe_formula(text: str) -> str | None:
    """'=B2-C2' / '=SUM(B2:B9)' as an expression of the allowed pieces only; None for anything else."""
    body = str(text or "").strip()
    if not body.startswith("=") or len(body) > 300:
        return None
    body, position, out = body[1:], 0, []
    while position < len(body):
        match = _FORMULA_TOKENS.match(body, position)
        if not match or match.end() == position:
            return None
        out.append(match.group(0).strip().upper())
        position = match.end()
    formula = "".join(out)
    return formula if formula and re.search(r"[A-Z]+\d|\d", formula) else None


class _Evaluator:
    """Works out allowed formulas over the planned grid so the saved file carries their results."""
    _ops = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}

    def __init__(self, grid: list[list]):
        self.grid, self.busy = grid, set()

    def value(self, row: int, column: int) -> float:
        if row < 0 or column < 0 or row >= len(self.grid) or column >= len(self.grid[row]):
            return 0.0
        cell = self.grid[row][column]
        if cell["kind"] == "number":
            return cell["value"]
        if cell["kind"] != "formula":
            return 0.0
        if "result" not in cell:
            if (row, column) in self.busy:
                raise ValueError("circular formula")
            self.busy.add((row, column))
            try:
                cell["result"] = self.run(cell["formula"])
            finally:
                self.busy.discard((row, column))
        return cell["result"]

    def run(self, formula: str) -> float:
        def cells(match):
            first, last = (_cell_ref(p) for p in match.group(0).split(":"))
            return "[" + ",".join(f"_v({r},{c})" for r in range(min(first[0], last[0]), max(first[0], last[0]) + 1)
                                  for c in range(min(first[1], last[1]), max(first[1], last[1]) + 1)) + "]"
        text = re.sub(r"\$?[A-Z]{1,2}\$?\d{1,5}:\$?[A-Z]{1,2}\$?\d{1,5}", cells, formula)
        text = re.sub(r"(?<![A-Z_])\$?([A-Z]{1,2})\$?(\d{1,5})\b", lambda m: "_v(%d,%d)" % _cell_ref(m.group(0)), text)
        return float(self._eval(ast.parse(text, mode="eval").body))

    def _eval(self, node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in self._ops:
            left, right = self._eval(node.left), self._eval(node.right)
            if isinstance(node.op, ast.Div) and right == 0:
                raise ValueError("division by zero")
            return self._ops[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = self._eval(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.List):
            return [self._eval(item) for item in node.elts]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name = node.func.id
            if name == "_v":
                return self.value(*(self._eval(a) for a in node.args))
            values = []
            for arg in node.args:
                item = self._eval(arg)
                values.extend(item if isinstance(item, list) else [item])
            if name == "SUM":
                return math.fsum(values)
            if name == "AVERAGE":
                return math.fsum(values) / len(values) if values else 0.0
            if name in ("MIN", "MAX"):
                return (min if name == "MIN" else max)(values) if values else 0.0
            if name == "ABS" and len(values) == 1:
                return abs(values[0])
            if name == "PMT" and len(values) == 3:  # Excel's PMT(rate, periods, present value): the payment, negative for a loan
                rate, periods, present = values
                if periods <= 0:
                    raise ValueError("no periods")
                return -present / periods if rate == 0 else -present * rate / (1 - (1 + rate) ** -periods)
            if name == "ROUND" and len(values) in (1, 2):
                digits = int(values[1]) if len(values) == 2 else 0
                return float(round(values[0], digits))
        raise ValueError("formula not allowed")


_KEY_VALUE = re.compile(r"^\s*(?:parameters?|metrics?|fields?|attributes?|propert(?:y|ies)|keys?|settings?|inputs?|variables?|assumptions?|"
                        r"details?|specifications?|specs?|loan\s+details?|summary)\s*$", re.I)
_UNIT_LABEL = re.compile(r"\b(?:rate|interest|%|percent|tenure|term|period|months?|years?|duration|ratio|count|number\s+of|no\.?\s+of)\b", re.I)


_LOAN = {"principal": r"\b(?:loan\s+amount|principal|amount\s+borrowed|loan\s+value|loan)\b",
         "rate": r"\b(?:interest(?:\s+rate)?|rate(?:\s+of\s+interest)?|roi)\b",
         "tenure": r"\b(?:tenure|term|period|duration|months?|years?)\b",
         "payment": r"\b(?:emi|monthly\s+(?:payment|instal+ments?|repayment))\b",
         "total_paid": r"^\s*total\s+(?:amount\s+)?(?:payment|payable|paid|repayment|amount)\b",
         "total_interest": r"^\s*total\s+interest\b"}


def _loan_payment(grid: list[list]) -> None:
    """A loan summary (amount, yearly rate, tenure, EMI): the EMI and totals become formulas instead of the model's
    arithmetic (found on 2026-12-14: Qwen wrote ₹43,155 for ₹5,00,000 at 9% over 12 months; the EMI is ₹43,725)."""
    if len(grid[0]) < 2:
        return
    found = {}
    for r in range(1, len(grid)):  # "Total payment" may be the last row, kept as the model's total
        if grid[r][1].get("total"):
            return  # a summed table, not a loan summary
        label, cell = grid[r][0].get("text", ""), grid[r][1]
        for role in ("total_interest", "total_paid", "payment", "principal", "rate", "tenure"):
            if role not in found and re.search(_LOAN[role], label, re.I):
                if role in ("total_interest", "total_paid", "payment") or cell["kind"] == "number":
                    found[role] = r
                break
    if not all(k in found for k in ("principal", "rate", "tenure", "payment")):
        return
    rate_cell, tenure_label = grid[found["rate"]][1], grid[found["tenure"]][0]["text"]
    if re.search(r"\bmonth(?:ly)?\b", grid[found["rate"]][0]["text"], re.I) or not 0 < rate_cell["value"] < 100:
        return  # a monthly or odd rate is left as written
    ref = lambda role: f"B{found[role] + 1}"  # noqa: E731
    rate = ref("rate") if rate_cell["percent"] or rate_cell["value"] < 1 else f"{ref('rate')}/100"
    periods = f"{ref('tenure')}*12" if re.search(r"\byears?\b", tenure_label, re.I) else ref("tenure")
    payment = f"ROUND(PMT({rate}/12,{periods},-{ref('principal')}),2)"
    grid[found["payment"]][1] = {"kind": "formula", "formula": payment}
    if "total_paid" in found:
        grid[found["total_paid"]][1] = {"kind": "formula", "formula": f"{ref('payment')}*{periods}"}
    if "total_interest" in found:
        grid[found["total_interest"]][1] = {"kind": "formula", "formula": f"{ref('payment')}*{periods}-{ref('principal')}"}


# Columns a person works out from others: written as formulas when a formula gives the model's numbers in every row.
_DERIVED = re.compile(r"%|\b(?:totals?|sum|sub-?total|average|avg|mean|profit|margin|markup|growth|change|chg|mom|yoy|qoq|wow|increase|"
                      r"decrease|diff(?:erence)?|variance|value|amount|gst|tax|vat|cgst|sgst|igst|net|gross|savings?|gain|loss|"
                      r"revenue|sales|cost|payable|due|balance|score|percent(?:age)?)\b", re.I)


def _derive_columns(grid: list[list], header: list[str], data_end: int) -> dict:
    """Profit, margin, growth (also month on month / year on year), totals and averages across a row, tax at a stated rate,
    quantity x price: the model's typed numbers become formulas when a formula reproduces every one of them
    (intelligence eval 2026-12-14). Only columns to the left are used, so no formula ever refers to itself.
    Returns {column: (template(row) -> formula, sources, row_wise)} for the total row."""
    rows = range(1, data_end)
    width = len(header)
    if len(rows) < 2 or width < 3:
        return {}

    def number(r, c):
        cell = grid[r][c]
        if cell["kind"] == "number":
            return cell
        parsed = parse_number(cell.get("text", "")) if cell["kind"] == "text" else None
        return dict(parsed, kind="number", text=cell.get("text", "")) if parsed else None

    def blank(r, c):
        return grid[r][c]["kind"] == "text" and re.fullmatch(r"\s*(?:[-\u2013\u2014]|n/?a|na|nil|--)?\s*", grid[r][c].get("text", ""), re.I)

    values = [[(number(r, c) or {}).get("value") if r else None for c in range(width)] for r in range(len(grid))]
    numeric = [c for c in range(1, width) if not _LABEL_COLUMN.search(header[c] or "")
               and sum(values[r][c] is not None for r in rows) >= max(2, len(rows) - 1)
               and all(values[r][c] is not None or blank(r, c) for r in rows)]
    derived = {}
    for t in numeric:
        if not _DERIVED.search(header[t] or ""):
            continue
        cells = {r: number(r, t) for r in rows}
        targets = {r: cells[r] for r in rows if cells[r]}
        if len(targets) < 2:
            continue
        percent = sum(c["percent"] for c in targets.values()) > len(targets) / 2

        def close(r, x, cell):
            v, step = cell["value"], 10 ** -cell["decimals"] / (100 if cell["percent"] else 1)
            return x is not None and abs(x - v) <= max(step * 0.55, abs(v) * 0.005)

        sources = [c for c in numeric if c < t and c not in derived] + [c for c in derived if c < t]
        L = _column_letter
        candidates = []
        for a in sources:
            for b in sources:
                if a == b:
                    continue
                if a < b:
                    candidates += [
                        (lambda R, a=a, b=b: f"{L(b)}{R}-{L(a)}{R}", lambda r, a=a, b=b: values[r][b] - values[r][a], (a, b), False),
                        (lambda R, a=a, b=b: f"{L(a)}{R}-{L(b)}{R}", lambda r, a=a, b=b: values[r][a] - values[r][b], (a, b), False),
                        (lambda R, a=a, b=b: f"{L(a)}{R}+{L(b)}{R}", lambda r, a=a, b=b: values[r][a] + values[r][b], (a, b), False),
                        (lambda R, a=a, b=b: f"{L(a)}{R}*{L(b)}{R}", lambda r, a=a, b=b: values[r][a] * values[r][b], (a, b), False),
                        (lambda R, a=a, b=b: f"({L(b)}{R}-{L(a)}{R})/{L(a)}{R}", lambda r, a=a, b=b: (values[r][b] - values[r][a]) / values[r][a], (a, b), True),
                        (lambda R, a=a, b=b: f"({L(b)}{R}-{L(a)}{R})/{L(b)}{R}", lambda r, a=a, b=b: (values[r][b] - values[r][a]) / values[r][b], (a, b), True),
                    ]
                candidates.append((lambda R, a=a, b=b: f"{L(a)}{R}/{L(b)}{R}", lambda r, a=a, b=b: values[r][a] / values[r][b], (a, b), True))
        run = [c for c in range(1, t) if c in sources]
        for i in range(len(run)):
            for j in range(i + 1, len(run)):
                if run[j] - run[i] != j - i:
                    break  # a range is a block of neighbouring columns
                span = run[i:j + 1]
                candidates += [
                    (lambda R, s=span: f"SUM({L(s[0])}{R}:{L(s[-1])}{R})", lambda r, s=span: sum(values[r][c] for c in s), tuple(span), False),
                    (lambda R, s=span: f"AVERAGE({L(s[0])}{R}:{L(s[-1])}{R})", lambda r, s=span: sum(values[r][c] for c in s) / len(s), tuple(span), False),
                ]
        rate = re.search(r"(\d{1,2}(?:\.\d{1,2})?)\s*%", header[t] or "")
        if rate:
            k = float(rate.group(1)) / 100
            candidates += [(lambda R, a=a, k=k: f"{L(a)}{R}*{k:g}", lambda r, a=a, k=k: values[r][a] * k, (a,), False) for a in sources]
        if re.search(r"growth|change|chg|mom|yoy|qoq|wow|increase|decrease|diff|variance", header[t] or "", re.I):
            for a in sorted(sources, key=lambda c: (c != t - 1, -c)):  # the column just before, first
                candidates += [
                    (lambda R, a=a: f"({L(a)}{R}-{L(a)}{R - 1})/{L(a)}{R - 1}", lambda r, a=a: (values[r][a] - values[r - 1][a]) / values[r - 1][a], (a,), None),
                    (lambda R, a=a: f"{L(a)}{R}-{L(a)}{R - 1}", lambda r, a=a: values[r][a] - values[r - 1][a], (a,), None),
                ]
        # "Growth (%)" over 14.0, 12.24, -7.14: a ratio the model wrote times 100 without the % sign (installed eval 2026-12-14).
        per_hundred = not percent and bool(re.search(r"%|percent|pct", header[t] or "", re.I))
        for template, compute, used, divides in candidates:
            previous = divides is None
            span = [r for r in rows if not (previous and r == rows[0])]
            if previous and rows[0] in targets:
                continue  # growth over the row before needs the first row empty
            scale = 1
            try:
                if any(values[r][c] is None for r in span for c in used) or (previous and any(values[r - 1][c] in (None, 0) for r in span for c in used)):
                    continue
                if divides and any(values[r][c] == 0 for r in span for c in used):
                    continue
                if not all(close(r, compute(r), targets[r]) for r in span if r in targets):
                    if not (per_hundred and divides is not False and "/" in template(2)
                            and all(close(r, compute(r) * 100, targets[r]) for r in span if r in targets)):
                        continue
                    scale = 100
            except (TypeError, ZeroDivisionError):
                continue
            if sum(r in targets for r in span) < 2:
                continue
            decimals = max((c["decimals"] for c in targets.values()), default=0)
            currency = max((c["currency"] for c in targets.values()), key=[c["currency"] for c in targets.values()].count, default="")
            if scale == 100:
                percent, currency = True, ""  # the true ratio, shown as a percent: 0.14 reads 14.00%
            for r in rows:
                if r in span:
                    grid[r][t] = {"kind": "formula", "formula": template(r + 1), "percent": percent, "decimals": decimals, "currency": currency}
                else:
                    grid[r][t] = {"kind": "text", "text": ""}
            derived[t] = (template, used, not previous)
            break
    return derived


def plan_sheet(sheet: dict) -> dict:
    """Cells typed, number formats chosen per column, a total row of SUM formulas, and a chart choice."""
    header, rows = sheet["header"], sheet["rows"]
    width = len(header)
    grid = [[{"kind": "text", "text": h} for h in header]]
    for row in rows:
        planned = []
        for text in row:
            formula = safe_formula(text) if text.startswith("=") else None
            number = parse_number(text) if formula is None else None
            planned.append({"kind": "formula", "formula": formula} if formula else
                           dict(number, kind="number", text=text) if number else {"kind": "text", "text": text})
        grid.append(planned)
    averaged = bool(_AVERAGED.search(" ".join([sheet.get("name") or "", sheet.get("context") or "", *header])))
    model_total = len(grid) > 2 and (_TOTAL_LABEL.match(grid[-1][0].get("text", "")) or
                                     (averaged and re.match(r"^\s*(?:class\s+)?(?:average|mean)\b", grid[-1][0].get("text", ""), re.I)))
    data_end = len(grid) - 1 if model_total else len(grid)  # exclusive grid row index of the data rows
    derived = _derive_columns(grid, header, data_end)
    data = grid[1:data_end]
    formats, numeric = [], []
    for column in range(width):
        cells = [r[column] for r in data if r[column]["kind"] != "text" or r[column]["text"]]
        numbers = [c for c in cells if c["kind"] == "number" or (c["kind"] == "formula" and "percent" in c)]
        counted = sum(c["kind"] in ("number", "formula") for c in cells)
        is_numeric = bool(cells) and counted >= max(1, math.ceil(len(cells) * 0.8)) and counted >= 1
        if column == 0 and width > 1:
            is_numeric = False  # the first column names the rows, even when the names are years
        if is_numeric and numbers and column not in derived and all(c["kind"] == "number" and not c["percent"] and float(c["value"]).is_integer()
                                          and 1900 <= c["value"] <= 2100 for c in cells):
            is_numeric = False  # a column of years labels, it is not summed or charted
        currency = max((c["currency"] for c in numbers), key=[c["currency"] for c in numbers].count, default="")
        percent = sum(c["percent"] for c in numbers) > len(numbers) / 2 if numbers else False
        decimals = min(4, max((c["decimals"] for c in numbers), default=0))
        formats.append({"currency": currency, "percent": percent, "decimals": decimals})
        numeric.append(is_numeric)
        if not is_numeric:
            for r in data:  # a stray number in a text column keeps the text as written
                if r[column]["kind"] == "number":
                    r[column] = {"kind": "text", "text": r[column]["text"]}
    labels = {c for c in range(width) if _LABEL_COLUMN.search(header[c] or "")}
    if averaged:
        summed = [c for c in range(1, width) if numeric[c] and c not in labels]
    else:
        summed = [c for c in range(width) if numeric[c] and c not in labels and not formats[c]["percent"] and not _NOT_SUMMED.search(header[c] or "")]
    settings = False
    unit_rows = [r for r in data if _UNIT_LABEL.search(r[0].get("text", "")) and  # "Year 1", "Month 3" are periods, still summed
                 not re.fullmatch(r"\s*(?:year|month|week|day|quarter|period|term)\s*\d+\s*", r[0].get("text", ""), re.I)]
    mixed = any(any(r[c]["kind"] == "number" and r[c].get("currency") for r in data) and
                any(r[c]["kind"] == "number" and not r[c].get("currency") for r in unit_rows) for c in summed)
    if width > 1 and not averaged and (_KEY_VALUE.match(header[0] or "") or mixed or
                                      len(unit_rows) >= 2 and len(unit_rows) >= len(data) * 0.4):
        summed, settings = [], True  # a list of settings (loan amount, rate, tenure): not one quantity, so no total or chart
    total = None
    if len(data) >= 2 and summed:
        total_row = [{"kind": "text", "text": ""} for _ in range(width)]
        total_row[0] = {"kind": "text", "text": "Average" if averaged else (grid[-1][0]["text"] if model_total else "Total")}
        for column in summed:
            letter = _column_letter(column)
            total_row[column] = {"kind": "formula", "formula": f"{'ROUND(AVERAGE' if averaged else 'SUM'}({letter}2:{letter}{data_end}{'),1)' if averaged else ')'}", "total": True}
        if model_total:
            # The model's own total row: its other cells stay, its sums are replaced by formulas worked out here.
            for column in range(1, width):
                if column not in summed and column not in derived and grid[-1][column].get("text"):
                    total_row[column] = {"kind": "text", "text": grid[-1][column]["text"]}
            grid[-1] = total_row
        else:
            grid.append(total_row)
        total = len(grid) - 1
        for column, (template, used, row_wise) in derived.items():
            # A growth or margin column's total is the same formula over the totals (never a sum of percentages).
            if column not in summed and row_wise and all(c in summed for c in used):
                total_row[column] = {"kind": "formula", "formula": template(total + 1), "total": True}
    elif model_total:
        pass  # nothing to sum: the model's row is kept as written
    _loan_payment(grid)
    evaluator = _Evaluator(grid)
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell["kind"] == "formula":
                try:
                    evaluator.value(r, c)
                except (ValueError, ZeroDivisionError, RecursionError, SyntaxError, TypeError, AttributeError):
                    grid[r][c] = {"kind": "text", "text": "=" + cell["formula"]}  # saved as text, never as a broken formula
    candidates = [c for c in range(1, width) if numeric[c] and c not in labels]
    # One chart shows one kind of number: amounts, or percentages when the table has nothing else.
    plain = [c for c in candidates if not formats[c]["percent"]]
    series = (plain or candidates)[:4]
    chart = None
    categories = [r[0].get("text", "") for r in grid[1:data_end]]
    if series and 2 <= len(categories) <= 50 and width > 1 and not settings:
        time_like = sum(bool(_TIME_LIKE.match(c or "")) for c in categories)
        if re.match(r"^\s*(?:months?|years?|weeks?|days?|quarters?|periods?|instal+ments?)\b", header[0] or "", re.I) and \
                all(re.fullmatch(r"\d{1,3}", c or "") for c in categories):
            time_like = len(categories)  # "Month 1, 2, 3 ...": a line over time
        kind = "line" if time_like >= max(3, len(categories) * 0.6) else "column"
        if len(series) == 1 and 2 <= len(categories) <= 8 and (formats[series[0]]["percent"] or
                                                               re.search(r"%|share|split|mix|breakdown", header[series[0]] or "", re.I)) \
                and all(evaluator.value(r, series[0]) >= 0 for r in range(1, data_end)):
            kind = "pie"
        chart = {"kind": kind, "series": series, "first": 1, "last": data_end - 1}
    if averaged and total is not None:
        formats = [dict(f, total_decimals=max(1, f["decimals"])) if not f["percent"] else f for f in formats]
    return {"name": sheet["name"], "grid": grid, "formats": formats, "numeric": numeric, "total": total,
            "chart": chart, "notes": sheet.get("notes") or [], "evaluator": evaluator}


# ---------------------------------------------------------------- writing and checking
def _number_format(fmt: dict, total: bool = False) -> str:
    places = "0" if not fmt["decimals"] else "0." + "0" * fmt["decimals"]
    if fmt["percent"]:
        return ("0" if not fmt["decimals"] else "0." + "0" * fmt["decimals"]) + "%"  # "12.5%" keeps its decimal (it showed 13%)
    base = "#,##" + places
    if fmt["currency"]:
        return f'"{fmt["currency"]}"{base};-"{fmt["currency"]}"{base}'
    return base


def _shown(cell: dict, fmt: dict) -> str:
    if cell["kind"] == "text":
        return cell["text"]
    value = cell["value"] if cell["kind"] == "number" else cell.get("result", 0.0)
    if fmt["percent"]:
        return f"{value * 100:,.{max(0, fmt['decimals'])}f}%"
    return f"{fmt['currency']}{value:,.{fmt['decimals']}f}"


def write_workbook(plan: dict, target: str | Path) -> list[dict]:
    import xlsxwriter

    target = Path(target)
    sheets = [plan_sheet(dict(s, context=plan.get("title") or "")) for s in plan["sheets"]]
    # Strings are never turned into numbers, formulas or links by the writer: only the plan decides.
    book = xlsxwriter.Workbook(str(target), {"strings_to_numbers": False, "strings_to_formulas": False, "strings_to_urls": False})
    book.set_properties({"title": plan["title"], "comments": "Created locally by Offline Studio"})
    header_fmt = book.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#1F3A5F", "border": 1, "border_color": "#1F3A5F",
                                  "valign": "vcenter", "text_wrap": True})
    text_fmt = book.add_format({"valign": "top"})
    total_text = book.add_format({"bold": True, "top": 2, "bg_color": "#EEF2F7"})
    note_fmt = book.add_format({"italic": True, "font_color": "#5B6575"})
    cache: dict = {}

    def number_fmt(fmt, total):
        if total and fmt.get("total_decimals"):
            fmt = dict(fmt, decimals=fmt["total_decimals"])
        key = (_number_format(fmt), total)
        if key not in cache:
            spec = {"num_format": key[0]}
            if total:
                spec.update(bold=True, top=2, bg_color="#EEF2F7")
            cache[key] = book.add_format(spec)
        return cache[key]

    palette = ["#2563EB", "#F59E0B", "#10B981", "#8B5CF6"]
    report = []
    for planned in sheets:
        ws = book.add_worksheet(planned["name"])
        grid, formats = planned["grid"], planned["formats"]
        width = len(grid[0])
        widths = [8.0] * width
        for r, row in enumerate(grid):
            is_total = r == planned["total"]
            for c, cell in enumerate(row):
                fmt = formats[c]
                widths[c] = max(widths[c], min(60.0, len(_shown(cell, fmt)) * 1.15 + 2))
                if r == 0:
                    ws.write_string(r, c, cell["text"], header_fmt)
                elif cell["kind"] == "number":
                    ws.write_number(r, c, cell["value"], number_fmt(fmt, is_total))
                elif cell["kind"] == "formula":
                    result = cell["result"]
                    ws.write_formula(r, c, "=" + cell["formula"], number_fmt(fmt, is_total), int(result) if float(result).is_integer() and abs(result) < 2 ** 53 else result)
                else:
                    ws.write_string(r, c, cell["text"], total_text if is_total else text_fmt)
        for c, w in enumerate(widths):
            ws.set_column(c, c, w)
        ws.freeze_panes(1, 0)
        ws.set_row(0, 22)
        data_last = planned["chart"]["last"] if planned["chart"] else (planned["total"] - 1 if planned["total"] else len(grid) - 1)
        if data_last >= 1:
            ws.autofilter(0, 0, data_last, width - 1)
        row_after = len(grid) + 1
        for note in planned["notes"][:40]:
            ws.write_string(row_after, 0, note, note_fmt)
            row_after += 1
        chart_kind = None
        if planned["chart"]:
            spec = planned["chart"]
            chart_kind = spec["kind"]
            chart = book.add_chart({"type": "pie" if chart_kind == "pie" else chart_kind})
            for n, column in enumerate(spec["series"]):
                series = {"name": [planned["name"], 0, column], "categories": [planned["name"], spec["first"], 0, spec["last"], 0],
                          "values": [planned["name"], spec["first"], column, spec["last"], column]}
                if chart_kind == "line":
                    series.update(line={"color": palette[n % 4], "width": 2.25}, marker={"type": "circle", "size": 6,
                                                                                         "fill": {"color": palette[n % 4]}, "border": {"color": palette[n % 4]}})
                elif chart_kind == "column":
                    series.update(fill={"color": palette[n % 4]}, gap=80)
                else:
                    series.update(points=[{"fill": {"color": palette[i % 4]}} for i in range(spec["last"] - spec["first"] + 1)],
                                  data_labels={"percentage": True})
                chart.add_series(series)
            chart.set_title({"name": planned["name"] if len(spec["series"]) > 1 else grid[0][spec["series"][0]]["text"] or planned["name"],
                             "name_font": {"size": 12, "bold": True}})
            chart.set_legend({"position": "bottom"} if len(spec["series"]) > 1 or chart_kind == "pie" else {"none": True})
            if chart_kind != "pie":
                chart.set_y_axis({"major_gridlines": {"visible": True, "line": {"color": "#E5E7EB"}},
                                  "num_format": _number_format(formats[spec["series"][0]])})
            chart.set_size({"width": 620, "height": 340})
            ws.insert_chart(1, width + 1, chart, {"x_offset": 10, "y_offset": 4})
        report.append({"name": planned["name"], "rows": (planned["total"] or len(grid)) - 1, "columns": width,
                       "totals": planned["total"] is not None, "chart": chart_kind,
                       "header": [c["text"] for c in grid[0]],
                       "total_values": {grid[0][c]["text"]: cell["result"] for c, cell in enumerate(grid[planned["total"]])
                                        if cell["kind"] == "formula"} if planned["total"] is not None else {}})
    about = book.add_worksheet(sheet_name("About", {s["name"].casefold() for s in sheets}))
    about.set_column(0, 0, 100)
    about.write_string(0, 0, plan["title"], book.add_format({"bold": True, "font_size": 16}))
    line = 2
    for text in plan.get("intro", [])[:60]:
        about.write_string(line, 0, text, book.add_format({"text_wrap": True}))
        line += 1
    about.write_string(line + 1, 0, "Totals are live formulas: change a value and they update.", note_fmt)
    book.close()
    return report


def verify_workbook(target: str | Path, report: list[dict]) -> None:
    """Read the saved file back: every sheet is there with its header and rows, and each total is what it should be."""
    import zipfile
    from document_tools import _ooxml_text, read_table

    target = Path(target)
    with zipfile.ZipFile(target) as package:
        if package.testzip() is not None:
            raise ValueError("The saved spreadsheet is damaged.")
    text, meta = _ooxml_text(target)
    if meta.get("sheets", 0) < len(report) + 1:
        raise ValueError("The saved spreadsheet is missing a sheet.")
    for sheet in report:
        if f"[Sheet: {sheet['name']}]" not in text:
            raise ValueError(f"The saved spreadsheet is missing the sheet {sheet['name']}.")
    first, expected = read_table(target), report[0]
    if [str(c).strip() for c in first["columns"][:len(expected["header"])]] != \
            [h.strip() or f"Column {n + 1}" for n, h in enumerate(expected["header"])][:len(first["columns"])]:
        raise ValueError("The saved spreadsheet's header does not match the table.")
    if expected["totals"]:
        saved = first["rows"][expected["rows"]] if len(first["rows"]) > expected["rows"] else {}
        for name, value in expected["total_values"].items():
            got = saved.get(name.strip())
            if isinstance(got, str):  # a column that also holds words is read back as text: "4189136" is still the number
                try:
                    got = float(got.replace(",", ""))
                except ValueError:
                    pass
            if not isinstance(got, (int, float)) or not math.isclose(float(got), value, rel_tol=1e-9, abs_tol=1e-9):
                raise ValueError(f"The saved total of {name} does not match its rows.")
    for sheet in report:
        for name, value in sheet["total_values"].items():
            if not math.isfinite(value):
                raise ValueError(f"The total of {name} is not a number.")


_LOAN_WORDS = re.compile(r"\b(?:emi|loan|amorti[sz]ation|repayment\s+(?:schedule|plan|table)|mortgage)\b", re.I)


def loan_request(text: str) -> dict | None:
    """{'principal', 'rate' (yearly, a fraction), 'months', 'currency'} when the request names all three; else None."""
    text = str(text or "")
    if not _LOAN_WORDS.search(text):
        return None
    rate = re.search(r"(\d{1,2}(?:\.\d{1,3})?)\s*(?:%|percent\b|per\s*cent\b)", text, re.I)
    tenure = re.search(r"(\d{1,3}(?:\.\d)?)\s*[- ]?(months?|mos?|years?|yrs?)\b", text, re.I)
    if not rate or not tenure or re.match(r"\s*(?:interest\s+|rate\s+)?(?:per\s+month|a\s+month|monthly|p\.?\s?m\b)", text[rate.end():], re.I) \
            or re.search(r"\bmonthly\s+(?:interest|rate)\b", text, re.I):
        return None  # a monthly rate is unusual enough to leave to the model
    rest = text[:min(rate.start(), tenure.start())] + " " + text[max(rate.end(), tenure.end()):] if rate.end() <= tenure.start() or tenure.end() <= rate.start() else text
    rest = rest.replace(rate.group(0), " ").replace(tenure.group(0), " ")
    amount = None
    for match in re.finditer(r"(₹|rs\.?|inr|\$|usd|€|£)?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|cr|l|k|thousand|million|mn|m)?\b(?:\s*(rupees?|dollars?))?", rest, re.I):
        unit = (match.group(3) or "").lower()
        try:
            value = float(match.group(2).replace(",", "")) * {"lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "crore": 1e7, "crores": 1e7, "cr": 1e7,
                                                              "l": 1e5, "k": 1e3, "thousand": 1e3, "million": 1e6, "mn": 1e6, "m": 1e6}.get(unit, 1)
        except ValueError:
            continue
        if value >= 1000 and (amount is None or value > amount[0]):
            symbol = (match.group(1) or match.group(4) or "").lower()
            currency = "$" if symbol in ("$", "usd") or symbol.startswith("dollar") else "€" if symbol == "€" else "£" if symbol == "£" else "₹"
            amount = (value, currency)
    if not amount:
        return None
    months = float(tenure.group(1)) * (12 if tenure.group(2).lower().startswith(("y",)) else 1)
    if not (1 <= months <= 480) or not months.is_integer() or not (0 < float(rate.group(1)) < 60):
        return None
    return {"principal": amount[0], "rate": float(rate.group(1)) / 100, "months": int(months), "currency": amount[1]}


def loan_schedule_markdown(text: str) -> str | None:
    """A loan summary and a month-by-month schedule written as formulas (the engine works out their values), so the
    EMI is never the model's arithmetic. None when the request is not a loan with an amount, a yearly rate and a tenure."""
    loan = loan_request(text)
    if not loan:
        return None
    p, r, n, cur = loan["principal"], loan["rate"], loan["months"], loan["currency"]
    money = (lambda v: f"{cur}{v:,.0f}") if cur != "₹" else (lambda v: "₹" + _indian(v))
    emi = round(p * (r / 12) / (1 - (1 + r / 12) ** -n), 2)
    rate_text = f"{r * 100:g}%"
    lines = [f"# Loan EMI schedule: {money(p)} at {rate_text} for {n} months", "",
             "The monthly instalment (EMI) and how each payment splits into interest and principal. Every figure is a formula.", "",
             "## Loan Summary", "", "| Parameter | Value |", "|---|---|", f"| Loan Amount | {money(p)} |", f"| Interest Rate (yearly) | {rate_text} |",
             f"| Tenure (Months) | {n} |", f"| Monthly EMI | {money(emi)} |", f"| Total Interest | {money(emi * n - p)} |", f"| Total Payment | {money(emi * n)} |", "",
             "## Schedule", "", f"| Month | Opening Balance ({cur}) | EMI ({cur}) | Interest ({cur}) | Principal ({cur}) | Closing Balance ({cur}) |",
             "|---|---|---|---|---|---|"]
    for month in range(1, n + 1):
        row = month + 1  # sheet row: the header is row 1
        opening = f"{p:.2f}" if month == 1 else f"=F{row - 1}"
        payment = f"=ROUND(PMT({r}/12,{n},-{p:.2f}),2)" if month == 1 else (f"=C{row - 1}" if month < n else f"=B{row}+D{row}")
        lines.append(f"| {month} | {opening} | {payment} | =ROUND(B{row}*{r}/12,2) | =C{row}-D{row} | =B{row}-E{row} |")
    return "\n".join(lines) + "\n"


def _indian(value: float) -> str:
    whole = f"{round(value):d}"
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + groups + [tail])


def create_workbook(markdown: str, target: str | Path, title: str = "") -> dict:
    """Markdown -> checked .xlsx. Returns the plan summary with 'sheetCount'."""
    plan = markdown_to_workbook(markdown, title)
    report = write_workbook(plan, target)
    verify_workbook(target, report)
    return {"title": plan["title"], "sheets": report, "sheetCount": len(report)}
