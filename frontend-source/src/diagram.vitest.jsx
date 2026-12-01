// Owner 2026-12-02: answers draw diagram boxes like online assistants, offline (```mermaid → diagram.js).
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {buildDiagram,parseFlowchart,parseSequence,parseMindmap,diagramKind,cleanLabel,wrapText,edgePath,approxMeasure} from './diagram.js';
import {DiagramBlock} from './diagramView.jsx';
import {RICH_ANSWER,DIAGRAM_GALLERY} from './fixtures/richAnswer.js';
afterEach(cleanup);

const blocks = (md) => [...md.matchAll(/```mermaid\n([\s\S]*?)```/g)].map(m => m[1]);
const overlaps = (a, b) => Math.abs(a.x - b.x) * 2 < a.w + b.w && Math.abs(a.y - b.y) * 2 < a.h + b.h;

describe('flowchart parsing',()=>{
  it('reads node shapes, chained and fanned links, link labels and styles',()=>{
    const g = parseFlowchart('flowchart LR\n A([Start]) --> B{OK?} & C[(Store)]\n B -- yes --> D\n B -->|no| A\n C -.-> D ==> E[["Sub [1]"]]\n D --- F((Done)):::hot');
    expect(g.dir).toBe('LR');
    expect(Object.fromEntries(g.nodes.map(n => [n.id, n.shape]))).toEqual({A:'stadium',B:'diamond',C:'database',D:'rect',E:'subroutine',F:'circle'});
    expect(g.nodes.find(n => n.id === 'E').label).toBe('Sub [1]');
    expect(g.edges.map(e => `${e.from}${e.to}:${e.style}:${e.label}:${e.arrow}`)).toEqual(
      ['AB:solid::true','AC:solid::true','BD:solid:yes:true','BA:solid:no:true','CD:dotted::true','DE:thick::true','DF:solid::false']);
  });
  it('accepts links without spaces, one-line graphs and ignores styling statements',()=>{
    expect(parseFlowchart('graph TD;A-->B;B-->C').edges).toHaveLength(2);
    const g = parseFlowchart('flowchart TD\n %% note\n classDef hot fill:#f00\n subgraph S [Group]\n a-->b\n end\n style a fill:#fff\n click a href "https://x"');
    expect(g.nodes.map(n => n.id)).toEqual(['a','b']);
    expect(g.groups[0].label).toBe('Group');
  });
  it('rejects broken syntax instead of drawing something wrong',()=>{
    expect(() => parseFlowchart('flowchart TD\n A-->')).toThrow();
    expect(() => parseFlowchart('flowchart TD\n A -> B')).toThrow();
  });
  it('cleans labels: quotes, entities, line breaks and markdown emphasis',()=>{
    expect(cleanLabel('"**Big** step<br/>two #quot;x#quot;"')).toBe('Big step\ntwo "x"');
    expect(wrapText('one two three four five six seven', 60, approxMeasure).length).toBeGreaterThan(1);
  });
});

describe('flowchart layout',()=>{
  it('stacks a top-down chain in order with no overlapping boxes',()=>{
    const d = buildDiagram(blocks(RICH_ANSWER)[0]);
    const ys = d.nodes.map(n => n.y);
    expect([...ys].sort((a, b) => a - b)).toEqual(ys);
    for (const [i, a] of d.nodes.entries()) for (const b of d.nodes.slice(i + 1)) expect(overlaps(a, b)).toBe(false);
    for (const n of d.nodes) { expect(n.x - n.w / 2).toBeGreaterThanOrEqual(0); expect(n.x + n.w / 2).toBeLessThanOrEqual(d.width); }
  });
  it('places branches side by side and routes a loop-back edge outside the boxes',()=>{
    const d = buildDiagram(blocks(DIAGRAM_GALLERY)[0]);
    for (const [i, a] of d.nodes.entries()) for (const b of d.nodes.slice(i + 1)) expect(overlaps(a, b)).toBe(false);
    const byId = Object.fromEntries(d.nodes.map(n => [n.id, n]));
    expect(byId.S.y).toBe(byId.L.y);
    const loop = d.edges.find(e => e.from === 'V' && e.to === 'S');
    expect(loop.orthogonal).toBe(true);
    const lane = Math.max(...loop.points.map(p => p.x));
    expect(lane).toBeGreaterThan(Math.max(...d.nodes.map(n => n.x + n.w / 2)));
    expect(lane).toBeLessThanOrEqual(d.width);
    expect(loop.labelBox.lines).toEqual(['no']);
  });
  it('lays out every direction and a mind map left to right',()=>{
    const src = blocks(DIAGRAM_GALLERY)[0];
    for (const dir of ['TD','LR','BT','RL']) {
      const d = buildDiagram(src.replace('flowchart TD', 'flowchart ' + dir));
      for (const n of d.nodes) { expect(n.x).toBeGreaterThan(0); expect(n.y).toBeGreaterThan(0); expect(n.x).toBeLessThan(d.width); expect(n.y).toBeLessThan(d.height); }
      for (const e of d.edges) expect(edgePath(e)).not.toMatch(/NaN|Infinity/);
    }
    const m = buildDiagram(blocks(DIAGRAM_GALLERY)[2]);
    expect(m.mindmap).toBe(true);
    const root = m.nodes[0];
    expect(m.nodes.slice(1).every(n => n.x > root.x)).toBe(true);
    expect(m.edges.every(e => !e.arrow)).toBe(true);
  });
  it('survives cycles, self-links and a large graph quickly',()=>{
    const self = buildDiagram('flowchart TD\n A-->A\n A-->B-->C-->A');
    expect(self.edges.find(e => e.self)).toBeTruthy();
    const lines = ['flowchart TD']; for (let i = 0; i < 120; i++) lines.push(`N${i}-->N${(i * 7 + 3) % 120}`);
    const t = performance.now(); const big = buildDiagram(lines.join('\n'));
    expect(big.nodes).toHaveLength(120); expect(performance.now() - t).toBeLessThan(1500);
  });
});

