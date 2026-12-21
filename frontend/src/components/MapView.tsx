import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { applyScene, setMapNames, boundsOf, byId, createMap, drawComparison, drawContext, drawSelection, type ChangeMark, type DrawOptions } from '../map/mapScene';
import { around, type Box } from '../map/viewbox';
import type { Equipment, MapData, Scene } from '../types';
import { hoverInfo } from '../map/hover';
import { mapInteraction, showBox, type Choices } from '../map/interaction';
import { MapOverview } from './MapOverview';

export { selectable } from '../map/picking';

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
  stationNames: boolean;
  lineNames: boolean;
  onToggleNames: () => void;
  selected: string | null;
  focus: Focus | null;
  viewport?: { box: Box; nonce: number } | null;
  context?: ReadonlySet<string> | null;
  changes?: ChangeMark[];
  onSelect: (id: string | null) => void;
  svgRef: React.RefObject<SVGSVGElement | null>;
  children?: React.ReactNode; // controls that lie on the map
}

export function MapView({ map, caption, elements, scene, drawing, stationNames, lineNames, onToggleNames, selected, focus, viewport, context, changes, onSelect, svgRef, children }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const tooltip = useRef<HTMLDivElement>(null);
  const interaction = useRef<ReturnType<typeof mapInteraction> | null>(null);
  const [choices, setChoices] = useState<Choices | null>(null);
  const [ready, setReady] = useState(0);
  const namesState = stationNames === lineNames ? stationNames : 'mixed';
  const select = useEffectEvent((id: string | null) => onSelect(id));
  useEffect(() => {
    const svg = createMap(map.svg);
    const surface = document.createElement('div');
    surface.className = 'map-surface'; surface.appendChild(svg);
    host.current!.replaceChildren(surface);
    svgRef.current = svg;
    svg.setAttribute('tabindex', '0');
    svg.setAttribute('aria-label', 'Network map');
    svg.setAttribute('aria-description', 'Drag to pan, scroll to zoom, click to select. Overlapping equipment opens a selection list.');
    const complex = elements.size >= 2000 || map.svg.length >= 500_000;
    const controls = mapInteraction(svg, host.current!, tooltip.current!, elements, select, setChoices, surface, complex);
    interaction.current = controls;
    setReady((n) => n + 1);
    return () => {
      controls.destroy();
      interaction.current = null;
      surface.remove();
      svgRef.current = null;
    };
    // the handlers only use refs and state setters; a new map builds a new element
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, elements]);

  useEffect(() => {
    if (svgRef.current) setMapNames(svgRef.current, stationNames, lineNames);
    interaction.current?.namesChanged();
  }, [ready, stationNames, lineNames, svgRef]);

  useEffect(() => {
    interaction.current?.clear();
    if (svgRef.current) { drawContext(svgRef.current, null); applyScene(svgRef.current, scene, drawing); }
  }, [ready, scene, drawing, svgRef]);

  useEffect(() => {
    if (svgRef.current) { drawContext(svgRef.current, null); drawComparison(svgRef.current, changes ?? []); }
  }, [ready, scene, drawing, changes, svgRef]);

  useEffect(() => {
    interaction.current?.clear();
    if (svgRef.current) drawContext(svgRef.current, context ?? null);
  }, [ready, scene, drawing, context, changes, svgRef]);

  useEffect(() => {
    if (svgRef.current) drawSelection(svgRef.current, selected && byId(svgRef.current, selected) ? selected : null);
  }, [ready, selected, svgRef, scene, drawing]);

  useEffect(() => {
    const svg = svgRef.current;
    if (!svg || !focus) return;
    interaction.current?.clear();
    const box = boundsOf(svg, focus.ids);
    if (box) showBox(svg, around(box, 700 * (map.line_width / 3)));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus]);

  useEffect(() => {
    if (!viewport || !svgRef.current) return;
    interaction.current?.clear(); showBox(svgRef.current, viewport.box);
  }, [ready, viewport, svgRef]);

  return (
    <div className="map" data-tour="map">
      <div className="map-canvas" ref={host} />
      <div className="map-tools" role="toolbar" aria-label="Map viewport">
        <button onClick={() => interaction.current?.zoom(0.7)} aria-label="Zoom in">+</button>
        <button onClick={() => interaction.current?.zoom(1 / 0.7)} aria-label="Zoom out">−</button>
        <button onClick={() => interaction.current?.fit()}>Fit whole map</button>
        <button className="map-names" aria-label="Map labels" aria-pressed={namesState}
          title={stationNames || lineNames ? 'Hide all map labels' : 'Show substation, line and point names'}
          onClick={onToggleNames}>Labels {namesState === 'mixed' ? 'partial' : namesState ? 'on' : 'off'}</button>
      </div>
      <div className="map-caption"><b>{map.title}</b><small>{caption}</small></div>
      <MapOverview map={map} svgRef={svgRef} ready={ready} onNavigate={() => interaction.current?.resetInput()} />
      <div className="map-tooltip" role="tooltip" ref={tooltip} hidden><b /><small /></div>
      {choices && <div className="map-picker" role="dialog" aria-label="Choose equipment"
        style={{ left: choices.x, top: choices.y }} onKeyDown={(event) => {
          if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
          const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[data-choice]')];
          const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
          const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1
            : (at + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length;
          event.preventDefault(); buttons[next]?.focus();
        }}>
        <div className="map-picker-heading"><b>Choose equipment ({choices.ids.length})</b>
          <button aria-label="Close equipment selection" onClick={() => { interaction.current?.clear(); svgRef.current?.focus({ preventScroll: true }); }}>×</button></div>
        <div className="map-picker-list" onPointerLeave={() => interaction.current?.preview(null)}>
          {choices.ids.map((id, i) => {
            const info = hoverInfo(elements, id)!;
            const code = elements.get(id)!.code;
            return <button key={id} data-choice autoFocus={i === 0}
              onPointerEnter={() => interaction.current?.preview(id)} onFocus={() => interaction.current?.preview(id)}
              onClick={() => { interaction.current?.clear(); onSelect(id); svgRef.current?.focus({ preventScroll: true }); }}>
              <b>{info.name}</b><small>{info.detail}{info.detail.includes(code) ? '' : ` · ${code}`}</small>
            </button>;
          })}
        </div>
      </div>}
      {children}
    </div>
  );
}
