// In-app confirm / prompt dialogs replace the browser's window.confirm / window.prompt (2026-11-28).
import React from 'react';
import {describe,it,expect,afterEach} from 'vitest';
import {render,screen,cleanup,fireEvent,act} from '@testing-library/react';
import {AppDialogHost,confirmDialog,promptDialog} from './appDialogs.jsx';
afterEach(cleanup);

describe('app dialogs', () => {
  it('confirm resolves true on the confirm button and false on Cancel', async () => {
    render(<AppDialogHost/>);
    let answer; act(() => { confirmDialog('It moves to Recently deleted.', {title: 'Delete conversation?', confirmLabel: 'Delete', danger: true}).then(v => { answer = v; }); });
    expect(await screen.findByText('Delete conversation?')).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole('button', {name: 'Delete'})); });
    expect(answer).toBe(true);
    act(() => { confirmDialog('Again?').then(v => { answer = v; }); });
    await screen.findByText('Again?');
    await act(async () => { fireEvent.click(screen.getByRole('button', {name: 'Cancel'})); });
    expect(answer).toBe(false);
  });

  it('prompt returns the trimmed text, or null when cancelled', async () => {
    render(<AppDialogHost/>);
    let answer; act(() => { promptDialog('Name it.', 'old.png', {title: 'Rename image'}).then(v => { answer = v; }); });
    const input = await screen.findByRole('textbox', {name: 'Rename image'});
    expect(input.value).toBe('old.png');
    fireEvent.change(input, {target: {value: '  Sunset  '}});
    await act(async () => { fireEvent.click(screen.getByRole('button', {name: 'Save'})); });
    expect(answer).toBe('Sunset');
    act(() => { promptDialog('Name it.', 'x').then(v => { answer = v; }); });
    await screen.findByRole('textbox');
    await act(async () => { fireEvent.click(screen.getByRole('button', {name: 'Cancel'})); });
    expect(answer).toBe(null);
  });
});
