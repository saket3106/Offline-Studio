// F0.4: the frontend follows job events and, after a reload, resubscribes from getJobs.
import {describe, it, expect} from 'vitest';
import {applyJobEvent, trackJobs} from './jobs.js';

const ev = (job_id, state, seq, extra = {}) => ({type: 'job', job_id, kind: 'workspace:index', state, seq, ...extra});

function fakeBridge(snapshot) {
  const listeners = new Set();
  let answer;
  return {
    event: {connect: (fn) => listeners.add(fn), disconnect: (fn) => listeners.delete(fn)},
    getJobs: (done) => { answer = () => done(JSON.stringify({ok: true, running: snapshot, finished: []})); },
    fire: (e) => listeners.forEach((fn) => fn(JSON.stringify(e))),
    answer: () => answer(),
    listeners,
  };
}

describe('applyJobEvent', () => {
  it('tracks a job until its one terminal state and ignores stale events', () => {
    let s = {};
    s = applyJobEvent(s, ev('a', 'queued', 0));
    s = applyJobEvent(s, ev('a', 'started', 1));
    s = applyJobEvent(s, ev('a', 'progress', 2, {message: 'half'}));
    expect(applyJobEvent(s, ev('a', 'started', 1))).toBe(s);
    expect(s.a.message).toBe('half');
    s = applyJobEvent(s, ev('a', 'cancelled', 3));
    expect(s).toEqual({});
  });
  it('keeps two jobs apart', () => {
    let s = applyJobEvent(applyJobEvent({}, ev('a', 'queued', 0)), ev('b', 'queued', 0));
    s = applyJobEvent(s, ev('b', 'failed', 1, {error: 'x'}));
    expect(Object.keys(s)).toEqual(['a']);
  });
});

describe('trackJobs after a window reload', () => {
  it('restores the running job from getJobs, then follows its events to the end', () => {
    const bridge = fakeBridge([ev('a', 'progress', 4, {message: 'Reading 3 of 9'})]);
    const states = [];
    const stop = trackJobs(bridge, (running) => states.push(Object.keys(running)));
    bridge.answer();
    expect(states.at(-1)).toEqual(['a']);
    bridge.fire(ev('a', 'progress', 5));
    bridge.fire(ev('a', 'succeeded', 6));
    expect(states.at(-1)).toEqual([]);
    stop();
    expect(bridge.listeners.size).toBe(0);
  });
  it('does not resurrect a job that ended before the snapshot reply arrived', () => {
    const bridge = fakeBridge([ev('a', 'progress', 4)]);
    const states = [];
    trackJobs(bridge, (running) => states.push(Object.keys(running)));
    bridge.fire(ev('a', 'cancelled', 5));
    bridge.answer();
    expect(states.flat()).not.toContain('a');
  });
});
