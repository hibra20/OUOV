import { useMemo, useState } from 'react';
import type { ImportReport, Issue } from '../types';

const STEP = 200; // drawn at once; further ones on request, none are left out

/** Where in the file an entry is. */
export function where(issue: Issue): string {
  return [
    issue.sheet,
    issue.row ? issue.row < 0 ? "new row" : `Row ${issue.row}` : '',
    issue.cell ? `Cell ${issue.cell}` : '',
    issue.column ? `Column “${issue.column}“` : '',
    issue.line ? `SVG line ${issue.line}` : '',
    issue.line && issue.reference ? issue.reference : '',
  ].filter(Boolean).join(' · ');
}

const FACTS = [["Found", 'found'], ["Expected", 'expected'], ["Remedy", 'fix']] as const;

function asText(issue: Issue): string {
  return [`[${issue.severity === 'error' ? "Errors" : "Notice"}] ${where(issue)}`, `  ${issue.message}`,
    ...FACTS.filter(([, key]) => issue[key]).map(([label, key]) => `  ${label}: ${issue[key]}`)].join('\n');
}

export function reportText(report: ImportReport): string {
  return [`Validation report ${report.filename}: ${report.errors} errors, ${report.warnings} notices`, '',
    ...errorsFirst(report.issues).map(asText)].join('\n');
}

export const errorsFirst = (issues: Issue[]) =>
  [...issues.filter((i) => i.severity === 'error'), ...issues.filter((i) => i.severity !== 'error')];

export function Facts({ issue }: { issue: Issue }) {
  return <>{FACTS.filter(([, key]) => issue[key]).map(([label, key]) => (
    <span key={key} className={`issue-fact ${key}`}><em>{label}</em> <span>{issue[key]}</span></span>
  ))}</>;
}

export function IssueList({ issues, onShow, compact }: { issues: Issue[]; onShow?: (issue: Issue) => void; compact?: boolean }) {
  const [severity, setSeverity] = useState<'all' | 'error' | 'warning'>('all');
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(STEP);
  const sorted = useMemo(() => errorsFirst(issues), [issues]);
  const found = useMemo(() => {
    const wanted = query.trim().toLocaleLowerCase('de');
    return sorted.filter((i) => (severity === 'all' || i.severity === severity)
      && (!wanted || asText(i).toLocaleLowerCase('de').includes(wanted)));
  }, [sorted, severity, query]);
  const errors = useMemo(() => issues.filter((i) => i.severity === 'error').length, [issues]);
  const choose = (next: typeof severity) => { setSeverity(next); setLimit(STEP); };
  return (
    <div className="issue-box">
      {!(compact && issues.length <= 5) && <div className="issue-tools">
        <div className="group" role="group" aria-label="Filter messages">
          <button type="button" aria-pressed={severity === 'all'} onClick={() => choose('all')}>All {issues.length}</button>
          <button type="button" aria-pressed={severity === 'error'} onClick={() => choose('error')}>Errors {errors}</button>
          <button type="button" aria-pressed={severity === 'warning'} onClick={() => choose('warning')}>Notices {issues.length - errors}</button>
        </div>
        <input type="search" placeholder="Search messages" aria-label="Search messages" value={query}
          onChange={(e) => { setQuery(e.target.value); setLimit(STEP); }} />
      </div>}
      <ul className="issue-list">
        {found.slice(0, limit).map((issue, n) => (
          <li key={n} className={issue.severity}>
            <b className="issue-place">{where(issue)}</b>
            <span className="issue-message">{issue.message}</span>
            <Facts issue={issue} />
            {onShow && !!issue.row && <button type="button" className="link" onClick={() => onShow(issue)}>Show in table</button>}
          </li>
        ))}
      </ul>
      {found.length > limit && <button type="button" className="issue-more" onClick={() => setLimit(limit + STEP)}>More {Math.min(STEP, found.length - limit)} show ({found.length - limit} remaining)</button>}
      {!found.length && <p className="note">No messages match the search.</p>}
    </div>
  );
}
