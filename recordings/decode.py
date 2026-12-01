"""Decode any recording the bundled Qt Multimedia (FFmpeg backend) can read into 16 kHz mono 16-bit PCM.

Runs in a worker thread: QAudioDecoder needs an event loop, so a local QEventLoop waits for it. Nothing new is
bundled: Qt Multimedia and its FFmpeg plugin already ship with the app."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from recordings.transcript import MAX_SECONDS, RATE

FIRST_AUDIO_SECONDS = 20  # no audio at all this long after starting: the file cannot be read
STALL_SECONDS = 30        # audio stopped arriving mid-file without "finished"


def _to_mono_16k(raw: bytes, rate: int, channels: int, kind: str):
    import numpy as np
    if kind == 'int16':
        x = np.frombuffer(raw, dtype='<i2').astype(np.float32)
    elif kind == 'int32':
        x = np.frombuffer(raw, dtype='<i4').astype(np.float32) / 65536.0
    elif kind == 'float':
        x = np.frombuffer(raw, dtype='<f4') * 32767.0
    elif kind == 'uint8':
        x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) * 256.0
    else:
        raise RuntimeError('This recording uses a sample format that cannot be read.')
    channels = max(1, int(channels or 1))
    if channels > 1:
        x = x[:len(x) - len(x) % channels].reshape(-1, channels).mean(axis=1)
    if rate and rate != RATE and len(x):
        count = int(round(len(x) * RATE / rate))
        x = np.interp(np.linspace(0, len(x) - 1, count), np.arange(len(x)), x)
    return np.clip(np.round(x), -32768, 32767).astype('<i2').tobytes()


def decode_audio(path, cancel_event: threading.Event | None = None, max_seconds: int = MAX_SECONDS,
                 on_progress=None) -> bytes:
    """16 kHz mono int16 little-endian PCM of the whole recording. Raises RuntimeError with a readable reason."""
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtMultimedia import QAudioDecoder, QAudioFormat

    source = Path(str(path))
    if not source.is_file():
        raise RuntimeError(f'The recording {source.name} was not found.')
    wanted = QAudioFormat()
    wanted.setSampleRate(RATE)
    wanted.setChannelCount(1)
    wanted.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    decoder = QAudioDecoder()
    decoder.setAudioFormat(wanted)
    decoder.setSource(QUrl.fromLocalFile(str(source.resolve())))
    kinds = {QAudioFormat.SampleFormat.Int16: 'int16', QAudioFormat.SampleFormat.Int32: 'int32',
             QAudioFormat.SampleFormat.Float: 'float', QAudioFormat.SampleFormat.UInt8: 'uint8'}
    parts, state = [], {'error': '', 'samples': 0, 'last': time.monotonic()}
    loop = QEventLoop()

    def ready():
        while decoder.bufferAvailable():
            buffer = decoder.read()
            if not buffer.isValid():
                continue
            fmt = buffer.format()
            raw = bytes(buffer.constData() if hasattr(buffer, 'constData') else buffer.data())
            pcm = raw if (fmt.sampleRate() == RATE and fmt.channelCount() == 1 and fmt.sampleFormat() == QAudioFormat.SampleFormat.Int16) \
                else _to_mono_16k(raw, fmt.sampleRate(), fmt.channelCount(), kinds.get(fmt.sampleFormat(), ''))
            parts.append(pcm)
            state['samples'] += len(pcm) // 2
            state['last'] = time.monotonic()
            if on_progress:
                on_progress(state['samples'] / RATE)
            if state['samples'] > max_seconds * RATE:
                state['error'] = f'This recording is longer than {max_seconds // 3600} hours. Split it and attach the parts.'
                decoder.stop()
                loop.quit()
                return

    def failed(*_):
        state['error'] = state['error'] or (decoder.errorString() or 'This recording could not be decoded.')
        loop.quit()

    def check_cancel():
        if cancel_event is not None and cancel_event.is_set():
            state['error'] = 'Cancelled'
            decoder.stop()
            loop.quit()
            return
        # A file the decoder cannot read sometimes gives neither an error nor "finished" (seen with a corrupt MP3):
        # give up when no audio came for a while instead of waiting forever.
        idle = time.monotonic() - state['last']
        if idle > (STALL_SECONDS if state['samples'] else FIRST_AUDIO_SECONDS):
            state['error'] = f'{source.name} could not be decoded. Is it a complete audio or video file?'
            decoder.stop()
            loop.quit()

    decoder.bufferReady.connect(ready)
    decoder.finished.connect(loop.quit)
    decoder.error.connect(failed)
    poll = QTimer()
    poll.setInterval(200)
    poll.timeout.connect(check_cancel)
    poll.start()
    decoder.start()
    loop.exec()
    poll.stop()
    ready()  # buffers that arrived with the finished signal
    decoder.stop()
    if state['error']:
        raise RuntimeError(state['error'])
    pcm = b''.join(parts)
    if len(pcm) < RATE:  # under half a second of sound
        raise RuntimeError(f'{source.name} has no audio track that could be read.')
    return pcm
