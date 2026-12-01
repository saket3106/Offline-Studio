// Run diagnostics, page side: bridge timings and bursts, sanitized clicks, page errors; batched to reportDiagnostics.
import {describe, it, expect, vi} from 'vitest';
import {createDesktopAdapter} from './dataAccess.js';
import {installDiagnostics, diagNav, diagFlush} from './diagnostics.js';

describe('run diagnostics collector', () => {
  it('batches timings, bursts, screens and clicks without any visible text', () => {
    vi.useFakeTimers();
    const batches = [];
    const native = {
      reportDiagnostics: (raw, cb) => { batches.push(JSON.parse(raw)); cb(JSON.stringify({ok: true, enabled: true})); },
      getDesktopPreferences: (cb) => cb('{"ok":true}'),
    };
    const bridge = createDesktopAdapter(native);
    installDiagnostics(bridge);
    for (let i = 0; i < 20; i++) bridge.getDesktopPreferences(() => {});
    diagNav('settings/Diagnostics');
    const button = document.createElement('button');
    button.className = 'chat-row-menu icon-button';
    button.setAttribute('aria-label', 'Actions for My secret plan');
    button.textContent = 'My secret plan';
    document.body.appendChild(button);
    button.click();
    console.warn('Slow image for', 'private-file.png');
    diagFlush();
    const batch = batches.at(-1);
    const text = JSON.stringify(batch);
    expect(batch.ipc.getDesktopPreferences[0]).toBe(20);
    expect(batch.events).toContainEqual({type: 'ipc_burst', method: 'getDesktopPreferences', calls_in_1s: 20});
    expect(batch.events).toContainEqual({type: 'nav', screen: 'settings/Diagnostics'});
    expect(batch.events).toContainEqual({type: 'click', label: 'button.chat-row-menu.icon-button'});
    expect(batch.events).toContainEqual({type: 'console_warn', message: 'Slow image for'});
    expect(text).not.toMatch(/secret|private-file/);
    expect(batch.ipc.reportDiagnostics).toBeUndefined();
    vi.useRealTimers();
  });
});
