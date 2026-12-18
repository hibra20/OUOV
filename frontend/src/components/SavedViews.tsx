import { useMemo, useState } from 'react';
import type { MapData, ViewFilter } from '../types';
import type { Visibility } from '../map/visibility';
import { viewBoxOf } from '../map/mapScene';
import { loadViews, mapKey, saveViews, type SavedView } from '../views';
import { Section } from './Section';

export function SavedViews({ map, filter, visibility, ghost, hidden, svgRef, onRestore }: {
  map: MapData; filter: ViewFilter; visibility: Visibility; ghost: boolean; hidden: string[];
  svgRef: React.RefObject<SVGSVGElement | null>; onRestore: (view: SavedView) => void;
}) {
  const [views, setViews] = useState(loadViews);
  const [name, setName] = useState('');
  const key = useMemo(() => mapKey(map), [map]);
  const own = views.filter((v) => v.map === key);
  const existing = own.find((v) => v.name.toLocaleLowerCase() === name.trim().toLocaleLowerCase());
  const update = (next: SavedView[]) => { saveViews(next); setViews(next); };
  return <Section id="saved-views" title="Saved views" closed badge={own.length}>
    <form className="saved-view-form" onSubmit={(event) => {
      event.preventDefault();
      if (!name.trim() || !svgRef.current) return;
      const view: SavedView = { id: existing?.id ?? crypto.randomUUID(), name: name.trim(), map: key, box: viewBoxOf(svgRef.current),
        filter: { ...filter, planning_state: filter.planning_state ?? 'myop' }, visibility, ghost, hidden };
      update([...views.filter((v) => v.id !== view.id), structuredClone(view)]); setName('');
    }}>
      <label>View name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="Region · planning period" /></label>
      <button disabled={!name.trim()}>{existing ? 'Update view' : 'Save view'}</button>
    </form>
    {!own.length && <p className="note">Save the map position, date range and display filters for this network.</p>}
    <ul className="saved-view-list">{own.map((view) => <li key={view.id}>
      <button onClick={() => onRestore(structuredClone(view))} title="Restore map position and filters">{view.name}</button>
      <button aria-label={`Delete saved view ${view.name}`} onClick={() => update(views.filter((v) => v.id !== view.id))}>×</button>
    </li>)}</ul>
  </Section>;
}
