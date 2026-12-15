// The app page's source as one text, for tests that check wording or wiring. The page was one file until 2026-12-16.
// Paths start at frontend-source, where both test runners start; under vitest import.meta.url is not a file address.
import {readFileSync} from 'node:fs';
import path from 'node:path';
export const PAGE_FILES=['main','appCore','modelSelector','imageViews','imageLibrary','messageView','composer','settingsDialog'];
export const pageSource=()=>PAGE_FILES.map(name=>readFileSync(path.resolve(process.cwd(),'src',`${name}.jsx`),'utf8')).join('\n');
