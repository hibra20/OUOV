/**
 * The time simulation: a span of days is walked through step by step, and the map shows what
 * applies in the current step. Days are numbers since 1970; a range is [from, to).
 */

import { dayNumber, isoDay, showDay } from './format';
import type { Range } from './timescale';

export interface Simulation {
  from: number;
  to: number;
  at: number; // first day of the current step
  step: number; // days per step; every day belongs to exactly one step, so nothing is skipped
  playing: boolean;
}

export const STEPS: [string, number][] = [['Tag', 1], ['Woche', 7], ['Monat', 30]];
export const SPEEDS: [string, number][] = [['langsam', 1600], ['normal', 800], ['schnell', 300]]; // ms per step

/** What is walked through: the window of the time plan. A window of one step runs on to the end of the plan. */
export function simulationRange([from, to]: Range, full: Range, step: number): Range {
  return to - from > step ? [from, to] : [from, Math.max(to, full[1])];
}

export function begin([from, to]: Range, step: number): Simulation {
  return { from, to, at: from, step, playing: true };
}

/** The days of the current step; the last one may be shorter. */
export function current({ at, step, to }: Simulation): Range {
  return [at, Math.min(at + step, to)];
}

const atEnd = (sim: Simulation) => sim.at + sim.step >= sim.to;

/** One step further. At the end it stays on the last step and halts. */
export function advance(sim: Simulation): Simulation {
  return atEnd(sim) ? { ...sim, playing: false } : { ...sim, at: sim.at + sim.step };
}

/** Goes on from where it halted; from the start again if it had run through. */
export function resume(sim: Simulation): Simulation {
  return { ...sim, at: atEnd(sim) ? sim.from : sim.at, playing: true };
}

/** The current step as dates for the view that is asked of the program. */
export function dates(sim: Simulation): { start: string; end: string } {
  const [first, end] = current(sim);
  return { start: isoDay(first), end: isoDay(end - 1) };
}

export function label(sim: Simulation): string {
  const { start, end } = dates(sim);
  return start === end ? showDay(start) : `${showDay(start)} – ${showDay(end)}`;
}

export const runs = (sim: Simulation, start: string, end: string | null) => {
  const [first, after] = current(sim);
  return dayNumber(start) < after && dayNumber(end ?? start) >= first;
};
