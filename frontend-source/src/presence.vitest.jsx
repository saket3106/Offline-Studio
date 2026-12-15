// POLISH 2: conditional menus fade out (presence.js) and the model popover is not clipped by the header.
import {pageSource} from './pageSource.testutil.js';
import React, {useState} from 'react';
import {readFileSync} from 'node:fs';
import {describe, it, expect, afterEach, vi} from 'vitest';
import {render, screen, cleanup, fireEvent, act} from '@testing-library/react';
import {usePresence, EXIT_MS} from './presence.js';
afterEach(() => { cleanup(); vi.useRealTimers(); });

function Menu() {
  const [open, setOpen] = useState(true);
  const p = usePresence(open);
  return <div>
    <button onClick={() => setOpen(false)}>close</button>
    {p.mounted && <div role="menu" data-testid="menu" className={p.closing ? 'is-closing' : ''} {...p.props}>items</div>}
  </div>;
}

describe('usePresence', () => {
  it('keeps a closed menu mounted, inert and marked closing for the exit, then unmounts it', () => {
    vi.useFakeTimers();
    window.matchMedia = window.matchMedia || (() => ({matches: false}));
    render(<Menu/>);
    fireEvent.click(screen.getByText('close'));
    const menu = screen.getByTestId('menu');
    expect(menu.className).toBe('is-closing');
    expect(menu.hasAttribute('inert')).toBe(true);
    act(() => { vi.advanceTimersByTime(EXIT_MS + 10); });
    expect(screen.queryByTestId('menu')).toBeNull();
  });

  it('unmounts at once under reduced motion', () => {
    const prev = window.matchMedia;
    window.matchMedia = () => ({matches: true});
    render(<Menu/>);
    fireEvent.click(screen.getByText('close'));
    expect(screen.queryByTestId('menu')).toBeNull();
    window.matchMedia = prev;
  });
});

describe('menu exit wiring', () => {
  const css = readFileSync('src/parity.css', 'utf8');
  it('plays parity-menu-out on the three conditional menus', () => {
    expect(css).toMatch(/:is\(\.plus-menu-panel, \.model-popover, \.mode-chip-menu\)\.is-closing \{ animation: parity-menu-out 150ms/);
    const main = pageSource(), intel = readFileSync('src/Intelligence.jsx', 'utf8');
    expect(main).toMatch(/modelPresence\.mounted && <section className=\{"model-popover"/);
    expect(main).toMatch(/attachPresence\.mounted &&/);
    expect(intel).toMatch(/presence\.mounted&&/);
  });
  it('does not clip the model popover inside the header (topbar-left must not hide overflow)', () => {
    const refinement = readFileSync('src/refinement.css', 'utf8');
    expect(refinement).not.toMatch(/\.topbar-left \{[^}]*overflow: hidden/);
  });
});
