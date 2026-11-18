// F5: a local job that runs past its usual time says "Taking longer than usual…" and offers Cancel; it never spins silently.
import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,act} from '@testing-library/react';
import {JobStatus,SLOW_AFTER_MS} from './workspace.jsx';
afterEach(()=>vi.useRealTimers());
describe('slow waits',()=>{
 it('switches to "Taking longer than usual…" with Cancel after the slow threshold',()=>{
  vi.useFakeTimers();const stop=vi.fn();
  const {rerender}=render(<JobStatus job={{running:'job-1',stop}}/>);
  expect(screen.getByRole('status').textContent).toContain('Working locally…');
  act(()=>{vi.advanceTimersByTime(SLOW_AFTER_MS-1)});expect(screen.queryByText(/Taking longer than usual/)).toBeNull();
  act(()=>{vi.advanceTimersByTime(1)});expect(screen.getByText(/Taking longer than usual…/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Cancel'}));expect(stop).toHaveBeenCalledTimes(1);
  rerender(<JobStatus job={{running:'',stop}}/>);expect(screen.queryByRole('status')).toBeNull();
 });
 it('a new job starts the clock again',()=>{
  vi.useFakeTimers();const {rerender}=render(<JobStatus job={{running:'a',stop(){}}}/>);
  act(()=>{vi.advanceTimersByTime(SLOW_AFTER_MS)});rerender(<JobStatus job={{running:'',stop(){}}}/>);rerender(<JobStatus job={{running:'b',stop(){}}}/>);
  expect(screen.getByRole('status').textContent).toContain('Working locally…');
 });
});
