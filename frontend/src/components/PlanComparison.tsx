import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { showPeriod } from '../format';
import type { Plan, PlanChange, PlanComparison as Comparison, PlanVersion } from '../types';
import { Growing } from './Growing';
import { IssueList } from './IssueList';

export const CHANGE_COLOURS = { added: '#15803D', removed: '#DC2626', changed: '#B45309' };
export const FIELD_LABELS: Record<string, string> = { start: 'Start', end: 'End', status: 'Status', type: 'Type', project: 'Project',
  operator: 'Operator', reason: 'Reason', responsible: 'Responsible', comment: 'Comment', element_ids: 'Equipment', name: 'Name', color: 'Colour' };

export function PlanComparison({ plan, state, result, onResult, onInspect }: {
  plan: Plan; state: 'myop' | 'original'; result: Comparison | null;
  onResult: (result: Comparison | null) => void; onInspect: (change: PlanChange) => void;
}) {
  const [versions, setVersions] = useState<PlanVersion[]>([]), [version, setVersion] = useState('');
  const [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState(''), [kind, setKind] = useState('all');
  const generation = useRef(0);
  useEffect(() => {
    let active = true;
    api.planVersions().then((items) => { if (active) setVersions(items); }).catch((e) => { if (active) setError(e.message); });
    return () => { active = false; generation.current++; };
  }, [plan]);
  useEffect(() => { generation.current++; setBusy(false); setError(null); }, [plan, state]);
  const compare = async (load: () => Promise<Comparison>) => {
    const request = ++generation.current; setBusy(true); setError(null);
    try { const next = await load(); if (request === generation.current) onResult(next); }
    catch (e) { if (request === generation.current) setError(e instanceof Error ? e.message : String(e)); }
    finally { if (request === generation.current) setBusy(false); }
  };
  const changes = result?.changes.filter((c) => (kind === 'all' || c.change === kind)
    && `${c.id} ${c.fields.join(' ')}`.toLowerCase().includes(query.trim().toLowerCase())) ?? [];
  return <div className="comparison-panel">
    <p>Compare an earlier Excel file with <b>{plan.filename}</b>. Neither file nor MYOP history is changed.</p>
    <p className="note">Schedule: {state === 'myop' ? 'Discussed in MYOP' : 'Reported'}. Unique measure IDs are matched when FS IDs differ; ambiguous periods remain separate.</p>
    <div className="actions">
      <label className="button">Choose comparison file<input type="file" accept=".xlsx" disabled={busy} onChange={(e) => {
        const file = e.target.files?.[0]; e.target.value = ''; if (file) compare(() => api.comparePlan(file, state));
      }} /></label>
      <label>Archived plan<select aria-label="Archived plan" value={version} disabled={busy} onChange={(e) => setVersion(e.target.value)}>
        <option value="">Select a saved version</option>{versions.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
      </select></label>
      <button disabled={!version || busy} onClick={() => compare(() => api.compareVersion(version, state))}>Compare archived plan</button>
      {result && <button onClick={() => onResult(null)}>Clear comparison</button>}
    </div>
    {busy && <p role="status">Comparing plan states …</p>}
    {error && <p role="alert" className="missing">{error}</p>}
    {result && <>
      <h3>{result.before} → {result.after}</h3>
      <p className="comparison-counts">{(['added', 'removed', 'changed'] as const).map((k) => <span key={k} style={{ color: CHANGE_COLOURS[k] }}>{result.changes.filter((c) => c.change === k).length} {k} </span>)}</p>
      {result.notes.map((note) => <p key={note} className="note">{note}</p>)}
      {result.issues.length > 0 && <details><summary>Comparison file messages ({result.issues.length})</summary><IssueList issues={result.issues} /></details>}
      <div className="actions"><input type="search" aria-label="Search plan changes" placeholder="Search changes" value={query} onChange={(e) => setQuery(e.target.value)} />
        <select aria-label="Change type" value={kind} onChange={(e) => setKind(e.target.value)}><option value="all">All changes</option>
          <option value="added">Added</option><option value="removed">Removed</option><option value="changed">Changed</option></select></div>
      {!changes.length && <p className="note">{result.changes.length ? 'No changes match this search.' : 'The compared planning data is identical.'}</p>}
      <ul className="cards"><Growing items={changes} resetKey={changes} render={(c) => <li className="card" style={{ borderLeftColor: CHANGE_COLOURS[c.change] }}>
        <button onClick={() => onInspect(c)}><span className="card-head"><code>{c.id}</code><em>{c.kind} · {c.change}</em></span>
          <span>{c.fields.map((f) => FIELD_LABELS[f] ?? f).join(' · ')}</span>
          {c.before && <small>Before: {showPeriod(c.before.start, c.before.end)} · {c.before.status}</small>}
          {c.after && <small>Current: {showPeriod(c.after.start, c.after.end)} · {c.after.status}</small>}
          {c.fields.filter((f) => !['start', 'end', 'status'].includes(f)).map((field) => <small key={field}>
            {FIELD_LABELS[field] ?? field}: {String(c.before?.[field] ?? '—')} → {String(c.after?.[field] ?? '—')}
          </small>)}
          <small>Show on map and timeline</small>
        </button>
      </li>} /></ul>
    </>}
  </div>;
}
