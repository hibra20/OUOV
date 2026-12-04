import { beforeEach, describe, expect, it } from 'vitest';
import { DEFAULT_LAYOUT, LIMITS, fit, loadLayout, saveLayout } from './layout';

describe('layout', () => {
  beforeEach(() => localStorage.clear());

  it('keeps the wanted sizes on a wide screen', () => {
    const sizes = fit(DEFAULT_LAYOUT, 1600, 1000);
    expect([sizes.rail, sizes.side, sizes.gantt]).toEqual([272, 360, 300]);
  });

  it('leaves room for the map on a narrow or low window', () => {
    const sizes = fit({ ...DEFAULT_LAYOUT, rail: 500, side: 700, gantt: 900 }, 1280, 700);
    expect(sizes.rail + sizes.side).toBeLessThanOrEqual(1280 - 408);
    expect(sizes.gantt).toBe(360);
    expect(sizes.max.side).toBe(1280 - 408 - sizes.rail);
  });

  it('keeps the Gantt name column from crowding out the time axis', () => {
    expect(fit(DEFAULT_LAYOUT, 1600, 900).names).toBe(DEFAULT_LAYOUT.names);
    const narrow = fit(DEFAULT_LAYOUT, 1100, 700);
    expect(narrow.names).toBeLessThan(200);
    const dragged = { ...DEFAULT_LAYOUT, names: 600 };
    expect(fit(dragged, 1600, 900).names).toBe(600);
    expect(fit(dragged, 1100, 700).names).toBe(fit(dragged, 1100, 700).max.names);
  });

  it('gives a closed pane no width', () => {
    const sizes = fit({ ...DEFAULT_LAYOUT, closed: { rail: true, side: false, gantt: false } }, 1200, 900);
    expect(sizes.rail).toBe(0);
  });

  it('is remembered, and nonsense in the store is ignored', () => {
    saveLayout({ ...DEFAULT_LAYOUT, side: 500, closed: { rail: true, side: false, gantt: false } });
    expect(loadLayout().side).toBe(500);
    expect(loadLayout().closed.rail).toBe(true);
    localStorage.setItem('outage-visualisation.layout.v1', '{"side": 99999, "rail": "x"}');
    expect(loadLayout().side).toBe(LIMITS.side[1]);
    expect(loadLayout().rail).toBe(DEFAULT_LAYOUT.rail);
    localStorage.setItem('outage-visualisation.layout.v1', 'kaputt');
    expect(loadLayout()).toEqual(DEFAULT_LAYOUT);
  });
});
