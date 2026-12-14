"""Offline word-level OCR for scanned PDF pages.

PP-OCRv4 text detection and recognition (Apache-2.0 ONNX models shipped by RapidOCR, kept in Models\\OCR) run on
onnxruntime with numpy and Pillow only: no OpenCV, shapely or pyclipper is bundled (PDF editor 2026-12-14). Boxes are
axis-aligned, which is what scanned forms, certificates and letters need; every word box is tightened to its ink so
an edit masks exactly the old word."""
from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

import numpy as np

DET = "ch_PP-OCRv4_det_infer.onnx"
REC = "ch_PP-OCRv4_rec_infer.onnx"
_LOCK = threading.Lock()
_SESSIONS: dict = {}
_CACHE: dict = {}
MISSING = ("Reading a scanned page needs the offline OCR models (Models\\OCR\\" + DET + " and " + REC
           + "), and they are not installed. Reinstall Offline Studio to restore them.")


def model_dir() -> Path | None:
    roots = []
    if os.environ.get("OFFLINE_STUDIO_OCR_MODELS"):
        roots.append(Path(os.environ["OFFLINE_STUDIO_OCR_MODELS"]))
    try:
        from integrated_runtime import APP_DIR
        roots.append(Path(APP_DIR).parent / "Models" / "OCR")
    except Exception:
        pass
    for root in roots:
        if (root / DET).is_file() and (root / REC).is_file():
            return root
    return None


def available() -> bool:
    return model_dir() is not None


