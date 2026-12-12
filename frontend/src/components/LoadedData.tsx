import type { MapData, Plan } from '../types';

export function LoadedData({ map, plan, location, workspace }: {
  map: MapData | null; plan: Plan | null; location: string; workspace?: string;
}) {
  if (!map && !plan) return null;
  const errors = plan?.issues.filter((i) => i.severity === 'error').length ?? 0;
  return <section className="loaded-data" aria-label="Loaded data">
    <dl><div><dt>SVG</dt><dd><span className={map ? 'loaded-ok' : ''}>{map ? '✓ ' : ''}{map?.filename ?? map?.title ?? "Not loaded yet"}</span>
      {map && <small>{map.elements.length} equipment</small>}</dd></div>
      <div><dt>Excel</dt><dd><span className={plan && !errors ? 'loaded-ok' : ''}>{plan && !errors ? '✓ ' : ''}{plan?.filename ?? "Not loaded yet"}</span>
        <small>{plan ? `${plan.measures.length} Measures${errors ? ` · ${errors} Errors – validate again` : ''}` : "Next step after SVG"}</small></dd></div></dl>
    <small className="loaded-location">{location}</small>
    {workspace && <details className="loaded-storage"><summary>Storage location</summary><div><strong>Current working files:</strong>
      {map && <code>{workspace}/map.svg</code>}{plan && <code>{workspace}/plan.xlsx</code>}
      <p>Click the GridHorizon logo and confirm to start again. Current work is archived in <code>{workspace}/history</code> ; then select both files again.</p></div></details>}
  </section>;
}
