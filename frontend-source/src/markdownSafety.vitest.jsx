import React from 'react';
import {describe,it,expect,afterEach} from 'vitest';
import {render,cleanup} from '@testing-library/react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {rehypePlugins,safeUrl} from './markdownSafety.js';

afterEach(cleanup);
const md = (text) => render(<ReactMarkdown urlTransform={safeUrl} remarkPlugins={[remarkGfm]} rehypePlugins={rehypePlugins}>{text}</ReactMarkdown>).container;

describe('Markdown safety',()=>{
  it('never turns model text into live HTML',()=>{
    const c = md('Hello <img src=x onerror="alert(1)"> <script>alert(2)</script> <iframe src="https://e.com"></iframe>');
    expect(c.querySelector('img,script,iframe')).toBeNull();
  });
  it('keeps web, mail and app links and empties script links',()=>{
    const c = md('[a](https://example.com) [b](mailto:x@example.com) [c](offlinegpt://chat/1?message=2) [d](javascript:alert(1)) [e](data:text/html,hi) [f](file:///C:/x)');
    const hrefs = [...c.querySelectorAll('a')].map(a => a.getAttribute('href') || '');
    expect(hrefs.slice(0, 3)).toEqual(['https://example.com', 'mailto:x@example.com', 'offlinegpt://chat/1?message=2']);
    expect(hrefs.slice(3).every(h => h === '')).toBe(true);
  });
  it('still renders tables, task lists, strikethrough and code fences',()=>{
    const c = md('| A | B |\n|---|---|\n| 1 | 2 |\n\n- [x] done\n\n~~old~~\n\n```py\nx = 1\n```');
    expect(c.querySelectorAll('table td')).toHaveLength(2);
    expect(c.querySelector('input[type=checkbox]')).toBeTruthy();
    expect(c.querySelector('del').textContent).toBe('old');
    expect(c.querySelector('pre code').className).toContain('language-py');
  });
});
