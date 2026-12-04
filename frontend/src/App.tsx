import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from './api';
import { APP_NAME, APP_SUBTITLE, Brand, Icon, Sculpture } from './components/Brand';
import { FilterRail } from './components/FilterRail';
import { MapView, selectable, type Focus } from './components/MapView';
import { ProblemDialog } from './components/ProblemDialog';
import { SidePanel, type Tab } from './components/SidePanel';
import { SimulationBar } from './components/SimulationBar';
import { Splitter } from './components/Splitter';
import { Timeline } from './components/Timeline';
import { Tour, tourSeen } from './components/Tour';
import { VisibilityPanel } from './components/VisibilityPanel';
import { download, exportPng, saveThroughProgram } from './export';
import { DEFAULT_LAYOUT, LIMITS, fit, loadLayout, saveLayout, type Pane, type Size } from './layout';
import { exportSvg } from './map/mapScene';
import { whyNotShown } from './map/reasons';
import { EVERYTHING, hiddenIds, loadVisibility, saveVisibility } from './map/visibility';
import { dates, label } from './simulation';
import { defaultWindow } from './timescale';
import type { MapData, Meta, Plan, Scene, ViewFilter } from './types';
import { useSimulation } from './useSimulation';

const NO_FILTER: ViewFilter = {
  start: null, end: null, mode: 'massnahmen', kinds: ['FS', 'ABN', 'IBN', 'PROJECT'],
  statuses: [], projects: null, operators: null,
};
const INACTIVE = ['Postponed', 'Rejected', 'Cancelled'];
const PANES: [Pane, string][] = [['rail', 'Filter'], ['gantt', 'Zeitplan'], ['side', 'Details']];
const today = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Berlin' }).format(new Date());

function useViewport() {
  const read = () => ({ width: window.innerWidth, height: window.innerHeight });
  const [size, setSize] = useState(read);
  useEffect(() => {
    const update = () => setSize(read());
    window.addEventListener('resize', update);
    return () => window.removeEventListener('resize', update);
  }, []);
  return size;
}

