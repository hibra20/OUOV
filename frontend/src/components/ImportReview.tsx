import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import type { ImportReport, Issue, MapData, Plan } from '../types';
import { GraphExplorer } from './GraphExplorer';
import { errorsFirst, Facts, IssueList, reportText, where } from './IssueList';
import { Loaded } from './Loaded';
import { MyopDialog } from './Myop';
import { SheetTable, type Place } from './SheetTable';
import { SubWindow } from './SubWindow';

const STORED = 'Geladener Plan · ';
type Look = { kind: 'file' | 'stored-plan' | 'plan-graph'; show: Place | null };

/** The first reason, up front: nobody should have to look for it. */
function Reason({ report }: { report: ImportReport }) {
  const errors = errorsFirst(report.issues).filter((i) => i.severity === 'error');
  if (!errors.length) return null;
  const first = errors[0];
  const stored = report.kind === 'map' && errors.every((i) => i.sheet.startsWith(STORED));
  return (
    <div className="validation-reason" role="alert">
      <h4>{report.kind === 'map' ? 'Warum die SVG nicht passt' : 'Warum die Excel-Datei nicht passt'}</h4>
      {stored && <p>Die SVG selbst ist lesbar. Aber {errors.length === 1 ? 'ein Eintrag' : `${errors.length.toLocaleString('de-DE')} Einträge`} des geladenen Plans {errors.length === 1 ? 'findet' : 'finden'} in ihr nicht das passende Betriebsmittel.</p>}
      <b>{first.message}</b>
      <small>{where(first)}</small>
      <Facts issue={first} />
      {errors.length > 1 && <p>Dazu {errors.length === 2 ? 'ein weiterer' : `${(errors.length - 1).toLocaleString('de-DE')} weitere`} Fehler im Prüfprotokoll.</p>}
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
  const heading = unchecked ? 'Prüfung nicht möglich' : failed ? 'Daten bitte korrigieren' : report ? 'Prüfung abgeschlossen' : 'Daten werden geprüft';
  const storedRows: Issue[] = report?.issues.filter((i) => i.sheet.startsWith(STORED)).map((i) => ({ ...i, sheet: i.sheet.slice(STORED.length) })) ?? [];
  const showRow = (issue: Issue) => setLook(issue.sheet.startsWith(STORED)
    ? { kind: 'stored-plan', show: { sheet: issue.sheet.slice(STORED.length), row: issue.row! } }
    : { kind: 'file', show: { sheet: issue.sheet, row: issue.row! } });
  const copy = async () => {
    try { await navigator.clipboard.writeText(reportText(report!)); setCopied('Kopiert.'); }
    catch { setCopied('Kopieren nicht möglich.'); }
  };
  return <>
    <MyopDialog title="Datei prüfen" onClose={onClose} busy={saving} className="import-dialog">
      <div className={`import-result ${failed ? 'failed' : report ? 'passed' : 'checking'}`} aria-live="polite" aria-busy={!report && !error}>
        <span className="import-result-symbol" aria-hidden="true">{failed ? '!' : report ? '✓' : <span className="validation-spinner" />}</span>
        <div><p className="eyebrow">{kind === 'map' ? '01 / Netzkarte' : '02 / SharePoint-Plan'}</p><h3>{heading}</h3><p className="import-filename">{file.name}</p></div>
      </div>
      {!report && !error && <><p className="note">Datei, Struktur und Zuordnungen werden vor der Übernahme geprüft.</p>
        <ol className="validation-checks pending"><li><span className="validation-spinner" />Datei und Struktur prüfen</li><li><span>○</span>Termine und Kennungen abgleichen</li><li><span>○</span>Prüfergebnis bereitstellen</li></ol></>}
      {report && <>{report.valid === false && <Reason report={report} />}
        <div className="validation-metrics">{report.summary.map((text) => <span key={text}>{text}</span>)}
          <span className={report.errors ? 'missing' : ''}>{report.errors} Fehler</span><span>{report.warnings} Hinweise</span></div>
        <ol className="validation-checks">{report.checks.map((check, i) => <li key={i} className={check.state} style={{ animationDelay: `${i * 65}ms` }}>
          <span className="validation-check-icon" aria-hidden="true">{check.state === 'passed' ? '✓' : check.state === 'warning' ? '!' : '×'}</span>
          <div><strong>{check.label}</strong><small>{check.detail}</small></div></li>)}</ol>
        <div className="actions validation-look">
          <button type="button" onClick={() => setLook({ kind: 'file', show: null })}>{kind === 'map' ? 'Struktur als Graph ansehen' : 'Datei als Tabelle ansehen'}</button>
          {kind === 'plan' && <button type="button" onClick={() => setLook({ kind: 'plan-graph', show: null })}>Datei als Graph ansehen</button>}
          {storedRows.length > 0 && <button type="button" onClick={() => setLook({ kind: 'stored-plan', show: null })}>Geladenen Plan als Tabelle</button>}
          {report.issues.length > 0 && <button type="button" onClick={copy}>Bericht kopieren</button>}
          {copied && <small role="status">{copied}</small>}
        </div>
        {report.issues.length > 0 && <details className="validation-details" open={!report.valid}><summary>Prüfprotokoll · {report.issues.length} Einträge</summary>
          <IssueList issues={report.issues} onShow={kind === 'plan' || storedRows.length ? showRow : undefined} /></details>}
        <p className="note">{report.valid ? report.warnings ? 'Die Daten sind verwendbar. Bitte beachte die Hinweise im Prüfprotokoll.' : 'Alle Daten in Ordnung. Du kannst die geprüfte Datei jetzt übernehmen.' : 'Diese Datei wurde nicht übernommen. Bitte die aufgeführten Fehler korrigieren und erneut hochladen.'}</p>
        {report.valid && nextStep && <p className="import-next-step"><b>{kind === 'map' ? 'Danach: Schritt 2 – Excel-Plan laden' : 'Danach: Schritt 3 – Planung öffnen'}</b><span>{kind === 'map' ? 'Übernimm die geprüfte SVG, um den Plan-Upload freizuschalten.' : 'Übernimm den Plan. In der Übersicht kannst du beide Dateien prüfen und die Planung öffnen.'}</span></p>}
      </>}
      {unchecked && <div className="validation-reason" role="alert"><h4>Die Datei wurde nicht geprüft</h4><b>{error}</b><p>Das sagt nichts darüber, ob die Datei in Ordnung ist.</p></div>}
      {report && error && <p className="missing" role="alert">Nicht übernommen: {error}</p>}
      <div className="actions"><button disabled={saving} onClick={onClose}>{failed ? 'Zur Dateiauswahl' : 'Abbrechen'}</button>
        {report?.valid && <button className="primary" disabled={saving} onClick={async () => {
          setSaving(true); setError('');
          try { const result = await api.applyImport(report.id!); token.current = null; onApply(result); }
          catch (err) { setError((err as Error).message); } finally { setSaving(false); }
        }}>{saving ? 'Wird übernommen …' : kind === 'plan' ? nextStep ? 'Plan übernehmen · Weiter zur Übersicht' : 'Validierte Daten öffnen' : nextStep ? 'SVG übernehmen · Weiter zu Schritt 2' : 'Geprüfte Karte übernehmen'}</button>}
      </div>
    </MyopDialog>
    {look && report && <SubWindow modal onClose={() => setLook(null)}
      title={look.kind === 'stored-plan' ? 'Geladener Plan als Tabelle' : kind === 'map' || look.kind === 'plan-graph' ? `Graph · ${file.name}` : `Tabelle · ${file.name}`}>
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
