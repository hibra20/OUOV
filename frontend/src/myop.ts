import { dayNumber, isoDay } from './format';
import type { DateChange, Measure, Plan } from './types';

export const fsKey = (m: Measure) => m.fs_id ?? m.id;
export const currentStart = (m: Measure) => m.myop_start ?? m.start;
export const currentEnd = (m: Measure) => m.myop_end ?? m.end;
export const signed = (n: number) => `${n > 0 ? '+' : ''}${Number(n.toFixed(2)).toLocaleString("en-GB")} days`;
export const durationDays = (start: string, end: string) => (Date.parse(end) - Date.parse(start)) / 86_400_000;
export function deviation(m: Measure, start: string, end: string): string {
  const delta = dayNumber(start) - dayNumber(m.start);
  const duration = durationDays(start, end) - durationDays(m.start, m.end!);
  return Math.abs(delta) > .00001 ? signed(delta) : Math.abs(duration) > .00001 ? `Duration ${signed(duration)}` : "Unchanged";
}

export function planningView(plan: Plan | null, discussed: boolean): Plan | null {
  return plan && discussed ? { ...plan, measures: plan.measures.map((m) => ({
    ...m, start: currentStart(m), end: currentEnd(m),
  })) } : plan;
}

const berlin = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Berlin',
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
const wallAt = (epoch: number) => berlin.format(new Date(epoch)).replace(' ', 'T');
const offsetAt = (epoch: number) => (Date.parse(`${wallAt(epoch)}Z`) - Math.floor(epoch / 1000) * 1000) / 60000;

export function berlinIso(epoch: number): string {
  const offset = offsetAt(epoch);
  const millis = ((epoch % 1000) + 1000) % 1000;
  const fraction = millis ? `.${String(millis).padStart(3, '0')}` : '';
  return `${wallAt(epoch)}${fraction}${offset >= 0 ? '+' : '-'}${String(Math.floor(Math.abs(offset) / 60)).padStart(2, '0')}:${String(Math.abs(offset) % 60).padStart(2, '0')}`;
}

/** Move by calendar days, resolving the destination's Berlin UTC offset. */
export function moveDate(iso: string, days: number): string {
  const day = isoDay(Math.floor(dayNumber(iso)) + days);
  // Resolve the UTC offset at the destination, including both daylight-saving transitions.
  const wall = `${day}${iso.slice(10, 19) || 'T00:00:00'}`;
  const guess = Date.parse(`${wall}Z`);
  let epoch = guess - offsetAt(guess) * 60000;
  if (wallAt(epoch) !== wall) {
    const adjusted = guess - offsetAt(epoch) * 60000;
    // At the spring gap, choose the next existing local time.
    epoch = wallAt(adjusted) === wall ? adjusted : Math.max(epoch, adjusted);
  }
  return berlinIso(epoch + new Date(iso).getUTCMilliseconds());
}

export function changeDates(m: Measure, days: number, kind: 'move' | 'start' | 'end'): DateChange {
  const start = currentStart(m), end = currentEnd(m)!;
  let nextStart = kind === 'end' ? start : moveDate(start, days);
  let nextEnd = kind === 'start' ? end : moveDate(end, days);
  if (kind === 'move') nextEnd = berlinIso(Date.parse(nextStart) + Date.parse(end) - Date.parse(start));
  if (Date.parse(nextEnd) < Date.parse(nextStart)) {
    if (kind === 'start') nextStart = end;
    else nextEnd = start;
  }
  return { fs_id: fsKey(m), revision: m.revision ?? 0, start: nextStart, end: nextEnd };
}
