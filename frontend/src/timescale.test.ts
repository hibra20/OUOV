import { describe, expect, it } from 'vitest';
import { dayNumber, isoDay } from './format';
import { axisRange, defaultWindow, isoWeek, matchName, nameTexts, rowsInRange, ticks, weekends } from './timescale';
import type { Equipment, Measure, Plan } from './types';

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
    expect(ticks(month, 600)[0].label).toBe('Week 9 · 01.03.');
    expect(ticks(month, 300)[0].label).toBe('Week 9');
    expect(ticks(month, 2000)[0].label).toBe('Mon 01.03.');
    expect(ticks(axisRange('2027-03-01', '2027-03-01', [0, 1]), 600).map((t) => t.label).slice(0, 2)).toEqual(['Mon 01.03.', '03:00']);
    expect(ticks(axisRange('2027-01-01', '2027-12-31', [0, 1]), 500).map((t) => t.label).slice(0, 2)).toEqual(['Jan 27', 'Mar 27']);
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

describe('filter of the name column', () => {
  const on = (id: string, ...targets: string[]) =>
    ({ ...measure(id, '2027-03-01T07:00:00+01:00', null), type: id.split('-')[0] as Measure['type'], targets: targets.map((element_id) => ({ element_id, row: 2 })) });
  const elements = new Map([
    ['SK-1', { id: 'SK-1', code: 'SK-380-1', name: 'Nordhafen – Weidenfeld 1' }],
    ['TR-2', { id: 'TR-2', code: 'TR-2', name: "Steinbrück · Transformer" }],
  ] as unknown as [string, Equipment][]);
  const texts = nameTexts(plan(on('FS-2027-001', 'SK-1'), on('FS-2027-002', 'TR-2'), on('IBN-7', 'SK-1', 'TR-2'), on('FS-9', 'weg')), elements);
  const found = (query: string) => texts.map((text, i) => (matchName(text, query) ? i : -1)).filter((i) => i >= 0);

  it('looks at the number of the measure and at the names and ids of its equipment', () => {
    expect(found('2027-002')).toEqual([1]);
    expect(found('weidenfeld')).toEqual([0, 2]);
    expect(found('sk-380')).toEqual([0, 2]);
    expect(found('weg')).toEqual([3]); // not in the map: its id is what the column shows
  });

  it('wants every word, in any order and case', () => {
    expect(found('  WEIDENFELD fs ')).toEqual([0]);
    expect(found('steinbrück ibn')).toEqual([2]);
    expect(found('nordhafen xyz')).toEqual([]);
  });

  it('shows several at once, separated by comma or semicolon', () => {
    expect(found('2027-001, 2027-002')).toEqual([0, 1]);
    expect(found('weidenfeld fs; steinbrück ibn')).toEqual([0, 2]);
    expect(found('2027-002,')).toEqual([1]); // still being typed
    expect(found('xyz, weg')).toEqual([3]);
  });

  it('keeps everything while nothing is typed', () => {
    expect(found('   ')).toEqual([0, 1, 2, 3]);
    expect(found(' , ; ')).toEqual([0, 1, 2, 3]);
  });
});
