import type { Plan, PlanNotice } from './types';
import { keep } from './settings';
const KEY = 'gridhorizon.notice-review.v1';
function hash(text: string) {
  let value = 2166136261;
  for (let i = 0; i < text.length; i++) value = Math.imul(value ^ text.charCodeAt(i), 16777619);
  return String(value >>> 0);
}
/** Review marks are personal navigation aids, not changes to the planning records. */
export function reviewKey(plan: Plan, state: string) {
  return hash(JSON.stringify([plan.filename, plan.imported_at, state, plan.measures.map((m) =>
    [m.fs_id, m.id, m.type, m.status, state === 'original' ? m.start : m.myop_start ?? m.start,
      state === 'original' ? m.end : m.myop_end ?? m.end, m.targets.map((t) => t.element_id)])]));
}
export const noticeKey = (hint: PlanNotice) => hash(JSON.stringify([hint.kind, [...hint.measure_ids].sort(), [...hint.element_ids].sort(), hint.start, hint.end, hint.message]));
export function reviewedNotices(key: string): Set<string> {
  try {
    const stored = JSON.parse(localStorage.getItem(KEY) ?? '{}')[key];
    return new Set(Array.isArray(stored) ? stored.filter((v): v is string => typeof v === 'string') : []);
  } catch { return new Set(); }
}
export function saveReviewed(key: string, reviewed: Set<string>) {
  let stored: Record<string, string[]> = {};
  try { const v = JSON.parse(localStorage.getItem(KEY) ?? '{}'); if (v && typeof v === 'object' && !Array.isArray(v)) stored = v; } catch { /* start with this plan */ }
  keep(KEY, JSON.stringify({ ...stored, [key]: [...reviewed] }));
}