def _sessions() -> dict:
    with _LOCK:
        if not _SESSIONS:
            folder = model_dir()
            if folder is None:
                raise RuntimeError(MISSING)
            import onnxruntime as ort
            options = ort.SessionOptions()
            options.log_severity_level = 3
            threads = max(1, min(4, (os.cpu_count() or 2) // 2))
            options.intra_op_num_threads = threads
            det = ort.InferenceSession(str(folder / DET), options, providers=["CPUExecutionProvider"])
            rec = ort.InferenceSession(str(folder / REC), options, providers=["CPUExecutionProvider"])
            characters = rec.get_modelmeta().custom_metadata_map["character"].splitlines()
            _SESSIONS.update(det=det, rec=rec, chars=["\0"] + characters + [" "])
        return _SESSIONS


def _components(mask: np.ndarray, prob: np.ndarray) -> list[tuple]:
    """Connected regions of a binary map as (x0, y0, x1, y1, mean probability): run-length labelling with a
    union-find over overlapping runs of neighbouring rows (8-connected)."""
    cumulative = np.cumsum(prob, axis=1, dtype=np.float64)
    runs, parent = [], []
    previous: list[int] = []

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for y in range(mask.shape[0]):
        row = mask[y]
        current = []
        if row.any():
            edges = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
            starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
            j = 0
            for s, e in zip(starts.tolist(), ends.tolist()):
                index = len(runs)
                runs.append((y, s, e))
                parent.append(index)
                current.append(index)
                while j < len(previous) and runs[previous[j]][2] < s:
                    j += 1
                k = j
                while k < len(previous) and runs[previous[k]][1] <= e:
                    a, b = root(index), root(previous[k])
                    if a != b:
                        parent[a] = b
                    k += 1
        previous = current
    boxes: dict[int, list] = {}
    for index, (y, s, e) in enumerate(runs):
        r = root(index)
        total = cumulative[y, e - 1] - (cumulative[y, s - 1] if s else 0.0)
        box = boxes.get(r)
        if box is None:
            boxes[r] = [s, y, e, y + 1, total, e - s]
        else:
            box[0], box[1], box[2], box[3] = min(box[0], s), min(box[1], y), max(box[2], e), max(box[3], y + 1)
            box[4] += total
            box[5] += e - s
    return [(b[0], b[1], b[2], b[3], b[4] / max(b[5], 1)) for b in boxes.values()]


def _detect(image: np.ndarray) -> list[tuple[float, float, float, float]]:
    from PIL import Image
    h, w = image.shape[:2]
    scale = 1.0
    if min(h, w) < 736:
        scale = 736 / min(h, w)
    if max(h, w) * scale > 2400:
        scale = 2400 / max(h, w)
    th, tw = max(32, int(round(h * scale / 32)) * 32), max(32, int(round(w * scale / 32)) * 32)
    resized = np.asarray(Image.fromarray(image).resize((tw, th), Image.BILINEAR), dtype=np.float32)
    tensor = ((resized / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)[None]
    prob = _sessions()["det"].run(None, {"x": tensor})[0][0, 0]
    mask = prob > 0.3
    mask = mask | np.roll(mask, 1, axis=0) | np.roll(mask, 1, axis=1)  # PP-OCR's 2x2 dilation
    sy, sx = h / th, w / tw
    found = []
    for x0, y0, x1, y1, score in _components(mask, prob):
        bw, bh = x1 - x0, y1 - y0
        if min(bw, bh) < 3 or score < 0.5:
            continue
        grow = bw * bh * 1.6 / (2 * (bw + bh))  # PP-OCR's unclip, for a rectangle
        found.append((max(0.0, (x0 - grow) * sx), max(0.0, (y0 - grow) * sy),
                      min(float(w), (x1 + grow) * sx), min(float(h), (y1 + grow) * sy)))
    found.sort(key=lambda b: (round((b[1] + b[3]) / 2 / max(8.0, (b[3] - b[1]) * 0.6)), b[0]))
    return found


def _ink(gray: np.ndarray) -> np.ndarray:
    """Dark-on-light ink mask of a crop: pixels well below the paper's brightness."""
    paper = float(np.percentile(gray, 90))
    darkest = float(np.percentile(gray, 3))
    if paper - darkest < 25:
        return np.zeros_like(gray, dtype=bool)
    return gray < (paper + darkest) / 2


def _recognize(image: np.ndarray, boxes: list[tuple]) -> list[dict]:
    from PIL import Image
    session = _sessions()
    chars = session["chars"]
    gray_page = np.asarray(Image.fromarray(image).convert("L"), dtype=np.float32)
    lines = []
    order = sorted(range(len(boxes)), key=lambda i: (boxes[i][2] - boxes[i][0]) / max(1.0, boxes[i][3] - boxes[i][1]))
    for start in range(0, len(order), 8):
        batch = order[start:start + 8]
        crops, widths = [], []
        for i in batch:
            x0, y0, x1, y1 = (int(round(v)) for v in boxes[i])
            crop = Image.fromarray(image[y0:max(y1, y0 + 1), x0:max(x1, x0 + 1)])
            width = max(8, int(np.ceil(48 * crop.width / max(1, crop.height))))
            crops.append(np.asarray(crop.resize((width, 48), Image.BILINEAR), dtype=np.float32))
            widths.append(width)
        padded = max(320, max(widths))
        tensor = np.zeros((len(batch), 3, 48, padded), dtype=np.float32)
        for k, crop in enumerate(crops):
            tensor[k, :, :, :crop.shape[1]] = ((crop / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)
        output = session["rec"].run(None, {"x": tensor})[0]
        for k, i in enumerate(batch):
            steps = output[k]
            best, score = steps.argmax(axis=1), steps.max(axis=1)
            cell = padded / steps.shape[0]
            picked, last = [], 0
            for t, c in enumerate(best.tolist()):
                if c and c != last:
                    picked.append((t, chars[c] if c < len(chars) else "", float(score[t])))
                last = c
            text = "".join(p[1] for p in picked).strip()
            if not text:
                continue
            x0, y0, x1, y1 = boxes[i]
            ratio = (x1 - x0) / widths[k]
            region = gray_page[int(y0):int(y1), int(x0):max(int(x1), int(x0) + 1)]
            line = {"text": "".join(p[1] for p in picked), "box": (float(x0), float(y0), float(x1), float(y1)),
                    "conf": float(np.mean([p[2] for p in picked])), "ink": _ink(region),
                    "chars": [(p[1], x0 + (p[0] + 0.5) * cell * ratio, p[2]) for p in picked]}
            line["words"] = []
            n = 0
            for piece in line["text"].split(" "):
                if piece:
                    line["words"].append({"text": piece, "box": span_box(line, n, n + len(piece)),
                                          "conf": float(np.mean([c[2] for c in line["chars"][n:n + len(piece)]]))})
                n += len(piece) + 1
            lines.append(line)
    lines.sort(key=lambda line: (round((line["box"][1] + line["box"][3]) / 2 / 6), line["box"][0]))
    return lines


def span_box(line: dict, i: int, j: int) -> tuple[float, float, float, float]:
    """Pixel box of characters i..j-1 of an OCR line: the edges sit in the blank columns between letters nearest to
    where the recognizer put the character boundaries, then the box shrinks to the ink inside."""
    chars, ink = line["chars"], line["ink"]
    x0, y0, x1, y1 = line["box"]
    width = ink.shape[1]
    cols = ink.any(axis=0)
    pitch = (chars[-1][1] - chars[0][1]) / max(1, len(chars) - 1) if len(chars) > 1 else (x1 - x0)

    def edge(position, side):
        guess = int(round(position - x0))
        reach = max(2, int(pitch * 0.6))
        best = None
        for c in range(max(0, guess - reach), min(width, guess + reach + 1)):
            if not cols[c] and (best is None or abs(c - guess) < abs(best - guess)):
                best = c
        return float(min(max(best if best is not None else guess, 0), width))

    left = 0.0 if i == 0 else edge((chars[i - 1][1] + chars[i][1]) / 2, -1)
    right = float(width) if j >= len(chars) else edge((chars[j - 1][1] + chars[j][1]) / 2, 1)
    part = ink[:, int(left):max(int(right), int(left) + 1)]
    xs, ys = np.flatnonzero(part.any(axis=0)), np.flatnonzero(part.any(axis=1))
    if xs.size and ys.size:
        return (x0 + left + xs[0], y0 + ys[0], x0 + left + xs[-1] + 1, y0 + ys[-1] + 1)
    return (x0 + left, y0, x0 + right, y1)


def ocr_image(image: np.ndarray) -> list[dict]:
    """Lines of text in an RGB uint8 array: [{"text", "box", "conf", "words": [{"text", "box", "conf"}]}], pixels."""
    boxes = _detect(image)
    return _recognize(image, boxes) if boxes else []


def page_image(page, dpi: int = 200) -> tuple[np.ndarray, float]:
    import pymupdf
    zoom = dpi / 72
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False, colorspace=pymupdf.csRGB)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3).copy(), zoom


def ocr_page(page, dpi: int = 200) -> list[dict]:
    """OCR of a PDF page with every box in unrotated PDF points (pymupdf.Rect); a line's to_pdf() converts a
    span_box() the same way. Cached by the page's pixels."""
    import pymupdf
    image, zoom = page_image(page, dpi)
    key = (hashlib.md5(image.tobytes()).hexdigest(), dpi)
    if key not in _CACHE:
        if len(_CACHE) > 24:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = ocr_image(image)
    back = pymupdf.Matrix(1 / zoom, 1 / zoom) * page.derotation_matrix

    def rect(box):
        return pymupdf.Rect(box) * back

    return [dict(line, rect=rect(line["box"]), to_pdf=rect, words=[dict(w, rect=rect(w["box"])) for w in line["words"]])
            for line in _CACHE[key]]


def page_has_text(page) -> bool:
    return bool(page.get_text("text").strip())
