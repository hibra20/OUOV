import { act, createRef, Profiler } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MapView } from './MapView';
import type { Equipment, MapData } from '../types';
import { viewBoxOf, exportSvg } from '../map/mapScene';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const item = (id: string, type: string, name: string, parent: string | null = null): Equipment => ({
  id, type, code: id, name, parent, circuit: 'line', voltage: 380, operator: null, conductor: null,
  stations: [], uuid: null, drawn: true,
});
const elements = new Map([item('line', 'SK', 'Nordhafen – Weidenfeld'), item('part', 'SKZ', "Section", 'line')].map((e) => [e.id, e]));
const map: MapData = { title: 'Testkarte', schema_id: 'gridplanner-svg/1', revision: null, line_width: 3,
  elements: [...elements.values()], svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200"><g id="line" data-type="SK" data-code="line"><g id="part" data-type="SKZ" data-code="part"><path d="M10 50 L300 50" stroke="#D62027" stroke-width="3"/></g></g></svg>' };
const drawing = { ghost: false, manuallyHidden: [], filtered: [] };
let root: Root, host: HTMLDivElement;
beforeEach(() => {
  vi.useFakeTimers();
  host = document.body.appendChild(document.createElement('div')); root = createRoot(host);
  vi.stubGlobal('ResizeObserver', undefined);
  Object.defineProperty(document, 'elementFromPoint', { configurable: true, value: vi.fn(() => null) });
  Object.defineProperty(document, 'elementsFromPoint', { configurable: true, value: vi.fn(() => []) });
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const move = (node: Element, x = 70, y = 50) => act(() => node.dispatchEvent(new MouseEvent('pointermove', { bubbles: true, clientX: x, clientY: y })));
const advance = (ms = 170) => act(() => vi.advanceTimersByTime(ms));
const tooltip = () => host.querySelector<HTMLElement>('[role=tooltip]')!;
const outline = () => host.querySelector('#outage-visualisation-hover')!;
const select = vi.fn(), commit = vi.fn();
const other = { ...item('other', 'SK', 'Parallel circuit'), circuit: 'other' };
const denseElements = new Map([...elements, [other.id, other]]);
const denseMap = { ...map, svg: map.svg.replace('</svg>', '<g id="other" data-code="other" data-type="SK"><path d="M10 52 L300 52" stroke="red"/></g></svg>') };
const svgRef = createRef<SVGSVGElement>();
function render(data = map, items = elements, onSelect = select) {
  act(() => root.render(<Profiler id="map" onRender={commit}><MapView stationNames lineNames onToggleNames={vi.fn()} map={data} caption="Plan" elements={items} scene={null} drawing={drawing}
    selected={null} focus={null} onSelect={onSelect} svgRef={svgRef} /></Profiler>));
  vi.spyOn(host.querySelector('.map-canvas')!, 'getBoundingClientRect').mockReturnValue({ x: 0, y: 0, left: 0, top: 0, width: 400, height: 200 } as DOMRect);
}
function clickMap(x = 70, y = 50) {
  const svg = svgRef.current!;
  act(() => {
    svg.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true, clientX: x, clientY: y }));
    svg.dispatchEvent(new MouseEvent('pointerup', { bubbles: true, clientX: x, clientY: y }));
  });
}

