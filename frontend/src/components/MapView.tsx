import { useEffect, useRef, useState } from 'react';
import { applyScene, boundsOf, byId, createMap, drawSelection, equipmentAt, viewBoxOf, type DrawOptions } from '../map/mapScene';
import { around, scaleOf, toMap, zoomAt, type Box } from '../map/viewbox';
import type { Equipment, MapData, Scene } from '../types';
import { hoverInfo } from '../map/hover';

export interface Focus {
  ids: string[];
  nonce: number;
}

interface Props {
  map: MapData;
  caption: string; // second line under the map title: the plan
  elements: Map<string, Equipment>;
  scene: Scene | null;
  drawing: DrawOptions;
  selected: string | null;
  focus: Focus | null;
  onSelect: (id: string | null) => void;
  svgRef: React.RefObject<SVGSVGElement | null>;
  children?: React.ReactNode; // controls that lie on the map
}

const RING_OFFSETS: [number, number][] = [[0, 0], ...[4, 9].flatMap((r) =>
  Array.from({ length: 8 }, (_, i): [number, number] => [r * Math.cos((i * Math.PI) / 4), r * Math.sin((i * Math.PI) / 4)]))];

/** What a pointer position means: thin lines also count when they are a few pixels away. */
function pick(svg: SVGSVGElement, x: number, y: number): string | null {
  for (const [dx, dy] of RING_OFFSETS) {
    const id = equipmentAt(svg, document.elementFromPoint(x + dx, y + dy));
    if (id) return id;
  }
  return null;
}

/** A branch stands for its leg or circuit; those are what a measure usually means. */
export function selectable(elements: Map<string, Equipment>, id: string): string | null {
  const element = elements.get(id);
  if (!element) return null;
  return element.type === 'SKZ' && element.parent ? element.parent : id;
}

export function MapView({ map, caption, elements, scene, drawing, selected, focus, onSelect, svgRef, children }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<{ name: string; detail: string; x: number; y: number } | null>(null);
  const [ready, setReady] = useState(0);

  const show = (box: Box) => svgRef.current?.setAttribute('viewBox', `${box.x} ${box.y} ${box.w} ${box.h}`);
  const full = (): Box => {
    const [x, y, w, h] = svgRef.current!.getAttribute('data-full-view')!.split(/[\s,]+/).map(Number);
    return { x, y, w, h };
  };
  const zoom = (factor: number, clientX?: number, clientY?: number) => {
    const svg = svgRef.current!;
    const screen = svg.getBoundingClientRect();
    const box = viewBoxOf(svg);
    const at = toMap(box, screen, clientX ?? screen.left + screen.width / 2, clientY ?? screen.top + screen.height / 2);
    show(zoomAt(box, at, factor, full()));
  };

  useEffect(() => {
    const svg = createMap(map.svg);
    host.current!.replaceChildren(svg);
    svgRef.current = svg;
    setHover(null);
    setReady((n) => n + 1);
    let drag: { x: number; y: number; box: Box; moved: boolean } | null = null;
    const wheel = (event: WheelEvent) => {
      event.preventDefault();
      zoom(Math.exp(event.deltaY * 0.0015), event.clientX, event.clientY);
    };
    const down = (event: PointerEvent) => {
      if (event.button !== 0) return;
      setHover(null);
      drag = { x: event.clientX, y: event.clientY, box: viewBoxOf(svg), moved: false };
      svg.setPointerCapture(event.pointerId);
    };
    const move = (event: PointerEvent) => {
      if (!drag) {
        const id = equipmentAt(svg, event.target as Element) ?? pick(svg, event.clientX, event.clientY);
        const info = id ? hoverInfo(elements, id) : null;
        const box = host.current!.getBoundingClientRect();
        setHover(info ? { ...info, x: Math.max(12, Math.min(event.clientX - box.left + 16, box.width - 304)),
          y: Math.max(12, Math.min(event.clientY - box.top + 16, box.height - 90)) } : null);
        return;
      }
      const dx = event.clientX - drag.x;
      const dy = event.clientY - drag.y;
      drag.moved ||= Math.hypot(dx, dy) > 4;
      if (!drag.moved) return;
      const scale = scaleOf(drag.box, svg.getBoundingClientRect());
      show({ ...drag.box, x: drag.box.x - dx / scale, y: drag.box.y - dy / scale });
    };
    const up = (event: PointerEvent) => {
      if (drag && !drag.moved) {
        const id = pick(svg, event.clientX, event.clientY);
        onSelect(id ? selectable(elements, id) : null);
      }
      drag = null;
    };
    svg.addEventListener('wheel', wheel, { passive: false });
    svg.addEventListener('pointerdown', down);
    svg.addEventListener('pointermove', move);
    svg.addEventListener('pointerleave', () => setHover(null));
    svg.addEventListener('pointerup', up);
    svg.addEventListener('pointercancel', () => (drag = null));
    return () => {
      svg.remove();
      svgRef.current = null;
    };
    // the handlers only use refs and state setters; a new map builds a new element
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, elements]);

  useEffect(() => {
    if (svgRef.current) applyScene(svgRef.current, scene, drawing);
  }, [ready, scene, drawing, svgRef]);

  useEffect(() => {
    if (svgRef.current) drawSelection(svgRef.current, selected && byId(svgRef.current, selected) ? selected : null);
  }, [ready, selected, svgRef, scene, drawing]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg || !focus) return;
    const box = boundsOf(svg, focus.ids);
    if (box) show(around(box, 700 * (map.line_width / 3)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus]);

  return (
    <div className="map" data-tour="map">
      <div className="map-canvas" ref={host} title="Ziehen verschiebt, Mausrad zoomt, Klick wählt aus" />
      <div className="map-tools" role="toolbar" aria-label="Kartenausschnitt">
        <button onClick={() => zoom(0.7)} aria-label="Vergrößern">+</button>
        <button onClick={() => zoom(1 / 0.7)} aria-label="Verkleinern">−</button>
        <button onClick={() => show(full())}>Ganze Karte</button>
      </div>
      <div className="map-caption"><b>{map.title}</b><small>{caption}</small></div>
      {hover && <div className="map-tooltip" role="tooltip" style={{ left: hover.x, top: hover.y }}><b>{hover.name}</b><small>{hover.detail}</small></div>}
      {children}
    </div>
  );
}
