/** Sizes of the adjustable areas. Remembered in the browser. */

export type Pane = 'rail' | 'side' | 'gantt';
export type Size = Pane | 'detail' | 'names';

export type Layout = Record<Size, number> & { closed: Record<Pane, boolean> };

export const DEFAULT_LAYOUT: Layout = {
  rail: 272, side: 360, gantt: 300, detail: 280, names: 270,
  closed: { rail: false, side: false, gantt: false },
};

export const LIMITS: Record<Size, [number, number]> = {
  rail: [210, 520], side: [270, 760], gantt: [150, 1200], detail: [110, 800], names: [110, 620],
};

const MAP_WIDTH = 408; // what the map keeps at least, with the gaps and handles around it
const REST_HEIGHT = 340; // header, footer and a usable map above the Gantt chart
const KEY = 'outage-visualisation.layout.v1';

export function clamp(value: number, [min, max]: [number, number]): number {
  return Math.round(Math.min(Math.max(value, min), Math.max(max, min)));
}

/** The sizes that fit the window now, and how far each handle may be dragged. */
export function fit(layout: Layout, width: number, height: number) {
  const wanted = (pane: 'rail' | 'side') => (layout.closed[pane] ? 0 : clamp(layout[pane], LIMITS[pane]));
  let rail = wanted('rail');
  let side = wanted('side');
  const over = () => rail + side + MAP_WIDTH - width;
  if (side && over() > 0) side = Math.max(LIMITS.side[0], side - over());
  if (rail && over() > 0) rail = Math.max(LIMITS.rail[0], rail - over());
  const ganttMax = Math.max(LIMITS.gantt[0], Math.min(LIMITS.gantt[1], height - REST_HEIGHT));
  // the name column of the Gantt chart leaves its time axis the larger part
  const stage = width - rail - side;
  const namesMax = Math.max(LIMITS.names[0], Math.min(LIMITS.names[1], stage - 260));
  const share = layout.names === DEFAULT_LAYOUT.names ? Math.max(stage * 0.38, LIMITS.names[0]) : namesMax;
  const names = clamp(Math.min(layout.names, share), [LIMITS.names[0], namesMax]);
  return {
    rail, side, names, gantt: clamp(layout.gantt, [LIMITS.gantt[0], ganttMax]),
    max: {
      names: namesMax,
      rail: Math.max(LIMITS.rail[0], Math.min(LIMITS.rail[1], width - side - MAP_WIDTH)),
      side: Math.max(LIMITS.side[0], Math.min(LIMITS.side[1], width - rail - MAP_WIDTH)),
      gantt: ganttMax,
    },
  };
}

export function loadLayout(): Layout {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    const layout: Layout = { ...DEFAULT_LAYOUT, closed: { ...DEFAULT_LAYOUT.closed } };
    for (const size of Object.keys(LIMITS) as Size[]) {
      if (Number.isFinite(saved[size])) layout[size] = clamp(saved[size], LIMITS[size]);
    }
    for (const pane of Object.keys(layout.closed) as Pane[]) layout.closed[pane] = saved.closed?.[pane] === true;
    return layout;
  } catch {
    return DEFAULT_LAYOUT;
  }
}

export function saveLayout(layout: Layout): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(layout));
  } catch {
    // private mode: the layout then lasts for this visit only
  }
}
