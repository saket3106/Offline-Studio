// First-run welcome (2026-11-28): opens once on a fresh install, three steps, saves the name and "done".
import React from 'react';
import {readFileSync} from 'node:fs';
import path from 'node:path';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {WelcomeDialog,shouldWelcome,setupRows,setupAction} from './welcome.jsx';
import {waitFor} from '@testing-library/react';
afterEach(cleanup);

const GB = 1024 ** 3;
const bridge = () => ({saveAppearancePreferences: vi.fn((raw, cb) => cb(JSON.stringify({ok: true, preferences: JSON.parse(raw)})))});

describe('shouldWelcome', () => {
  it('opens only for a pending install with no conversation yet', () => {
    expect(shouldWelcome({ui_welcome: 'pending'}, [], true)).toBe(true);
    expect(shouldWelcome({ui_welcome: 'pending'}, [{id: 'a', empty: true}], true)).toBe(true);
    expect(shouldWelcome({ui_welcome: 'pending'}, [{id: 'a', empty: false}], true)).toBe(false);
    expect(shouldWelcome({ui_welcome: 'done'}, [], true)).toBe(false);
    // Before the saved preferences or the chat list have been read, nothing opens.
    expect(shouldWelcome({ui_welcome: 'unknown'}, [], true)).toBe(false);
    expect(shouldWelcome({ui_welcome: 'pending'}, [], false)).toBe(false);
  });
});

describe('WelcomeDialog', () => {
  it('walks three steps, picks a theme and saves the name with done', () => {
    const b = bridge(), onTheme = vi.fn(), onClose = vi.fn();
    render(<WelcomeDialog open bridge={b} onTheme={onTheme} onClose={onClose} theme="dark"
      modelHealth={{modelName: 'Qwen3.5-9B-Q4_K_M', freeRamBytes: 6 * GB, freeGpuBytes: 5 * GB}}/>);
    expect(screen.getByText('Welcome to Offline Studio')).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText('Your name (optional)'), {target: {value: '  Sam '}});
    fireEvent.click(screen.getByRole('button', {name: /Continue/}));
    expect(screen.getByRole('radio', {name: /Black/}).getAttribute('aria-checked')).toBe('true');
    fireEvent.click(screen.getByRole('radio', {name: /Paper/}));
    expect(onTheme).toHaveBeenCalledWith('light');
    fireEvent.click(screen.getByRole('button', {name: /Continue/}));
    expect(screen.getByText('Ready when you are, Sam')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', {name: 'Start'}));
    expect(JSON.parse(b.saveAppearancePreferences.mock.calls[0][0])).toEqual({ui_welcome: 'done', ui_user_name: 'Sam'});
    expect(onClose).toHaveBeenCalled();
  });

  it('stays open and unsaved when focus leaves or a click lands outside; Escape still ends it', async () => {
    const b = bridge(), onClose = vi.fn();
    render(<><button type="button">elsewhere</button><WelcomeDialog open bridge={b} onTheme={vi.fn()} onClose={onClose} theme="dark" modelHealth={{}}/></>);
    const dialog = await screen.findByRole('dialog');
    fireEvent.focusOut(dialog, {relatedTarget: null});
    fireEvent.pointerDown(document.body); fireEvent.mouseDown(document.body); fireEvent.click(document.body);
    await new Promise(resolve => setTimeout(resolve, 50));
    expect(b.saveAppearancePreferences).not.toHaveBeenCalled(); expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByText('Welcome to Offline Studio')).toBeTruthy();
    fireEvent.keyDown(document.activeElement || dialog, {key: 'Escape'});
    await waitFor(() => expect(b.saveAppearancePreferences).toHaveBeenCalled());
    expect(JSON.parse(b.saveAppearancePreferences.mock.calls[0][0])).toEqual({ui_welcome: 'done'}); expect(onClose).toHaveBeenCalled();
  });

  it('Skip marks it done without touching an unchanged name', () => {
    const b = bridge(), onClose = vi.fn();
    render(<WelcomeDialog open bridge={b} onClose={onClose} name="Sam"/>);
    fireEvent.click(screen.getByRole('button', {name: 'Skip'}));
    expect(JSON.parse(b.saveAppearancePreferences.mock.calls[0][0])).toEqual({ui_welcome: 'done'});
    expect(onClose).toHaveBeenCalled();
  });
});

