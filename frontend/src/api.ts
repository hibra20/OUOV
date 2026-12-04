import type { DiscussionRequest, ImportReport, MapData, Meeting, Meta, Plan, Scene, ViewFilter } from './types';

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set('X-Outage-Visualisation-Client', 'web');
  const response = await fetch(`/api${path}`, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === 'string' ? body.detail : `Anfrage fehlgeschlagen (${response.status}).`;
    throw new ApiError(response.status, detail);
  }
  return response;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await send(path, init);
  return (response.status === 204 ? undefined : await response.json()) as T;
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
  meta: () => request<Meta>('/meta'),
  map: () => optional<MapData>('/map'),
  plan: () => request<Plan | null>('/plan'),
  uploadMap: (file: File) => upload<MapData>('/map', file),
  uploadPlan: (file: File) => upload<Plan>('/plan', file),
  closePlan: () => request<void>('/plan', { method: 'DELETE' }),
  resetWorkspace: async () => {
    try {
      await request<void>('/workspace', { method: 'DELETE' });
    } catch (error) {
      if (error instanceof ApiError && (error.status === 404 || error.status === 405)) {
        throw new ApiError(error.status, 'Der laufende Server unterstützt den Neustart der Dateiauswahl noch nicht. Bitte GridHorizon vollständig beenden und über das Startprogramm neu öffnen. Ein Neuladen der Browserseite reicht nicht aus. Deine geladenen Daten bleiben erhalten.');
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
