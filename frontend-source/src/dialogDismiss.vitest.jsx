// Dialogs never act on switching windows; decisions and typed input also survive a stray click outside (2026-12-12).
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent,act} from '@testing-library/react';
import {onDismiss,switchedAway} from './dialogDismiss.js';
import {AppDialogHost,confirmDialog,promptDialog} from './appDialogs.jsx';
import {AgentWorkspacePanel} from './agent.jsx';
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
afterEach(cleanup);

const details = reason => ({reason, cancel: vi.fn()});
const settle = () => act(() => new Promise(resolve => setTimeout(resolve, 50)));
// What Base UI sees when the window loses focus, then a press on the page outside the dialog.
async function switchAwayAndClickOutside(dialog) {
  await act(async () => {
    fireEvent.focusOut(dialog, {relatedTarget: null});
    fireEvent.pointerDown(document.body); fireEvent.mouseDown(document.body); fireEvent.click(document.body);
  });
  await settle();
}

describe('onDismiss', () => {
  it('closes on Escape and close buttons, never on switching windows, and on outside presses only when asked', () => {
    const close = vi.fn(), handler = onDismiss(close), strict = onDismiss(close, {outside: false});
    const away = details('focus-out'), outside = details('outside-press'), outsideStrict = details('outside-press');
    handler(false, away); expect(away.cancel).toHaveBeenCalled(); expect(close).not.toHaveBeenCalled();
    strict(false, outsideStrict); expect(outsideStrict.cancel).toHaveBeenCalled(); expect(close).not.toHaveBeenCalled();
    handler(false, outside); expect(close).toHaveBeenCalledTimes(1);
    strict(false, details('escape-key')); strict(false, details('close-press')); expect(close).toHaveBeenCalledTimes(3);
    handler(true, details('trigger-press')); expect(close).toHaveBeenCalledTimes(3);
    expect(switchedAway(details('focus-out'))).toBe(true); expect(switchedAway(details('escape-key'))).toBe(false);
  });
});

describe('dialogs that decide something', () => {
  it('a confirm and a prompt keep their question and typed text when the window loses focus or a click lands outside', async () => {
    render(<AppDialogHost/>);
    let answer = 'unset'; act(() => { confirmDialog('It moves to Recently deleted.', {title: 'Delete conversation?', confirmLabel: 'Delete'}).then(v => { answer = v; }); });
    await screen.findByText('Delete conversation?');
    await switchAwayAndClickOutside(screen.getByRole('alertdialog'));
    expect(answer).toBe('unset'); expect(screen.getByText('Delete conversation?')).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole('button', {name: 'Cancel'})); });
    expect(answer).toBe(false);

    act(() => { promptDialog('Name it.', 'old.png', {title: 'Rename image'}).then(v => { answer = v; }); });
    const input = await screen.findByRole('textbox', {name: 'Rename image'});
    fireEvent.change(input, {target: {value: 'Sunset'}});
    await switchAwayAndClickOutside(screen.getByRole('dialog'));
    expect(screen.getByRole('textbox', {name: 'Rename image'}).value).toBe('Sunset');
    await act(async () => { fireEvent.click(screen.getByRole('button', {name: 'Save'})); });
    expect(answer).toBe('Sunset');
  });

  it('an agent approval is not denied by switching windows or a stray click; Escape still denies it', async () => {
    let receive; const bridge = {event: {connect: fn => { receive = fn; }, disconnect: () => {}}, cancelAgent: vi.fn()};
    const request = vi.fn(async () => ({ok: true}));
    render(<AgentWorkspacePanel bridge={bridge} request={request} onInfo={vi.fn()} chatId="one" info={{available: true}} onDisable={() => {}}/>);
    const approval = {requestId: 'r1', digest: 'a'.repeat(64), expiresInSeconds: 90, tool: 'write_file', preview: {target: 'notes.txt', effects: 'Write a file.'}};
    await act(() => receive(JSON.stringify({type: 'agentStatus', chatId: 'one', taskId: 'task', state: 'AWAITING_APPROVAL', approval})));
    const dialog = await screen.findByRole('dialog');
    await switchAwayAndClickOutside(dialog);
    expect(request.mock.calls.filter(call => call[0] === 'approveAgent')).toEqual([]);
    expect(screen.getByRole('dialog')).toBeTruthy();
    await act(async () => { fireEvent.keyDown(document.activeElement || dialog, {key: 'Escape'}); });
    await settle();
    expect(request.mock.calls.filter(call => call[0] === 'approveAgent').map(call => call[4])).toEqual([false]);
  });
});
