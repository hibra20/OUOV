import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { mapMotion, NAVIGATION_IDLE_MS } from './motion';
import { showBox } from './interaction';
import { viewBoxOf } from './mapScene';
import { movingViewport, scaleOf, toMap, type Box } from './viewbox';

const full = { x: 10, y: 20, w: 1000, h: 800 };
let svg: SVGSVGElement, surface: HTMLDivElement, host: HTMLDivElement;
const rect = { left: 30, top: 50, width: 900, height: 400 } as DOMRect;
beforeEach(() => {
  vi.useFakeTimers();
  host = document.createElement('div'); surface = document.createElement('div');
  svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  host.append(surface); surface.append(svg);
  svg.setAttribute('viewBox', '10 20 1000 800');
  vi.spyOn(host, 'getBoundingClientRect').mockReturnValue(rect);
});
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });

// Reconstruct the screen mapping independently from the painted SVG and CSS surface.
function paintedPoint(x: number, y: number): [number, number] {
  const [vx, vy, w, h] = svg.getAttribute('viewBox')!.split(' ').map(Number);
  const scale = Math.min(rect.width / w, rect.height / h);
  const values = surface.style.transform.match(/[-+]?\d*\.?\d+(?:e[-+]?\d+)?/g)?.map(Number);
  const dx = values?.[1] ?? 0, dy = values?.[2] ?? 0, ratio = values?.[4] ?? 1; // translate3d's name contains 3
  return [rect.left + rect.width / 2 + dx + (x - vx - w / 2) * scale * ratio,
    rect.top + rect.height / 2 + dy + (y - vy - h / 2) * scale * ratio];
}
function expectAligned(box: Box) {
  const point = [275, 343], actual = paintedPoint(point[0], point[1]);
  const scale = scaleOf(box, rect);
  expect(actual[0]).toBeCloseTo(rect.left + rect.width / 2 + (point[0] - box.x - box.w / 2) * scale, 2);
  expect(actual[1]).toBeCloseTo(rect.top + rect.height / 2 + (point[1] - box.y - box.h / 2) * scale, 2);
}

it('composites repeated pans without rewriting the SVG and commits the exact logical viewport', () => {
  const motion = mapMotion(svg, surface, host, full), writes = vi.spyOn(svg, 'setAttribute');
  motion.preview({ ...full, x: -40, y: 30 });
  motion.preview({ ...full, x: -80, y: 40 });
  expect(writes.mock.calls.filter(([key]) => key === 'viewBox')).toHaveLength(0);
  expect(viewBoxOf(svg)).toEqual({ ...full, x: -80, y: 40 });
  expectAligned(viewBoxOf(svg));
  motion.finish();
  expect(svg.getAttribute('viewBox')).toBe('-80 40 1000 800');
  expect(surface.hasAttribute('data-moving')).toBe(false);
  expect(surface.style.transform).toBe('');
  expect(movingViewport.has(svg)).toBe(false);
  motion.destroy(); expect(vi.getTimerCount()).toBe(0);
});

it('keeps the cursor anchor through accumulated zoom, then commits after idle', () => {
  const motion = mapMotion(svg, surface, host, full), cursor = { x: 510, y: 180 };
  const anchor = toMap(full, rect, cursor.x, cursor.y);
  motion.zoom(.97, cursor.x, cursor.y); motion.zoom(.97, cursor.x, cursor.y);
  expect(toMap(viewBoxOf(svg), rect, cursor.x, cursor.y)[0]).toBeCloseTo(anchor[0]);
  expect(toMap(viewBoxOf(svg), rect, cursor.x, cursor.y)[1]).toBeCloseTo(anchor[1]);
  expectAligned(viewBoxOf(svg));
  vi.advanceTimersByTime(NAVIGATION_IDLE_MS - 1);
  expect(movingViewport.has(svg)).toBe(true);
  vi.advanceTimersByTime(1);
  expect(movingViewport.has(svg)).toBe(false);
  motion.destroy();
});

it('rebases before overscan is exhausted and respects an external viewport change', () => {
  const motion = mapMotion(svg, surface, host, full);
  const far = { ...full, x: -1400, y: 1700 };
  motion.preview(far); expectAligned(far);
  expect(viewBoxOf(svg)).toEqual(far);
  motion.zoom(1000, 400, 200);
  expect(viewBoxOf(svg).w).toBe(full.w * 2);
  expectAligned(viewBoxOf(svg));
  showBox(svg, full);
  expect(surface.style.transform).toBe('');
  vi.advanceTimersByTime(1000);
  expect(viewBoxOf(svg)).toEqual(full);
  motion.destroy(); expect(vi.getTimerCount()).toBe(0);
});
