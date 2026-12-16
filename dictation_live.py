"""Dictation: the words appear in the message box while they are spoken.

The warm Whisper server reads the sound of the sentence being spoken again and again (about 0.3 s each); after a pause in a longer text that part is
settled and only the new sound is read. When the user stops, the ordinary final pass over everything replaces what was shown.
Without a warm server on the graphics card nothing is shown early and dictation works as before."""
from __future__ import annotations

import threading
import time

STEP_S = .35        # new sound worth another look
PAUSE_S = .7        # a pause that settles what was said before it, once that is long enough
SETTLE_S = 12.0     # shorter speech is read again as a whole: more of the sentence makes every word surer, and takes no longer
LONGEST_S = 20.0    # Whisper reads 30 s at a time; long speech without a pause is cut at its quietest moment
LEAD_S = .25


def join(settled: str, words: str) -> str:
    return (settled.rstrip() + " " + words.lstrip()).strip() if settled and words else settled or words


def quiet_cut(pcm, rate) -> int:
    """Byte offset of the quietest 100 ms between 6 s and 1 s before the end."""
    import numpy as np
    frame = max(1, rate // 10)
    x = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype="<i2").astype(np.float32)
    first, last = max(0, len(x) - 6 * rate) // frame, max(1, (len(x) - rate) // frame)
    loud = [float(np.mean(x[i * frame:(i + 1) * frame] ** 2)) for i in range(first, last)]
    return (first + loud.index(min(loud))) * frame * 2 + frame if loud else len(pcm)


class LiveDictation:
    def __init__(self, audio, decode, show, clock=time.monotonic, sleep=time.sleep):
        """audio() -> (all sound so far, rate), or None when the recording ended; decode(pcm, rate, before, piece) -> text or None (not
        ready); piece names the stretch of speech; show(text, part) gets everything said so far in this part."""
        self.audio, self.decode, self.show, self.clock, self.sleep = audio, decode, show, clock, sleep
        self.settled, self.words, self.start, self.read, self.shown = "", "", 0, 0, ""
        self.part, self.kept, self.lock = 0, 0, threading.Lock()

    def keep(self, part):
        """The person corrected the words: they are the page's now. What follows is a new part, read from here on."""
        with self.lock:
            self.part, self.kept = part, self.read
            self.settled, self.words, self.shown, self.start = "", "", "", self.read

    def step(self) -> bool:
        """One look at the sound. False when the recording ended."""
        from live_voice import voiced_after
        now = self.audio()
        if now is None:
            return False
        pcm, rate = now
        with self.lock:
            turn = self.part
        second = 2 * rate
        if len(pcm) - self.read < STEP_S * second:
            return True
        part = pcm[self.start:]
        if not voiced_after(part, rate, max(0, self.read - self.start)):
            with self.lock:
                if turn == self.part and len(pcm) - self.read >= PAUSE_S * second and self.read - self.start >= SETTLE_S * second:
                    self._settle(self.words, max(self.start, (len(pcm) - int(LEAD_S * second)) // 2 * 2))
            return True
        cut = quiet_cut(part, rate) if len(part) > LONGEST_S * second else 0
        text = self.decode(part[:cut] if cut else part, rate, self.settled[-200:], (turn, self.start))
        if text is None:
            return True
        with self.lock:
            if turn != self.part:
                return True  # corrected meanwhile: these words are in the box already
            if cut:
                self._settle(text, self.start + cut)
            else:
                self.words, self.read = text or self.words, len(pcm)
        said = join(self.settled, self.words.rstrip(" .?!…"))  # the end of an unfinished sentence is only a guess
        if said != self.shown and self.audio() is not None:
            self.shown = said
            self.show(said, turn)
        return True

    def _settle(self, text, start):
        self.settled, self.words, self.start, self.read = join(self.settled, text), "", start, start

    def rest(self, pcm, rate):
        """For the final pass: the sound after the last correction, or None when nothing was said since."""
        from live_voice import voiced_after
        with self.lock:
            kept = self.kept
        if not kept:
            return pcm
        return pcm[kept:] + bytes(rate) if voiced_after(pcm, rate, kept) else None

    def run(self):
        while self.step():
            self.sleep(.06)

    def begin(self):
        threading.Thread(target=self.run, name="dictation-words", daemon=True).start()
        return self
