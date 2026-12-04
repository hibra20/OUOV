import { describe, expect, it } from 'vitest';
import { changeDates, moveDate, planningView } from './myop';
import { dayNumber } from './format';
import type { Measure, Plan } from './types';

const measure: Measure = { id: 'FS-1', fs_id: 'stable-id', type: 'FS', status: 'Confirmed', revision: 2,
  start: '2027-03-01T07:15:30+01:00', end: '2027-03-05T18:45:59+01:00', project_id: null,
  tso: null, reason: null, responsible: null, comment: null, targets: [] };

describe('MYOP dates', () => {
  it('moves start and end equally, preserving seconds and duration', () => {
    const next = changeDates(measure, 8, 'move');
    expect(next).toEqual({ fs_id: 'stable-id', revision: 2, start: '2027-03-09T07:15:30+01:00', end: '2027-03-13T18:45:59+01:00' });
    expect(dayNumber(next.end) - dayNumber(next.start)).toBe(dayNumber(measure.end!) - dayNumber(measure.start));
  });
  it('uses the discussed period for subsequent revisions', () => {
    const next = changeDates({ ...measure, myop_start: '2027-04-02T07:15:30+02:00', myop_end: '2027-04-06T18:45:59+02:00' }, -1, 'move');
    expect(next.start).toBe('2027-04-01T07:15:30+02:00');
    expect(next.end).toBe('2027-04-05T18:45:59+02:00');
  });
  it('resizes one end and prevents negative durations', () => {
    expect(changeDates(measure, 2, 'start').end).toBe(measure.end);
    expect(changeDates(measure, 2, 'end').start).toBe(measure.start);
    expect(changeDates(measure, 20, 'start').start).toBe(measure.end);
    expect(changeDates(measure, -20, 'end').end).toBe(measure.start);
  });
  it('resolves Berlin summer and winter offsets and crosses year boundaries', () => {
    expect(moveDate('2027-03-26T07:15:30+01:00', 3)).toBe('2027-03-29T07:15:30+02:00');
    expect(moveDate('2027-10-29T07:15:30+02:00', 3)).toBe('2027-11-01T07:15:30+01:00');
    expect(moveDate('2027-12-30T07:15:30+01:00', 3)).toBe('2028-01-02T07:15:30+01:00');
  });
  it('preserves elapsed outage duration across daylight-saving transitions', () => {
    const outage = { ...measure, start: '2027-03-15T07:00:00+01:00', end: '2027-03-26T18:00:00+01:00' };
    const moved = changeDates(outage, 8, 'move');
    expect(moved.start).toBe('2027-03-23T07:00:00+01:00');
    expect(moved.end).toBe('2027-04-03T19:00:00+02:00');
    expect(Date.parse(moved.end) - Date.parse(moved.start)).toBe(Date.parse(outage.end) - Date.parse(outage.start));
    expect(moveDate('2027-03-27T01:30:00+01:00', 1)).toBe('2027-03-28T01:30:00+01:00');
  });
  it('switches planning state without mutating the baseline', () => {
    const plan: Plan = { filename: 'plan.xlsx', imported_at: '2027-01-01', projects: [], issues: [], measures: [{ ...measure, myop_start: '2027-05-01T07:00:00+02:00' }] };
    expect(planningView(plan, true)!.measures[0].start).toBe('2027-05-01T07:00:00+02:00');
    expect(planningView(plan, false)).toBe(plan);
    expect(plan.measures[0].start).toBe(measure.start);
  });
});
