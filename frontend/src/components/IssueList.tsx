import { useMemo, useState } from 'react';
import type { ImportReport, Issue } from '../types';

const STEP = 200; // drawn at once; further ones on request, none are left out

/** Where in the file an entry is. */
export function where(issue: Issue): string {
  return [
    issue.sheet,
    issue.row ? issue.row < 0 ? 'neue Zeile' : `Zeile ${issue.row}` : '',
    issue.cell ? `Zelle ${issue.cell}` : '',
    issue.column ? `Spalte „${issue.column}“` : '',
    issue.line ? `SVG-Zeile ${issue.line}` : '',
    issue.line && issue.reference ? issue.reference : '',
  ].filter(Boolean).join(' · ');
}

const FACTS = [['Gefunden', 'found'], ['Erwartet', 'expected'], ['Abhilfe', 'fix']] as const;

function asText(issue: Issue): string {
  return [`[${issue.severity === 'error' ? 'Fehler' : 'Hinweis'}] ${where(issue)}`, `  ${issue.message}`,
    ...FACTS.filter(([, key]) => issue[key]).map(([label, key]) => `  ${label}: ${issue[key]}`)].join('\n');
}

export function reportText(report: ImportReport): string {
  return [`Prüfbericht ${report.filename}: ${report.errors} Fehler, ${report.warnings} Hinweise`, '',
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
        <div className="group" role="group" aria-label="Meldungen filtern">
          <button type="button" aria-pressed={severity === 'all'} onClick={() => choose('all')}>Alle {issues.length}</button>
          <button type="button" aria-pressed={severity === 'error'} onClick={() => choose('error')}>Fehler {errors}</button>
          <button type="button" aria-pressed={severity === 'warning'} onClick={() => choose('warning')}>Hinweise {issues.length - errors}</button>
        </div>
        <input type="search" placeholder="Meldungen durchsuchen" aria-label="Meldungen durchsuchen" value={query}
          onChange={(e) => { setQuery(e.target.value); setLimit(STEP); }} />
      </div>}
      <ul className="issue-list">
        {found.slice(0, limit).map((issue, n) => (
          <li key={n} className={issue.severity}>
            <b className="issue-place">{where(issue)}</b>
            <span className="issue-message">{issue.message}</span>
            <Facts issue={issue} />
            {onShow && !!issue.row && <button type="button" className="link" onClick={() => onShow(issue)}>In der Tabelle zeigen</button>}
          </li>
        ))}
      </ul>
      {found.length > limit && <button type="button" className="issue-more" onClick={() => setLimit(limit + STEP)}>Weitere {Math.min(STEP, found.length - limit)} anzeigen ({found.length - limit} übrig)</button>}
      {!found.length && <p className="note">Keine Meldung passt zur Suche.</p>}
    </div>
  );
}
