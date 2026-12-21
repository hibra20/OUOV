import { useEffect, useRef, useState } from 'react';
import type { MapData } from '../types';
import { fullView, showBox } from '../map/interaction';
import { viewBoxOf } from '../map/mapScene';
import { toMap } from '../map/viewbox';
import { overviewImage } from '../map/overviewImage';
import { motionFor } from '../map/motion';

/** The overview uses a cached bitmap; moving the viewport updates only its rectangle. */
export function MapOverview({ map, svgRef, ready, onNavigate }: {
  map: MapData; svgRef: React.RefObject<SVGSVGElement | null>; ready: number; onNavigate: () => void;
}) {
  const [open, setOpen] = useState(true);
  const preview = useRef<SVGSVGElement>(null), image = useRef<SVGImageElement>(null), viewport = useRef<SVGRectElement>(null);
  const navigate = useRef(onNavigate);
  useEffect(() => { navigate.current = onNavigate; }, [onNavigate]);
  useEffect(() => {
    const main = svgRef.current, mini = preview.current;
    if (!main || !mini || !open) return;
    const full = fullView(main);
    mini.setAttribute('viewBox', `${full.x} ${full.y} ${full.w} ${full.h}`);
    for (const [k, value] of Object.entries({ x: full.x, y: full.y, width: full.w, height: full.h })) image.current!.setAttribute(k, String(value));
    const update = () => {
      const box = viewBoxOf(main), rect = viewport.current!;
      for (const [k, v] of Object.entries({ x: box.x, y: box.y, width: box.w, height: box.h })) rect.setAttribute(k, String(v));
    };
    update(); main.addEventListener('map-viewport', update);
    let url: string | null = null, disposed = false;
    const load = async () => {
      const bitmap = await overviewImage(map, full);
      if (disposed) return;
      url = URL.createObjectURL(bitmap);
      image.current!.setAttribute('href', url);
    };
    const idle = typeof requestIdleCallback === 'function' ? requestIdleCallback(load, { timeout: 1000 }) : window.setTimeout(load, 0);
    let frame = 0, point: { x: number; y: number } | null = null, dragging = false;
    let bounds: DOMRect;
    const motion = motionFor(main);
    const jump = () => {
      frame = 0;
      if (!point) return;
      // Dragging on past the edge stops there instead of leaving the network behind.
      const px = Math.min(Math.max(point.x, bounds.left), bounds.left + bounds.width), py = Math.min(Math.max(point.y, bounds.top), bounds.top + bounds.height);
      const [x, y] = toMap(full, bounds, px, py), box = viewBoxOf(main);
      const target = { ...box, x: x - box.w / 2, y: y - box.h / 2 };
      if (motion) motion.preview(target, true); else showBox(main, target);
    };
    const move = (event: PointerEvent) => {
      if (!dragging) return;
      point = { x: event.clientX, y: event.clientY };
      if (!frame) frame = requestAnimationFrame(jump);
    };
    const down = (event: PointerEvent) => {
      if (event.button !== 0) return;
      navigate.current();
      bounds = mini.getBoundingClientRect();
      dragging = true; mini.setPointerCapture?.(event.pointerId); move(event);
    };
    const up = (event: PointerEvent) => {
      if (!dragging) return;
      point = { x: event.clientX, y: event.clientY }; cancelAnimationFrame(frame); jump(); dragging = false; motion?.settle();
    };
    const cancel = () => { if (!dragging) return; dragging = false; point = null; cancelAnimationFrame(frame); frame = 0; motion?.settle(); };
    const key = (event: KeyboardEvent) => {
      const box = viewBoxOf(main);
      const directions: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
      if (event.key !== 'Home' && !directions[event.key]) return;
      event.preventDefault(); navigate.current();
      const [dx, dy] = directions[event.key] ?? [0, 0];
      const target = event.key === 'Home' ? full : { ...box, x: box.x + dx * box.w / 10, y: box.y + dy * box.h / 10 };
      if (motion) motion.preview(target); else showBox(main, target);
    };
    mini.addEventListener('pointerdown', down); mini.addEventListener('pointermove', move); mini.addEventListener('pointerup', up);
    mini.addEventListener('pointercancel', cancel); mini.addEventListener('lostpointercapture', cancel); mini.addEventListener('keydown', key);
    return () => {
      disposed = true; cancel();
      if (typeof cancelIdleCallback === 'function') cancelIdleCallback(idle); else clearTimeout(idle);
      if (url) URL.revokeObjectURL(url);
      main.removeEventListener('map-viewport', update);
      mini.removeEventListener('pointerdown', down); mini.removeEventListener('pointermove', move); mini.removeEventListener('pointerup', up);
      mini.removeEventListener('pointercancel', cancel); mini.removeEventListener('lostpointercapture', cancel); mini.removeEventListener('keydown', key);
    };
  }, [map, svgRef, ready, open]);
  return <div className="map-overview">
    <button aria-expanded={open} onClick={() => setOpen((v) => !v)}>{open ? 'Hide overview' : 'Overview'}</button>
    <svg ref={preview} style={{ display: open ? undefined : 'none' }} aria-hidden={!open} role="img" tabIndex={open ? 0 : -1} aria-label="Network overview"
      aria-description="Click or drag to move the map. Arrow keys move the viewport; Home fits the entire network.">
      <image ref={image} preserveAspectRatio="none" />
      <rect ref={viewport} fill="rgb(3 105 161 / 12%)" stroke="#0369A1" strokeWidth="2" vectorEffect="non-scaling-stroke" />
    </svg>
  </div>;
}
