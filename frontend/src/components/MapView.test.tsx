import { act, createRef } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MapView } from './MapView';
import type { Equipment, MapData } from '../types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const item = (id: string, type: string, name: string, parent: string | null = null): Equipment => ({
  id, type, code: id, name, parent, circuit: 'line', voltage: 380, operator: null, conductor: null,
  stations: [], uuid: null, drawn: true,
});
const elements = new Map([item('line', 'SK', 'Nordhafen – Weidenfeld'), item('part', 'SKZ', 'Abschnitt', 'line')].map((e) => [e.id, e]));
const map: MapData = { title: 'Testkarte', schema_id: 'gridplanner-svg/1', revision: null, line_width: 3,
  elements: [...elements.values()], svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200"><g id="line" data-type="SK" data-code="line"><g id="part" data-type="SKZ" data-code="part"><path d="M10 50 L300 50" stroke="#D62027" stroke-width="3"/></g></g><g class="crossing" data-over="part" data-under="other"><path d="M0 0 L10 0"/></g></svg>' };
const drawing = { ghost: false, manuallyHidden: [], filtered: [], stationNames: true, lineNames: true };
let root: Root, host: HTMLDivElement;
beforeEach(() => {
  host = document.body.appendChild(document.createElement('div')); root = createRoot(host);
  vi.stubGlobal('ResizeObserver', undefined);
  Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => null) });
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const move = (node: Element, x = 70, y = 50) => act(() => node.dispatchEvent(new MouseEvent('pointermove', { bubbles: true, clientX: x, clientY: y })));
function render() {
  act(() => root.render(<MapView map={map} caption="Plan" elements={elements} scene={null} drawing={drawing}
    selected={null} focus={null} onSelect={vi.fn()} svgRef={createRef<SVGSVGElement>()} />));
  vi.spyOn(host.querySelector('.map-canvas')!, 'getBoundingClientRect').mockReturnValue({ x: 0, y: 0, left: 0, top: 0, width: 400, height: 200 } as DOMRect);
}

describe('map hover', () => {
  it('shows a floating human-readable line name on its section and clears it on leave', () => {
    render(); move(host.querySelector('#part path')!);
    expect(host.querySelector('[role=tooltip]')!.textContent).toContain('Nordhafen – Weidenfeld');
    expect(host.querySelector('[role=tooltip]')!.textContent).toContain('380 kV');
    act(() => host.querySelector('svg')!.dispatchEvent(new MouseEvent('pointerleave')));
    expect(host.querySelector('[role=tooltip]')).toBeNull();
  });
  it('resolves hover on the crossing arc to its upper line', () => {
    render(); move(host.querySelector('g.crossing path')!);
    expect(host.querySelector('[role=tooltip] b')!.textContent).toBe('Nordhafen – Weidenfeld');
  });
});
