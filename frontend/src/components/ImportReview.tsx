import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import type { ImportReport, Issue, MapData, Plan } from '../types';
import { GraphExplorer } from './GraphExplorer';
import { errorsFirst, Facts, IssueList, reportText, where } from './IssueList';
import { Loaded } from './Loaded';
import { MyopDialog } from './Myop';
import { SheetTable, type Place } from './SheetTable';
import { SubWindow } from './SubWindow';

const STORED = "Loaded plan · ";
type Look = { kind: 'file' | 'stored-plan' | 'plan-graph'; show: Place | null };

/** The first reason, up front: nobody should have to look for it. */
function Reason({ report }: { report: ImportReport }) {
  const errors = errorsFirst(report.issues).filter((i) => i.severity === 'error');
  if (!errors.length) return null;
  const first = errors[0];
  const stored = report.kind === 'map' && errors.every((i) => i.sheet.startsWith(STORED));
  return (
    <div className="validation-reason" role="alert">
      <h4>{report.kind === 'map' ? "Why the SVG does not match" : "Why the Excel file does not match"}</h4>
      {stored && <p>The SVG itself is readable. However, {errors.length === 1 ? "one entry" : `${errors.length.toLocaleString("en-GB")} entries`} in the loaded plan {errors.length === 1 ? "" : ""} cannot be matched to equipment in this map.</p>}
      <b>{first.message}</b>
      <small>{where(first)}</small>
      <Facts issue={first} />
      {errors.length > 1 && <p>Also {errors.length === 2 ? "one additional" : `${(errors.length - 1).toLocaleString("en-GB")} more`} error in the validation report.</p>}
    </div>
  );
}

