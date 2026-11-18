// F0.4: long jobs report queued -> started -> progress* -> one terminal state as `job` events (contracts/jobs.py).
// A window that reloads mid-job asks getJobs for the running set, then follows the same events, so its Stop button
// and status line come back instead of the job silently continuing behind a blank screen.
export const TERMINAL = new Set(['succeeded', 'failed', 'cancelled']);

const parse = (raw) => { try { return typeof raw === 'string' ? JSON.parse(raw) : raw || {}; } catch { return {}; } };

// Pure reducer: running jobs by id. Events older than what is held (lower seq) are ignored.
export function applyJobEvent(running, event) {
  if (!event || event.type !== 'job' || !event.job_id) return running;
  const held = running[event.job_id];
  if (held && Number(event.seq) <= Number(held.seq)) return running;
  const next = {...running};
  if (TERMINAL.has(event.state)) delete next[event.job_id];
  else next[event.job_id] = event;
  return next;
}

// Seeds from getJobs (when the bridge has it), then follows job events. Returns an unsubscribe function.
export function trackJobs(bridge, onChange) {
  let running = {}, live = true;
  const ended = new Set();
  const push = (next) => { if (next !== running) { running = next; if (live) onChange(running); } };
  const receive = (raw) => { const e = parse(raw); if (e.type === 'job' && TERMINAL.has(e.state)) ended.add(e.job_id); push(applyJobEvent(running, e)); };
  bridge?.event?.connect?.(receive);
  if (bridge?.getJobs) {
    bridge.getJobs((raw) => {
      const snap = parse(raw);
      let next = running;
      for (const job of snap.running || []) if (!next[job.job_id] && !ended.has(job.job_id)) next = applyJobEvent(next, {type: 'job', ...job});
      push(next);
    });
  }
  return () => { live = false; try { bridge?.event?.disconnect?.(receive); } catch {} };
}
