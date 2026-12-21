import { afterEach, expect, it, vi } from 'vitest';
import { overviewImage } from './overviewImage';
import type { MapData } from '../types';

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });
it('rasterizes once per map, caps bitmap dimensions and releases the source URL', async () => {
  const create = vi.fn(() => 'blob:source'), revoke = vi.fn(), decode = vi.fn(async () => {}), draw = vi.fn();
  vi.stubGlobal('URL', { createObjectURL: create, revokeObjectURL: revoke });
  vi.stubGlobal('Image', class { src = ''; decode = decode; });
  const bitmap = new Blob(['pixels'], { type: 'image/png' });
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage: draw } as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (this: HTMLCanvasElement, done) {
    expect(this.width).toBe(512); expect(this.height).toBe(256); done(bitmap);
  });
  const map = { svg: '<svg/>' } as MapData, full = { x: 0, y: 0, w: 1000, h: 500 };
  const a = overviewImage(map, full), b = overviewImage(map, full);
  expect(a).toBe(b); expect(await a).toBe(bitmap);
  expect(draw).toHaveBeenCalledOnce(); expect(decode).toHaveBeenCalledOnce();
  expect(revoke).toHaveBeenCalledWith('blob:source');
});
it('retains the original image as a fallback when SVG decoding fails', async () => {
  const revoke = vi.fn();
  vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:fallback'), revokeObjectURL: revoke });
  vi.stubGlobal('Image', class { src = ''; async decode() { throw new Error('decode unavailable'); } });
  const blob = await overviewImage({ svg: '<svg/>' } as MapData, { x: 0, y: 0, w: 10, h: 10 });
  expect(blob.type).toBe('image/svg+xml'); expect(revoke).toHaveBeenCalledWith('blob:fallback');
});
