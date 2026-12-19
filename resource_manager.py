"""One place that decides whether a heavy local model may take memory (2026-12-18).

Before this every loader had its own number: 2 GB here, 3 GB there, 700 MB somewhere else, and none knew what another was
about to take. The detection stays where it was (integrated_runtime: physical_memory_status, available_cuda_memory,
EngineManager.resource_lease); this module holds the rules, the reservations and the pressure watch.

- ``verdict(kind, available, size)``: 'ok', 'tight' or 'short' for one piece of work, after what others reserved.
- ``reserve(kind, ram)``: memory promised to a load that has not taken it yet; it lapses by itself.
- ``chat_plan(...)``: what a chat model needs in RAM after the graphics card took its part.
- ``PressureWatch``: NORMAL / ELEVATED / HIGH / CRITICAL from free RAM, its share of this PC and Windows' commit limit;
  it gives idle models back, never one that is answering, and not twice in quick succession.
"""
import logging
import threading
import time
from dataclasses import dataclass

logger = logging.getLogger('offline_gpt')
MiB = 1024 ** 2
GiB = 1024 ** 3
NORMAL, ELEVATED, HIGH, CRITICAL = 'NORMAL', 'ELEVATED', 'HIGH', 'CRITICAL'
LEVELS = (NORMAL, ELEVATED, HIGH, CRITICAL)


@dataclass(frozen=True)
class Rule:
    """RAM beside the files themselves: below ``room`` other idle models should go first, below ``least`` it must not start."""
    room: int
    least: int


RULES = {
    'speech': Rule(2 * GiB, 700 * MiB),            # Kokoro on the processor
    'whisper': Rule(700 * MiB, 384 * MiB),         # beside the model file
    'vision': Rule(512 * MiB, 512 * MiB),          # beside model and projector
    'embedding': Rule(768 * MiB, 512 * MiB),       # measured 2026-12-19: 37 MB loaded, 130 MB at its peak
    'workspace': Rule(2 * GiB, 0),                 # indexing, picture composition
    'reference_image': Rule(4 * GiB, 4 * GiB),
    'upscale': Rule(2 * GiB, 2 * GiB),
    'warm_chat': Rule(3 * GiB, 3 * GiB),           # optional: a load nobody asked for yet
    'chat': Rule(1 * GiB, 512 * MiB),              # beside the part that stays in RAM
}


