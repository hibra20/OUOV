import { describe, expect, it } from 'vitest';
import { dayNumber, isoDay } from './format';
import { axisRange, defaultWindow, isoWeek, rowsInRange, ticks, weekends } from './timescale';
import type { Measure, Plan } from './types';

const measure = (id: string, start: string, end: string | null) =>
  ({ id, type: end ? 'FS' : 'IBN', status: 'Confirmed', start, end, targets: [] }) as unknown as Measure;
const plan = (...measures: Measure[]) => ({ filename: 'p.xlsx', measures, projects: [], issues: [] }) as unknown as Plan;
const day = dayNumber;

const sample = plan(
  measure('LATE', '2027-06-01T07:00:00+02:00', '2027-06-04T18:00:00+02:00'),
  measure('SECOND', '2027-03-15T07:00:00+01:00', '2027-03-26T18:00:00+01:00'),
  measure('FIRST', '2027-03-01T07:00:00+01:00', '2027-03-19T18:00:00+01:00'),
  measure('POINT', '2027-03-20T00:00:00+01:00', null),
);

describe('time axis', () => {
  it('is exactly the window from..to', () => {
    expect(axisRange('2027-03-08', '2027-03-14', [0, 1])).toEqual([day('2027-03-08'), day('2027-03-15')]);
    expect(axisRange(null, null, [10, 20])).toEqual([10, 20]);
    expect(axisRange('2027-03-08', '2027-03-08', [0, 1])[1] - day('2027-03-08')).toBe(1);
  });

  it('lists only measures in view that touch the window, earliest first', () => {
    const all = new Set([0, 1, 2, 3]);
    const range = axisRange('2027-03-19', '2027-03-20', [0, 1]);
    expect(rowsInRange(sample, all, range).map((i) => sample.measures[i].id)).toEqual(['FIRST', 'SECOND', 'POINT']);
    expect(rowsInRange(sample, new Set([1]), range)).toEqual([1]);
    expect(rowsInRange(sample, all, axisRange('2027-04-01', '2027-04-30', [0, 1]))).toEqual([]);
  });

  it('opens a new plan on one month, from its first measure or from today', () => {
    expect(defaultWindow(sample, '2026-12-04')).toEqual({ start: '2027-03-01', end: '2027-03-30' });
    expect(defaultWindow(sample, '2027-03-10')).toEqual({ start: '2027-03-10', end: '2027-04-08' });
    expect(defaultWindow(sample, '2027-05-01')?.start).toBe('2027-06-01');
    expect(defaultWindow(sample, '2030-01-01')?.start).toBe('2027-03-01');
    expect(defaultWindow(plan(), '2027-01-01')).toBeNull();
  });

  it('picks marks that fit the width', () => {
    const month = axisRange('2027-03-01', '2027-03-30', [0, 1]);
    expect(ticks(month, 600)[0].label).toBe('KW 9 · 01.03.');
    expect(ticks(month, 300)[0].label).toBe('KW 9');
    expect(ticks(month, 2000)[0].label).toBe('Mo 01.03.');
    expect(ticks(axisRange('2027-03-01', '2027-03-01', [0, 1]), 600).map((t) => t.label).slice(0, 2)).toEqual(['Mo 01.03.', '03:00']);
    expect(ticks(axisRange('2027-01-01', '2027-12-31', [0, 1]), 500).map((t) => t.label).slice(0, 2)).toEqual(['Jan 27', 'Mär 27']);
    for (const t of ticks(month, 900)) expect(t.at).toBeGreaterThanOrEqual(month[0]);
  });

  it('knows calendar weeks and weekends', () => {
    expect(isoWeek(day('2027-01-01'))).toBe(53);
    expect(isoWeek(day('2027-01-04'))).toBe(1);
    const spans = weekends(axisRange('2027-03-07', '2027-03-14', [0, 1]), 600);
    expect(spans.map(([a, b]) => [isoDay(a), b - a])).toEqual([['2027-03-07', 1], ['2027-03-13', 2]]);
    expect(weekends(axisRange('2027-01-01', '2027-12-31', [0, 1]), 600)).toEqual([]);
  });
});
