import { act, createRef } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, expect, it, vi } from 'vitest';
import { SavedViews } from './SavedViews';
import { EVERYTHING } from '../map/visibility';
import { loadViews } from '../views';
import type { MapData, ViewFilter } from '../types';
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const map = { svg: '<svg/>', schema_id: 'gridplanner-svg/1' } as MapData;
const filter: ViewFilter = { start: '2027-03-01', end: '2027-03-31', mode: 'massnahmen', kinds: ['FS'],
  planning_state: 'myop', statuses: ['Confirmed'], projects: null, operators: null };
const host = document.createElement('div'), root = createRoot(host);
afterEach(() => { act(() => root.render(null)); localStorage.clear(); vi.restoreAllMocks(); });
it('saves and restores an independent snapshot, keeps it after remount and isolates networks', () => {
  const svgRef = createRef<SVGSVGElement>();
  svgRef.current = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svgRef.current.setAttribute('viewBox', '10 20 300 200');
  const restore = vi.fn();
  const render = (data = map) => act(() => root.render(<SavedViews map={data} filter={filter} visibility={EVERYTHING}
    ghost={false} hidden={['hidden']} svgRef={svgRef} onRestore={restore} />));
  render();
  const input = host.querySelector('input')!;
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, 'North · March');
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  act(() => host.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })));
  expect(loadViews()).toHaveLength(1);
  act(() => root.render(null)); render();
  act(() => host.querySelector<HTMLButtonElement>('.saved-view-list button')!.click());
  expect(restore.mock.lastCall![0]).toMatchObject({ name: 'North · March', box: { x: 10, y: 20, w: 300, h: 200 }, filter, hidden: ['hidden'] });
  render({ ...map, svg: '<svg viewBox="0 0 1 1"/>' });
  expect(host.querySelectorAll('.saved-view-list li')).toHaveLength(0);
  render();
  act(() => host.querySelector<HTMLButtonElement>('[aria-label="Delete saved view North · March"]')!.click());
  expect(loadViews()).toEqual([]);
});
it('ignores malformed or incompatible stored views', () => {
  localStorage.setItem('gridhorizon.views.v1', '{broken'); expect(loadViews()).toEqual([]);
  localStorage.setItem('gridhorizon.views.v1', JSON.stringify({ version: 1, views: [{ name: 'broken', box: { w: -1 } }] }));
  expect(loadViews()).toEqual([]);
});
