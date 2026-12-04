import { useMemo, useState } from 'react';
import { PaneToggle } from './PaneToggle';
import { KIND_DE, STATUS_DE, TYPE_DE } from '../format';
import type { Equipment, Kind, Meta, Plan, ViewFilter } from '../types';
import { Liquid } from './Liquid';
import { Section } from './Section';

interface Props {
  onCollapse?: () => void;
  meta: Meta;
  plan: Plan | null;
  elements: Map<string, Equipment>;
  filter: ViewFilter;
  planStart: string | null;
  ghost: boolean;
  onChange: (change: Partial<ViewFilter>) => void;
  onGhost: (value: boolean) => void;
  onPick: (id: string) => void;
  hidden?: boolean;
  children?: React.ReactNode; // the visibility of the map itself
}

const KINDS: Kind[] = ['FS', 'ABN', 'IBN', 'PROJECT'];

function toggle<T>(list: T[], value: T): T[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

/** A restriction that is off (null) while nothing is ticked. */
function restrict<T>(list: T[] | null, value: T): T[] | null {
  const next = toggle(list ?? [], value);
  return next.length ? next : null;
}

export function FilterRail({ meta, plan, elements, filter, planStart, ghost, onChange, onGhost, onPick, hidden, children, onCollapse }: Props) {
  const [query, setQuery] = useState('');
  const operators = useMemo(
    () => [...new Set([...elements.values()].flatMap((e) => (e.operator ?? '').split(';').map((s) => s.trim())))]
      .filter(Boolean).sort((a, b) => a.localeCompare(b, 'de')),
    [elements],
  );
  const found = useMemo(() => {
    const wanted = query.trim().toLowerCase();
    if (wanted.length < 2) return [];
    return [...elements.values()]
      .filter((e) => e.type !== 'SKZ' && (e.name.toLowerCase().includes(wanted) || e.id.toLowerCase().includes(wanted)))
      .slice(0, 30);
  }, [elements, query]);
  const count = (kind: Kind) =>
    kind === 'PROJECT' ? (plan?.projects.length ?? 0) : new Set(plan?.measures.filter((m) => m.type === kind).map((m) => m.id)).size;

  return (
    <aside className="rail" hidden={hidden}>
      {onCollapse && <div className="pane-heading"><span>Filter</span><PaneToggle title="Filter" direction="left" onClick={onCollapse} /></div>}
      <section className="search" data-tour="search">
        <input type="search" placeholder="Betriebsmittel suchen" aria-label="Betriebsmittel suchen" value={query}
          onChange={(e) => setQuery(e.target.value)} />
        {query.trim().length >= 2 && found.length === 0 && (
          <p className="missing" role="alert">Kein Betriebsmittel „{query.trim()}“ in dieser Karte gefunden.</p>
        )}
        {found.length > 0 && (
          <ul className="results">
            {found.map((e) => (
              <li key={e.id}>
                <button onClick={() => { onPick(e.id); setQuery(''); }}>
                  <span>{e.name}</span>
                  <small>{TYPE_DE[e.type] ?? e.type} · <code>{e.id}</code></small>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {children}

      <Section id="view" title="Planansicht">
        <Liquid role="radiogroup" aria-label="Ansicht">
          {([['massnahmen', 'Maßnahmen'], ['netzstand', 'Netzstand']] as const).map(([mode, label]) => (
            <button key={mode} role="radio" aria-checked={filter.mode === mode}
              onClick={() => onChange(mode === 'netzstand' && !filter.end && planStart
                ? { mode, start: planStart, end: planStart } : { mode })}>
              {label}
            </button>
          ))}
        </Liquid>
        {filter.mode === 'netzstand' && (
          <>
            <p className="note">Außer Betrieb genommene und noch nicht in Betrieb gesetzte Betriebsmittel werden zum letzten Tag des Zeitraums entfernt.</p>
            <label className="check"><input type="checkbox" checked={ghost} onChange={(e) => onGhost(e.target.checked)} />Entfernte blass anzeigen</label>
          </>
        )}
      </Section>

      <Section id="kinds" title="Hervorheben">
        {KINDS.map((kind) => (
          <label key={kind} className="check">
            <input type="checkbox" checked={filter.kinds.includes(kind)} onChange={() => onChange({ kinds: toggle(filter.kinds, kind) })} />
            <i className={`swatch${kind === 'ABN' ? ' abn-swatch' : ''}`} aria-hidden="true"
              style={{ background: kind === 'ABN' ? undefined : meta.colours[kind], color: meta.colours[kind] }}>{kind === 'ABN' ? <span>×</span> : null}</i>
            {KIND_DE[kind]}
            <span className="count">{count(kind)}</span>
          </label>
        ))}
        <p className="note">ABN in der Maßnahmenansicht: kräftig gepunktete Kontur mit rotem ×, bis eine neue IBN folgt. Grau: zum Stichtag nicht vorhanden (nach ABN oder vor IBN).</p>
      </Section>

      <Section id="status" title="Maßnahmenstatus" closed badge={`${filter.statuses.length}/${meta.statuses.length}`}>
        {meta.statuses.map((s) => (
          <label key={s} className="check"><input type="checkbox" checked={filter.statuses.includes(s)} onChange={() => onChange({ statuses: toggle(filter.statuses, s) })} />{STATUS_DE[s] ?? s}</label>
        ))}
      </Section>

      <Section id="projects" title="Projekte" badge={filter.projects ? `${filter.projects.length} gewählt` : 'alle'}>
        {plan?.projects.map((p) => (
          <label key={p.id} className="check">
            <input type="checkbox" checked={filter.projects?.includes(p.id) ?? false} onChange={() => onChange({ projects: restrict(filter.projects, p.id) })} />
            <i className="swatch" style={{ background: p.color }} />{p.name}
          </label>
        ))}
        {!plan?.projects.length && <p className="note">Der Plan enthält keine Projekte.</p>}
      </Section>

      <Section id="tso" title="Maßnahmen nach ÜNB" closed badge={filter.operators ? `${filter.operators.length} gewählt` : 'alle'}>
        {operators.map((o) => (
          <label key={o} className="check"><input type="checkbox" checked={filter.operators?.includes(o) ?? false} onChange={() => onChange({ operators: restrict(filter.operators, o) })} />{o}</label>
        ))}
      </Section>
    </aside>
  );
}
