import { Facts } from './IssueList';
import { Fragment, useMemo } from 'react';
import { STATUS_DE, showDay, showPeriod, typeName } from '../format';
import { LIMITS } from '../layout';
import type { DiscussionRequest, Equipment, Gone, Measure, Meta, Plan, Scene } from '../types';
import { DiscussionPanel } from './Myop';
import { PaneToggle } from './PaneToggle';
import { Icon } from './Brand';
import { Growing } from './Growing';
import { Liquid } from './Liquid';
import { Splitter } from './Splitter';

export type Tab = 'measures' | 'hints' | 'import' | 'myop';

interface Props {
  onCollapse?: () => void;
  originalPlan?: Plan | null;
  selectedFs?: string | null;
  onDiscussion?: (request: DiscussionRequest) => Promise<void>;
  onSummary?: (id: string) => void;
  meta: Meta;
  plan: Plan | null;
  scene: Scene | null;
  elements: Map<string, Equipment>;
  selected: string | null;
  manuallyHidden: string[];
  filtered: string[]; // switched off in the visibility settings
  tab: Tab;
  onTab: (tab: Tab) => void;
  onSelect: (id: string | null) => void;
  onFocus: (ids: string[], measure?: number) => void; // measure: its position in the plan
  onToggleHidden: (id: string) => void;
  hidden?: boolean;
  detailHeight: number;
  onDetailHeight: (height: number | null) => void;
}

function chain(elements: Map<string, Equipment>, id: string): Equipment[] {
  const found: Equipment[] = [];
  for (let e = elements.get(id); e; e = e.parent ? elements.get(e.parent) : undefined) found.unshift(e);
  return found;
}

const goneText = (gone: Gone) => gone.reason === 'decommissioned'
  ? `außer Betrieb seit ${showDay(gone.since)}`
  : `noch nicht in Betrieb, IBN am ${showDay(gone.since)}`;

function MeasureCard({ measure, meta, elements, project, onFocus, dim, off, missing }: {
  measure: Measure; meta: Meta; elements: Map<string, Equipment>; project?: string; onFocus: () => void; dim?: boolean; off: Set<string>; missing: string[];
}) {
  const ids = measure.targets.map((t) => t.element_id);
  // the list stays complete whatever the map shows, so it has to say what cannot be seen there
  const unseen = ids.filter((id) => chain(elements, id).some((e) => off.has(e.id))).length;
  return (
    <li className={dim ? 'card dim' : 'card'} style={{ borderLeftColor: meta.colours[measure.type] }}>
      <button onClick={onFocus}>
        <span className="card-head"><b style={{ background: `color-mix(in srgb, ${meta.colours[measure.type]} 32%, white)` }}>{measure.type}</b><code>{measure.id}</code><em>{STATUS_DE[measure.status] ?? measure.status}</em></span>
        <span>{showPeriod(measure.start, measure.end)}</span>
        {ids.map((id) => <span key={id} className="target">{elements.get(id)?.name ?? id}</span>)}
        {missing.length > 0 && <small className="missing">⚠ nicht hervorgehoben, fehlt in der Karte: {missing.join(', ')}</small>}
        {unseen > 0 && <small className="unseen">{unseen === ids.length ? 'auf der Karte ausgeblendet' : `${unseen} von ${ids.length} auf der Karte ausgeblendet`}</small>}
        {(measure.reason || project) && <small>{[measure.reason, project].filter(Boolean).join(' · ')}</small>}
        {(measure.responsible || measure.comment) && <small>{[measure.responsible, measure.comment].filter(Boolean).join(' · ')}</small>}
      </button>
    </li>
  );
}