// U6 (2026-12-01): "Models" offers the starter set that suits the computer.
const info = {
  hardware: {cpu: {name: 'Test CPU'}, ram: {total: 16 * GB}},
  tier: {label: 'Mid-range graphics card', engine: 'Processor', chat: 'qwen3.5-9b', voiceChat: 'gemma-4-e4b', voice: 'whisper-large-v3-turbo', needsCpuEngine: false},
  models: [
    {id: 'qwen3.5-9b', kind: 'chat', name: 'Qwen3.5 9B', file: 'Qwen3.5-9B-Q4_K_M.gguf', installed: true, path: 'M/Qwen3.5-9B-Q4_K_M.gguf', extrasMissing: [], enoughDisk: true, bytes: 5 * GB},
    {id: 'gemma-4-e4b', kind: 'chat', name: 'Gemma 4 E4B', file: 'gemma-4-E4B-it-Q4_K_M.gguf', installed: false, extrasMissing: ['vision'], enoughDisk: true, bytes: 5 * GB, downloadBytes: 6 * GB},
    {id: 'whisper-large-v3-turbo', kind: 'voice', name: 'Whisper turbo', file: 'ggml-large-v3-turbo-q5_0.bin', installed: true, extrasMissing: [], enoughDisk: true, bytes: GB},
    {id: 'qwen3.5-27b', kind: 'chat', name: 'Qwen3.5 27B', file: 'x.gguf', installed: false, extrasMissing: [], enoughDisk: false, bytes: 17 * GB},
  ],
};