class Reservation:
    def __init__(self, ledger, kind, ram, until):
        self.ledger, self.kind, self.ram, self.until = ledger, kind, int(ram), until

    def release(self):
        self.ledger.drop(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.release()


class Ledger:
    """Memory promised to loads that are on their way. A reservation ends with its load, or by its time limit."""

    def __init__(self, clock=time.monotonic):
        self._lock, self._rows, self._clock = threading.Lock(), [], clock

    def reserve(self, kind, ram, seconds=120):
        row = Reservation(self, kind, max(0, ram), self._clock() + seconds)
        with self._lock:
            self._rows.append(row)
        return row

    def drop(self, row):
        with self._lock:
            if row in self._rows:
                self._rows.remove(row)

    def rows(self):
        with self._lock:
            now = self._clock()
            self._rows = [r for r in self._rows if r.until > now]
            return list(self._rows)

    def promised(self, besides=''):
        return sum(r.ram for r in self.rows() if r.kind != besides)


LEDGER = Ledger()
reserve = LEDGER.reserve


def left_for(kind, available):
    """Free RAM once the other promised loads have taken theirs; None when Windows did not say."""
    return None if available is None else max(0, available - LEDGER.promised(besides=kind))


def verdict(kind, available, size=0):
    """'ok' | 'tight' (release what is idle first) | 'short' (do not start). ``size`` = bytes of the files it loads."""
    rule, left = RULES[kind], left_for(kind, available)
    if left is None:
        return 'ok'
    if left < size + rule.least:
        return 'short'
    return 'ok' if left >= size + rule.room else 'tight'


def chat_plan(weights, cache, gpu_free, gpu_keep, available, processor_only=False, mapped=True):
    """{'host', 'gpu', 'verdict'} for a chat model of ``weights`` bytes with an attention cache of ``cache`` bytes.

    llama.cpp fits as many layers as the card has room for and keeps the rest in RAM. Of a ``mapped`` file up to a quarter
    of that rest may be missing: those pages come from disk again. More than that would read gigabytes per word, so the
    load is refused instead of making the whole PC crawl. Read directly (not mapped) the rest is private memory, and a
    load shared with the card needs about a quarter more while it runs (measured 2026-12-19: 3.2 GB of rest took 4.2 GB,
    and a load allowed with 3.8 GB free left the PC 20 MB)."""
    whole = int(weights) + int(cache or 0)
    gpu = 0 if processor_only or not gpu_free else min(whole, max(0, int(gpu_free) - int(gpu_keep)))
    host = whole - gpu
    result = verdict('chat', available, host if mapped or not gpu else host * 1.25)
    left = left_for('chat', available)
    if result == 'short' and mapped and host and left is not None and left >= host * .75 + RULES['chat'].least:
        result = 'tight'
    if not host:  # all of it is on the card: the loader's own floor (256 MB) decides
        result = 'ok' if result == 'ok' else 'tight'
    return {'host': host, 'gpu': gpu, 'verdict': result}


def refusal(name, need, available, other=''):
    """``other``: an installed model that does fit now. The page offers it as a button (errorRecovery in uiLogic.js)."""
    return (f'{name} needs about {need / GiB:.1f} GB of free memory on this PC and {(available or 0) / GiB:.1f} GB is free. '
            + (f'{other} is installed and fits now. ' if other else '') + 'Close other programs or choose a smaller model in Settings ▸ Models. Nothing was changed.')


def busy(engine):
    """True while a model is answering: nothing may unload it."""
    count = getattr(engine, '_active_inference_count', 0)
    return isinstance(count, int) and count > 0


def release_chat(engine, reason, **how):
    """Unload the chat model for other work, unless it is answering. True when it was released."""
    if busy(engine):
        logger.info('The chat model is answering and stays loaded (%s)', reason)
        return False
    engine._unload_chat(reason=reason, **how)
    return True


def pressure(memory, before=NORMAL):
    """The level for one reading of physical_memory_status(). Going back down needs 15 % more than going up."""
    available, total = memory.get('available'), memory.get('total')
    if available is None or not total:
        return NORMAL
    steps = ((CRITICAL, max(256 * MiB, total * .025)), (HIGH, max(GiB, total * .06)), (ELEVATED, max(2 * GiB, total * .12)))

    def level(slack):
        for name, floor in steps:
            if available < floor * slack:
                return name
        return NORMAL
    now = level(1)
    if LEVELS.index(now) < LEVELS.index(before):
        eased = level(1.15)
        now = eased if LEVELS.index(eased) <= LEVELS.index(before) else before
    commit, limit = memory.get('pagefile_available'), memory.get('pagefile_total')
    if commit is not None and limit:  # Windows refuses new memory at this limit even while RAM is free
        if commit < 512 * MiB:
            return CRITICAL
        if commit < limit * .04 and LEVELS.index(now) < LEVELS.index(HIGH):
            return HIGH
    return now


class PressureWatch:
    """Looks every few seconds and gives idle models back when the PC runs short.

    HIGH for three looks: the helpers go (speech recognition, document search). CRITICAL for two: the idle chat model goes
    as well. What was released is not released again for COOL_S, and a model loaded or used in the last REST_S stays, so
    nothing is unloaded and reloaded in turn."""
    EVERY_S, REST_S, COOL_S, GAP_S = 5.0, 45.0, 180.0, 60.0

    def __init__(self, read, engine, release_helpers, may_release=lambda: True, tell=lambda event: None, clock=time.monotonic):
        self.read, self.engine, self.release_helpers = read, engine, release_helpers
        self.may_release, self.tell, self.clock = may_release, tell, clock
        self.level, self.count, self.lowest = NORMAL, 0, None
        self.on_gap = None  # called when this thread did not run for GAP_S: the PC slept
        self._cool = {'helpers': -1e9, 'chat': -1e9}
        self._stop = threading.Event()
        self._thread = None

    def look(self):
        memory = self.read()
        available = memory.get('available')
        if available is not None:
            self.lowest = available if self.lowest is None else min(self.lowest, available)
        level = pressure(memory, self.level)
        if level != self.level:
            logger.info('Memory pressure %s -> %s (%s MB free, %s MB promised)', self.level, level,
                        None if available is None else available // MiB, LEDGER.promised() // MiB)
            self.tell({'level': level, 'before': self.level, 'released': ''})
        self.count = self.count + 1 if level == self.level else 1
        self.level = level
        released = self._relieve(level)
        if released:
            self.tell({'level': level, 'before': level, 'released': released})
        return released

    def _relieve(self, level):
        now = self.clock()
        if level not in (HIGH, CRITICAL) or self.count < (2 if level == CRITICAL else 3) or not self.may_release():
            return ''
        if now - self._cool['helpers'] >= self.COOL_S:
            self._cool['helpers'] = now
            if self.release_helpers():
                return 'helpers'
        if level == CRITICAL and now - self._cool['chat'] >= self.COOL_S and self._chat_rests():
            # The lease keeps a question that arrives now from meeting a model that is being unloaded.
            if not self.engine.resource_lock.acquire(blocking=False):
                return ''
            try:
                if self._chat_rests() and release_chat(self.engine, 'This PC is almost out of memory'):
                    self._cool['chat'] = now
                    return 'chat'
            finally:
                self.engine.resource_lock.release()
        return ''

    def _chat_rests(self):
        engine = self.engine
        used = max(getattr(engine, '_last_request_time', 0) or 0, getattr(engine, 'chat_loaded_at', 0) or 0)
        return bool(getattr(engine, 'loaded_model', '')) and not busy(engine) and self.clock() - used >= self.REST_S

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='memory-watch', daemon=True)
            self._thread.start()
        return self

    def _run(self):
        last = self.clock()
        while not self._stop.wait(self.EVERY_S):
            try:
                now = self.clock()
                slept, last = now - last > self.GAP_S, now
                if slept and self.on_gap:
                    self.on_gap()
                self.look()
            except Exception:
                logger.debug('Memory watch failed', exc_info=True)

    def stop(self):
        self._stop.set()


def snapshot(engine=None, memory=None, gpu=None, level=None):
    """What the release check and Run diagnostics record: numbers only."""
    from integrated_runtime import gpu_status_snapshot, physical_memory_status
    memory = memory or physical_memory_status()
    gpu = gpu or gpu_status_snapshot()
    return {'level': level or pressure(memory), 'ramTotal': memory.get('total'), 'ramAvailable': memory.get('available'),
            'commitAvailable': memory.get('pagefile_available'), 'gpuUsed': gpu.get('used'), 'gpuFree': gpu.get('free'),
            'promised': [{'kind': r.kind, 'ram': r.ram} for r in LEDGER.rows()], 'answering': busy(engine) if engine else False,
            'chatLoaded': bool(getattr(engine, 'loaded_model', '')) if engine else False}
