// What a map or plan can contain must not break the interface (security audit 2026-12-04).
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, takeSession } from './api';
import { Recovery } from './components/Recovery';
import { Timeline } from './components/Timeline';
import { dayNumber, isoDay, typeName } from './format';
import { applyScene, boundsOf, createMap, exportSvg } from './map/mapScene';
import { axisRange, defaultWindow, extent, ticks, weekends } from './timescale';
import type { Meta, Plan, ViewFilter } from './types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const options = { ghost: false, manuallyHidden: [] as string[], filtered: [], stationNames: true, lineNames: true };
const svgText = (inner: string, root = '') =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" ${root}>${inner}</svg>`;
const line = '<g id="L" data-code="L" data-type="SK"><path d="M0 0 L10 10" stroke="#D62027"/></g>';

let host: HTMLDivElement, root: Root;
beforeEach(() => {
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
  localStorage.clear();
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, '', '/');
});

describe('entry', () => {
  const sent = async () => {
    const fetch = vi.fn().mockResolvedValue(new Response('{}', { headers: { 'Content-Type': 'application/json' } }));
    vi.stubGlobal('fetch', fetch);
    await api.meta();
    return fetch.mock.calls[0][1].headers.get('X-Outage-Visualisation-Session');
  };

  it('takes the session token out of the entry address and keeps sending it', async () => {
    window.history.replaceState(null, '', '/#sitzung=abc_123-x');
    takeSession();
    expect(window.location.hash).toBe('');
    expect(await sent()).toBe('abc_123-x');
    takeSession(); // a reload, without anything after "#"
    expect(await sent()).toBe('abc_123-x');
  });

  it('sends none when none was handed over', async () => {
    window.history.replaceState(null, '', '/#anderes');
    takeSession();
    expect(window.location.hash).toBe('#anderes');
    expect(await sent()).toBeNull();
  });
});

describe('maps', () => {
  it('does not take over classes of the application from the root of a map', () => {
    expect(createMap(svgText(line, 'class="app welcome"')).hasAttribute('class')).toBe(false);
  });

  it('copes with a name that refers to something with a line break', () => {
    const svg = createMap(svgText(`${line}<text data-for="a&#10;b">Name</text>`));
    expect(() => applyScene(svg, null, { ...options, lineNames: false })).not.toThrow();
  });

  it('copes with a background that is not a direct child', () => {
    expect(() => createMap(svgText(`<g><rect id="background" width="1" height="1"/></g>${line}`))).not.toThrow();
  });

  it('measures an outline with very many points', () => {
    const points = Array.from({ length: 200_000 }, (_, i) => `L${i} ${i % 7}`).join(' ');
    const svg = createMap(svgText(`<g id="L" data-code="L" data-type="SK"><path d="M0 0 ${points}"/></g>`));
    expect(boundsOf(svg, ['L'])).toEqual({ x: 0, y: 0, w: 199_999, h: 6 });
  });

  it('finds the drawing of very many logical parts quickly', () => {
    const parts = Array.from({ length: 4000 }, (_, i) =>
      `<g id="p${i}" data-code="p${i}" data-parent="L"><line x1="${i}" y1="0" x2="${i}" y2="1"/></g>`).join('');
    const svg = createMap(svgText(`${line}${parts}`));
    const before = performance.now();
    expect(boundsOf(svg, ['L'])!.w).toBe(3999);
    expect(performance.now() - before).toBeLessThan(1500);
  });

  it('exports neither what is not shown nor which measures lie behind a shadow', () => {
    const svg = createMap(svgText(`${line}<g id="G" data-code="G" data-type="SK" data-operator="Geheim"><path d="M5 5 L6 6"/></g>`));
    applyScene(svg, { highlights: [{ element_id: 'L', rings: [{ kind: 'FS', color: '#F59E0B', sources: ['FS-9'] }] }],
      hidden: [], absent: [], active: [], active_projects: [], hints: [] }, { ...options, manuallyHidden: ['G'] });
    const { text } = exportSvg(svg);
    expect(text).toContain('data-kind="FS"');
    expect(text).not.toContain('Geheim');
    expect(text).not.toContain('data-sources');
    expect(svg.querySelector('#G')).not.toBeNull(); // only the copy
    applyScene(svg, null, { ...options, ghost: true, manuallyHidden: ['G'] });
    expect(exportSvg(svg).text).toContain('Geheim'); // faded is still shown
  });

  it('names every kind of equipment as text', () => {
    expect(typeName('UA')).toBe('Umspannanlage');
    for (const odd of ['__proto__', 'constructor', 'toString', 'XY']) expect(typeName(odd)).toBe(odd);
  });
});

