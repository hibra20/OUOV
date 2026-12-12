import { act, useState } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GraphCanvas } from '../components/GraphCanvas';
import type { GraphNode } from '../types';
import type { View } from './model';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let host: HTMLDivElement, root: Root;
let strokes = 0;
let dots: { x: number; y: number; r: number }[] = [];
let words: string[] = [];

beforeEach(() => {
  const context = {
    setTransform() {}, setLineDash() {}, beginPath() {}, moveTo() {}, lineTo() {}, fill() {},
    clearRect() { strokes = 0; dots = []; words = []; }, // every picture starts empty
    stroke() { strokes++; },
    arc(x: number, y: number, r: number) { dots.push({ x, y, r }); },
    fillText(text: string) { words.push(text); },
  };
  vi.stubGlobal('ResizeObserver', undefined);
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(context as unknown as CanvasRenderingContext2D);
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const station = (n: number, x: number, y: number): GraphNode => ({
  key: `v${n}`, id: `v${n}`, type: 'UA', code: `UA-${n}`, name: `Station ${n}`, voltage: 380, line: 1, x, y,
  state: 'ok', attributes: {}, problems: [],
});
/** 30 × 20 stations, each joined to the next one. */
const large: View = {
  vertices: Array.from({ length: 600 }, (_, n) => ({ key: `v${n}`, node: station(n, (n % 30) * 400, Math.floor(n / 30) * 400) })),
  links: Array.from({ length: 599 }, (_, n) => ({ a: `v${n}`, b: `v${n + 1}`, kind: 'leitung' as const, via: null, circuit: null, voltage: 380 })),
};

let choose: (key: string | null) => void;
function Chooser({ view, seen }: { view: View; seen?: (key: string | null) => void }) {
  const [selected, setSelected] = useState<string | null>(null);
  choose = setSelected;
  return <GraphCanvas view={view} free={false} selected={selected} onSelect={(key) => { seen?.(key); setSelected(key); }} />;
}
const render = (node: React.ReactNode) => act(async () => root.render(node));
const centre = { x: 400, y: 250 }; // without a layout the canvas counts as 800 × 500

describe('names in the graph', () => {
  const close: View = { vertices: [[0, 0, 0], [1, 1, 0], [2, 4000, 3000]].map(([n, x, y]) => ({ key: `v${n}`, node: station(n, x, y) })), links: [] };

  it('does not write names over each other, and always writes the chosen one', async () => {
    await render(<Chooser view={close} />);
    expect(words.filter((w) => w === 'Station 0' || w === 'Station 1')).toHaveLength(1);
    expect(words).toContain('Station 2');
    await act(async () => choose('v1'));
    expect(words).toContain('Station 1');
    expect(words).not.toContain('Station 0');
  });
});

describe('drawing large graphs', () => {
  it('strokes links of one look together instead of one by one', async () => {
    await render(<Chooser view={large} />);
    expect(dots.length).toBeGreaterThanOrEqual(600);
    expect(strokes).toBeGreaterThan(0);
    expect(strokes).toBeLessThan(20);
  });

  it('draws the chosen vertex on top and brings it close when chosen outside the picture', async () => {
    await render(<Chooser view={large} />);
    await act(async () => choose('v31'));
    const last = dots.at(-1)!;
    expect(last.x).toBeCloseTo(centre.x, -2);
    expect(last.y).toBeCloseTo(centre.y, -2);
    expect(words).toContain('Station 31');
    expect(words).toContain('Station 30'); // what it is joined to is named too
    expect(words.length).toBeLessThan(250);
  });

  it('draws a crowd of vertices as small dots, the choice and its neighbours in full', async () => {
    const crowd: View = { links: large.links, vertices: Array.from({ length: 6000 }, (_, n) => ({ key: `v${n}`, node: station(n, (n % 100) * 50, Math.floor(n / 100) * 50) })) };
    await render(<Chooser view={crowd} />);
    expect(Math.max(...dots.map((d) => d.r))).toBeLessThan(4);
    await render(<Chooser view={large} />);
    expect(Math.max(...dots.map((d) => d.r))).toBe(7); // stations of a graph that fits keep their size
  });

  it('does not move the picture when a vertex is clicked in it', async () => {
    const seen = vi.fn();
    await render(<Chooser view={large} seen={seen} />);
    const target = { ...dots[0] };
    const canvas = host.querySelector('canvas')!;
    for (const type of ['pointerdown', 'pointerup']) {
      await act(async () => { canvas.dispatchEvent(new MouseEvent(type, { clientX: target.x, clientY: target.y, bubbles: true })); });
    }
    expect(seen).toHaveBeenCalledWith('v0');
    expect(dots.at(-1)!.x).toBeCloseTo(target.x, 5);
    expect(dots.at(-1)!.y).toBeCloseTo(target.y, 5);
  });
});
