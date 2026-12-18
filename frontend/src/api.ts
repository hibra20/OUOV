import type { DiscussionRequest, EditorView, EditResult, GraphData, ImportReport, MapData, Meeting, Meta, Plan, PlanChanges, Scene, Tables, ViewFilter } from './types';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

const SESSION = 'gridhorizon.session';

const watchers = new Set<(reason: string) => void>();

/** Called with the reason when the program no longer accepts this page. */
export function onSessionLost(watch: (reason: string) => void): () => void {
  watchers.add(watch);
  return () => { watchers.delete(watch); };
}

/**
 * The entry address ends with a token after "#". It is kept for this origin only (a cookie
 * would also go to other ports of this computer) and taken out of the address at once.
 */
export function takeSession() {
  const found = /^#session=([\w-]+)$/.exec(window.location.hash);
  if (!found) return;
  try {
    localStorage.setItem(SESSION, found[1]);
  } catch {
    return; // the address stays, so that a reload still works
  }
  window.history.replaceState(null, '', window.location.pathname + window.location.search);
}

function session(): string | null {
  try {
    return localStorage.getItem(SESSION);
  } catch {
    return /^#session=([\w-]+)$/.exec(window.location.hash)?.[1] ?? null;
  }
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set('X-Outage-Visualisation-Client', 'web');
  const token = session();
  if (token) headers.set('X-Outage-Visualisation-Session', token);
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError(0, "The application is not responding. Is GridHorizon still running? If necessary, reopen it using the launcher.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === 'string' ? body.detail : `Request failed (${response.status}).`;
    if (response.status === 401) watchers.forEach((watch) => watch(detail));
    throw new ApiError(response.status, detail);
  }
  return response;
}

/** A long text that several places of an answer share is sent once (shared_texts.py). */
function parsed(body: string): unknown {
  if (!body.startsWith('{"$texts":')) return JSON.parse(body);
  let texts: string[] | undefined; // the first thing read, so it is there for all that follows
  const whole = JSON.parse(body, (key, value) => {
    if (!texts && key === '$texts') texts = value;
    else if (texts && typeof value?.$t === 'number') return texts[value.$t];
    return value;
  });
  return whole.$data;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await send(path, init);
  return (response.status === 204 ? undefined : parsed(await response.text())) as T;
}

/** The loaded map, or null if there is none yet. */
async function optional<T>(path: string): Promise<T | null> {
  try {
    return await request<T>(path);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

function upload<T>(path: string, file: File): Promise<T> {
  const body = new FormData();
  body.append('file', file);
  return request<T>(path, { method: 'POST', body });
}

export const api = {
  validateImport: (kind: 'map' | 'plan', file: File, signal: AbortSignal) => {
    const body = new FormData(); body.append('file', file);
    return request<ImportReport>(`/imports/validate/${kind}`, { method: 'POST', body, signal });
  },
  applyImport: (id: string) => request<{ kind: 'map' | 'plan'; map: MapData; plan: Plan | null }>(`/imports/${id}/apply`, { method: 'POST' }),
  discardImport: (id: string) => request<void>(`/imports/${id}`, { method: 'DELETE' }),
  exportPlan: () => send('/plan.xlsx').then((r) => r.blob()),
  startMeeting: (meeting: Omit<Meeting, 'id' | 'ended_at'>) => request<Plan>('/myop/meetings', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(meeting),
  }),
  endMeeting: (id: string) => request<Plan>(`/myop/meetings/${encodeURIComponent(id)}/end`, { method: 'POST' }),
  discuss: (entry: DiscussionRequest) => request<Plan>('/myop/discussion', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(entry),
  }),
  rowOrder: (fs_ids: string[]) => request<Plan>('/myop/order', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ fs_ids }),
  }),
  planTable: () => request<Tables>('/plan/table'),
  fileTable: (file: File) => upload<Tables>('/table', file),
  mapGraph: () => request<GraphData>('/map/graph'),
  fileGraph: (file: File) => upload<GraphData>('/graph', file),
  planGraph: () => request<GraphData>('/plan/graph'),
  filePlanGraph: (file: File) => upload<GraphData>('/plan/graph', file),
  planEditor: () => request<EditorView>('/plan/editor'),
  editPlan: (changes: PlanChanges) => request<EditResult>('/plan/edit', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(changes),
  }),
  meta: () => request<Meta>('/meta'),
  settings: () => request<Record<string, string>>('/settings'),
  saveSettings: (changes: Record<string, string>) => request<void>('/settings', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(changes), keepalive: true,
  }),
  map: () => optional<MapData>('/map'),
  plan: () => request<Plan | null>('/plan'),
  planVersions: () => request<import('./types').PlanVersion[]>('/plan/versions'),
  planNotices: (state: string) => request<{ hints: import('./types').PlanNotice[]; version: number }>(`/plan/notices?planning_state=${state}`),
  comparePlan: (file: File, state: string) => upload<import('./types').PlanComparison>(`/plan/compare?planning_state=${state}`, file),
  compareVersion: (id: string, state: string) => request<import('./types').PlanComparison>(`/plan/versions/${encodeURIComponent(id)}/compare?planning_state=${state}`),
  uploadMap: (file: File) => upload<MapData>('/map', file),
  uploadPlan: (file: File) => upload<Plan>('/plan', file),
  closePlan: () => request<void>('/plan', { method: 'DELETE' }),
  resetWorkspace: async () => {
    try {
      await request<void>('/workspace', { method: 'DELETE' });
    } catch (error) {
      if (error instanceof ApiError && (error.status === 404 || error.status === 405)) {
        throw new ApiError(error.status, "The running server does not support restarting file selection. Close GridHorizon completely and reopen it using the launcher. Reloading the browser page is not enough. Your loaded data will be retained.");
      }
      throw error;
    }
  },
  demo: () => request<MapData>('/demo', { method: 'POST' }),
  template: () => send('/template.xlsx').then((response) => response.blob()),
  save: (name: string, content: Blob) =>
    request<{ saved: boolean }>(`/save?name=${encodeURIComponent(name)}`, { method: 'POST', body: content }),
  scene: (view: ViewFilter, signal: AbortSignal) =>
    request<Scene>('/scene', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(view),
      signal,
    }),
};
