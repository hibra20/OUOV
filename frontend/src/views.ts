import type { MapData, ViewFilter } from './types';
import type { Visibility } from './map/visibility';
import type { Box } from './map/viewbox';
import { keep } from './settings';

const KEY = 'gridhorizon.views.v1';
export interface SavedView {
  id: string; name: string; map: string; box: Box;
  filter: ViewFilter; visibility: Visibility; ghost: boolean; hidden: string[];
}
const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every((s) => typeof s === 'string');
const nullableStrings = (v: unknown) => v === null || strings(v);
const day = (v: unknown) => v === null || typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v)
  && Number.isFinite(Date.parse(v)) && new Date(v).toISOString().slice(0, 10) === v;

export function validBox(v: unknown): v is Box {
  return object(v) && ['x', 'y', 'w', 'h'].every((k) => typeof v[k] === 'number' && Number.isFinite(v[k])) && Number(v.w) > 0 && Number(v.h) > 0;
}
function valid(v: unknown): v is SavedView {
  if (!object(v) || !['id', 'name', 'map'].every((k) => typeof v[k] === 'string' && v[k]) || !validBox(v.box)
    || !strings(v.hidden) || typeof v.ghost !== 'boolean' || !object(v.filter) || !object(v.visibility)) return false;
  const f = v.filter, s = v.visibility;
  return day(f.start) && day(f.end) && (!f.start || !f.end || String(f.start) <= String(f.end))
    && ['massnahmen', 'netzstand'].includes(String(f.mode)) && ['myop', 'original'].includes(String(f.planning_state))
    && strings(f.kinds) && f.kinds.every((k) => ['FS', 'ABN', 'IBN', 'PROJECT'].includes(k))
    && strings(f.statuses) && nullableStrings(f.projects) && nullableStrings(f.operators)
    && object(s.levels) && ['380', '380/220', '220'].every((k) => typeof (s.levels as Record<string, unknown>)[k] === 'boolean')
    && ['overhead', 'cable', 'transformers', 'junctions', 'transitions', 'stationNames', 'lineNames'].every((k) => typeof s[k] === 'boolean')
    && strings(s.hiddenOperators);
}
/** A map's geometry and identifiers define where a saved viewport belongs. */
export function mapKey(map: MapData): string {
  let hash = 2166136261;
  for (let i = 0; i < map.svg.length; i++) hash = Math.imul(hash ^ map.svg.charCodeAt(i), 16777619);
  return `${map.schema_id}:${map.svg.length}:${hash >>> 0}`;
}
export function loadViews(): SavedView[] {
  try {
    const stored = JSON.parse(localStorage.getItem(KEY) ?? 'null');
    return object(stored) && stored.version === 1 && Array.isArray(stored.views) ? stored.views.filter(valid) : [];
  } catch { return []; }
}
export function saveViews(views: SavedView[]) { keep(KEY, JSON.stringify({ version: 1, views })); }