describe('map hover', () => {
  it('shows a floating human-readable line name on its section and clears it on leave', () => {
    render(); move(host.querySelector('#part path')!);
    expect(tooltip().hidden).toBe(true);
    advance(140); expect(tooltip().hidden).toBe(true);
    advance(30);
    expect(tooltip().hidden).toBe(false);
    expect(tooltip().textContent).toContain('Nordhafen – Weidenfeld');
    expect(tooltip().textContent).toContain('380 kV');
    expect(outline().querySelector('path')).not.toBeNull();
    act(() => host.querySelector('svg')!.dispatchEvent(new MouseEvent('pointerleave')));
    expect(tooltip().hidden).toBe(true);
    expect(outline().children).toHaveLength(0);
  });

  it('coalesces event bursts, avoids React commits and reuses the settled outline', () => {
    render();
    const svg = svgRef.current!, path = host.querySelector('#part path')!;
    vi.mocked(document.elementFromPoint).mockReturnValue(path);
    commit.mockClear();
    for (let i = 0; i < 100; i++) move(svg, 70 + i, 50);
    expect(document.elementFromPoint).not.toHaveBeenCalled();
    advance(16);
    expect(document.elementFromPoint).not.toHaveBeenCalled();
    expect(document.elementsFromPoint).not.toHaveBeenCalled();
    advance(150);
    expect(document.elementFromPoint).toHaveBeenCalledTimes(1);
    const geometry = outline().firstChild;
    const previousPosition = tooltip().style.transform;
    for (let i = 0; i < 100; i++) move(path, 80 + i, 55);
    advance(16);
    expect(outline().firstChild).toBe(geometry);
    expect(tooltip().style.transform).not.toBe(previousPosition);
    expect(commit).not.toHaveBeenCalled();
  });

  it('does not probe empty space during a sweep and caches a stationary miss', () => {
    render();
    const svg = svgRef.current!;
    for (let i = 0; i < 60; i++) { move(svg, i * 10, 50); advance(16); }
    expect(document.elementFromPoint).not.toHaveBeenCalled();
    advance(150);
    advance(10); // the points are probed in several short tasks
    expect(document.elementFromPoint).toHaveBeenCalledTimes(25);
    for (let i = 0; i < 20; i++) { move(svg, 590 + i % 3, 50); advance(16); }
    advance(150);
    expect(document.elementFromPoint).toHaveBeenCalledTimes(25);
    expect(tooltip().hidden).toBe(true);
  });

  it('keeps the settled line through small movements and waits before switching', () => {
    render(denseMap, denseElements);
    move(host.querySelector('#part path')!); advance();
    move(host.querySelector('#other path')!, 72, 50); advance();
    expect(tooltip().textContent).toContain('Nordhafen');
    move(host.querySelector('#other path')!, 85, 50); advance(140);
    expect(tooltip().textContent).toContain('Nordhafen');
    advance(30);
    expect(tooltip().textContent).toContain('Parallel circuit');
  });

  it('cancels pending work on leave, zoom, drag, filtering and unmount', () => {
    render();
    const svg = svgRef.current!, path = host.querySelector('#part path')!;
    move(path); advance(20);
    act(() => svg.dispatchEvent(new MouseEvent('pointerleave'))); advance();
    expect(tooltip().hidden).toBe(true);
    move(path); advance(20);
    act(() => svg.dispatchEvent(new WheelEvent('wheel', { deltaY: 1 }))); advance();
    expect(tooltip().hidden).toBe(true);
    move(path); advance();
    expect(tooltip().hidden).toBe(true);
    advance(700); move(path); advance();
    expect(tooltip().hidden).toBe(false);
    act(() => svg.dispatchEvent(new MouseEvent('pointerdown'))); advance();
    expect(tooltip().hidden).toBe(true);
    act(() => svg.dispatchEvent(new MouseEvent('pointercancel')));
    move(path); advance();
    act(() => root.render(<MapView stationNames lineNames onToggleNames={vi.fn()} map={map} caption="Plan" elements={elements} scene={null}
      drawing={{ ...drawing, filtered: ['line'] }} selected={null} focus={null} onSelect={select} svgRef={svgRef} />));
    expect(tooltip().hidden).toBe(true);
    move(host.querySelector('#part path')!); advance(16);
    act(() => root.render(null)); advance();
    expect(vi.getTimerCount()).toBe(0);
  });

  it('offers overlapping circuits once each and previews and selects them', () => {
    render(denseMap, denseElements);
    const first = host.querySelector('#part path')!, second = host.querySelector('#other path')!;
    vi.mocked(document.elementsFromPoint).mockReturnValue([first, second, first.parentElement!]);
    select.mockClear(); clickMap();
    const picker = host.querySelector('[role=dialog]')!;
    const buttons = [...picker.querySelectorAll<HTMLButtonElement>('[data-choice]')];
    expect(buttons).toHaveLength(2);
    expect(select).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(buttons[0]);
    act(() => buttons[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true })));
    expect(document.activeElement).toBe(buttons[1]);
    expect(outline().querySelector('path')!.getAttribute('d')).toBe('M10 52 L300 52');
    act(() => picker.querySelector('.map-picker-list')!.dispatchEvent(new Event('scroll')));
    expect(host.querySelector('[role=dialog]')).not.toBeNull();
    act(() => buttons[1].click());
    expect(select).toHaveBeenCalledWith('other');
    expect(host.querySelector('[role=dialog]')).toBeNull();
    expect(outline().children).toHaveLength(0);
  });

  it('dismisses the chooser with Escape, an outside click or zoom', () => {
    render(denseMap, denseElements);
    vi.mocked(document.elementsFromPoint).mockReturnValue([host.querySelector('#part path')!, host.querySelector('#other path')!]);
    clickMap();
    act(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })));
    expect(host.querySelector('[role=dialog]')).toBeNull();
    expect(document.activeElement).toBe(svgRef.current);
    clickMap();
    act(() => document.body.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true })));
    expect(host.querySelector('[role=dialog]')).toBeNull();
    clickMap();
    act(() => host.querySelector<HTMLButtonElement>('[aria-label="Zoom in"]')!.click());
    expect(host.querySelector('[role=dialog]')).toBeNull();
  });

  it('selects unambiguous equipment directly and uses the latest callback without rebuilding the SVG', () => {
    render();
    const svg = svgRef.current!;
    vi.mocked(document.elementsFromPoint).mockReturnValue([host.querySelector('#part path')!]);
    const latest = vi.fn(); render(map, elements, latest);
    expect(svgRef.current).toBe(svg);
    clickMap();
    expect(latest).toHaveBeenCalledWith('line');
    expect(host.querySelector('[role=dialog]')).toBeNull();
  });

  it('coalesces wheel zoom and pan without hit tests or accidental selections', () => {
    render(); select.mockClear();
    const svg = svgRef.current!;
    const initial = svg.getAttribute('viewBox');
    act(() => {
      for (let i = 0; i < 30; i++) svg.dispatchEvent(new WheelEvent('wheel', { deltaY: -1 }));
    });
    expect(svg.getAttribute('viewBox')).toBe(initial);
    advance(16);
    expect(svg.getAttribute('viewBox')).not.toBe(initial);
    const zoomed = svg.getAttribute('viewBox');
    act(() => svg.dispatchEvent(new MouseEvent('pointerdown', { clientX: 10, clientY: 10 })));
    for (let i = 0; i < 30; i++) move(svg, 20 + i, 20);
    expect(svg.getAttribute('viewBox')).toBe(zoomed);
    advance(16);
    expect(svg.getAttribute('viewBox')).not.toBe(zoomed);
    act(() => svg.dispatchEvent(new MouseEvent('pointerup', { clientX: 49, clientY: 20 })));
    expect(select).not.toHaveBeenCalled();
    expect(document.elementFromPoint).not.toHaveBeenCalled();
    expect(document.elementsFromPoint).not.toHaveBeenCalled();
  });

  it('keeps one preview across wheel gaps, mouse moves and toolbar clicks, including on small maps', () => {
    render();
    const svg = svgRef.current!, surface = svg.parentElement!;
    const wheel = () => svg.dispatchEvent(new WheelEvent('wheel', { deltaY: -10, clientX: 45, clientY: 30 }));
    const zoom = host.querySelector<HTMLButtonElement>('[aria-label="Zoom in"]')!;
    const bounds = vi.mocked(host.querySelector('.map-canvas')!.getBoundingClientRect);
    commit.mockClear();
    act(wheel); advance(250); move(svg); advance(200);
    expect(surface.hasAttribute('data-moving')).toBe(true);
    act(wheel); advance(250); act(() => zoom.click()); advance(690);
    expect(surface.hasAttribute('data-moving')).toBe(true);
    expect(tooltip().hidden).toBe(true);
    expect(bounds).toHaveBeenCalledTimes(1);
    expect(commit).not.toHaveBeenCalled();
    advance(20);
    expect(surface.hasAttribute('data-moving')).toBe(false);
  });

  it('names the element under a mouse that stays still after zooming', () => {
    render();
    const svg = svgRef.current!;
    vi.mocked(document.elementsFromPoint).mockReturnValue([host.querySelector('#part path')!]);
    vi.mocked(document.elementFromPoint).mockReturnValue(host.querySelector('#part path')!);
    act(() => svg.dispatchEvent(new WheelEvent('wheel', { deltaY: -10, clientX: 45, clientY: 30 })));
    advance(100);
    act(() => svg.dispatchEvent(new MouseEvent('pointerleave'))); // the cover comes between mouse and SVG
    advance(500);
    expect(tooltip().hidden).toBe(true);
    advance(300);
    expect(tooltip().hidden).toBe(false);
    expect(tooltip().querySelector('b')!.textContent).not.toBe('');
  });

  it('commits large-map gestures before selecting and keeps exports free of preview state', () => {
    const many = new Map([...elements, ...Array.from({ length: 2000 }, (_, i) => {
      const e = item(`extra-${i}`, 'SK', `Circuit ${i}`); return [e.id, e] as const;
    })]);
    render(map, many); select.mockClear();
    const svg = svgRef.current!, surface = host.querySelector<HTMLElement>('.map-surface')!;
    act(() => svg.dispatchEvent(new MouseEvent('pointerdown', { clientX: 70, clientY: 50 })));
    move(svg, 130, 70); advance(16);
    expect(surface.hasAttribute('data-moving')).toBe(true);
    expect(viewBoxOf(svg)).toEqual({ x: -60, y: -20, w: 400, h: 200 });
    const exported = exportSvg(svg).text;
    expect(exported).toContain('viewBox="0 0 400 200"');
    expect(exported).not.toContain('data-moving');
    act(() => svg.dispatchEvent(new MouseEvent('pointerup', { clientX: 130, clientY: 70 })));
    expect(surface.hasAttribute('data-moving')).toBe(true);
    advance(700);
    expect(viewBoxOf(svg)).toEqual({ x: -60, y: -20, w: 400, h: 200 });
    expect(surface.hasAttribute('data-moving')).toBe(false);
    expect(select).not.toHaveBeenCalled();
    vi.mocked(document.elementsFromPoint).mockReturnValue([host.querySelector('#part path')!]);
    clickMap(130, 70);
    expect(select).toHaveBeenCalledWith('line');
  });
});
