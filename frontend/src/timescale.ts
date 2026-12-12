/** The time axis of the Gantt chart. Days are numbers since 1970; a range is [first, end). */

import { dayNumber, isoDay } from './format';
import type { Equipment, Plan } from './types';

export type Range = [number, number];

const MONTHS = ['Jan', 'Feb', "Mar", 'Apr', "May", 'Jun', 'Jul', 'Aug', 'Sep', "Oct", 'Nov', "Dec"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/** Smallest and largest of many numbers; `Math.min(...list)` overflows with large plans. */
export function bounds(values: number[]): [number, number] {
  let low = Infinity, high = -Infinity;
  for (const value of values) {
    if (value < low) low = value;
    if (value > high) high = value;
  }
  return [low, high];
}

/** All days any dated entry of the plan touches, with a small margin. */
export function extent(plan: Plan): Range | null {
  const days = [...plan.measures, ...plan.projects].flatMap((e) => [e.start, e.end]).filter(Boolean)
    .map((iso) => dayNumber(iso!));
  if (!days.length) return null;
  const [low, high] = bounds(days);
  const first = Math.floor(low);
  const end = Math.floor(high) + 1;
  const margin = Math.max(1, Math.round((end - first) * 0.02));
  return [first - margin, end + margin];
}

/** Exactly the window from..to (both inclusive); an open side reaches to the end of the plan. */
export function axisRange(start: string | null, end: string | null, full: Range): Range {
  const first = start ? dayNumber(start) : full[0];
  const last = end ? dayNumber(end) + 1 : full[1];
  return [first, Math.max(last, first + 1)];
}

/** The measures to list: in view and inside the range, earliest first. */
export function rowsInRange(plan: Plan, active: Set<number>, [first, end]: Range): number[] {
  return plan.measures
    .map((m, i) => ({ i, id: m.id, from: dayNumber(m.start), to: dayNumber(m.end ?? m.start) }))
    .filter((m) => active.has(m.i) && m.from < end && m.to >= first)
    .sort((a, b) => a.from - b.from || a.id.localeCompare(b.id, 'de'))
    .map((m) => m.i);
}

/** Per measure of the plan, what the name column can be searched for: its number and its equipment. */
export function nameTexts(plan: Plan, elements: Map<string, Equipment>): string[] {
  return plan.measures.map((m) => [m.id, m.type, ...m.targets.flatMap(({ element_id }) => {
    const element = elements.get(element_id);
    return element ? [element.name, element.code, element.id] : [element_id];
  })].join('\n').toLocaleLowerCase('de'));
}

/**
 * Comma or semicolon separate searches; a measure is shown if it fits one of them, that is, if
 * all words of that search occur in any order. Nothing typed matches everything.
 */
export function matchName(text: string, query: string): boolean {
  const searches = query.toLocaleLowerCase('de').split(/[,;]/).map((s) => s.trim()).filter(Boolean);
  return !searches.length || searches.some((search) => search.split(/\s+/).every((word) => text.includes(word)));
}

/** What a freshly read plan shows: a month from now, or from its first measure. */
export function defaultWindow(plan: Plan, today: string): { start: string; end: string } | null {
  if (!plan.measures.length) return null;
  const now = dayNumber(today);
  const upcoming = plan.measures.filter((m) => dayNumber(m.end ?? m.start) >= now);
  const first = Math.floor(bounds((upcoming.length ? upcoming : plan.measures).map((m) => dayNumber(m.start)))[0]);
  const start = upcoming.length ? Math.max(first, now) : first;
  return { start: isoDay(start), end: isoDay(start + 29) };
}

export interface Tick {
  at: number;
  label: string;
}

const two = (n: number) => String(n).padStart(2, '0');
const date = (day: number) => new Date(Math.floor(day) * 86_400_000);
const dayLabel = (day: number) => `${two(date(day).getUTCDate())}.${two(date(day).getUTCMonth() + 1)}.`;

export function isoWeek(day: number): number {
  const thursday = date(day);
  thursday.setUTCDate(thursday.getUTCDate() + 3 - ((thursday.getUTCDay() + 6) % 7));
  const newYear = Date.UTC(thursday.getUTCFullYear(), 0, 1);
  return Math.floor((thursday.getTime() - newYear) / 86_400_000 / 7) + 1;
}

/** Marks on the axis, as fine as the width in pixels allows. */
export function ticks([first, end]: Range, width: number): Tick[] {
  const perDay = Math.max(width, 100) / (end - first);
  const result: Tick[] = [];
  const hours = [3, 6, 12].find((h) => (perDay * h) / 24 >= 52);
  if (hours) {
    const step = hours / 24;
    for (let at = Math.ceil(first / step) * step; at < end; at += step) {
      result.push({ at, label: Number.isInteger(at) ? `${WEEKDAYS[date(at).getUTCDay()]} ${dayLabel(at)}` : `${two(Math.round((at % 1) * 24))}:00` });
    }
    return result;
  }
  if (perDay >= 44) {
    const weekday = perDay >= 66;
    for (let at = Math.ceil(first); at < end; at += 1) result.push({ at, label: `${weekday ? `${WEEKDAYS[date(at).getUTCDay()]} ` : ''}${dayLabel(at)}` });
    return result;
  }
  const weeks = [1, 2].find((w) => perDay * 7 * w >= 56);
  if (weeks) {
    let at = Math.ceil(first);
    while (date(at).getUTCDay() !== 1) at += 1;
    for (; at < end; at += 7 * weeks) result.push({ at, label: perDay * 7 * weeks >= 100 ? `Week ${isoWeek(at)} · ${dayLabel(at)}` : `Week ${isoWeek(at)}` });
    return result;
  }
  const months = [1, 2, 3, 6, 12, 24, 60].find((m) => perDay * 30 * m >= 52) ?? 120;
  const from = date(first);
  let index = from.getUTCFullYear() * 12 + from.getUTCMonth();
  index = Math.ceil(index / months) * months;
  for (;; index += months) {
    const year = Math.floor(index / 12);
    const at = Date.UTC(year, index % 12, 1) / 86_400_000;
    if (at >= end) return result;
    if (at >= first) result.push({ at, label: months >= 12 ? String(year) : `${MONTHS[index % 12]} ${String(year).slice(2)}` });
  }
}

/** Saturdays and Sundays inside the range, where single days can still be told apart. */
export function weekends([first, end]: Range, width: number): Range[] {
  if (Math.max(width, 100) / (end - first) < 5) return [];
  const result: Range[] = [];
  for (let day = Math.floor(first); day < end; day += 1) {
    const weekday = date(day).getUTCDay();
    if (weekday === 6) result.push([Math.max(day, first), Math.min(day + 2, end)]);
    else if (weekday === 0 && day === Math.floor(first)) result.push([first, Math.min(day + 1, end)]);
  }
  return result;
}
