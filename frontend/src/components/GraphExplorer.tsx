import { useCallback, useMemo, useState } from 'react';
import { adjacency, byKey, inPlan, kindOf, nameOf, neighbourhood, networkView, RELATIONS, schema, structureView, troubled as wrongOnly, TYPE_COLOURS, typeName, without, type Link } from '../graph/model';
import type { GraphData, GraphNode } from '../types';
import { GraphCanvas } from './GraphCanvas';
import { Growing } from './Growing';
import { IssueList } from './IssueList';

const FREE = 600; // up to this many nodes the database view arranges itself; larger ones keep the places of the map

export function GraphExplorer({ data, onShowOnMap, onShowRow }: {
  data: GraphData; onShowOnMap?: (id: string) => void; onShowRow?: (sheet: string, row: number) => void;
}) {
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

  const planned = useMemo(() => data.nodes.some(inPlan), [data]);
  const [mode, setMode] = useState<'netz' | 'struktur'>(() => planned || !net.vertices.length ? 'struktur' : 'netz');
  const [hidden, setHidden] = useState<ReadonlySet<string>>(() => new Set());
  const [onlyWrong, setOnlyWrong] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [depth, setDepth] = useState(0); // 0: everything
  const [free, setFree] = useState<boolean | null>(null); // null: as fits the view
  const [query, setQuery] = useState('');
  const [list, setList] = useState<'probleme' | 'allein' | { title: string; keys: string[] } | null>(null);

  const filtered = useMemo(() => {
    if (mode === 'netz') return net;
    return without(onlyWrong ? wrongOnly(all) : all, hidden);
  }, [mode, net, all, hidden, onlyWrong]);
  const around = depth && selected && filtered.vertices.some((v) => v.key === selected) ? selected : null;
  const view = useMemo(() => around ? neighbourhood(filtered, around, depth) : filtered, [filtered, around, depth]);
  const arrangedFreely = free ?? (mode === 'struktur' && view.vertices.length <= FREE);
  const relationTypes = useMemo(() => schema(data), [data]);
  const types = useMemo(() => {
    const found = new Map<string, number>();
    for (const n of data.nodes) {
      const type = n.state === 'fehlt' ? 'fehlt' : n.type ?? '';
      found.set(type, (found.get(type) ?? 0) + 1);
    }
    const order = Object.keys(TYPE_COLOURS);
    return [...found].sort(([a], [b]) => (order.indexOf(a) + 100 * +(a === 'fehlt')) - (order.indexOf(b) + 100 * +(b === 'fehlt')));
  }, [data]);
  const toggle = (type: string) => setHidden((now) => { const next = new Set(now); if (!next.delete(type)) next.add(type); return next; });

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
  const count = (n: number, one: string, many: string) => `${n.toLocaleString("en-GB")} ${n === 1 ? one : many}`;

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
        <div className="group" role="group" aria-label="Display">
          <button type="button" aria-pressed={mode === 'netz'} onClick={() => setMode('netz')}>Network</button>
          <button type="button" aria-pressed={mode === 'struktur'} onClick={() => setMode('struktur')}>Database</button>
        </div>
        <div className="group" role="group" aria-label="Layout">
          <button type="button" aria-pressed={!arrangedFreely} onClick={() => setFree(false)}>As drawn on the map</button>
          <button type="button" aria-pressed={arrangedFreely} onClick={() => setFree(true)}>Spread out</button>
        </div>
        <label>Selection neighbourhood
          <select value={depth} onChange={(e) => setDepth(Number(e.target.value))}>
            <option value={0}>show all</option><option value={1}>1 step</option><option value={2}>2 steps</option><option value={4}>4 steps</option>
          </select>
        </label>
        <input type="search" placeholder="Search name, code or ID" aria-label="Search graph" value={query} onChange={(e) => setQuery(e.target.value)} />
      </div>
      <p className="graph-stats">
        {count(stations, 'station', 'stations')} · {count(net.links.length, 'connection', 'connections')} · {planned ? count(data.nodes.length, 'node', 'nodes') : count(data.nodes.length, 'group', 'groups')}
        {alone.length > 0 && <> · <button type="button" className="link" onClick={() => setList(list === 'allein' ? null : 'allein')}>{count(alone.length, 'node', 'nodes')} disconnected</button></>}
        {missing > 0 && <> · {count(missing, "missing target", "missing targets")}</>}
        {troubled.length > 0 && <> · <button type="button" className="link" onClick={() => setList(list === 'probleme' ? null : 'probleme')}>{planned ? count(troubled.length, "node with issues", "nodes with issues") : count(troubled.length, "group with issues", "groups with issues")}</button></>}
      </p>
      {mode === 'struktur' && <div className="graph-types" role="group" aria-label="Node types">
        {types.map(([type, n]) => <button type="button" key={type} aria-pressed={!hidden.has(type)} onClick={() => toggle(type)}>
          <i style={type === 'fehlt' ? undefined : { background: TYPE_COLOURS[type] }} className={type === 'fehlt' ? 'gone' : ''} />
          {type === 'fehlt' ? "Missing" : typeName(type || null)} <small>{n.toLocaleString("en-GB")}</small></button>)}
        <label className="graph-wrong"><input type="checkbox" checked={onlyWrong} onChange={(e) => setOnlyWrong(e.target.checked)} />issues only</label>
      </div>}
      <div className="graph-body">
        <div className="graph-area">
          {data.nodes.length ? <GraphCanvas view={view} free={arrangedFreely} byType={mode === 'struktur'} selected={selected} onSelect={select} />
            : <p className="note window-note">A graph cannot be created from this file. See the reason on the right.</p>}
          {data.nodes.length > 0 && view.vertices.length === 0 && <p className="note graph-empty" role="status">{onlyWrong && !troubled.length
            ? "No issues: all references have a target and no messages concern a node."
            : "All nodes are hidden. Enable a node type or the overview above."}</p>}
          <p className="graph-legend">{mode === 'netz' && <><i className="v380" />380 kV <i className="v220" />220 kV <i className="other" />no voltage </>}<i className="odd" />has issues <i className="gone" />Reference has no target</p>
        </div>
        <aside className="graph-details">
          {query.trim() ? <><h2>{count(found.length, 'result', 'results')}</h2>{choices(found, found)}</>
            : list ? <><button type="button" className="link" onClick={() => setList(null)}>← back</button><h2>{list === 'allein' ? "Disconnected" : list === 'probleme' ? "Has issues" : list.title}</h2>
              {choices(list === 'allein' ? alone.map((v) => v.node) : list === 'probleme' ? troubled : list.keys.map((k) => nodes.get(k)!), list)}</>
            : current ? <>
              <button type="button" className="link" onClick={() => setSelected(null)}>← Overview</button>
              <h3>{nameOf(current)}</h3>
              <p className="note">{kindOf(current)}{current.voltage ? ` · ${current.voltage} kV` : ''}{current.line ? ` · SVG line ${current.line}` : ''}{current.sheet ? ` · ${current.sheet}, row ${current.row}` : ''}</p>
              {onShowOnMap && current.id && current.state !== 'fehlt' && current.state !== 'unvollstaendig' && <button type="button" onClick={() => onShowOnMap(current.id!)}>Show on map</button>}
              {onShowRow && current.sheet && current.row && <button type="button" onClick={() => onShowRow(current.sheet!, current.row!)}>Go to table row</button>}
              {current.problems.map((p, n) => <p key={n} className="missing">{p}</p>)}
              {joined.has(current.key) && <><h2>Connected in the network to</h2><ul className="graph-list"><Growing items={joined.get(current.key)!} resetKey={current.key} render={({ key, link }) => (
                <li>{choice(nodes.get(key)!, link.via ? `via ${nodes.get(link.via)?.code ?? link.via}${link.circuit ? ` (${nameOf(nodes.get(link.circuit) ?? nodes.get(link.via)!)})` : ''}` : undefined)}</li>
              )} /></ul></>}
              {relations.has(current.key) && <><h2>Structure</h2><ul className="graph-list"><Growing items={relations.get(current.key)!} resetKey={current.key} render={({ title, key }) => <li>{choice(nodes.get(key)!, title)}</li>} /></ul></>}
              {Object.keys(current.attributes).length > 0 && <><h2>{current.sheet ? "Table values" : "SVG attributes"}</h2><dl>{Object.entries(current.attributes).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl></>}
            </>
            : <>
              <p className="note">Click or search for a node to see its connections and attributes.</p>
              {mode === 'struktur' && relationTypes.length > 0 && <><h2>Data structure</h2><ul className="graph-schema">
                {relationTypes.map((r) => <li key={r.title}><span>{r.title}</span><small>{r.count.toLocaleString("en-GB")}</small>
                  {r.broken.length > 0 && <button type="button" className="link missing" onClick={() => setList({ title: `${r.title}: no target`, keys: r.broken })}>{r.broken.length.toLocaleString("en-GB")} no target</button>}</li>)}
              </ul></>}
              {data.problems.length > 0 ? <><h2>File messages</h2><IssueList issues={data.problems} /></> : <p className="note">No messages about the structure of this file.</p>}
            </>}
        </aside>
      </div>
    </div>
  );
}
