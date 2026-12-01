"""Pure helpers for recording transcripts: which files count as recordings, where to cut long audio, and how the
saved transcript reads. No Qt, no model, no files touched except by transcript_path's caller."""
from __future__ import annotations

import array
import re
import sys
from pathlib import Path

AUDIO_SUFFIXES = {'.mp3', '.wav', '.m4a', '.aac', '.ogg', '.oga', '.opus', '.flac', '.wma',
                  '.webm', '.mp4', '.m4v', '.mkv', '.mov', '.avi', '.wmv'}
RATE = 16000
CHUNK_SECONDS = 120      # each Whisper request: short enough for progress, cancel and the request timeout
SEARCH_SECONDS = 8       # look back this far from a chunk's end for a quiet place to cut
WINDOW_SECONDS = 0.25
MAX_SECONDS = 4 * 3600   # a 4-hour recording is ~460 MB of 16 kHz PCM; longer ones are refused, not truncated silently
PARAGRAPH_SECONDS = 45   # one timestamp per paragraph keeps the transcript readable

DEFAULT_PROMPT = ('Summarize this recording: the main points, any decisions, action items (with who and when if '
                  'said) and open questions. Mention timestamps for the key moments.')


def is_audio(path) -> bool:
    return bool(path) and Path(str(path)).suffix.casefold() in AUDIO_SUFFIXES


def recording_prompt(text: str) -> str:
    """The user's question, or the summary request when they attached a recording without words."""
    return str(text or '').strip() or DEFAULT_PROMPT


def _samples(pcm: bytes) -> array.array:
    samples = array.array('h')
    samples.frombytes(pcm[:len(pcm) - len(pcm) % 2])
    if sys.byteorder != 'little':
        samples.byteswap()
    return samples


def chunk_bounds(pcm: bytes, rate: int = RATE, target: float = CHUNK_SECONDS, search: float = SEARCH_SECONDS):
    """(start, end) sample ranges covering the whole recording. Each cut is at the quietest quarter second in the
    last `search` seconds before `target`, so words are not split in half where a pause exists."""
    samples = _samples(pcm)
    total = len(samples)
    size, look, window = int(target * rate), int(search * rate), max(1, int(WINDOW_SECONDS * rate))
    bounds, start = [], 0
    while total - start > size:
        best, best_energy = start + size, None
        for cut in range(start + size - look, start + size - window + 1, window):
            part = samples[cut:cut + window:8]  # every 8th sample is plenty to compare loudness
            energy = sum(abs(v) for v in part)
            if best_energy is None or energy < best_energy:
                best, best_energy = cut + window // 2, energy
        bounds.append((start, best))
        start = best
    if total - start > 0:
        bounds.append((start, total))
    return bounds


def clock(seconds: float) -> str:
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f'{hours}:{minutes:02d}:{secs:02d}' if hours else f'{minutes:02d}:{secs:02d}'


def _segment_start(segment: dict) -> float | None:
    if 'start' in segment:
        try:
            return float(segment['start'])
        except (TypeError, ValueError):
            return None
    offsets = segment.get('offsets')
    if isinstance(offsets, dict) and 'from' in offsets:
        try:
            return float(offsets['from']) / 1000
        except (TypeError, ValueError):
            return None
    return None


def timed_lines(pieces) -> list[tuple[float, str]]:
    """pieces: (offset_seconds, text, segments) per chunk. Returns (start_seconds, text) lines in order; a chunk
    without usable segments becomes one line at its offset."""
    lines = []
    for offset, text, segments in pieces:
        used = False
        for segment in segments or []:
            if not isinstance(segment, dict):
                continue
            words = re.sub(r'\s+', ' ', str(segment.get('text', ''))).strip()
            start = _segment_start(segment)
            if words and start is not None:
                lines.append((offset + start, words))
                used = True
        if not used:
            words = re.sub(r'\s+', ' ', str(text or '')).strip()
            if words:
                lines.append((offset, words))
    return lines


def transcript_markdown(name: str, pieces, duration: float) -> str:
    """The saved transcript: a heading, the length, then paragraphs that each start with a [mm:ss] timestamp."""
    paragraphs, current, current_start = [], [], None
    for start, words in timed_lines(pieces):
        if current and start - current_start >= PARAGRAPH_SECONDS:
            paragraphs.append(f'[{clock(current_start)}] ' + ' '.join(current))
            current = []
        if not current:
            current_start = start
        current.append(words)
    if current:
        paragraphs.append(f'[{clock(current_start)}] ' + ' '.join(current))
    body = '\n\n'.join(paragraphs) if paragraphs else '(No speech was found in this recording.)'
    return f'# Transcript: {name}\n\nLength: {clock(duration)}. Transcribed on this PC.\n\n{body}\n'


def transcript_path(folder, source) -> Path:
    """A new file in `folder` named after the recording; never overwrites an earlier transcript."""
    folder = Path(folder)
    stem = re.sub(r'[^\w\- ]+', '', Path(str(source)).stem).strip()[:80] or 'recording'
    path = folder / f'{stem} transcript.md'
    number = 2
    while path.exists():
        path = folder / f'{stem} transcript {number}.md'
        number += 1
    return path
