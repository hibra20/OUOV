import { useEffect, useRef, useState } from 'react';
import type { MapData, Plan } from '../types';
import { Icon } from './Brand';

type Step = 1 | 2 | 3;
export function ImportSteps({ map, plan, focusPlan, onImport, onOpen, onView, onStepChange }: {
  map: MapData | null; plan: Plan | null; focusPlan: boolean;
  onImport: (kind: 'map' | 'plan', file: File) => void; onOpen: () => void;
  onView?: (view: 'table' | 'graph') => void;
  onStepChange?: (step: Step) => void;
}) {
  const planInput = useRef<HTMLInputElement>(null);
  const planReady = !!map && !!plan && !plan.issues.some((i) => i.severity === 'error');
  const [review, setReview] = useState<Step | null>(null);
  const step: Step = review ?? (planReady ? 3 : map ? 2 : 1);
  useEffect(() => setReview(null), [map, plan]);
  useEffect(() => onStepChange?.(step), [step, onStepChange]);
  useEffect(() => {
    if (focusPlan && step === 2) planInput.current?.focus({ preventScroll: true });
  }, [focusPlan, step, map]);
  const upload = (kind: 'map' | 'plan', replace: boolean) => <label className={`button${replace ? '' : ' primary'}`}>
    <Icon name="upload" />{replace ? 'Andere Datei auswählen' : kind === 'map' ? 'SVG-Datei auswählen' : 'Excel-Datei auswählen'}
    <input ref={kind === 'plan' ? planInput : undefined} type="file" accept={kind === 'map' ? '.svg,image/svg+xml' : '.xlsx'}
      aria-label={kind === 'map' ? replace ? 'SVG ersetzen' : 'SVG laden' : replace ? 'Plan ersetzen' : 'Plan laden'}
      onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ''; if (file) onImport(kind, file); }} />
  </label>;
  const file = (kind: 'map' | 'plan') => <div className="process-file">
    <span className="process-check" aria-hidden="true">✓</span>
    <div><small>{kind === 'map' ? 'SVG-Netzkarte' : 'Excel-Plan'}</small><strong>{kind === 'map' ? map?.filename ?? map?.title : plan?.filename}</strong>
      <small>{kind === 'map' ? `${map?.elements.length} Betriebsmittel · ${map?.title}` : `${plan?.measures.length} Maßnahmen · ${plan?.projects.length} Projekte`}</small></div>
    <span className="process-file-status">Geprüft</span>
  </div>;
  return <section className="import-process" aria-label="Planung in drei Schritten vorbereiten">
    <nav aria-label="Ladeprozess"><ol className="process-stepper">
      {([[1, 'Netzkarte', !!map], [2, 'Plan', planReady], [3, 'Planung', false]] as const).map(([number, title, done]) => {
        const locked = number === 2 ? !map : number === 3 ? !planReady : false;
        return <li key={number} className={`${step === number ? 'current' : done ? 'complete' : 'pending'}${locked ? ' locked' : ''}`} aria-current={step === number ? 'step' : undefined}>
          <button disabled={locked} onClick={() => setReview(number)} aria-label={`Schritt ${number}: ${title}${locked ? ' · noch gesperrt' : ''}`}>
            <span className="process-node" aria-hidden="true">{done && step !== number ? '✓' : number}</span>
            <span><b>{title}</b><small>{step === number ? 'Aktueller Schritt' : done ? 'Abgeschlossen' : locked ? 'Noch gesperrt' : 'Als Nächstes'}</small></span>
          </button>
        </li>;
      })}
    </ol></nav>
    <div className="process-panel" key={step}>
      <div className="process-panel-heading"><span>Schritt {step} von 3</span><span>{step === 3 ? 'Bereit zum Start' : 'Datei auswählen → prüfen → übernehmen'}</span></div>
      <h2>{step === 1 ? map ? 'Deine geladene Netzkarte.' : 'Zuerst die Netzkarte.' : step === 2 ? planReady ? 'Dein geladener Plan.' : 'Jetzt den passenden Plan.' : 'Alles bereit für die Planung.'}</h2>
      <p className="process-description">{step === 1 ? map ? 'Diese SVG bleibt gespeichert. Du kannst sie weiterverwenden oder eine andere Datei auswählen.' : 'Lade die SVG-Datei deines Netzes. Nach der Prüfung geht es direkt mit dem Excel-Plan weiter.' : step === 2 ? planReady ? 'Netzkarte und Plan bleiben geladen. Du kannst den Plan weiterverwenden oder ersetzen.' : 'Die Netzkarte ist geladen. Ergänze jetzt den zugehörigen Excel-Plan aus SharePoint.' : 'Beide Dateien sind geprüft und geladen. Öffne jetzt die Netzkarte und den Zeitplan.'}</p>
      {step === 1 && <div data-tour="load">{map ? <>{file('map')}<div className="process-replace">{upload('map', true)}</div></> : <div className="process-upload"><Icon name="upload" /><b>SVG-Netzkarte auswählen</b><small>Die Struktur und Betriebsmittel-Kennungen werden anschließend geprüft.</small>{upload('map', false)}</div>}</div>}
      {step === 2 && <div data-tour="import">{file('map')}
        <div className="process-connection" aria-hidden="true">↓</div>
        {planReady ? <>{file('plan')}<div className="process-replace">{upload('plan', true)}</div></> : <div className="process-upload"><Icon name="upload" /><b>Excel-Plan hinzufügen</b><small>Die SVG bleibt gespeichert. Dein Plan wird vor der Übernahme damit abgeglichen.</small>{upload('plan', !!plan)}</div>}
      </div>}
      {step === 3 && <div className="process-summary">{file('map')}{file('plan')}</div>}
      {step === 3 && onView && <div className="process-views"><span>Daten ansehen und prüfen:</span>
        <button type="button" onClick={() => onView('table')}>Plan als Tabelle bearbeiten</button>
        <button type="button" onClick={() => onView('graph')}>Netzgraph öffnen</button></div>}
      <div className="process-footer">
        {step > 1 ? <button className="process-back" onClick={() => setReview(step === 3 ? 2 : 1)}>← Zurück</button> : <span />}
        {step === 1 && map && <button className="primary" onClick={() => setReview(planReady ? 3 : 2)}>{planReady ? 'Weiter zur Übersicht' : 'Weiter zum Plan'} →</button>}
        {step === 2 && planReady && <button className="primary" onClick={() => setReview(3)}>Weiter zur Übersicht →</button>}
        {step === 3 && <button className="primary" onClick={onOpen}>Planung öffnen <span aria-hidden="true">↗</span></button>}
      </div>
    </div>
    <p className="process-status" role="status" aria-live="polite">{planReady ? 'Netzkarte und Plan sind vollständig geladen. Ein erneuter Upload ist nicht nötig.' : step === 1 ? map ? 'Deine SVG ist geladen. Mit „Weiter zum Plan“ setzt du den Ablauf fort.' : 'Schritt 2 wird nach Übernahme einer gültigen SVG freigeschaltet.' : 'SVG erfolgreich geladen. Nächster Schritt: Excel-Plan laden.'}</p>
    {map && !planReady && <button className="process-map-only" onClick={onOpen}>Optional: nur die Netzkarte ansehen ↗</button>}
  </section>;
}
