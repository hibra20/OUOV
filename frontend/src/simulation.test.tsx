import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from './api';
import { SimulationBar } from './components/SimulationBar';
import { dayNumber } from './format';
import { advance, begin, current, dates, label, resume, runs, simulationRange, type Simulation } from './simulation';
import type { MapData, Plan, Scene, ViewFilter } from './types';
import { useSimulation } from './useSimulation';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const day = dayNumber;
const sim = (at: string, step = 1): Simulation => ({ from: day('2027-03-01'), to: day('2027-03-11'), at: day(at), step, playing: true });

describe('walking through a span of days', () => {
  it('covers every day exactly once, whatever the step', () => {
    for (const step of [1, 3, 7, 30]) {
      const seen: number[] = [];
      let s = begin([day('2027-03-01'), day('2027-03-11')], step);
      while (s.playing) {
        const [first, end] = current(s);
        for (let d = first; d < end; d += 1) seen.push(d);
        s = advance(s);
      }
      expect(seen).toEqual(Array.from({ length: 10 }, (_, i) => day('2027-03-01') + i));
    }
  });

  it('halts on the last step and starts over only then', () => {
    const last = advance(sim('2027-03-10'));
    expect(last).toMatchObject({ at: day('2027-03-10'), playing: false });
    expect(resume(last)).toMatchObject({ at: day('2027-03-01'), playing: true });
    expect(resume({ ...sim('2027-03-04'), playing: false })).toMatchObject({ at: day('2027-03-04'), playing: true });
  });

  it('names the step, cut at the end of the span', () => {
    expect(label(sim('2027-03-04'))).toBe('04.03.2027');
    expect(dates(sim('2027-03-08', 7))).toEqual({ start: '2027-03-08', end: '2027-03-10' });
    expect(label(sim('2027-03-01', 7))).toBe('01.03.2027 – 07.03.2027');
  });

  it('counts a measure as running if it touches the step', () => {
    const step = sim('2027-03-04');
    expect(runs(step, '2027-03-04T23:00', '2027-03-05T02:00')).toBe(true);
    expect(runs(step, '2027-03-01T08:00', '2027-03-04T00:00')).toBe(true);
    expect(runs(step, '2027-03-05T00:00', '2027-03-06T00:00')).toBe(false);
    expect(runs(step, '2027-03-04T12:00', null)).toBe(true);
  });

  it('walks to the end of the plan if the window is only one step long', () => {
    const full: [number, number] = [day('2027-01-01'), day('2028-01-01')];
    expect(simulationRange([day('2027-03-01'), day('2027-04-01')], full, 1)).toEqual([day('2027-03-01'), day('2027-04-01')]);
    expect(simulationRange([day('2027-03-01'), day('2027-03-02')], full, 1)).toEqual([day('2027-03-01'), day('2028-01-01')]);
  });
});

const plan = { measures: [{ start: '2027-03-01T00:00', end: '2027-03-10T00:00' }], projects: [] } as unknown as Plan;
const map = {} as MapData;
const filter: ViewFilter = { start: '2027-03-01', end: '2027-03-03', mode: 'massnahmen', kinds: ['FS'], statuses: [], projects: null, operators: null };
const empty: Scene = { highlights: [], hidden: [], absent: [], active: [], active_projects: [], hints: [] };

describe('the buttons', () => {
  let host: HTMLDivElement;
  let root: Root;
  let asked: ViewFilter[];
  const failed = vi.fn();

  function Harness({ view = filter }: { view?: ViewFilter }) {
    const { control } = useSimulation(view, plan, map, failed);
    return <SimulationBar simulation={control} />;
  }

  beforeEach(() => {
    vi.useFakeTimers();
    failed.mockReset();
    asked = [];
    vi.spyOn(api, 'scene').mockImplementation(async (view) => { asked.push(view); return empty; });
    host = document.body.appendChild(document.createElement('div'));
    root = createRoot(host);
    act(() => root.render(<Harness />));
  });
  afterEach(() => {
    act(() => root.unmount());
    host.remove();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  const button = (text: RegExp) => Array.from(host.querySelectorAll('button')).find((b) => text.test(b.textContent ?? ''))!;
  const press = (text: RegExp) => act(async () => button(text).click());
  const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
  const shown = () => host.querySelector('output')?.textContent;

  it('runs day by day, pauses, goes on and stops', async () => {
    expect(host.querySelectorAll('button')).toHaveLength(1); // nothing to pause or stop yet
    await press(/Date simulation/);
    expect(shown()).toBe('01.03.2027');
    await wait(800);
    expect(shown()).toBe('02.03.2027');
    await press(/Pause/);
    await wait(5000);
    expect(shown()).toBe('02.03.2027');
    await press(/Continue/);
    await wait(800);
    expect(shown()).toBe('03.03.2027');
    await wait(800);
    expect(button(/Pause/).disabled).toBe(true); // the end
    await press(/Stop/);
    expect(shown()).toBeUndefined();
    expect(asked.map((v) => v.start)).toEqual(['2027-03-01', '2027-03-02', '2027-03-03']);
    expect(asked.every((v) => v.start === v.end)).toBe(true);
  });

  it('waits for each step to be answered before it moves on', async () => {
    vi.mocked(api.scene).mockImplementation(() => new Promise(() => {}));
    await press(/Date simulation/);
    await wait(10_000);
    expect(shown()).toBe('01.03.2027');
  });

  it('halts and reports if a step cannot be fetched', async () => {
    vi.mocked(api.scene).mockRejectedValue(new Error('gone'));
    await press(/Date simulation/);
    await wait(2000);
    expect(failed).toHaveBeenCalledWith('gone');
    expect(button(/Continue/).disabled).toBe(false);
  });

  it('ends when another window is chosen', async () => {
    await press(/Date simulation/);
    await act(async () => root.render(<Harness view={{ ...filter, end: '2027-03-09' }} />));
    expect(shown()).toBeUndefined();
  });
});