export function ImportReview({ file, kind, onClose, onApply, nextStep = false }: {
  nextStep?: boolean;
  file: File; kind: 'map' | 'plan'; onClose: () => void;
  onApply: (result: { kind: 'map' | 'plan'; map: MapData; plan: Plan | null }) => void;
}) {
  const [report, setReport] = useState<ImportReport | null>(null);
  const [error, setError] = useState(''), [saving, setSaving] = useState(false);
  const [look, setLook] = useState<Look | null>(null);
  const [copied, setCopied] = useState('');
  const token = useRef<string | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    api.validateImport(kind, file, abort.signal).then((result) => {
      if (!abort.signal.aborted) { token.current = result.id; setReport(result); }
    }).catch((err) => { if (!abort.signal.aborted) setError(err.message); });
    return () => { abort.abort(); if (token.current) void api.discardImport(token.current).catch(() => {}); };
  }, [file, kind]);
  const unchecked = !report && !!error;
  const failed = unchecked || report?.valid === false;
  const heading = unchecked ? "Validation unavailable" : failed ? "Please correct the data" : report ? "Validation complete" : "Validating data";
  const storedRows: Issue[] = report?.issues.filter((i) => i.sheet.startsWith(STORED)).map((i) => ({ ...i, sheet: i.sheet.slice(STORED.length) })) ?? [];
  const showRow = (issue: Issue) => setLook(issue.sheet.startsWith(STORED)
    ? { kind: 'stored-plan', show: { sheet: issue.sheet.slice(STORED.length), row: issue.row! } }
    : { kind: 'file', show: { sheet: issue.sheet, row: issue.row! } });
  const copy = async () => {
    try { await navigator.clipboard.writeText(reportText(report!)); setCopied("Copied."); }
    catch { setCopied("Copying unavailable."); }
  };
  return <>
    <MyopDialog title="Validate file" onClose={onClose} busy={saving} className="import-dialog">
      <div className={`import-result ${failed ? 'failed' : report ? 'passed' : 'checking'}`} aria-live="polite" aria-busy={!report && !error}>
        <span className="import-result-symbol" aria-hidden="true">{failed ? '!' : report ? '✓' : <span className="validation-spinner" />}</span>
        <div><p className="eyebrow">{kind === 'map' ? "01 / Network map" : "02 / SharePoint plan"}</p><h3>{heading}</h3><p className="import-filename">{file.name}</p></div>
      </div>
      {!report && !error && <><p className="note">The file, structure and equipment references are checked before import.</p>
        <ol className="validation-checks pending"><li><span className="validation-spinner" />Check file and structure</li><li><span>○</span>Check dates and equipment references</li><li><span>○</span>Prepare validation results</li></ol></>}
      {report && <>{report.valid === false && <Reason report={report} />}
        <div className="validation-metrics">{report.summary.map((text) => <span key={text}>{text}</span>)}
          <span className={report.errors ? 'missing' : ''}>{report.errors} Errors</span><span>{report.warnings} Notices</span></div>
        <ol className="validation-checks">{report.checks.map((check, i) => <li key={i} className={check.state} style={{ animationDelay: `${i * 65}ms` }}>
          <span className="validation-check-icon" aria-hidden="true">{check.state === 'passed' ? '✓' : check.state === 'warning' ? '!' : '×'}</span>
          <div><strong>{check.label}</strong><small>{check.detail}</small></div></li>)}</ol>
        <div className="actions validation-look">
          <button type="button" onClick={() => setLook({ kind: 'file', show: null })}>{kind === 'map' ? "View structure as a graph" : "View file as a table"}</button>
          {kind === 'plan' && <button type="button" onClick={() => setLook({ kind: 'plan-graph', show: null })}>View file as a graph</button>}
          {storedRows.length > 0 && <button type="button" onClick={() => setLook({ kind: 'stored-plan', show: null })}>Loaded plan as a table</button>}
          {report.issues.length > 0 && <button type="button" onClick={copy}>Copy report</button>}
          {copied && <small role="status">{copied}</small>}
        </div>
        {report.issues.length > 0 && <details className="validation-details" open={!report.valid}><summary>Validation report · {report.issues.length} entries</summary>
          <IssueList issues={report.issues} onShow={kind === 'plan' || storedRows.length ? showRow : undefined} /></details>}
        <p className="note">{report.valid ? report.warnings ? "The data can be used. Please review the notices in the validation report." : "All data is valid. You can now import the validated file." : "This file was not imported. Correct the listed errors and upload it again."}</p>
        {report.valid && nextStep && <p className="import-next-step"><b>{kind === 'map' ? "Next: Step 2 – Load Excel plan" : "Next: Step 3 – Open planning view"}</b><span>{kind === 'map' ? "Import the validated SVG to enable plan upload." : "Import the plan. In the overview, review both files and open the planning view."}</span></p>}
      </>}
      {unchecked && <div className="validation-reason" role="alert"><h4>The file was not validated</h4><b>{error}</b><p>This does not indicate whether the file is valid.</p></div>}
      {report && error && <p className="missing" role="alert">Not imported: {error}</p>}
      <div className="actions"><button disabled={saving} onClick={onClose}>{failed ? "Back to file selection" : "Cancel"}</button>
        {report?.valid && <button className="primary" disabled={saving} onClick={async () => {
          setSaving(true); setError('');
          try { const result = await api.applyImport(report.id!); token.current = null; onApply(result); }
          catch (err) { setError((err as Error).message); } finally { setSaving(false); }
        }}>{saving ? "Importing …" : kind === 'plan' ? nextStep ? "Import plan · Continue to overview" : "Open validated data" : nextStep ? "Import SVG · Continue to step 2" : "Import validated map"}</button>}
      </div>
    </MyopDialog>
    {look && report && <SubWindow modal onClose={() => setLook(null)}
      title={look.kind === 'stored-plan' ? "Loaded plan as a table" : kind === 'map' || look.kind === 'plan-graph' ? `Graph · ${file.name}` : `Table · ${file.name}`}>
      {look.kind === 'plan-graph'
        ? <Loaded key="plan-graph" load={() => api.filePlanGraph(file)}>{(graph) => <GraphExplorer data={graph} onShowRow={(sheet, row) => setLook({ kind: 'file', show: { sheet, row } })} />}</Loaded>
        : look.kind === 'stored-plan'
        ? <Loaded key="stored" load={api.planTable}>{(tables) => <SheetTable sheets={tables.sheets} issues={storedRows} show={look.show} />}</Loaded>
        : kind === 'map'
          ? <Loaded key="graph" load={() => api.fileGraph(file)}>{(graph) => <GraphExplorer data={graph} />}</Loaded>
          : <Loaded key="table" load={() => api.fileTable(file)}>{(tables) => <SheetTable sheets={tables.sheets} issues={report.issues} show={look.show} />}</Loaded>}
    </SubWindow>}
  </>;
}
