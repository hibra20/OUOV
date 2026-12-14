import { useMemo, useState } from 'react';
import { PaneToggle } from './PaneToggle';
import { KIND_LABELS, STATUS_LABELS, typeName } from '../format';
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
    // many elements share one text: each text is split once
    () => [...new Set([...new Set([...elements.values()].map((e) => e.operator ?? ''))]
      .flatMap((text) => text.split(';').map((s) => s.trim())))]
      .filter(Boolean).sort((a, b) => a.localeCompare(b, 'de')),
    [elements],
  );
  const found = useMemo(() => {
    const wanted = query.trim().toLowerCase();
    if (wanted.length < 2) return [];
    return [...elements.values()]
      .filter((e) => e.type !== 'SKZ' && [e.name, e.code, e.id].some((text) => text.toLowerCase().includes(wanted)))
      .slice(0, 30);
  }, [elements, query]);
  const count = (kind: Kind) =>
    kind === 'PROJECT' ? (plan?.projects.length ?? 0) : new Set(plan?.measures.filter((m) => m.type === kind).map((m) => m.id)).size;

  return (
    <aside className="rail" hidden={hidden}>
      {onCollapse && <div className="pane-heading"><span>Filter</span><PaneToggle title="Filter" direction="left" onClick={onCollapse} /></div>}
      <section className="search" data-tour="search">
        <input type="search" placeholder="Search equipment" aria-label="Search equipment" value={query}
          onChange={(e) => setQuery(e.target.value)} />
        {query.trim().length >= 2 && found.length === 0 && (
          <p className="missing" role="alert">No equipment matching “{query.trim()}” found in this map.</p>
        )}
        {found.length > 0 && (
          <ul className="results">
            {found.map((e) => (
              <li key={e.id}>
                <button onClick={() => { onPick(e.id); setQuery(''); }}>
                  <span>{e.name}</span>
                  <small>{typeName(e.type)} · <code>{e.code}</code></small>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {children}

      <Section id="view" title="Plan view">
        <Liquid role="radiogroup" aria-label="View">
          {([['massnahmen', "Measures"], ['netzstand', "Network state"]] as const).map(([mode, label]) => (
            <button key={mode} role="radio" aria-checked={filter.mode === mode}
              onClick={() => onChange(mode === 'netzstand' && !filter.end && planStart
                ? { mode, start: planStart, end: planStart } : { mode })}>
              {label}
            </button>
          ))}
        </Liquid>
        {filter.mode === 'netzstand' && (
          <>
            <p className="note">Decommissioned equipment and equipment not yet commissioned are removed as of the last day of the date range.</p>
            <label className="check"><input type="checkbox" checked={ghost} onChange={(e) => onGhost(e.target.checked)} />Fade removed equipment</label>
          </>
        )}
      </Section>

      <Section id="kinds" title="Highlight">
        {KINDS.map((kind) => (
          <label key={kind} className="check">
            <input type="checkbox" checked={filter.kinds.includes(kind)} onChange={() => onChange({ kinds: toggle(filter.kinds, kind) })} />
            <i className={`swatch${kind === 'ABN' ? ' abn-swatch' : ''}`} aria-hidden="true"
              style={{ background: kind === 'ABN' ? undefined : meta.colours[kind], color: meta.colours[kind] }}>{kind === 'ABN' ? <span>×</span> : null}</i>
            {KIND_LABELS[kind]}
            <span className="count">{count(kind)}</span>
          </label>
        ))}
        <p className="note">ABN in the measures view: a bold dotted outline and red × until a subsequent IBN. Grey: not present on the selected date (after ABN or before IBN).</p>
      </Section>

      <Section id="status" title="Measure status" closed badge={`${filter.statuses.length}/${meta.statuses.length}`}>
        {meta.statuses.map((s) => (
          <label key={s} className="check"><input type="checkbox" checked={filter.statuses.includes(s)} onChange={() => onChange({ statuses: toggle(filter.statuses, s) })} />{STATUS_LABELS[s] ?? s}</label>
        ))}
      </Section>

      <Section id="projects" title="Projects" badge={filter.projects ? `${filter.projects.length} selected` : "all"}>
        {plan?.projects.map((p) => (
          <label key={p.id} className="check">
            <input type="checkbox" checked={filter.projects?.includes(p.id) ?? false} onChange={() => onChange({ projects: restrict(filter.projects, p.id) })} />
            <i className="swatch" style={{ background: p.color }} />{p.name}
          </label>
        ))}
        {!plan?.projects.length && <p className="note">The plan contains no projects.</p>}
      </Section>

      <Section id="tso" title="Measures by TSO" closed badge={filter.operators ? `${filter.operators.length} selected` : "all"}>
        {operators.map((o) => (
          <label key={o} className="check"><input type="checkbox" checked={filter.operators?.includes(o) ?? false} onChange={() => onChange({ operators: restrict(filter.operators, o) })} />{o}</label>
        ))}
      </Section>
    </aside>
  );
}
