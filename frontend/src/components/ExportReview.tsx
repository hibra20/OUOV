import { useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import type { Issue, Plan, PlanNotice } from '../types';
import { noticeKey, reviewedNotices, reviewKey } from '../notices';
import { MyopDialog } from './Myop';
import { Growing } from './Growing';

export type ExportKind = 'plan' | 'svg' | 'png';
export function ExportReview({ kind, plan, state, unsaved, viewNotes, onClose, onExport, onIssue, onNotices, onHistory, onTable }: {
  kind: ExportKind; plan: Plan | null; state: string; unsaved: number; viewNotes: string[];
  onClose: () => void; onExport: () => Promise<void>; onIssue: (issue: Issue) => void;
  onNotices: () => void; onHistory: () => void; onTable: () => void;
}) {
  const [hints, setHints] = useState<PlanNotice[] | null>(null), [checking, setChecking] = useState(!!plan);
  const [error, setError] = useState<string | null>(null), [exporting, setExporting] = useState(false), [failure, setFailure] = useState<string | null>(null);
  const reviewed = useMemo(() => plan ? reviewedNotices(reviewKey(plan, state)) : new Set<string>(), [plan, state]);
  useEffect(() => {
    let active = true; setHints(null); setError(null); setChecking(!!plan);
    if (plan) api.planNotices(state).then((r) => { if (active) setHints(r.hints); }).catch((e) => { if (active) setError(e.message); })
      .finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, [plan, state]);
  const issues = plan?.issues ?? [], errors = issues.filter((i) => i.severity === 'error').length;
  const missing = issues.filter((i) => i.kind).length, remaining = hints?.filter((h) => !reviewed.has(noticeKey(h))).length;
  const open = plan?.discussion_history?.filter((h) => h.kind === 'open').length ?? 0;
  const title = kind === 'plan' ? 'Excel plan' : `${kind.toUpperCase()} map`;
  return <MyopDialog title="Review before export" onClose={onClose} busy={exporting}>
    <div className="export-review">
      <h3>{title}</h3>
      <p>{kind === 'plan' ? 'The Excel export contains the entire saved plan, original data and MYOP records. Map and date filters do not restrict it.'
        : 'The map export contains the full drawing with the current highlights and display settings. Hidden equipment is excluded; the current zoom does not crop the export.'}</p>
      {!!unsaved && <div className="review-warning"><b>{unsaved} unapplied table changes</b><p>These edits are not included. Apply them in the table first or export the saved state.</p><button onClick={onTable}>Open table</button></div>}
      <dl className="export-checks"><dt>Import errors</dt><dd>{errors}</dd><dt>Equipment that cannot be displayed</dt><dd>{missing}</dd>
        <dt>Full-plan notices</dt><dd>{checking ? 'Checking …' : error ? 'Check unavailable' : hints?.length ?? 'No plan'}</dd>
        <dt>Not yet reviewed here</dt><dd>{remaining ?? '—'}</dd><dt>Recorded MYOP open points</dt><dd>{open}</dd></dl>
      {error && <p role="alert" className="missing">The notice check could not be completed: {error}</p>}
      {issues.length > 0 && <><h2>Import messages</h2><ul className="cards"><Growing items={issues} resetKey={issues} render={(issue) => <li className="card warn">
        <button onClick={() => onIssue(issue)}><span>{issue.sheet}{issue.row ? ` · row ${issue.row}` : ''}: {issue.message}</span><small>Open the affected place</small></button>
      </li>} /></ul></>}
      {plan && <div className="actions"><button onClick={onNotices}>Review notices</button>{open > 0 && <button onClick={onHistory}>Open MYOP history</button>}</div>}
      {kind !== 'plan' && <><h2>Map settings in this export</h2><ul>{viewNotes.map((note) => <li key={note}>{note}</li>)}</ul></>}
      <p className="note">Review marks do not resolve technical conflicts. Exporting does not correct data errors or authorise switching.</p>
      {failure && <p role="alert" className="missing">{failure}</p>}
      <div className="actions"><button disabled={exporting} onClick={onClose}>Cancel</button>
        <button className="primary" disabled={checking || exporting} onClick={async () => {
          setExporting(true); setFailure(null);
          try { await onExport(); onClose(); } catch (e) { setFailure(e instanceof Error ? e.message : String(e)); }
          finally { setExporting(false); }
        }}>{exporting ? 'Exporting …' : error ? 'Export without notice check' : unsaved ? 'Export saved state' : `Export ${title}`}</button></div>
    </div>
  </MyopDialog>;
}
