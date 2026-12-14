/**
 * Which equipment the map shows. Display only: measures, hints and the plan stay complete.
 *
 * Levels: "380" and "220" are the circuits and single-level stations of that voltage,
 * "380/220" the coupling stations as a whole. With 380/220 switched off a coupling station
 * keeps the busbar of a level that is still shown, so that no line ends in nothing.
 * The same holds for operators: a station stays as long as a shown line ends there.
 */
import type { Equipment } from '../types';

export type Level = '380' | '380/220' | '220';

export interface Visibility {
  levels: Record<Level, boolean>;
  overhead: boolean;
  cable: boolean;
  transformers: boolean;
  junctions: boolean;
  transitions: boolean;
  stationNames: boolean;
  lineNames: boolean;
  hiddenOperators: string[];
}

export const EVERYTHING: Visibility = {
  levels: { '380': true, '380/220': true, '220': true },
  overhead: true,
  cable: true,
  transformers: true,
  junctions: true,
  transitions: true,
  stationNames: true,
  lineNames: true,
  hiddenOperators: [],
};

export const NO_OPERATOR = "not specified";

const split = new Map<string, string[]>(); // many elements share one text

export function operatorsOf(element: Equipment): string[] {
  const text = element.operator ?? '';
  let found = split.get(text);
  if (!found) {
    const names = text.split(';').map((s) => s.trim()).filter(Boolean);
    split.set(text, found = names.length ? names : [NO_OPERATOR]);
  }
  return found;
}

/** Per station: its busbars and transformers, and the level category it belongs to. */
export function stationParts(elements: Map<string, Equipment>) {
  const stations = new Map<string, { buses: Equipment[]; transformers: Equipment[]; level: Level }>();
  for (const e of elements.values()) {
    if (e.type === 'UA') stations.set(e.id, { buses: [], transformers: [], level: e.voltage === 220 ? '220' : '380' });
  }
  for (const e of elements.values()) {
    const station = e.parent ? stations.get(e.parent) : undefined;
    if (e.type === 'SS') station?.buses.push(e);
    if (e.type === 'TR') station?.transformers.push(e);
  }
  for (const station of stations.values()) {
    const voltages = new Set(station.buses.map((b) => b.voltage));
    if (voltages.has(380) && voltages.has(220)) station.level = '380/220';
  }
  return stations;
}

/** The ids of the groups to take out of the picture. */
export function hiddenIds(elements: Map<string, Equipment>, view: Visibility): string[] {
  const operatorShown = (e: Equipment) => operatorsOf(e).some((o) => !view.hiddenOperators.includes(o));
  const levelShown = (voltage: number | null) => voltage === null || view.levels[voltage === 220 ? '220' : '380'];
  const hidden: string[] = [];
  const lines = new Map<string, Set<number | null>>(); // station -> voltages of the shown circuits ending there
  for (const e of elements.values()) {
    if (e.type !== 'SK') continue;
    if (!levelShown(e.voltage) || !operatorShown(e)) {
      hidden.push(e.id);
      continue;
    }
    for (const station of e.stations) {
      if (!lines.has(station)) lines.set(station, new Set());
      lines.get(station)!.add(e.voltage);
    }
  }
  for (const e of elements.values()) {
    if (
      (e.type === 'SKZ' && ((e.conductor === 'cable' && !view.cable) || (e.conductor === 'overhead' && !view.overhead))) ||
      (e.type === 'VS' && !view.junctions) ||
      (e.type === 'KUE' && !view.transitions)
    ) hidden.push(e.id);
  }
  for (const [id, { buses, transformers, level }] of stationParts(elements)) {
    const own = operatorShown(elements.get(id)!);
    const ends = lines.get(id);
    if (level === '380/220' && view.levels['380/220'] && (own || ends)) {
      if (!view.transformers) hidden.push(...transformers.map((t) => t.id));
      continue;
    }
    const gone = buses.filter((b) => !(levelShown(b.voltage) && (own || ends?.has(b.voltage))));
    const empty = buses.length ? gone.length === buses.length : !(view.levels[level] && (own || ends));
    if (empty) hidden.push(id);
    else {
      // what is left of a coupling station without its coupling has no transformers
      hidden.push(...gone.map((b) => b.id));
      if (level === '380/220' || !view.transformers) hidden.push(...transformers.map((t) => t.id));
    }
  }
  return hidden;
}

const STORE = 'outage-visualisation.visibility.v1';

export function loadVisibility(): Visibility {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE) ?? 'null');
    return saved ? { ...EVERYTHING, ...saved, levels: { ...EVERYTHING.levels, ...saved.levels }, hiddenOperators: [] } : EVERYTHING;
  } catch {
    return EVERYTHING;
  }
}

export function saveVisibility(view: Visibility) {
  try {
    localStorage.setItem(STORE, JSON.stringify(view));
  } catch {
    /* a browser without storage forgets the setting */
  }
}
