import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import type { ImportReport, MapData, Plan } from '../types';
import { MyopDialog } from './Myop';

export function ImportReview({ file, kind, onClose, onApply, nextStep = false }: {
  nextStep?: boolean;
  file: File; kind: 'map' | 'plan'; onClose: () => void;
  onApply: (result: { kind: 'map' | 'plan'; map: MapData; plan: Plan | null }) => void;
}) {
  const [report, setReport] = useState<ImportReport | null>(null);
  const [error, setError] = useState(''), [saving, setSaving] = useState(false);
  const token = useRef<string | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    api.validateImport(kind, file, abort.signal).then((result) => {
      if (!abort.signal.aborted) { token.current = result.id; setReport(result); }
    }).catch((err) => { if (!abort.signal.aborted) setError(err.message); });
    return () => { abort.abort(); if (token.current) void api.discardImport(token.current).catch(() => {}); };
  }, [file, kind]);
  const failed = !!error || report?.valid === false;
  const heading = failed ? 'Daten bitte korrigieren' : report ? 'Prüfung abgeschlossen' : 'Daten werden geprüft';
  return <MyopDialog title="Datei prüfen" onClose={onClose} busy={saving}>
    <div className={`import-result ${failed ? 'failed' : report ? 'passed' : 'checking'}`} aria-live="polite" aria-busy={!report && !error}>
      <span className="import-result-symbol" aria-hidden="true">{failed ? '!' : report ? '✓' : <span className="validation-spinner" />}</span>
      <div><p className="eyebrow">{kind === 'map' ? '01 / Netzkarte' : '02 / SharePoint-Plan'}</p><h3>{heading}</h3><p className="import-filename">{file.name}</p></div>
    </div>
    {!report && !error && <><p className="note">Datei, Struktur und Zuordnungen werden vor der Übernahme geprüft.</p>
      <ol className="validation-checks pending"><li><span className="validation-spinner" />Datei und Struktur prüfen</li><li><span>○</span>Termine und Kennungen abgleichen</li><li><span>○</span>Prüfergebnis bereitstellen</li></ol></>}
    {report && <><div className="validation-metrics">{report.summary.map((text) => <span key={text}>{text}</span>)}
      <span className={report.errors ? 'missing' : ''}>{report.errors} Fehler</span><span>{report.warnings} Hinweise</span></div>
      <ol className="validation-checks">{report.checks.map((check, i) => <li key={i} className={check.state} style={{ animationDelay: `${i * 65}ms` }}>
        <span className="validation-check-icon" aria-hidden="true">{check.state === 'passed' ? '✓' : check.state === 'warning' ? '!' : '×'}</span>
        <div><strong>{check.label}</strong><small>{check.detail}</small></div></li>)}</ol>
      {report.issues.length > 0 && <details className="validation-details" open={!report.valid}><summary>Prüfprotokoll · {report.issues.length} Einträge</summary>
        <ul>{report.issues.map((issue, i) => <li key={i} className={issue.severity === 'error' ? 'missing' : ''}>
          <b>{issue.sheet}{issue.row ? ` · Zeile ${issue.row}` : ''}{issue.column ? ` · ${issue.column}` : ''}</b><span>{issue.message}</span></li>)}</ul></details>}
      <p className="note">{report.valid ? report.warnings ? 'Die Daten sind verwendbar. Bitte beachte die Hinweise im Prüfprotokoll.' : 'Alle Daten in Ordnung. Du kannst die geprüfte Datei jetzt übernehmen.' : 'Diese Datei wurde nicht übernommen. Bitte die aufgeführten Fehler korrigieren und erneut hochladen.'}</p>
      {report.valid && nextStep && <p className="import-next-step"><b>{kind === 'map' ? 'Danach: Schritt 2 – Excel-Plan laden' : 'Danach: Schritt 3 – Planung öffnen'}</b><span>{kind === 'map' ? 'Übernimm die geprüfte SVG, um den Plan-Upload freizuschalten.' : 'Übernimm den Plan. In der Übersicht kannst du beide Dateien prüfen und die Planung öffnen.'}</span></p>}
    </>}
    {error && <p className="missing" role="alert">{error}</p>}
    <div className="actions"><button disabled={saving} onClick={onClose}>{failed ? 'Zur Dateiauswahl' : 'Abbrechen'}</button>
      {report?.valid && <button className="primary" disabled={saving} onClick={async () => {
        setSaving(true); setError('');
        try { const result = await api.applyImport(report.id!); token.current = null; onApply(result); }
        catch (err) { setError((err as Error).message); } finally { setSaving(false); }
      }}>{saving ? 'Wird übernommen …' : kind === 'plan' ? nextStep ? 'Plan übernehmen · Weiter zur Übersicht' : 'Validierte Daten öffnen' : nextStep ? 'SVG übernehmen · Weiter zu Schritt 2' : 'Geprüfte Karte übernehmen'}</button>}
    </div>
  </MyopDialog>;
}
