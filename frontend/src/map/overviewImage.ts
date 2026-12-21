import type { MapData } from '../types';
import type { Box } from './viewbox';

const previews = new WeakMap<MapData, Promise<Blob>>();

/** Cache only a small bitmap for each live map. A vector image in the overview
 * otherwise replays the entire drawing when its viewport rectangle changes. */
export function overviewImage(map: MapData, full: Box): Promise<Blob> {
  let pending = previews.get(map);
  if (!pending) {
    pending = rasterize(map.svg, full);
    previews.set(map, pending);
  }
  return pending;
}

async function rasterize(text: string, full: Box): Promise<Blob> {
  const source = new Blob([text], { type: 'image/svg+xml' });
  const url = URL.createObjectURL(source), image = new Image();
  try {
    image.src = url;
    await image.decode();
    const canvas = document.createElement('canvas'), scale = 512 / Math.max(full.w, full.h);
    canvas.width = Math.max(1, Math.round(full.w * scale));
    canvas.height = Math.max(1, Math.round(full.h * scale));
    const context = canvas.getContext('2d');
    if (!context) return source;
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    return await new Promise<Blob>((resolve) => canvas.toBlob((blob) => resolve(blob ?? source), 'image/png'));
  } catch {
    // Keep navigation and the original preview on browsers without SVG decoding/canvas support.
    return source;
  } finally {
    image.src = ''; URL.revokeObjectURL(url);
  }
}
