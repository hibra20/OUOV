import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { mapNames, NAME_BATCH } from './names';
import { mapMotion, NAVIGATION_IDLE_MS } from './motion';
import { createMap, exportSvg, setMapNames } from './mapScene';

const full = { x: 0, y: 0, w: 1000, h: 500 };
const rect = { left: 0, top: 0, width: 1000, height: 500 } as DOMRect;
const drawing = (labels: string) => createMap(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 500">
  <g id="a" data-code="A" data-type="UA"/><g id="b" data-code="B" data-type="SK"/>${labels}</svg>`);
const near = '<text id="near" data-for="A" x="100" y="100" font-size="7">Near</text>';
const far = '<text id="far" data-for="B" x="900" y="450" font-size="7">Far</text>';
const turned = '<g transform="rotate(5)"><text id="turned" data-for="B" x="900" y="450">Turned</text></g>';
const off = (svg: Element) => [...svg.querySelectorAll('[data-name-off]')].map((e) => e.id);
beforeEach(() => { vi.useFakeTimers(); });
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });

it('takes every name out at once and brings back only those in view', () => {
  const svg = drawing(near + far + turned), names = mapNames(svg);
  names.hide();
  expect(off(svg)).toEqual(['near', 'far', 'turned']);
  names.restore({ x: 0, y: 0, w: 300, h: 150 }, rect);
  vi.runAllTimers();
  // a name whose place is not known for certain is never left out
  expect(off(svg)).toEqual(['far']);
  names.restore(full, rect); vi.runAllTimers();
  expect(off(svg)).toEqual([]);
});

it('includes the bands beside a view box of another shape, and long names reaching into view', () => {
  const svg = drawing(`${near}<text id="long" data-for="A" x="100" y="300" font-size="7">${'x'.repeat(100)}</text>`), names = mapNames(svg);
  names.hide();
  // 100 x 100 units in a 1000 x 500 field also show 50 units on either side
  names.restore({ x: 190, y: 50, w: 100, h: 100 }, rect); vi.runAllTimers();
  expect(off(svg)).toEqual([]);
  names.restore({ x: 500, y: 250, w: 100, h: 100 }, rect); vi.runAllTimers();
  expect(off(svg)).toEqual(['near']);
});

it('restores in batches that a new gesture interrupts', () => {
  const count = NAME_BATCH * 2 + 10;
  const svg = drawing(Array.from({ length: count }, (_, i) => `<text data-for="A" x="${i % 900}" y="10">n</text>`).join('')), names = mapNames(svg);
  names.hide(); names.restore(full, rect);
  expect(off(svg)).toHaveLength(count - NAME_BATCH);
  names.hide(); vi.runAllTimers();
  expect(off(svg)).toHaveLength(count);
  names.destroy(); expect(vi.getTimerCount()).toBe(0);
});

it('never brings back a category that was switched off by hand', () => {
  const svg = drawing(near + far), names = mapNames(svg);
  setMapNames(svg, false, true);
  names.hide(); names.restore(full, rect); vi.runAllTimers();
  expect(off(svg)).toEqual(['near']);
  setMapNames(svg, true, true);
  names.restore(full, rect); vi.runAllTimers();
  expect(off(svg)).toEqual([]);
});

it('exports all enabled names, also in the middle of a gesture', () => {
  const svg = drawing(near + far);
  mapNames(svg).hide();
  const { text } = exportSvg(svg);
  expect(text).toContain('Near'); expect(text).toContain('Far'); expect(text).not.toContain('data-name-off');
  setMapNames(svg, false, true);
  expect(exportSvg(svg).text).not.toContain('Near');
});

it('keeps names out through wheel pauses and redraws the view before the first name returns', () => {
  const svg = drawing(near + far), host = document.createElement('div'), surface = document.createElement('div');
  host.append(surface); surface.append(svg);
  vi.spyOn(host, 'getBoundingClientRect').mockReturnValue(rect);
  const motion = mapMotion(svg, surface, host, full);
  for (let i = 0; i < 4; i++) { motion.zoom(.99); expect(off(svg)).toHaveLength(2); vi.advanceTimersByTime(NAVIGATION_IDLE_MS - 50); }
  expect(off(svg)).toHaveLength(2);
  const before = svg.getAttribute('viewBox');
  vi.advanceTimersByTime(50);
  expect(svg.getAttribute('viewBox')).not.toBe(before);
  expect(off(svg)).toHaveLength(2);
  vi.runAllTimers();
  expect(off(svg)).toEqual([]);
  motion.destroy(); expect(vi.getTimerCount()).toBe(0);
});