describe('This PC step', () => {
  it('lists engine, chat, Live Voice and speech in order, without unrelated models', () => {
    const withEngine = {...info, models: [...info.models, {id: 'llama-vulkan', kind: 'engine', name: 'Engine', installed: false, extrasMissing: [], enoughDisk: true, bytes: GB}]};
    expect(setupRows(withEngine).map(r => [r.id, r.role])).toEqual([['llama-vulkan', 'engine'], ['qwen3.5-9b', 'chat'], ['gemma-4-e4b', 'voiceChat'], ['whisper-large-v3-turbo', 'voice']]);
    expect(setupRows(null)).toEqual([]);
  });

  it('offers download, use or in use from the saved settings', () => {
    const [chat, live, voice] = setupRows(info);
    expect(setupAction(chat, {gpt_oss_gguf: 'C:/Models/Qwen3.5-9B-Q4_K_M.gguf'})).toEqual({label: 'Ready'});
    expect(setupAction(chat, {})).toEqual({op: 'useChat', label: 'Use'});
    expect(setupAction(live, {})).toEqual({op: 'download', label: 'Download'});
    expect(setupAction({...live, installed: true, extrasMissing: []}, {assistant_model: 'D:/x/gemma-4-E4B-it-Q4_K_M.gguf'})).toEqual({label: 'Ready'});
    expect(setupAction({...live, installed: true, extrasMissing: []}, {assistant_model: 'D:/x/other.gguf'})).toEqual({op: 'useAssistant', label: 'Use'});
    // No separate voice model chosen: the chat model talks too, so one download is enough (owner 2026-12-15).
    const both = {...chat, roles: ['chat', 'voiceChat']};
    expect(setupAction(both, {gpt_oss_gguf: 'C:/Models/Qwen3.5-9B-Q4_K_M.gguf', assistant_model: ''})).toEqual({label: 'Ready'});
    expect(setupAction(both, {})).toEqual({op: 'useChat', label: 'Use'});
    expect(setupAction(voice, {voice_model_path: 'ggml-large-v3-turbo-q5_0.bin'})).toEqual({label: 'Ready'});
    // No NVIDIA card: small ships too and takes over by itself, so there is nothing to press.
    expect(setupAction({...voice, id: 'whisper-small', file: 'ggml-small-q5_1.bin'}, {voice_model_path: 'ggml-large-v3-turbo-q5_0.bin'})).toEqual({label: 'Ready'});
    expect(setupAction({...info.models[3], role: 'chat'}, {})).toEqual({label: 'Not enough disk space'});
    expect(setupAction({kind: 'engine', role: 'engine', installed: true, extrasMissing: []})).toEqual({label: 'Ready'});
  });

  it('reads the PC, shows four steps and follows a download live', async () => {
    const listeners = new Set(), sent = [], queue = [];
    const b = {
      ...bridge(),
      getSettings: cb => cb(JSON.stringify({gpt_oss_gguf: 'Qwen3.5-9B-Q4_K_M.gguf'})),
      event: {connect: f => listeners.add(f), disconnect: f => listeners.delete(f)},
      downloadRequest: (raw, cb) => {
        const a = JSON.parse(raw); queue.push(a);
        const jobs = a.op === 'add' ? [{id: 'd1', key: a.id, name: 'Gemma 4 E4B', kind: 'chat', state: 'downloading', done: GB, total: 4 * GB, speed: 1e7, eta: 300}] : [];
        cb(JSON.stringify({ok: true, value: {jobs, active: jobs.length}}));
      },
      workspaceRequest: (action, raw, cb) => {
        const args = JSON.parse(raw), requestId = 'r' + sent.length; sent.push([action, args]);
        cb(JSON.stringify({ok: true, requestId}));
        const value = args.operation === 'hardware' ? info : {id: args.id, name: 'x'};
        setTimeout(() => listeners.forEach(f => f(JSON.stringify({type: 'workspaceResult', requestId, ok: true, value}))), 0);
      },
    };
    render(<WelcomeDialog open bridge={b} onTheme={() => {}} theme="dark"/>);
    expect(screen.getByRole('list', {name: /Step 1 of 4/})).toBeTruthy();
    fireEvent.click(screen.getByRole('button', {name: /Continue/}));
    fireEvent.click(screen.getByRole('button', {name: /Continue/}));
    expect(screen.getByText('Choose your models')).toBeTruthy();
    await waitFor(() => expect(screen.getByText(/Gemma 4 E4B/)).toBeTruthy());
    expect(screen.getByText(/Mid-range graphics card/)).toBeTruthy();
    expect(screen.queryByText(/Qwen3.5 27B/)).toBeNull();
    await waitFor(() => expect(screen.getAllByText('Ready', {selector: '.feature-state'}).length).toBe(1));
    fireEvent.click(screen.getByRole('button', {name: 'Download Gemma 4 E4B'}));
    await waitFor(() => expect(queue).toContainEqual({op: 'add', id: 'gemma-4-e4b'}));
    await waitFor(() => expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('25'));
    expect(sent.every(([action]) => action === 'modelLibrary')).toBe(true);
  });

  it('never blurs, moves or resizes: one opaque screen that stays the same element on every step', async () => {
    render(<WelcomeDialog open bridge={bridge()} onTheme={() => {}} theme="dark"/>);
    const body = document.querySelector('.welcome-body');
    expect(document.querySelector('.dialog-overlay')).toBeNull();
    fireEvent.click(screen.getByRole('button', {name: /Continue/}));
    expect(document.querySelector('.welcome-body')).toBe(body);
    const css = readFileSync(path.resolve(process.cwd(), 'src', 'welcome.css'), 'utf8');
    expect(css).not.toMatch(/backdrop-filter|@keyframes|animation:/);
  });

  it('keeps three steps when the bridge cannot read hardware', () => {
    render(<WelcomeDialog open bridge={bridge()}/>);
    expect(screen.getByRole('list', {name: /Step 1 of 3/})).toBeTruthy();
  });
});
