import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Equipment } from '../types';
import { createMap } from './mapScene';
import { clickTargets, hoverTarget, selectable } from './picking';

const equipment = (id: string, type = 'SK', parent: string | null = null) =>
  ({ id, type, parent } as Equipment);
afterEach(() => vi.restoreAllMocks());

describe('dense map picking', () => {
  it('keeps a drawn section selectable when its parent is missing', () => {
    expect(selectable(new Map([['part', equipment('part', 'SKZ', 'missing')]]), 'part')).toBe('part');
  });
  it('deduplicates sections, retains independent legs and ignores hidden equipment and containers', () => {
    const svg = createMap(`<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
      <g id="circuit" data-code="C"><g id="leg" data-code="L">
        <g data-code="A" id="a"><path/></g><g data-code="B" id="b"><path/></g>
      </g></g><g id="other" data-code="O"><path/></g>
      <g data-outage-visualisation-hidden="true"><g id="hidden" data-code="H"><path/></g></g>
    </svg>`);
    const elements = new Map([
      equipment('circuit'), equipment('leg', 'BEIN', 'circuit'), equipment('a', 'SKZ', 'leg'),
      equipment('b', 'SKZ', 'leg'), equipment('other'), equipment('hidden'),
    ].map((e) => [e.id, e]));
    const paths = [...svg.querySelectorAll('path')];
    const native = vi.fn(() => [...paths, svg.querySelector('#circuit')!, svg]);
    Object.defineProperty(document, 'elementsFromPoint', { configurable: true, value: native });
    expect(clickTargets(svg, elements, 10, 10)).toEqual(['leg', 'other']);
    expect(native).toHaveBeenCalledTimes(17);
  });

  it('uses the direct painted target without probing, and bounds empty-space probes independently of network size', () => {
    const svg = createMap('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><g id="line" data-code="L"><path/></g></svg>');
    const elements = new Map(Array.from({ length: 50_000 }, (_, i) => [`unused-${i}`, equipment(`unused-${i}`)]));
    elements.set('line', equipment('line'));
    const native = vi.fn(() => null);
    Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: native });
    expect(hoverTarget(svg, elements, svg.querySelector('path'), 10, 10)).toBe('line');
    expect(native).not.toHaveBeenCalled();
    expect(hoverTarget(svg, elements, svg, 10, 10)).toBeNull();
    expect(native).toHaveBeenCalledTimes(25);
  });
});
