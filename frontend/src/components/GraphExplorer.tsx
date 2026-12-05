import { useCallback, useMemo, useState } from 'react';
import { adjacency, byKey, kindOf, nameOf, neighbourhood, networkView, structureView, type Link } from '../graph/model';
import type { GraphData, GraphNode } from '../types';
import { GraphCanvas } from './GraphCanvas';
import { Growing } from './Growing';
import { IssueList } from './IssueList';

const RELATIONS = { teil: ['Teil von', 'Enthält'], stromkreis: ['Stromkreis', 'Gehört zum Stromkreis'], von: ['Beginnt an', 'Anfang des Abschnitts'], nach: ['Endet an', 'Ende des Abschnitts'] };

export function GraphExplorer({ data, onShowOnMap }: { data: GraphData; onShowOnMap?: (id: string) => void }) {
  const nodes = useMemo(() => byKey(data), [data]);
  const net = useMemo(() => networkView(data), [data]);
  const all = useMemo(() => structureView(data), [data]);
  const netKeys = useMemo(() => new Set(net.vertices.map((v) => v.key)), [net]);
  const netNext = useMemo(() => adjacency(net), [net]);
  const alone = useMemo(() => net.vertices.filter((v) => !netNext.get(v.key)!.length), [net, netNext]);
  const relations = useMemo(() => {
    const found = new Map<string, Map<string, string[]>>();
    const add = (from: string, title: string, key: string) => {
      const others = found.get(from) ?? new Map<string, string[]>();
      found.set(from, others.set(key, [...(others.get(key) ?? []), title]));
    };
    for (const e of data.edges) { add(e.source, RELATIONS[e.kind][0], e.target); add(e.target, RELATIONS[e.kind][1], e.source); }
    return new Map([...found].map(([from, others]) => [from, [...others].map(([key, titles]) => ({ key, title: titles.join(', ') }))]));
  }, [data]);
  const joined = useMemo(() => {
    const found = new Map<string, { key: string; link: Link }[]>();
    const add = (from: string, key: string, link: Link) => { const list = found.get(from); if (list) list.push({ key, link }); else found.set(from, [{ key, link }]); };
    for (const link of net.links) { add(link.a, link.b, link); add(link.b, link.a, link); }
    return found;
  }, [net]);

  const [mode, setMode] = useState<'netz' | 'struktur'>(() => net.vertices.length ? 'netz' : 'struktur');
  const [selected, setSelected] = useState<string | null>(null);
  const [depth, setDepth] = useState(0); // 0: everything
  const [free, setFree] = useState<boolean | null>(null); // null: as fits the view
  const [query, setQuery] = useState('');
  const [list, setList] = useState<'probleme' | 'allein' | null>(null);

  const base = mode === 'netz' ? net : all;
  const around = depth && selected ? selected : null;
  const view = useMemo(() => around ? neighbourhood(base, around, depth) : base, [base, around, depth]);
  const arrangedFreely = free ?? mode === 'struktur';

  const select = useCallback((key: string | null) => {
    setSelected(key);
    if (key) { setQuery(''); setList(null); } // show what was chosen, not the list it was in
    if (key && !netKeys.has(key)) setMode('struktur'); // sections, circuits, … only exist there
  }, [netKeys]);

  const found = useMemo(() => {
    const wanted = query.trim().toLocaleLowerCase('de');
    if (!wanted) return [];
    const hits = data.nodes.filter((n) => [n.name, n.code, n.id].some((v) => v?.toLocaleLowerCase('de').includes(wanted)));
    return [...hits.filter((n) => n.type === 'UA'), ...hits.filter((n) => n.type !== 'UA')];
  }, [data, query]);
  const troubled = useMemo(() => data.nodes.filter((n) => n.state !== 'ok'), [data]);
  const stations = useMemo(() => data.nodes.filter((n) => n.type === 'UA').length, [data]);
  const missing = useMemo(() => data.nodes.filter((n) => n.state === 'fehlt').length, [data]);
  const count = (n: number, one: string, many: string) => `${n.toLocaleString('de-DE')} ${n === 1 ? one : many}`;

  const choice = (n: GraphNode, extra?: string) => (
    <button type="button" className={`neighbour ${n.state}`} onClick={() => select(n.key)}>
      <span>{nameOf(n)}</span><small>{kindOf(n)}{extra ? ` · ${extra}` : ''}</small>
    </button>
  );
  const choices = (items: GraphNode[], reset: unknown) => <ul className="graph-list"><Growing items={items} resetKey={reset} render={(n) => <li>{choice(n)}</li>} /></ul>;
  const current = selected ? nodes.get(selected) ?? null : null;

  return (
    <div className="graph">
      <div className="graph-tools">
        <div className="group" role="group" aria-label="Darstellung">
          <button type="button" aria-pressed={mode === 'netz'} onClick={() => setMode('netz')}>Netz</button>
          <button type="button" aria-pressed={mode === 'struktur'} onClick={() => setMode('struktur')}>SVG-Struktur</button>
        </div>
        <div className="group" role="group" aria-label="Anordnung">
          <button type="button" aria-pressed={!arrangedFreely} onClick={() => setFree(false)}>Wie in der Karte</button>
          <button type="button" aria-pressed={arrangedFreely} onClick={() => setFree(true)}>Entzerrt</button>
        </div>
        <label>Umgebung der Auswahl
          <select value={depth} onChange={(e) => setDepth(Number(e.target.value))}>
            <option value={0}>alles zeigen</option><option value={1}>1 Schritt</option><option value={2}>2 Schritte</option><option value={4}>4 Schritte</option>
          </select>
        </label>
        <input type="search" placeholder="Name, Code oder id suchen" aria-label="Im Graph suchen" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <p className="graph-stats">
        {count(stations, 'Station', 'Stationen')} · {count(net.links.length, 'Verbindung', 'Verbindungen')} · {count(data.nodes.length, 'Gruppe', 'Gruppen')}
        {alone.length > 0 && <> · <button type="button" className="link" onClick={() => setList(list === 'allein' ? null : 'allein')}>{count(alone.length, 'Knoten', 'Knoten')} ohne Verbindung</button></>}
        {missing > 0 && <> · {count(missing, 'fehlendes Ziel', 'fehlende Ziele')}</>}
        {troubled.length > 0 && <> · <button type="button" className="link" onClick={() => setList(list === 'probleme' ? null : 'probleme')}>{count(troubled.length, 'auffällige Gruppe', 'auffällige Gruppen')}</button></>}
      </p>
      <div className="graph-body">
        <div className="graph-area">
          {data.nodes.length ? <GraphCanvas view={view} free={arrangedFreely} selected={selected} onSelect={select} />
            : <p className="note window-note">Aus dieser Datei lässt sich kein Graph bilden. Der Grund steht rechts.</p>}
          <p className="graph-legend"><i className="v380" />380 kV <i className="v220" />220 kV <i className="other" />ohne Spannung <i className="odd" />auffällig <i className="gone" />fehlt in der Karte</p>
        </div>
        <aside className="graph-details">
          {query.trim() ? <><h2>{count(found.length, 'Treffer', 'Treffer')}</h2>{choices(found, found)}</>
            : list ? <><button type="button" className="link" onClick={() => setList(null)}>← zurück</button><h2>{list === 'allein' ? 'Ohne Verbindung' : 'Auffällig'}</h2>
              {choices(list === 'allein' ? alone.map((v) => v.node) : troubled, list)}</>
            : current ? <>
              <button type="button" className="link" onClick={() => setSelected(null)}>← Übersicht</button>
              <h3>{nameOf(current)}</h3>
              <p className="note">{kindOf(current)}{current.voltage ? ` · ${current.voltage} kV` : ''}{current.line ? ` · SVG-Zeile ${current.line}` : ''}</p>
              {onShowOnMap && current.id && current.state !== 'fehlt' && current.state !== 'unvollstaendig' && <button type="button" onClick={() => onShowOnMap(current.id!)}>Auf der Karte zeigen</button>}
              {current.problems.map((p, n) => <p key={n} className="missing">{p}</p>)}
              {joined.has(current.key) && <><h2>Im Netz verbunden mit</h2><ul className="graph-list"><Growing items={joined.get(current.key)!} resetKey={current.key} render={({ key, link }) => (
                <li>{choice(nodes.get(key)!, link.via ? `über ${nodes.get(link.via)?.code ?? link.via}${link.circuit ? ` (${nameOf(nodes.get(link.circuit) ?? nodes.get(link.via)!)})` : ''}` : undefined)}</li>
              )} /></ul></>}
              {relations.has(current.key) && <><h2>Struktur</h2><ul className="graph-list"><Growing items={relations.get(current.key)!} resetKey={current.key} render={({ title, key }) => <li>{choice(nodes.get(key)!, title)}</li>} /></ul></>}
              {Object.keys(current.attributes).length > 0 && <><h2>Attribute im SVG</h2><dl>{Object.entries(current.attributes).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl></>}
            </>
            : <>
              <p className="note">Knoten anklicken oder suchen, um Verbindungen und Attribute zu sehen.</p>
              {data.problems.length > 0 ? <><h2>Meldungen zur Datei</h2><IssueList issues={data.problems} /></> : <p className="note">Zur Struktur dieser Datei gibt es keine Meldungen.</p>}
            </>}
        </aside>
      </div>
    </div>
  );
}
