import type { MapData, Meta, Plan, Scene, ViewFilter } from './types';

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
  meta: () => request<Meta>('/meta'),
  map: () => optional<MapData>('/map'),
  plan: () => request<Plan | null>('/plan'),
  uploadMap: (file: File) => upload<MapData>('/map', file),
  uploadPlan: (file: File) => upload<Plan>('/plan', file),
  closePlan: () => request<void>('/plan', { method: 'DELETE' }),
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
