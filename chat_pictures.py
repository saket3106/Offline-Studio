"""Right-sized copies of pictures for the chat.

A phone photo is 12 megapixels: 48 MB of decoded pixels, and up to twice that on the graphics chip, for a picture shown
400 px wide. A chat with ten of them ran the window out of graphics memory (2026-12-17). The page asks here first:
small pictures are shown as they are, large ones as a copy no larger than SIDE, and a file that is gone is named.
"""
import hashlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SIDE = 1280
PLAIN_PIXELS = 1_800_000      # up to about 1344 x 1344 the original is shown
PLAIN_BYTES = 6_000_000
SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}
_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='chat-picture')
_lock = threading.Lock()
_making = set()
_answers = {}                 # path -> (modified, size, answer); the file is only checked, not read, the next time


def _size(image):
    """(width, height) as the picture is shown: a phone photo may be stored on its side."""
    width, height = image.size
    turned = image.getexif().get(0x0112) in (5, 6, 7, 8) if image.format in ('JPEG', 'WEBP', 'PNG') else False
    return (height, width) if turned else (width, height)


def copy_path(path, folder):
    info = path.stat()
    key = hashlib.sha256(f'{str(path).casefold()}|{info.st_mtime_ns}|{info.st_size}|{SIDE}'.encode('utf-8')).hexdigest()[:20]
    return Path(folder) / f'chat_{key}.webp'


def look(path, folder):
    """{state: ready|making|missing, src, width, height}. Reads only the header, so it may run on the main thread."""
    raw = str(path or '')
    source = Path(raw)
    if not raw or source.suffix.lower() not in SUFFIXES or not source.is_file():
        return {'state': 'missing', 'path': raw}
    from PIL import Image
    try:
        with Image.open(source) as image:
            width, height = _size(image)
    except Exception:  # Pillow raises many kinds for a damaged file
        return {'state': 'missing', 'path': raw}
    found = {'state': 'ready', 'path': raw, 'src': str(source), 'width': width, 'height': height}
    if width * height <= PLAIN_PIXELS and source.stat().st_size <= PLAIN_BYTES:
        return found
    small = copy_path(source, folder)
    if small.is_file() and small.stat().st_size:
        return {**found, 'src': str(small)}
    return {**found, 'state': 'making', 'src': ''}


def make(path, folder):
    """Writes the smaller copy and returns the same answer as look(); the original when it cannot be made."""
    found = look(path, folder)
    if found['state'] != 'making':
        return found
    from PIL import Image, ImageOps
    source, target = Path(found['path']), copy_path(Path(found['path']), folder)
    part = target.with_suffix(f'.{os.getpid()}.part')
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as image:
            image.draft('RGB', (SIDE, SIDE))
            image = ImageOps.exif_transpose(image)
            image.thumbnail((SIDE, SIDE), Image.Resampling.LANCZOS)
            image.convert('RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB').save(part, 'WEBP', quality=88, method=2)
        os.replace(part, target)
        return {**found, 'state': 'ready', 'src': str(target)}
    except Exception:  # a full disk or an odd file: the original still shows
        part.unlink(missing_ok=True)
        return {**found, 'state': 'ready', 'src': str(source)}


def request(path, folder, done):
    """A known picture is answered at once. Otherwise {state: making}, and done(answer) once from the background:
    reading the first photo of a chat held the window for 135 ms (2026-12-17)."""
    raw = str(path or '')
    try:
        info = os.stat(raw)
    except (OSError, ValueError):
        return {'state': 'missing', 'path': raw}
    mark = (info.st_mtime_ns, info.st_size)
    with _lock:
        known = _answers.get(raw)
        if known and known[0] == mark and os.path.isfile(known[1]['src']):
            return known[1]
        if raw in _making:
            return {'state': 'making', 'path': raw, 'src': ''}
        _making.add(raw)

    def work():
        answer = {'state': 'missing', 'path': raw}
        try:
            answer = make(raw, folder)
        finally:
            with _lock:
                _making.discard(raw)
                if answer['state'] == 'ready':
                    if len(_answers) >= 2000:
                        _answers.clear()
                    _answers[raw] = (mark, answer)
            done(answer)
    _pool.submit(work)
    return {'state': 'making', 'path': raw, 'src': ''}
