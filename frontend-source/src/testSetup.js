import {afterEach} from 'vitest';
import {cleanup} from '@testing-library/react';
import {loadAllParts} from './lazyParts.jsx';
afterEach(()=>{cleanup();localStorage.clear();});
globalThis.ResizeObserver=class {observe(){}unobserve(){}disconnect(){}};
globalThis.matchMedia=()=>({matches:false,addEventListener(){},removeEventListener(){}});
// The app loads some parts on first use (lazyParts.jsx); tests render them at once, as a preloaded app does.
await loadAllParts();