describe('sequence and mind map parsing',()=>{
  it('reads participants, aliases, arrows, notes, blocks and autonumber',()=>{
    const s = parseSequence(blocks(DIAGRAM_GALLERY)[3]);
    expect(s.actors.map(a => `${a.id}=${a.label}`)).toEqual(['U=You','S=Offline Studio','W=Web']);
    const msgs = s.events.filter(e => e.type === 'message');
    expect(msgs.map(m => m.text)).toEqual(['1. Ask a question','2. Search','3. Results','4. Answer locally','5. Answer with sources']);
    expect(msgs[2].dashed).toBe(true); expect(msgs[0].head).toBe('filled');
    expect(s.events.map(e => e.type)).toEqual(['message','block','message','message','divider','message','end','note','message']);
    const arrows = parseSequence('sequenceDiagram\n A-xB: lost\n A--)B: async\n A->B: plain\n A->>+B: on\n B-->>-A: off');
    expect(arrows.events.map(e => e.head)).toEqual(['cross','open','none','filled','filled']);
  });
  it('closes open blocks and lays rows top to bottom with room for every label',()=>{
    const d = buildDiagram('sequenceDiagram\n A->>B: a fairly long message label that needs width\n loop every second\n B->>A: tick');
    const rows = d.rows.filter(r => r.type === 'message');
    expect(rows[1].y).toBeGreaterThan(rows[0].y);
    expect(Math.abs(d.actors[1].x - d.actors[0].x)).toBeGreaterThan(approxMeasure('a fairly long message label that needs width') * 0.6);
    expect(d.rows.find(r => r.type === 'block').y2).toBeGreaterThan(rows[1].y);
  });
  it('parses an indented mind map into one tree',()=>{
    const g = parseMindmap('mindmap\n  root((Topic))\n    A\n      A1\n    B');
    expect(g.edges.map(e => `${e.from}>${e.to}`)).toEqual(['m0>m1','m1>m2','m0>m3']);
    expect(() => parseMindmap('mindmap\n  one\ntwo')).toThrow();
  });
  it('names diagram kinds and refuses the ones it cannot draw',()=>{
    expect(diagramKind('%% c\ngraph LR\nA-->B')).toBe('flowchart');
    expect(diagramKind('sequenceDiagram')).toBe('sequence');
    try { buildDiagram('pie\n "a": 1'); throw new Error('drew a pie'); } catch (e) { expect(e.unsupported).toBe(true); }
  });
});

describe('DiagramBlock',()=>{
  it('draws a finished diagram as SVG with every label as text, never markup',()=>{
    const {container} = render(<DiagramBlock source={'flowchart TD\n A["<img src=x onerror=alert(1)>"] --> B[Done]'} />);
    const svg = container.querySelector('svg.diagram-svg');
    expect(svg).toBeTruthy();
    expect(container.querySelector('img')).toBeNull();
    expect(svg.textContent.replace(/\s/g, '')).toContain('<imgsrc=xonerror=alert(1)>');
    expect(screen.getByRole('img', {name: 'Flowchart diagram'})).toBeTruthy();
  });
  it('shows a placeholder while the diagram is still streaming',()=>{
    const {container} = render(<DiagramBlock source={'flowchart TD\n A-->'} streaming />);
    expect(screen.getByRole('status').textContent).toContain('Drawing diagram');
    expect(container.querySelector('svg.diagram-svg')).toBeNull();
  });
  it('falls back to the source with a plain note when it cannot draw',()=>{
    render(<DiagramBlock source={'gantt\n title Plan'} />);
    expect(screen.getByRole('note').textContent).toMatch(/not drawn offline yet; showing its source/);
    expect(screen.getByLabelText('Diagram source').textContent).toContain('gantt');
    cleanup();
    render(<DiagramBlock source={'flowchart TD\n A -> B'} />);
    expect(screen.getByRole('note').textContent).toBe('This diagram could not be drawn; showing its source.');
  });
  it('toggles to the source and copies it',async()=>{
    const onCopy = vi.fn(async () => true);
    render(<DiagramBlock source={'flowchart TD\n A-->B'} onCopy={onCopy} />);
    fireEvent.click(screen.getByLabelText('Show diagram source'));
    expect(screen.getByLabelText('Diagram source').textContent).toContain('A-->B');
    fireEvent.click(screen.getByLabelText('Copy diagram source'));
    expect(onCopy).toHaveBeenCalledWith('flowchart TD\n A-->B');
  });
});
