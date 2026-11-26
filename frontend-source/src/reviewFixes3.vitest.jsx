import {describe,it,expect} from 'vitest';
import {mergeRun} from './assistantWorkspace.jsx';

// Review BUG-061: revision 0 is a real revision, so an older copy cannot overwrite a newer one.
describe('mergeRun revisions', () => {
  it('keeps the newer run when a revision-0 update arrives late', () => {
    const runs = [{id:'a', status:'done', revision:1}];
    expect(mergeRun(runs, {id:'a', status:'running', revision:0})[0].status).toBe('done');
  });
  it('accepts a newer revision over revision 0', () => {
    const runs = [{id:'a', status:'running', revision:0}];
    expect(mergeRun(runs, {id:'a', status:'done', revision:1})[0].status).toBe('done');
  });
  it('still accepts updates without a revision', () => {
    const runs = [{id:'a', status:'running'}];
    expect(mergeRun(runs, {id:'a', status:'error'})[0].status).toBe('error');
  });
});
