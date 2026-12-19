// A6: one clean error card for chat, image and tool errors.
import {pageSource} from './pageSource.testutil.js';
import React from 'react';
import {readFileSync} from 'node:fs';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {ErrorCard,describeError} from './errorCard.jsx';
import {errorRecovery} from './uiLogic.js';
afterEach(cleanup);

const BUDGET = 'Error: The local model exhausted its response budget. Diagnostic: tools-6dae6de77e60';

describe('describeError',()=>{
  it('turns the recorded budget error into a title, one human line and a diagnostic ID',()=>{
    const info = describeError(BUDGET);
    expect(info.title).toBe('Couldn’t finish the answer');
    expect(info.explanation).toBe('The answer ran out of room before it finished.');
    expect(info.diagnostic).toBe('tools-6dae6de77e60');
    expect(info.explanation).not.toMatch(/^Error:/);
  });
  it('names image and tool errors by what failed',()=>{
    expect(describeError('Image engine error: CUDA out of memory').title).toBe('Couldn’t make the image');
    expect(describeError('Image engine error: CUDA out of memory').explanation).toMatch(/enough free memory/);
    expect(describeError('That took too long and was stopped. Try again.','tool').title).toBe('Couldn’t finish that step');
  });
  it('keeps an unknown message as one sentence',()=>{
    expect(describeError('Error: The folder is read-only. Pick another one.').explanation).toBe('The folder is read-only.');
  });
});

describe('a model that does not fit',()=>{
  const text=other=>`Error: Qwen3.5-9B-Q4_K_M needs about 4.5 GB of free memory on this PC and 2.1 GB is free. ${other}Close other programs or choose a smaller model in Settings ▸ Models. Nothing was changed.`;
  it('offers the installed model that fits, and nothing when there is none',()=>{
    expect(errorRecovery(text('Qwen3-4B-Q4_K_M is installed and fits now. '))).toEqual({label:'Answer with Qwen3 4B',lighter:true});
    expect(errorRecovery(text(''))).toBeNull();
    expect(describeError(text('')).explanation).toMatch(/2\.1 GB is free\.$/);
  });
});

describe('ErrorCard',()=>{
  it('puts the icon and title in one row, with Try again and Details inline',()=>{
    const retry = vi.fn();
    const {container} = render(<ErrorCard text={BUDGET} onRetry={retry}/>);
    const head = container.querySelector('.error-card-head');
    expect(head.querySelectorAll('svg').length).toBe(1);
    expect(head.querySelector('strong').textContent).toBe('Couldn’t finish the answer');
    expect(container.textContent).not.toMatch(/Error:/);
    expect(container.querySelectorAll('.error-card svg').length).toBeLessThanOrEqual(3);
    fireEvent.click(screen.getByText('Try again'));
    expect(retry).toHaveBeenCalledOnce();
    expect(container.querySelector('.error-card-id')).toBeNull();
    fireEvent.click(screen.getByText('Details'));
    expect(container.querySelector('.error-card-id code').textContent).toBe('tools-6dae6de77e60');
    expect(screen.getByLabelText('Copy diagnostic ID')).toBeTruthy();
  });
  it('is the one component used by chat failures and workspace/tool panels',()=>{
    const main = pageSource(), ws = readFileSync('src/workspaceCore.jsx','utf8');
    expect(main).toMatch(/isFailure && <ErrorCard text=\{message\.content\}/);
    expect(main).not.toMatch(/task-error-card|Task could not finish/);
    expect(ws).toMatch(/<ErrorCard text=\{friendlyError\(message\)\} kind="tool"/);
  });
});
