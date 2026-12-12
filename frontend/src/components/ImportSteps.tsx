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
    <Icon name="upload" />{replace ? "Select another file" : kind === 'map' ? "Select SVG file" : "Select Excel file"}
    <input ref={kind === 'plan' ? planInput : undefined} type="file" accept={kind === 'map' ? '.svg,image/svg+xml' : '.xlsx'}
      aria-label={kind === 'map' ? replace ? "Replace SVG" : "Load SVG" : replace ? "Replace plan" : "Load plan"}
      onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ''; if (file) onImport(kind, file); }} />
  </label>;
  const file = (kind: 'map' | 'plan') => <div className="process-file">
    <span className="process-check" aria-hidden="true">✓</span>
    <div><small>{kind === 'map' ? "SVG network map" : "Excel plan"}</small><strong>{kind === 'map' ? map?.filename ?? map?.title : plan?.filename}</strong>
      <small>{kind === 'map' ? `${map?.elements.length} equipment · ${map?.title}` : `${plan?.measures.length} measures · ${plan?.projects.length} Projects`}</small></div>
    <span className="process-file-status">Validated</span>
  </div>;
  return <section className="import-process" aria-label="Prepare your plan in three steps">
    <nav aria-label="Import process"><ol className="process-stepper">
      {([[1, "Network map", !!map], [2, 'Plan', planReady], [3, "Planning", false]] as const).map(([number, title, done]) => {
        const locked = number === 2 ? !map : number === 3 ? !planReady : false;
        return <li key={number} className={`${step === number ? 'current' : done ? 'complete' : 'pending'}${locked ? ' locked' : ''}`} aria-current={step === number ? 'step' : undefined}>
          <button disabled={locked} onClick={() => setReview(number)} aria-label={`Step ${number}: ${title}${locked ? " · locked" : ''}`}>
            <span className="process-node" aria-hidden="true">{done && step !== number ? '✓' : number}</span>
            <span><b>{title}</b><small>{step === number ? "Current step" : done ? "Completed" : locked ? "Locked" : "Up next"}</small></span>
          </button>
        </li>;
      })}
    </ol></nav>
    <div className="process-panel" key={step}>
      <div className="process-panel-heading"><span>Step {step} of 3</span><span>{step === 3 ? "Ready to start" : "Select file → validate → import"}</span></div>
      <h2>{step === 1 ? map ? "Your loaded network map." : "Start with the network map." : step === 2 ? planReady ? "Your loaded plan." : "Now add the matching plan." : "Everything is ready for planning."}</h2>
      <p className="process-description">{step === 1 ? map ? "This SVG remains saved. Continue using it or select another file." : "Load your network SVG file. After validation, continue with the Excel plan." : step === 2 ? planReady ? "The map and plan remain loaded. Continue using the plan or replace it." : "The map is loaded. Now add the matching Excel plan from SharePoint." : "Both files are validated and loaded. Open the map and timeline."}</p>
      {step === 1 && <div data-tour="load">{map ? <>{file('map')}<div className="process-replace">{upload('map', true)}</div></> : <div className="process-upload"><Icon name="upload" /><b>Select SVG network map</b><small>The structure and equipment references will then be validated.</small>{upload('map', false)}</div>}</div>}
      {step === 2 && <div data-tour="import">{file('map')}
        <div className="process-connection" aria-hidden="true">↓</div>
        {planReady ? <>{file('plan')}<div className="process-replace">{upload('plan', true)}</div></> : <div className="process-upload"><Icon name="upload" /><b>Add Excel plan</b><small>The SVG remains saved. Your plan will be checked against it before import.</small>{upload('plan', !!plan)}</div>}
      </div>}
      {step === 3 && <div className="process-summary">{file('map')}{file('plan')}</div>}
      {step === 3 && onView && <div className="process-views"><span>Review and validate data:</span>
        <button type="button" onClick={() => onView('table')}>Edit plan as a table</button>
        <button type="button" onClick={() => onView('graph')}>Open network graph</button></div>}
      <div className="process-footer">
        {step > 1 ? <button className="process-back" onClick={() => setReview(step === 3 ? 2 : 1)}>← Back</button> : <span />}
        {step === 1 && map && <button className="primary" onClick={() => setReview(planReady ? 3 : 2)}>{planReady ? "Continue to overview" : "Continue to plan"} →</button>}
        {step === 2 && planReady && <button className="primary" onClick={() => setReview(3)}>Continue to overview →</button>}
        {step === 3 && <button className="primary" onClick={onOpen}>Open planning view <span aria-hidden="true">↗</span></button>}
      </div>
    </div>
    <p className="process-status" role="status" aria-live="polite">{planReady ? "The map and plan are fully loaded. There is no need to upload them again." : step === 1 ? map ? "Your SVG is loaded. Select “Continue to plan” to proceed." : "Step 2 becomes available after importing a valid SVG." : "SVG loaded successfully. Next step: load the Excel plan."}</p>
    {map && !planReady && <button className="process-map-only" onClick={onOpen}>Optional: view the map only ↗</button>}
  </section>;
}
