export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

// The logical viewport remains available while a gesture moves a composited surface.
export const movingViewport = new WeakMap<Element, Box>();

interface Size {
  left: number;
  top: number;
  width: number;
  height: number;
}

/** Screen pixels per map unit of a viewBox shown with `xMidYMid meet`. */
export function scaleOf(box: Box, screen: Size): number {
  return Math.min(screen.width / box.w, screen.height / box.h) || 1;
}

export function toMap(box: Box, screen: Size, clientX: number, clientY: number): [number, number] {
  const scale = scaleOf(box, screen);
  return [
    box.x + box.w / 2 + (clientX - screen.left - screen.width / 2) / scale,
    box.y + box.h / 2 + (clientY - screen.top - screen.height / 2) / scale,
  ];
}

/** Zoom by `factor` (< 1 closes in) keeping the map point `at` under the pointer. */
export function zoomAt(box: Box, at: [number, number], factor: number, full: Box): Box {
  const width = Math.min(Math.max(box.w * factor, full.w / 60), full.w * 2);
  const f = width / box.w;
  return { x: at[0] - (at[0] - box.x) * f, y: at[1] - (at[1] - box.y) * f, w: width, h: box.h * f };
}

/** The view that shows `target` with room around it, never closer than `minimum` wide. */
export function around(target: Box, minimum: number): Box {
  const w = Math.max(target.w * 1.5, minimum);
  const h = Math.max(target.h * 1.5, minimum * 0.6);
  return { x: target.x + target.w / 2 - w / 2, y: target.y + target.h / 2 - h / 2, w, h };
}
