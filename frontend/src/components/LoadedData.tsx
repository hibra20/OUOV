import type { MapData, Plan } from '../types';

export function LoadedData({ map, plan, location, workspace }: {
  map: MapData | null; plan: Plan | null; location: string; workspace?: string;
}) {
  if (!map && !plan) return null;
  const errors = plan?.issues.filter((i) => i.severity === 'error').length ?? 0;
  return <section className="loaded-data" aria-label="Geladener Datenstand">
    <div className="loaded-data-heading"><strong>Geladener Datenstand</strong><small>{location}</small></div>
    <dl><div><dt>SVG-Netzkarte</dt><dd><span className={map ? 'loaded-ok' : ''}>{map ? '✓ ' : ''}{map?.filename ?? map?.title ?? 'Noch nicht geladen'}</span>
      {map && <small>Geladen · {map.elements.length} Betriebsmittel</small>}</dd></div>
      <div><dt>Excel-Plan</dt><dd><span className={plan && !errors ? 'loaded-ok' : ''}>{plan && !errors ? '✓ ' : ''}{plan?.filename ?? 'Noch nicht geladen'}</span>
        <small>{plan ? `${plan.measures.length} Maßnahmen · ${errors ? `${errors} Fehler – erneut prüfen` : 'Geladen'}` : 'Nächster Schritt nach der SVG'}</small></dd></div></dl>
    {workspace && <details className="loaded-storage"><summary>Speicherort</summary><div><strong>Aktuelle Arbeitsdateien im Programm:</strong>
      {map && <code>{workspace}/map.svg</code>}{plan && <code>{workspace}/plan.xlsx</code>}
      <p>Über das GridHorizon-Logo beginnst du nach Bestätigung neu. Der aktuelle Stand wird unter <code>{workspace}/history</code> archiviert; anschließend wählst du beide Dateien neu aus.</p></div></details>}
  </section>;
}
