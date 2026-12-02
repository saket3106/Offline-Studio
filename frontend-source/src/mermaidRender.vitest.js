// State diagrams written with flowchart edge labels are repaired before Mermaid draws them.
import {describe, it, expect} from 'vitest';
import {normalizeMermaid} from './mermaidRender.js';

describe('normalizeMermaid', () => {
  it('moves |label| on a state transition after a colon', () => {
    const src = 'stateDiagram-v2\n    [*] --> Start\n    Validate --> |Error| Fix\n    Validate-->|OK|Encrypt\n    Start --> Validate: Check?\n';
    expect(normalizeMermaid(src)).toBe('stateDiagram-v2\n    [*] --> Start\n    Validate --> Fix : Error\n    Validate --> Encrypt : OK\n    Start --> Validate: Check?\n');
  });
  it('leaves flowcharts and other kinds alone', () => {
    const flow = 'flowchart TD\n  A --> |yes| B\n';
    expect(normalizeMermaid(flow)).toBe(flow);
  });
});
