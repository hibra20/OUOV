import { useEffect, useMemo, useRef } from 'react';
import { force } from '../graph/force';
import { arrange, nameOf, phrase, RELATIONS, TYPE_COLOURS, type Point, type View } from '../graph/model';
import type { GraphEdge, GraphNode } from '../types';

const PAINT: Record<number, string> = { 380: '#d62027', 220: '#008a45' };
const OTHER = '#756b5e';
const SLICE = 14; // milliseconds of arranging per frame
const BATCH = 2000; // lines or dots drawn as one path
const CROWDED = 220; // from here on names are left out and a choice is brought close
const EDGE: Partial<Record<GraphEdge['kind'], string>> = { stromkreis: '#d9a3a0', von: '#8a9bb5', nach: '#8a9bb5', betrifft: '#d97706', projekt: '#7c3aed', umfasst: '#a78bfa' };

/** Draws a view; drag to move, wheel to zoom, click to choose. */
export function GraphCanvas({ view, free, byType = false, selected, onSelect }: {
  view: View; free: boolean; byType?: boolean; selected: string | null; onSelect: (key: string | null) => void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const camera = useRef({ x: 0, y: 0, zoom: 1 });
  const state = useRef({ selected, hover: null as string | null });
  state.current.selected = selected;
  const redraw = useRef(() => {});
  const clicked = useRef(false); // the choice was made in the picture itself
  const places = useMemo(() => arrange(view), [view]);

  useEffect(() => {
    const node = canvas.current!;
    const context = node.getContext('2d');
    if (!context) return;
    const keys = view.vertices.map((v) => v.key);
    const number = new Map(keys.map((k, i) => [k, i]));
    const links = view.links.flatMap((l) => {
      const a = number.get(l.a), b = number.get(l.b);
      return a === undefined || b === undefined ? [] : [{ a, b, link: l }];
    });
    let points = Float64Array.from(keys.flatMap((k) => [places.get(k)!.x, places.get(k)!.y]));
    const run = free ? force(points, links.map((l) => [l.a, l.b])) : null;
    if (run) points = run.places;
    let size = { width: 800, height: 500 };
    let moved = false; // once the user moves the view it is no longer fitted

    const fit = () => {
      let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
      for (let i = 0; i < points.length; i += 2) {
        left = Math.min(left, points[i]); right = Math.max(right, points[i]);
        top = Math.min(top, points[i + 1]); bottom = Math.max(bottom, points[i + 1]);
      }
      if (!keys.length) return;
      const zoom = Math.min(4, (size.width - 80) / Math.max(1, right - left), (size.height - 80) / Math.max(1, bottom - top));
      camera.current = { x: (left + right) / 2, y: (top + bottom) / 2, zoom: Math.max(zoom, 1e-4) };
    };
    const screen = (i: number): Point => ({
      x: (points[2 * i] - camera.current.x) * camera.current.zoom + size.width / 2,
      y: (points[2 * i + 1] - camera.current.y) * camera.current.zoom + size.height / 2,
    });
    /** The chosen vertex, the links that belong to the choice and the vertices at their ends. */
    const choice = () => {
      const wanted = state.current.selected;
      const chosen = wanted === null ? -1 : number.get(wanted) ?? -1;
      const strong = new Set<number>(), joined = new Set<number>();
      if (wanted !== null) {
        links.forEach(({ a, b, link }, n) => {
          if (a === chosen || b === chosen || link.via === wanted || link.circuit === wanted) {
            strong.add(n); joined.add(a); joined.add(b);
          }
        });
      }
      joined.delete(chosen);
      return { chosen, strong, joined };
    };
    const draw = () => {
      const ratio = window.devicePixelRatio || 1;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, size.width, size.height);
      const { chosen, strong, joined } = choice();
      const focused = chosen >= 0 || strong.size > 0;
      const at = keys.map((_, i) => screen(i));

      // links of one look are stroked together: tens of thousands of single strokes stall the page
      const looks = new Map<string, { colour: string; dashed: boolean; near: boolean; ends: number[] }>();
      links.forEach(({ a, b, link }, n) => {
        const colour = link.kind === 'teil' ? '#c4b5a2' : byType ? EDGE[link.kind as GraphEdge['kind']] ?? OTHER : PAINT[link.voltage ?? 0] ?? OTHER;
        const dashed = link.kind === 'stromkreis', near = strong.has(n);
        const name = `${colour} ${dashed} ${near}`;
        let look = looks.get(name);
        if (!look) looks.set(name, look = { colour, dashed, near, ends: [] });
        look.ends.push(a, b);
      });
      // what belongs to the choice lies on top, the rest steps back
      for (const { colour, dashed, near, ends } of [...looks.values()].sort((p, q) => Number(p.near) - Number(q.near))) {
        context.globalAlpha = focused && !near ? 0.22 : 1;
        context.strokeStyle = colour;
        context.lineWidth = near ? 3.5 : 1.3;
        context.setLineDash(dashed ? [4, 4] : []);
        for (let from = 0; from < ends.length; from += 2 * BATCH) {
          context.beginPath();
          for (let i = from; i < Math.min(ends.length, from + 2 * BATCH); i += 2) {
            const a = at[ends[i]], b = at[ends[i + 1]];
            context.moveTo(a.x, a.y); context.lineTo(b.x, b.y);
          }
          context.stroke();
        }
      }
      context.setLineDash([]);

      const visible: number[] = [];
      at.forEach((p, i) => { if (p.x > -40 && p.y > -40 && p.x < size.width + 40 && p.y < size.height + 40) visible.push(i); });
      // so many in the picture that full dots would cover each other and every link: draw them smaller
      const crowded = Math.min(1, Math.max(0.25, Math.sqrt(1500 / visible.length)));
      const sizeOf = (i: number) => {
        const type = view.vertices[i].node.type;
        return type === 'UA' || type === 'PROJECT' ? 7 : view.vertices[i].key.startsWith('plan:') ? 6 : 4.5;
      };
      const radiusOf = (i: number) => sizeOf(i) * (i === chosen ? 1.5 : joined.has(i) ? 1 : crowded);
      const colourOf = (item: GraphNode) => (byType ? TYPE_COLOURS[item.type ?? ''] : PAINT[item.voltage ?? 0]) ?? OTHER;
      const dot = (i: number) => {
        const item = view.vertices[i].node, p = at[i];
        context.setLineDash(item.state === 'fehlt' ? [3, 2] : []);
        context.beginPath(); context.arc(p.x, p.y, radiusOf(i), 0, 2 * Math.PI);
        context.fillStyle = item.state === 'fehlt' ? '#faf9f7' : colourOf(item);
        context.fill();
        if (item.state !== 'ok' || i === chosen) {
          context.strokeStyle = i === chosen ? '#252523' : item.state === 'fehlt' ? '#8f5a14' : '#f59e0b';
          context.lineWidth = 2.5; context.stroke();
        }
      };
      const plain = new Map<string, number[]>();
      const single: number[] = [];
      for (const i of visible) {
        if (i === chosen || joined.has(i)) continue;
        const item = view.vertices[i].node;
        if (item.state !== 'ok') { single.push(i); continue; }
        const colour = colourOf(item);
        const list = plain.get(colour);
        if (list) list.push(i); else plain.set(colour, [i]);
      }
      context.globalAlpha = focused ? 0.4 : 1;
      for (const [colour, list] of plain) {
        context.fillStyle = colour;
        for (let from = 0; from < list.length; from += BATCH) {
          context.beginPath();
          for (const i of list.slice(from, from + BATCH)) {
            const p = at[i], radius = radiusOf(i);
            context.moveTo(p.x + radius, p.y); context.arc(p.x, p.y, radius, 0, 2 * Math.PI);
          }
          context.fill();
        }
      }
      single.forEach(dot);
      context.globalAlpha = 1;
      for (const i of joined) dot(i);
      if (chosen >= 0) {
        const p = at[chosen];
        context.setLineDash([]);
        context.beginPath(); context.arc(p.x, p.y, radiusOf(chosen) + 6, 0, 2 * Math.PI);
        context.strokeStyle = '#252523'; context.lineWidth = 1.5; context.stroke();
        dot(chosen);
      }
      context.setLineDash([]);

      context.font = '11px Manrope, Arial, sans-serif';
      context.fillStyle = '#252523';
      // a name that would lie over another waits for zooming in or pointing at it; the choice always says its own
      const hovered = state.current.hover === null ? undefined : number.get(state.current.hover);
      const asked = [chosen, hovered ?? -1].filter((i) => i >= 0);
      const weight = (i: number) => joined.has(i) ? 0 : sizeOf(i) >= 6 ? 1 : 2;
      const others = [...(visible.length <= CROWDED ? visible : joined.size <= 60 ? joined : [])].sort((a, b) => weight(a) - weight(b));
      const taken: { left: number; right: number; y: number }[] = [];
      for (const i of new Set([...asked, ...others])) {
        const text = nameOf(view.vertices[i].node), left = at[i].x + radiusOf(i) + 3, y = at[i].y + 3.5;
        const right = left + text.length * 5.8; // about the width of a letter at this size
        if (!asked.includes(i) && taken.some((t) => left < t.right && right > t.left && Math.abs(y - t.y) < 12)) continue;
        taken.push({ left, right, y });
        context.fillText(text, left, y);
      }
      // as in a graph database: the relations of the choice say what they are
      if (byType && strong.size <= 30) {
        context.fillStyle = '#756b5e';
        context.font = '9.5px Manrope, Arial, sans-serif';
        for (const n of strong) {
          const { a, b, link } = links[n];
          const kind = link.kind as GraphEdge['kind'];
          if (kind in RELATIONS) context.fillText(phrase(kind), (at[a].x + at[b].x) / 2 + 4, (at[a].y + at[b].y) / 2 - 2);
        }
      }
    };
    /** Shows the choice together with what it is joined to. */
    const close = () => {
      const { chosen, joined } = choice();
      if (chosen < 0) return;
      const extent = (items: Iterable<number>) => {
        let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
        for (const i of items) {
          left = Math.min(left, points[2 * i]); right = Math.max(right, points[2 * i]);
          top = Math.min(top, points[2 * i + 1]); bottom = Math.max(bottom, points[2 * i + 1]);
        }
        return { left, top, right, bottom };
      };
      const whole = extent(keys.keys()), near = extent([chosen, ...joined]);
      const least = Math.max(whole.right - whole.left, whole.bottom - whole.top, 1) / 12; // not closer than this
      // the choice stays in the middle
      const x = points[2 * chosen], y = points[2 * chosen + 1];
      const width = Math.max(least, 2 * Math.max(x - near.left, near.right - x));
      const height = Math.max(least * 0.6, 2 * Math.max(y - near.top, near.bottom - y));
      const zoom = Math.min(4, (size.width - 80) / width, (size.height - 80) / height);
      camera.current = { x, y, zoom: Math.max(zoom, 1e-4) };
    };
    let follow = false; // while arranging, a choice brought close is kept in view
    const resize = () => {
      const box = node.getBoundingClientRect();
      size = { width: box.width || 800, height: box.height || 500 };
      const ratio = window.devicePixelRatio || 1;
      node.width = Math.round(size.width * ratio); node.height = Math.round(size.height * ratio);
      if (!moved) fit();
      draw();
    };
    const hit = (x: number, y: number) => {
      let best: string | null = null, nearest = 14 * 14;
      keys.forEach((key, i) => {
        const p = screen(i), d = (p.x - x) ** 2 + (p.y - y) ** 2;
        if (d < nearest) { nearest = d; best = key; }
      });
      return best;
    };
    const point = (e: MouseEvent) => { const box = node.getBoundingClientRect(); return { x: e.clientX - box.left, y: e.clientY - box.top }; };
    let drag: { x: number; y: number; far: boolean } | null = null;
    const down = (e: PointerEvent) => { drag = { ...point(e), far: false }; node.setPointerCapture?.(e.pointerId); };
    const move = (e: PointerEvent) => {
      const p = point(e);
      if (drag) {
        if (!drag.far && Math.hypot(p.x - drag.x, p.y - drag.y) < 4) return;
        moved = true; follow = false;
        camera.current.x -= (p.x - drag.x) / camera.current.zoom;
        camera.current.y -= (p.y - drag.y) / camera.current.zoom;
        drag = { ...p, far: true };
        draw();
      } else {
        const over = hit(p.x, p.y);
        if (over !== state.current.hover) { state.current.hover = over; node.style.cursor = over ? 'pointer' : 'grab'; draw(); }
      }
    };
    const up = (e: PointerEvent) => {
      if (drag && !drag.far) {
        const p = point(e), key = hit(p.x, p.y);
        if (key !== state.current.selected) { clicked.current = true; follow = false; onSelect(key); }
      }
      drag = null;
    };
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      moved = true; follow = false;
      const p = point(e), c = camera.current;
      const zoom = Math.min(40, Math.max(1e-4, c.zoom * Math.exp(-e.deltaY * 0.0015)));
      c.x += (p.x - size.width / 2) * (1 / c.zoom - 1 / zoom);
      c.y += (p.y - size.height / 2) * (1 / c.zoom - 1 / zoom);
      c.zoom = zoom;
      draw();
    };
    node.addEventListener('pointerdown', down); node.addEventListener('pointermove', move);
    node.addEventListener('pointerup', up); node.addEventListener('wheel', wheel, { passive: false });
    redraw.current = () => {
      // a vertex chosen elsewhere is brought into view
      const i = state.current.selected === null ? undefined : number.get(state.current.selected);
      if (!clicked.current) {
        follow = false;
        if (i !== undefined) {
          const p = screen(i);
          if (keys.length > CROWDED) { moved = true; follow = true; close(); }
          else if (p.x < 20 || p.y < 20 || p.x > size.width - 20 || p.y > size.height - 20) { moved = true; camera.current.x = points[2 * i]; camera.current.y = points[2 * i + 1]; }
        }
      }
      clicked.current = false;
      draw();
    };
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(resize);
    observer?.observe(node);
    resize();
    let frame = 0;
    const animate = () => {
      const end = performance.now() + SLICE;
      let more = true;
      while (more && performance.now() < end) more = run!.step();
      if (!moved) fit();
      else if (follow) close();
      draw();
      if (more) frame = requestAnimationFrame(animate);
    };
    if (run) frame = requestAnimationFrame(animate);
    return () => {
      cancelAnimationFrame(frame); observer?.disconnect();
      node.removeEventListener('pointerdown', down); node.removeEventListener('pointermove', move);
      node.removeEventListener('pointerup', up); node.removeEventListener('wheel', wheel);
      redraw.current = () => {};
    };
  }, [view, free, byType, places, onSelect]);

  useEffect(() => redraw.current(), [selected]);

  return <canvas ref={canvas} className="graph-canvas" aria-label={`Graph mit ${view.vertices.length} Knoten und ${view.links.length} Verbindungen`} />;
}