describe('plans', () => {
  const far = { filename: 'p.xlsx', projects: [], issues: [], measures: [
    { id: 'X', type: 'FS', status: 'Confirmed', start: '9999-12-30T07:00:00+01:00', end: '9999-12-31T23:59:59+01:00', targets: [] },
  ] } as unknown as Plan;

  it('shows a plan that uses the last day of the calendar', () => {
    const window = defaultWindow(far, '2027-01-01')!;
    expect(window).toEqual({ start: '9999-12-30', end: '9999-12-31' });
    const range = axisRange(window.start, window.end, extent(far)!);
    expect(() => [ticks(range, 800), weekends(range, 800), ticks(extent(far)!, 800)]).not.toThrow();
    expect(isoDay(dayNumber('9999-12-31') + 40)).toBe('9999-12-31');
  });

  it('copes with very many measures and highlighted outlines', () => {
    const many = { ...far, measures: Array.from({ length: 200_000 }, (_, i) => ({ ...far.measures[0], id: `M${i}`,
      start: '2027-03-01T07:00:00+01:00', end: '2027-03-02T07:00:00+01:00' })) } as Plan;
    expect(extent(many)).not.toBeNull();
    expect(defaultWindow(many, '2027-01-01')!.start).toBe('2027-03-01');
    const lines = '<line x1="0" y1="0" x2="1" y2="1"/>'.repeat(40_000);
    const svg = createMap(svgText(`<g id="L" data-code="L" data-type="SK">${lines}</g>`));
    const appended = vi.spyOn(Element.prototype, 'append');
    applyScene(svg, { highlights: [{ element_id: 'L', rings: [{ kind: 'FS', color: '#F59E0B', sources: ['x'] }] }],
      hidden: [], absent: [], active: [], active_projects: [], hints: [] }, options);
    // one call with every shape as an argument overflows the stack in a browser
    expect(Math.max(0, ...appended.mock.calls.map((call) => call.length))).toBeLessThan(1000);
    expect(svg.querySelectorAll('#highlights line')).toHaveLength(40_000);
  }, 30_000);

  it('draws the schedule although a decommissioning without an end carries MYOP dates', () => {
    vi.stubGlobal('ResizeObserver', undefined);
    const measure = { id: 'ABN-1', fs_id: 'a', type: 'ABN', status: 'Confirmed', start: '2027-03-01T00:00:00+01:00', end: null,
      myop_start: '2027-03-02T00:00:00+01:00', myop_end: '2027-03-02T00:00:00+01:00', project_id: null, targets: [], revision: 1 };
    const plan = { filename: 'p.xlsx', imported_at: '2027-01-01', measures: [measure], projects: [], issues: [] } as unknown as Plan;
    const meta = { colours: { FS: '#000000', ABN: '#000000', IBN: '#000000', PROJECT: '#000000' }, statuses: [] } as unknown as Meta;
    const filter = { start: '2027-03-01', end: '2027-03-30', planning_state: 'myop' } as ViewFilter;
    act(() => root.render(<Timeline meta={meta} plan={plan} originalPlan={plan} elements={new Map()} filter={filter} active={new Set([0])}
      selected={null} today="2027-03-01" simulation={null} collapsed={false} names={200} namesMax={400}
      onNames={vi.fn()} onCollapse={vi.fn()} onWindow={vi.fn()} onPick={vi.fn()} />));
    expect(host.textContent).toContain('ABN-1');
  });
});

describe('recovery', () => {
  function Broken(): never {
    throw new Error('Zeichnung kaputt');
  }

  it('keeps a way out when drawing fails', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const close = vi.spyOn(api, 'closePlan').mockResolvedValue(undefined);
    const reload = vi.fn();
    act(() => root.render(<Recovery reload={reload}><Broken /></Recovery>));
    expect(host.querySelector('[role=alert]')!.textContent).toContain('Zeichnung kaputt');
    const labels = [...host.querySelectorAll('button')].map((b) => b.textContent);
    expect(labels).toEqual(['Neu laden', 'Plan schließen', 'Neu beginnen']);
    await act(async () => host.querySelectorAll('button')[1].click());
    expect(close).toHaveBeenCalledOnce();
    expect(reload).toHaveBeenCalledOnce();
  });
});