export function SidePanel({ meta, plan, scene, elements, selected, manuallyHidden, filtered, tab, onTab, onSelect, onFocus, onToggleHidden, hidden: closed, detailHeight, onDetailHeight, originalPlan, selectedFs, onDiscussion, onSummary, onCollapse }: Props) {
  const names = useMemo(() => new Map(plan?.projects.map((p) => [p.id, p.name]) ?? []), [plan]);
  const projectName = (id: string | null) => (id ? (names.get(id) ?? id) : undefined);
  const element = selected ? elements.get(selected) : undefined;
  const off = new Set([...filtered, ...manuallyHidden]);
  const path = element ? chain(elements, element.id) : [];
  // measures on the selection itself, on what contains it, or on a part of it
  const touches = (target: string) => path.some((p) => p.id === target) || chain(elements, target).some((p) => p.id === selected);
  const own = element ? (plan?.measures.map((m, i) => [m, i] as const).filter(([m]) => m.targets.some((t) => touches(t.element_id))) ?? []) : [];
  const ownProjects = element ? (plan?.projects.filter((p) => p.element_ids.some(touches)) ?? []) : [];
  const active = new Set(scene?.active ?? []);
  const hidden = new Map(scene?.hidden.map((h) => [h.element_id, h]) ?? []);
  const inView = plan?.measures.map((m, i) => [m, i] as const).filter(([, i]) => active.has(i)) ?? [];
  const issues = plan?.issues ?? [];
  const errors = issues.filter((i) => i.severity === 'error').length;
  const unshown = issues.filter((i) => i.kind);
  const missing = useMemo(() => {
    const found = new Map<string, string[]>();
    for (const i of plan?.issues ?? []) {
      if (i.kind && i.entry) found.set(i.entry, [...(found.get(i.entry) ?? []), i.reference!]);
    }
    return found;
  }, [plan]);
  const missingOf = (id: string) => missing.get(id) ?? [];
  const entries = useMemo(() => new Set(plan?.measures.map((m) => m.id)).size, [plan]);
  const absent = new Map(scene?.absent.map((a) => [a.element_id, a]) ?? []);
  // the state of the selection, which may come from what contains it
  const state = [...path].reverse().map((p) => hidden.get(p.id) ?? absent.get(p.id)).find(Boolean);
  const gone: [string, Gone[]][] = [['Entfernt zum Stichtag', [...hidden.values()]], ['Nicht vorhanden zum Stichtag', [...absent.values()]]];
  const view = scene ?? plan; // a new answer of the server starts the lists from their beginning
  const card = (m: Measure, i: number, dim?: boolean) => (
    <MeasureCard key={i} measure={m} meta={meta} elements={elements} project={projectName(m.project_id)}
      onFocus={() => onFocus(m.targets.map((t) => t.element_id), i)} dim={dim} off={off} missing={missingOf(m.id)} />
  );

  return (
    <aside className="side" hidden={closed} data-tour="side">
      {onCollapse && <div className="pane-heading"><PaneToggle title="Details" direction="right" onClick={onCollapse} /><span>Details</span></div>}
      {element && tab !== 'myop' && (
        <>
        <section className="detail">
          <div className="detail-head">
            <nav aria-label="Zugehörigkeit">
              {path.map((p) => (
                <button key={p.id} aria-current={p.id === element.id} onClick={() => onSelect(p.id)}>{typeName(p.type)}</button>
              ))}
            </nav>
            <button className="close" onClick={() => onSelect(null)} aria-label="Auswahl aufheben"><Icon name="close" /></button>
          </div>
          <h3>{element.name}</h3>
          <dl>
            <dt>Kennung</dt><dd><code>{element.code}</code></dd>
            {element.id !== element.code && <><dt>ID</dt><dd><code>{element.id}</code></dd></>}
            {element.voltage && <><dt>Spannung</dt><dd>{element.voltage} kV</dd></>}
            {element.operator && <><dt>Betreiber</dt><dd>{element.operator}</dd></>}
            {element.uuid && `_${element.uuid}` !== element.id && <><dt>UUID</dt><dd><code>{element.uuid}</code></dd></>}
            {state && <><dt>Zustand</dt><dd>{goneText(state)} · {state.measure_id}</dd></>}
          </dl>
          <div className="chips">
            <button onClick={() => onFocus([element.id])}>Heranzoomen</button>
            <button onClick={() => onToggleHidden(element.id)}>{manuallyHidden.includes(element.id) ? 'Wieder einblenden' : 'Ausblenden'}</button>
            <button onClick={() => navigator.clipboard?.writeText(element.id)}>ID kopieren</button>
          </div>
          {own.length === 0 && ownProjects.length === 0 && <p className="note">Keine Maßnahme und kein Projekt für diese Auswahl.</p>}
          <ul className="cards">
            <Growing items={own} resetKey={selected} render={([m, i]) => card(m, i, !active.has(i))} />
            {ownProjects.map((p) => (
              <li key={p.id} className="card" style={{ borderLeftColor: p.color }}>
                <button onClick={() => onFocus(p.element_ids)}>
                  <span className="card-head"><b>Projekt</b><code>{p.id}</code><em>{p.status}</em></span>
                  <span>{p.name}</span><small>{showPeriod(p.start, p.end)}</small>
                </button>
              </li>
            ))}
          </ul>
        </section>
        <Splitter axis="y" label="Höhe der Auswahl" value={detailHeight} min={LIMITS.detail[0]} max={LIMITS.detail[1]}
          onChange={onDetailHeight} onReset={() => onDetailHeight(null)} />
        </>
      )}

      <div className="side-list">
      {manuallyHidden.length > 0 && (
        <section className="hidden-list">
          <h2>Von Hand ausgeblendet</h2>
          <div className="chips">
            {manuallyHidden.map((id) => <button key={id} onClick={() => onToggleHidden(id)} title="Wieder einblenden">{elements.get(id)?.name ?? id} ×</button>)}
          </div>
        </section>
      )}

      <div className="tabs">
        <Liquid role="tablist">
        {([['measures', 'Maßnahmen', inView.length], ['hints', 'Hinweise', scene?.hints.length ?? 0], ['import', 'Import', issues.length], ['myop', 'MYOP', plan?.discussion_history?.length ?? 0]] as const).map(([key, label, n]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => onTab(key)}>
            {label}<span className={`badge${(key === 'hints' && n) || (key === 'import' && errors) ? ' alert' : ''}`}>{n}</span>
          </button>
        ))}
        </Liquid>
      </div>

      <div className="tab-body" role="tabpanel">
        {originalPlan && tab === 'myop' && onDiscussion && onSummary && <DiscussionPanel plan={originalPlan} initialFs={selectedFs ?? null} onSave={onDiscussion} onSummary={onSummary} />}
        {!plan && <p className="note">Noch kein Plan importiert. Die Vorlage enthält alle Betriebsmittel der geladenen Karte.</p>}
        {plan && tab === 'measures' && (
          <>
            {unshown.length > 0 && (
              <>
                <h2 className="missing">⚠ Nicht darstellbar ({unshown.length})</h2>
                <ul className="cards">
                  <Growing items={unshown} resetKey={plan} render={(issue) => (
                    <li className="card failed">
                      <button onClick={() => onTab('import')}>
                        <span className="card-head"><code>{issue.entry ?? '–'}</code><em>{issue.sheet}, Zeile {issue.row}</em></span>
                        <span>{issue.message}</span>
                      </button>
                    </li>
                  )} />
                </ul>
              </>
            )}
            {gone.filter(([, list]) => list.length > 0).map(([title, list]) => (
              <Fragment key={title}>
                <h2>{title}</h2>
                <ul className="cards">
                  <Growing items={list} resetKey={view} render={(h) => (
                    <li className="card" style={{ borderLeftColor: h.reason === 'decommissioned' ? meta.colours.ABN : 'var(--absent)' }}>
                      <button onClick={() => { onSelect(h.element_id); onFocus([h.element_id]); }}>
                        <span>{elements.get(h.element_id)?.name ?? h.element_id}</span>
                        <small>{goneText(h)} · {h.measure_id}</small>
                      </button>
                    </li>
                  )} />
                </ul>
              </Fragment>
            ))}
            <h2>Im Zeitfenster</h2>
            {inView.length === 0 && <p className="note">Keine Maßnahme passt zu Zeitfenster und Filtern.</p>}
            <ul className="cards">
              <Growing items={inView} resetKey={view} render={([m, i]) => card(m, i)} />
            </ul>
          </>
        )}
        {plan && tab === 'hints' && (
          <>
            <p className="note">Aus den in der Karte gezeichneten Verbindungen abgeleitet. Keine Netzberechnung und keine Schaltfreigabe.</p>
            {!scene?.hints.length && <p className="note">Keine Hinweise für diese Ansicht.</p>}
            <ul className="cards">
              <Growing items={scene?.hints ?? []} resetKey={view} render={(h) => (
                <li className="card warn">
                  <button onClick={() => onFocus(h.element_ids)}>
                    <span>{h.message}</span>
                    {h.measure_ids.length > 0 && <small>{h.measure_ids.join(' · ')}</small>}
                  </button>
                </li>
              )} />
            </ul>
          </>
        )}
        {plan && tab === 'import' && (
          <>
            <p className="note">{plan.filename}: {entries} Maßnahmen, {plan.projects.length} Projekte. {errors ? `${errors} Zeilen wurden wegen Fehlern nicht übernommen.` : 'Keine Fehler.'}</p>
            {issues.length > 0 && (
              <table className="issues">
                <thead><tr><th>Blatt</th><th>Zeile</th><th>Meldung</th></tr></thead>
                <tbody>
                  <Growing as="tr" items={issues} resetKey={plan} render={(issue) => (
                    <tr className={issue.severity}>
                      <td>{issue.sheet}</td><td>{issue.row}</td>
                      <td>{issue.column && <b>{issue.column}: </b>}{issue.message}<Facts issue={issue} /></td>
                    </tr>
                  )} />
                </tbody>
              </table>
            )}
          </>
        )}
      </div>
      </div>
    </aside>
  );
}
