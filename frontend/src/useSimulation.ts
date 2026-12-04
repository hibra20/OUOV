/** Runs the time simulation and fetches the view of every step. */

import { useEffect, useMemo, useState } from 'react';
import { api } from './api';
import { advance, begin, dates, resume, simulationRange, type Simulation } from './simulation';
import { isoDay } from './format';
import { axisRange, extent } from './timescale';
import type { MapData, Plan, Scene, ViewFilter } from './types';

export interface SimulationControl {
  state: Simulation | null; // null: not simulating
  step: number; // days
  pace: number; // ms per step
  play: () => void;
  pause: () => void;
  stop: () => void;
  setStep: (days: number) => void;
  setPace: (ms: number) => void;
}

export function useSimulation(filter: ViewFilter, plan: Plan | null, map: MapData | null, onError: (message: string) => void) {
  const [state, setState] = useState<Simulation | null>(null);
  const [step, chooseStep] = useState(1);
  const [pace, setPace] = useState(800);
  const [frame, setFrame] = useState<{ view: ViewFilter; scene: Scene } | null>(null);
  // another plan, map or window ends it; the other filters apply to the running simulation
  useEffect(() => setState(null), [plan, map, filter.start, filter.end]);

  const { from, to, at } = state ?? {};
  const days = state?.step;
  /** The view of everything that is walked through: what the time plan lists. */
  const span = useMemo(
    () => (from === undefined ? filter : { ...filter, start: isoDay(from), end: isoDay(to! - 1) }),
    [filter, from, to],
  );
  /** The view of the current step: what the map and the details show. */
  const view = useMemo(
    () => (from === undefined ? null : { ...filter, ...dates({ from, to: to!, at: at!, step: days!, playing: false }) }),
    [filter, from, to, at, days],
  );

  useEffect(() => {
    if (!view || !map || !plan) {
      setFrame(null);
      return;
    }
    const abort = new AbortController();
    api.scene(view, abort.signal).then((scene) => setFrame({ view, scene })).catch((error) => {
      if (abort.signal.aborted) return;
      setState((s) => s && { ...s, playing: false });
      onError(error.message);
    });
    return () => abort.abort();
  }, [view, map, plan, onError]);

  // the next step is timed from the moment this one is on the screen, so none is skipped over
  const playing = state?.playing ?? false;
  const drawn = view !== null && frame?.view === view;
  useEffect(() => {
    if (!playing || !drawn) return;
    const timer = window.setTimeout(() => setState((s) => s && advance(s)), pace);
    return () => window.clearTimeout(timer);
  }, [playing, drawn, view, pace]);

  const control: SimulationControl = {
    state, step, pace, setPace,
    play: () => setState((s) => {
      if (s) return resume(s);
      const full = plan && extent(plan);
      return full ? begin(simulationRange(axisRange(filter.start, filter.end, full), full, step), step) : null;
    }),
    pause: () => setState((s) => s && { ...s, playing: false }),
    stop: () => setState(null),
    setStep: (value) => {
      chooseStep(value);
      setState((s) => s && { ...s, step: value });
    },
  };
  return { control, span, scene: state ? (frame?.scene ?? null) : null };
}