export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [map, setMap] = useState<MapData | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [filter, setFilter] = useState<ViewFilter>(NO_FILTER);
  const [scene, setScene] = useState<Scene | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [manuallyHidden, setManuallyHidden] = useState<string[]>([]);
  const [ghost, setGhost] = useState(false);
  const [visibility, setVisibility] = useState(loadVisibility);
  const [tab, setTab] = useState<Tab>('measures');
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);
  const [showProblems, setShowProblems] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [layout, setLayout] = useState(loadLayout);
  const [touring, setTouring] = useState(false);
  const viewport = useViewport();
  // the introduction needs every area on the screen; what the user had closed stays remembered
  const closed = touring ? DEFAULT_LAYOUT.closed : layout.closed;
  const sizes = fit({ ...layout, closed }, viewport.width, viewport.height);
  const simulation = useSimulation(filter, plan, map, setMessage);
  const sim = simulation.control.state;
  const shownScene = simulation.scene ?? scene; // while simulating: the current step
  useEffect(() => saveLayout(layout), [layout]);
  const resize = (size: Size) => (value: number | null) => setLayout((l) => ({ ...l, [size]: value ?? DEFAULT_LAYOUT[size] }));
  const open = (pane: Pane, value: boolean) => setLayout((l) => ({ ...l, closed: { ...l.closed, [pane]: !value } }));

  const active = useMemo(() => new Set(scene?.active ?? []), [scene]);
  const elements = useMemo(() => new Map(map?.elements.map((e) => [e.id, e]) ?? []), [map]);
  const filtered = useMemo(() => hiddenIds(elements, visibility), [elements, visibility]);
  const drawing = useMemo(
    () => ({ ghost, manuallyHidden, filtered, stationNames: visibility.stationNames, lineNames: visibility.lineNames }),
    [ghost, manuallyHidden, filtered, visibility],
  );
  useEffect(() => saveVisibility(visibility), [visibility]);
  const problems = useMemo(() => plan?.issues.filter((i) => i.severity === 'error') ?? [], [plan]);
  // every newly read plan (import, other map, start) says at once what it could not show
  useEffect(() => setShowProblems(problems.length > 0), [problems]);
  useEffect(() => setMessage(null), [filter, visibility, manuallyHidden]);
  const planStart = useMemo(() => plan?.measures.map((m) => m.start.slice(0, 10)).sort()[0] ?? null, [plan]);

  const run = useCallback(async (task: () => Promise<void>) => {
    setBusy(true);
    setMessage(null);
    try {
      await task();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }, []);

  const showMap = (data: MapData | null) => {
    setMap(data);
    setScene(null);
    setSelected(null);
    setManuallyHidden([]);
    setVisibility((v) => ({ ...v, hiddenOperators: [] }));
    setFocus(null);
  };
  const showPlan = (next: Plan | null) => {
    setPlan(next);
    setScene(null);
    const window = next && defaultWindow(next, today());
    setFilter((f) => ({ ...f, start: window?.start ?? null, end: window?.end ?? null, mode: 'massnahmen', projects: null }));
    setTab('measures');
  };

  useEffect(() => {
    run(async () => {
      const info = await api.meta();
      saveThroughProgram(info.window);
      setMeta(info);
      setFilter((f) => ({ ...f, statuses: info.statuses.filter((s) => !INACTIVE.includes(s)) }));
      showMap(await api.map());
      showPlan(await api.plan());
      if (!tourSeen()) setTouring(true);
    });
  }, [run]);

  useEffect(() => {
    if (!map || !plan || !filter.statuses) return;
    const abort = new AbortController();
    api.scene(simulation.span, abort.signal).then(setScene).catch((error) => {
      if (!abort.signal.aborted) setMessage(error.message);
    });
    return () => abort.abort();
  }, [map, plan, filter.statuses, simulation.span]);

  const focusOn = (ids: string[]) => setFocus((f) => ({ ids, nonce: (f?.nonce ?? 0) + 1 }));
  /** Select and show equipment; say so if some of it cannot be seen highlighted. */
  const pick = (ids: string[], measure?: number) => {
    const context = {
      elements, ghost, filtered: new Set(filtered), manual: new Set(manuallyHidden),
      removed: new Map(shownScene?.hidden.map((h) => [h.element_id, h]) ?? []),
    };
    const checked = ids.map((id) => [id, whyNotShown(id, context)] as const);
    const reasons = checked.map(([, reason]) => reason).filter((r): r is string => r !== null);
    const visible = checked.filter(([, reason]) => reason === null).map(([id]) => id);
    if (measure !== undefined && shownScene && plan && !shownScene.active.includes(measure)) {
      const why = sim ? `läuft im simulierten Schritt ${label(sim)} nicht` : 'liegt außerhalb von Zeitfenster oder Filtern';
      reasons.unshift(`Maßnahme ${plan.measures[measure].id} ${why}`);
    }
    setMessage(reasons.length ? `Nicht hervorgehoben: ${reasons.slice(0, 3).join('; ')}${reasons.length > 3 ? ` und ${reasons.length - 3} weitere` : ''}.` : null);
    const shown = visible.length ? visible : ids;
    setSelected(shown.length ? selectable(elements, shown[0]) : null);
    if (visible.length) focusOn(visible);
  };
  const filename = (extension: string) => {
    const { start, end } = sim ? dates(sim) : filter;
    return `netzkarte_${start ?? 'gesamt'}${end && end !== start ? `_${end}` : ''}.${extension}`;
  };

  const showDemo = () => run(async () => { showMap(await api.demo()); showPlan(await api.plan()); });

  const chooseFile = (label: string, accept: string, use: (file: File) => Promise<void>, primary = false, tour?: string) => (
    <label className={primary ? 'button primary' : 'button'} data-tour={tour}>
      {label}
      <Icon name={primary ? 'plus' : 'upload'} />
      <input type="file" accept={accept} onChange={(event) => {
        const file = event.target.files?.[0];
        event.target.value = '';
        if (file) run(() => use(file));
      }} />
    </label>
  );

  return (
    <div className="app">
      <header>
        <Brand />
        {map && (
          <div className="group views" role="group" aria-label="Bereiche ein- und ausblenden" data-tour="views">
            {PANES.map(([pane, label]) => (
              <button key={pane} aria-pressed={!closed[pane]} onClick={() => open(pane, closed[pane])}>{label}</button>
            ))}
          </div>
        )}
        <div className="actions">
          {chooseFile('Karte laden', '.svg,image/svg+xml', async (file) => { showMap(await api.uploadMap(file)); showPlan(await api.plan()); }, false, 'load')}
          {problems.length > 0 && <button className="problem-button" onClick={() => setShowProblems(true)}><Icon name="alert" />{problems.length} nicht darstellbar</button>}
          {map && <button data-tour="template" onClick={() => run(async () => download(await api.template(), 'gridhorizon-planvorlage.xlsx'))}>Excel-Vorlage<Icon name="download" /></button>}
          {map && chooseFile('Plan importieren', '.xlsx', async (file) => showPlan(await api.uploadPlan(file)), true, 'import')}
          {plan && <button onClick={() => run(async () => { await api.closePlan(); showPlan(null); })}>Plan schließen</button>}
          {map && (
            <div className="group" role="group" aria-label="Karte exportieren" data-tour="export">
              <button onClick={() => run(() => download(new Blob([exportSvg(svgRef.current!).text], { type: 'image/svg+xml' }), filename('svg')))} aria-label="SVG exportieren" title="Ansicht als SVG exportieren"><Icon name="download" />SVG</button>
              <button onClick={() => run(async () => download(await exportPng(svgRef.current!), filename('png')))} aria-label="PNG exportieren" title="Ansicht als PNG exportieren">PNG</button>
            </div>
          )}
          <button className="help" data-tour="help" onClick={() => setTouring(true)} aria-label="Einführung zeigen" title="Einführung zeigen">?</button>
        </div>
      </header>

      {message && <div className="alert" role="alert">{message}<button onClick={() => setMessage(null)} aria-label="Meldung schließen"><Icon name="close" /></button></div>}

      {!meta || !map ? (
        <div className="welcome">
          {busy ? <p>Wird geladen …</p> : (
            <div className="hero">
              <div>
                <p className="eyebrow">{APP_NAME} {APP_SUBTITLE}</p>
                <h1>Freischaltungen.<span>Auf der Netzkarte.</span></h1>
                <p className="lead">Lade eine Netzkarte (SVG mit Betriebsmittel-Gruppen) und importiere danach den Plan als Excel-Datei. Oder probiere das Werkzeug mit einem frei erfundenen Beispielnetz.</p>
                <div className="actions">
                  {chooseFile('Karte laden', '.svg,image/svg+xml', async (file) => { showMap(await api.uploadMap(file)); showPlan(await api.plan()); }, true)}
                  <button onClick={showDemo}>Beispiel laden</button>
                </div>
              </div>
              <Sculpture />
            </div>
          )}
        </div>
      ) : (
        <main style={{
          ['--rail-w' as string]: `${sizes.rail}px`, ['--side-w' as string]: `${sizes.side}px`,
          ['--gantt-h' as string]: `${sizes.gantt}px`, ['--detail-h' as string]: `${layout.detail}px`,
        }}>
          <FilterRail meta={meta} plan={plan} elements={elements} filter={filter} planStart={planStart} ghost={ghost}
            onChange={(change) => setFilter((f) => ({ ...f, ...change }))} onGhost={setGhost}
            onPick={(id) => pick([id])} hidden={closed.rail}>
            <VisibilityPanel elements={elements} visibility={visibility} onChange={setVisibility}
              manual={manuallyHidden.length}
              onReset={() => { setVisibility(EVERYTHING); setManuallyHidden([]); }} />
          </FilterRail>
          {!closed.rail && (
            <Splitter axis="x" label="Breite der Filter" value={sizes.rail} min={LIMITS.rail[0]} max={sizes.max.rail}
              onChange={resize('rail')} onReset={() => resize('rail')(null)} />
          )}
          <div className="stage">
            <MapView map={map} caption={plan ? `${sim ? `Simulation ${label(sim)} · ` : ''}${plan.filename}` : 'noch kein Plan'}
              elements={elements} scene={plan ? shownScene : null} drawing={drawing}
              selected={selected} focus={focus} onSelect={setSelected} svgRef={svgRef}>
              {plan && <SimulationBar simulation={simulation.control} />}
            </MapView>
            {!closed.gantt && (
              <Splitter axis="y" invert label="Höhe des Zeitplans" value={sizes.gantt} min={LIMITS.gantt[0]} max={sizes.max.gantt}
                onChange={resize('gantt')} onReset={() => resize('gantt')(null)} />
            )}
            {plan ? (
              <Timeline meta={meta} plan={plan} elements={elements} filter={filter} active={active}
                selected={selected} today={today()} simulation={sim} collapsed={closed.gantt} onCollapse={() => open('gantt', closed.gantt)}
                names={sizes.names} namesMax={sizes.max.names} onNames={resize('names')}
                onWindow={(start, end) => setFilter((f) => ({ ...f, start, end }))} onPick={pick} />
            ) : (
              !closed.gantt && <div className="timeline empty" data-tour="gantt">Noch kein Plan. Lade die Excel-Vorlage herunter, fülle das Blatt „Massnahmen“ aus und importiere die Datei.</div>
            )}
          </div>
          {!closed.side && (
            <Splitter axis="x" invert label="Breite der Details" value={sizes.side} min={LIMITS.side[0]} max={sizes.max.side}
              onChange={resize('side')} onReset={() => resize('side')(null)} />
          )}
          <SidePanel meta={meta} plan={plan} scene={plan ? shownScene : null} elements={elements} selected={selected}
            manuallyHidden={manuallyHidden} filtered={filtered} tab={tab} onTab={setTab} onSelect={setSelected} onFocus={pick}
            hidden={closed.side} detailHeight={layout.detail} onDetailHeight={resize('detail')}
            onToggleHidden={(id) => setManuallyHidden((list) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]))} />
        </main>
      )}
      {showProblems && plan && (
        <ProblemDialog filename={plan.filename} problems={problems} onClose={() => setShowProblems(false)}
          onDetails={() => { setShowProblems(false); setSelected(null); setTab('import'); open('side', true); }} />
      )}
      {touring && <Tour hasMap={!!map} busy={busy} onDemo={showDemo} onClose={() => setTouring(false)} />}
      <footer>
        <span> </span>
        <span>{APP_NAME} {APP_SUBTITLE}</span>
      </footer>
    </div>
  );
}
