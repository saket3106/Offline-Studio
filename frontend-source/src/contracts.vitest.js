// F0: the frontend checks every outgoing bridge call and incoming event against contracts.generated.js.
// Vitest runs as a development build, so a contract break throws here; the shipped path is covered by reportContract.
import {readFileSync} from 'node:fs';
import {describe, it, expect, vi} from 'vitest';
import {METHODS, EVENTS, checkCall, checkEvent} from './contracts.generated.js';
import {createDesktopAdapter, desktopCall} from './dataAccess.js';

describe('generated contract', () => {
  it('lists the bridge methods and events', () => {
    expect(Object.keys(METHODS).length).toBeGreaterThan(100);
    expect(METHODS.sendMessage.required).toBe(2);
    expect(EVENTS.busy).toEqual({value: 'bool', status: 'str'});
  });
  it('checks call arity, types and JSON arguments', () => {
    expect(checkCall('renameChat', ['5', 'Trip plan'])).toBeNull();
    expect(checkCall('renameChat', [5, 'Trip plan'])).toBeNull(); // QWebChannel turns a number into a str argument
    expect(checkCall('renameChat', ['5'])).toMatch(/expected 2..2 arguments/);
    expect(checkCall('pinChat', ['5', 'yes'])).toMatch(/pinned: expected bool/);
    expect(checkCall('saveSettings', ['{oops'])).toMatch(/not valid JSON/);
    expect(checkCall('noSuchMethod', [])).toMatch(/not in the bridge contract/);
  });
  it('checks events', () => {
    expect(checkEvent('{"type":"busy","value":true,"status":"Working"}')).toBeNull();
    expect(checkEvent({type: 'chat', message: {}})).toMatch(/missing id/);
    expect(checkEvent({type: 'mystery'})).toMatch(/not in the bridge contract/);
  });
});

describe('dataAccess boundary (development build)', () => {
  it('throws on a call that breaks the contract and never reaches the backend', async () => {
    const native = {renameChat: vi.fn((cid, title, done) => done('{"ok":true}'))};
    const bridge = createDesktopAdapter(native);
    await expect(desktopCall(bridge, 'renameChat', '5')).rejects.toThrow(/Bridge contract: renameChat/);
    expect(native.renameChat).not.toHaveBeenCalled();
    expect(await desktopCall(bridge, 'renameChat', '5', 'Trip')).toBe('{"ok":true}');
  });
  it('throws on an event that breaks the contract and passes valid events through unchanged', () => {
    let fire;
    const native = {event: {connect(fn) { fire = fn; }, disconnect() {}}};
    const seen = [];
    createDesktopAdapter(native).event.connect((raw) => seen.push(raw));
    fire('{"type":"libraryUpdated"}');
    expect(seen).toEqual(['{"type":"libraryUpdated"}']);
    expect(() => fire('{"type":"busy","value":"yes","status":"x"}')).toThrow(/Bridge contract: event busy.value/);
  });
  it('shows a toast in the shipped app when the backend refuses a call', () => {
    const main = readFileSync('src/main.jsx', 'utf8');
    expect(main).toMatch(/addEventListener\(CONTRACT_ERROR_EVENT, \(\) => showToast\(/);
    const da = readFileSync('src/dataAccess.js', 'utf8');
    expect(da).toMatch(/"contractError": true/);
    expect(da).toMatch(/logFrontendError/);
  });
});
