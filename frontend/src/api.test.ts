import { afterEach, expect, it, vi } from 'vitest';
import { api, ApiError } from './api';

afterEach(() => vi.unstubAllGlobals());

it.each([404, 405])('explains how to update a running server without the reset endpoint (%s)', async (status) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'Method Not Allowed' }), {
    status, headers: { 'Content-Type': 'application/json' },
  })));
  const error = await api.resetWorkspace().catch((error: unknown) => error);
  expect(error).toBeInstanceOf(ApiError);
  expect(error).toMatchObject({ status });
  expect((error as Error).message).toContain('Close GridHorizon completely');
  expect((error as Error).message).toContain("Reloading the browser page is not enough");
});

it('closes the workspace through the protected reset endpoint', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal('fetch', fetch);
  await expect(api.resetWorkspace()).resolves.toBeUndefined();
  const [path, init] = fetch.mock.calls[0];
  expect(path).toBe('/api/workspace');
  expect(init.method).toBe('DELETE');
  expect(init.headers.get('X-Outage-Visualisation-Client')).toBe('web');
});
