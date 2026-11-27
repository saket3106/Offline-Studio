// First-run welcome (2026-11-28): opens once on a fresh install, three steps, saves the name and "done".
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {WelcomeDialog,shouldWelcome} from './welcome.jsx';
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
    expect(screen.getByText('6.0 GB')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', {name: 'Start'}));
    expect(JSON.parse(b.saveAppearancePreferences.mock.calls[0][0])).toEqual({ui_welcome: 'done', ui_user_name: 'Sam'});
    expect(onClose).toHaveBeenCalled();
  });

  it('Skip marks it done without touching an unchanged name', () => {
    const b = bridge(), onClose = vi.fn();
    render(<WelcomeDialog open bridge={b} onClose={onClose} name="Sam"/>);
    fireEvent.click(screen.getByRole('button', {name: 'Skip'}));
    expect(JSON.parse(b.saveAppearancePreferences.mock.calls[0][0])).toEqual({ui_welcome: 'done'});
    expect(onClose).toHaveBeenCalled();
  });
});
