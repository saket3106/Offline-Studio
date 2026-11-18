"""Long-job lifecycle (F0.4): queued -> started -> progress* -> exactly one of succeeded | failed | cancelled.

``JobBoard`` is the only way a long job reports its state to the frontend. Each transition is sent as a ``job``
event with the same ``job_id`` and an increasing ``seq``. Out-of-order or repeated transitions are refused: logged,
raised in a development run, never sent. ``snapshot()`` returns the current jobs so a reloaded window can
resubscribe (bridge method ``getJobs``).
"""
import threading
import time

from .validate import report

QUEUED, STARTED, PROGRESS = 'queued', 'started', 'progress'
TERMINAL = ('succeeded', 'failed', 'cancelled')
_NEXT = {None: {QUEUED}, QUEUED: {STARTED, *TERMINAL}, STARTED: {PROGRESS, *TERMINAL}, PROGRESS: {PROGRESS, *TERMINAL}}
KEEP_FINISHED = 20


class JobBoard:
    def __init__(self, emit):
        self._emit = emit
        self._jobs = {}
        self._finished = []
        self._lock = threading.Lock()

    def _move(self, job_id, state, kind=None, **extra):
        with self._lock:
            job = self._jobs.get(job_id)
            current = job['state'] if job else None
            if job is None and any(j['job_id'] == job_id for j in self._finished):
                current = 'finished'
            if state not in _NEXT.get(current, set()):
                problem = f'job {job_id}: {current or "new"} -> {state} is out of order'
            else:
                problem = None
                if job is None:
                    job = self._jobs[job_id] = {'job_id': job_id, 'kind': kind or 'job', 'state': state, 'seq': 0, 'created': time.time()}
                else:
                    job['seq'] += 1
                    job['state'] = state
                job.update({k: v for k, v in extra.items() if v is not None})
                event = {'type': 'job', **{k: v for k, v in job.items() if k != 'created'}}
                if state in TERMINAL:
                    self._finished = (self._finished + [self._jobs.pop(job_id)])[-KEEP_FINISHED:]
        if problem:
            report(problem)
            return False
        self._emit(event)
        return True

    def queued(self, job_id, kind):
        return self._move(job_id, QUEUED, kind=kind)

    def started(self, job_id):
        return self._move(job_id, STARTED)

    def progress(self, job_id, message=None, fraction=None):
        return self._move(job_id, PROGRESS, message=message, fraction=fraction)

    def finish(self, job_id, state, error=None):
        if state not in TERMINAL:
            raise ValueError(state)
        return self._move(job_id, state, error=error)

    def snapshot(self):
        with self._lock:
            strip = lambda j: {k: v for k, v in j.items() if k != 'created'}
            return {'running': [strip(j) for j in self._jobs.values()], 'finished': [strip(j) for j in self._finished]}
