import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, onSessionLost } from './api';
import { APP_NAME, APP_SUBTITLE, Brand, Icon } from './components/Brand';
import { FilterRail } from './components/FilterRail';
import { MapView, selectable, type Focus } from './components/MapView';
import { ProblemDialog } from './components/ProblemDialog';
import { SidePanel, type Tab } from './components/SidePanel';
import { SimulationBar } from './components/SimulationBar';
import { Splitter } from './components/Splitter';
import { Timeline } from './components/Timeline';
import { ConfirmChange, MeetingSummary, StartMeeting } from './components/Myop';
import { fsKey, planningView } from './myop';
import { Tour, tourSeen } from './components/Tour';
import { VisibilityPanel } from './components/VisibilityPanel';
import { download, exportPng, saveThroughProgram } from './export';
import { DEFAULT_LAYOUT, LIMITS, fit, loadLayout, saveLayout, type Pane, type Size } from './layout';
import { exportSvg } from './map/mapScene';
import { whyNotShown } from './map/reasons';
import { EVERYTHING, hiddenIds, loadVisibility, saveVisibility } from './map/visibility';
import { dates, label } from './simulation';
import { defaultWindow } from './timescale';
import type { DateChange, DiscussionRequest, MapData, Meta, Plan, Scene, ViewFilter } from './types';
import { useSimulation } from './useSimulation';
import { useFullscreen } from './useFullscreen';
import { ImportReview } from './components/ImportReview';
import { ImportSteps } from './components/ImportSteps';
import { LoadedData } from './components/LoadedData';
import { PaneToggle } from './components/PaneToggle';
import { GraphExplorer } from './components/GraphExplorer';
import { Loaded } from './components/Loaded';
import { SessionLost } from './components/SessionLost';
import { EMPTY_DRAFT, pending, PlanEditor, type Draft } from './components/PlanEditor';
import type { Place } from './components/SheetTable';
import { SubWindow } from './components/SubWindow';
import { MyopDialog } from './components/Myop';

const NO_FILTER: ViewFilter = {
  planning_state: 'myop',
  start: null, end: null, mode: 'massnahmen', kinds: ['FS', 'ABN', 'IBN', 'PROJECT'],
  statuses: [], projects: null, operators: null,
};
const INACTIVE = ['Postponed', 'Rejected', 'Cancelled'];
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
  const appRef = useRef<HTMLDivElement>(null);
  const [home, setHome] = useState(true);
  const [confirmHome, setConfirmHome] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [resetError, setResetError] = useState<string | null>(null);
  const [importing, setImporting] = useState<{ file: File; kind: 'map' | 'plan' } | null>(null);
  const [focusPlanUpload, setFocusPlanUpload] = useState(false);
  const [preparationStep, setPreparationStep] = useState<1 | 2 | 3 | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [map, setMap] = useState<MapData | null>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [startingMeeting, setStartingMeeting] = useState(false);
  const [pendingChanges, setPendingChanges] = useState<DateChange[] | null>(null);
  const [summary, setSummary] = useState<string | null>(null);
  const [selectedFs, setSelectedFs] = useState<string | null>(null);
  const meeting = plan?.meetings?.find((m) => !m.ended_at);
  const [filter, setFilter] = useState<ViewFilter>(NO_FILTER);
  const displayedPlan = useMemo(() => planningView(plan, filter.planning_state !== 'original'), [plan, filter.planning_state]);
  const [scene, setScene] = useState<Scene | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [manuallyHidden, setManuallyHidden] = useState<string[]>([]);
  const [ghost, setGhost] = useState(false);
  const [visibility, setVisibility] = useState(loadVisibility);
  const [tab, setTab] = useState<Tab>('measures');
  const [message, setMessage] = useState<string | null>(null);
  const [restoreProblem, setRestoreProblem] = useState<string | null>(null); // stored files that could not be read
  const [confirmDemo, setConfirmDemo] = useState(false);
  const [lost, setLost] = useState<string | null>(null); // why the program no longer accepts this page
  useEffect(() => onSessionLost(setLost), []);
  const [windows, setWindows] = useState({ table: false, graph: false });
  const show = (name: 'table' | 'graph', value: boolean) => setWindows((w) => ({ ...w, [name]: value }));
  const [board, setBoard] = useState<'map' | 'table' | 'graph'>('map'); // what fills the middle of the planning view
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT); // entered in the table, not yet taken over
  const [place, setPlace] = useState<Place | null>(null); // the row of the table asked for
  const graphVersion = useMemo(() => ({}), [map, plan]);
  const unsaved = pending(draft) > 0;
  useEffect(() => {
    if (!unsaved) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [unsaved]);
  const fullscreen = useFullscreen(appRef, setMessage);
  const [busy, setBusy] = useState(true);
  const [showProblems, setShowProblems] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [layout, setLayout] = useState(loadLayout);
  const [touring, setTouring] = useState(false);
  const viewport = useViewport();
  // the introduction needs every area on the screen; what the user had closed stays remembered
  const closed = touring ? DEFAULT_LAYOUT.closed : layout.closed;
  const sizes = fit({ ...layout, closed }, viewport.width, viewport.height);
  const simulation = useSimulation(filter, displayedPlan, map, setMessage);
  const sim = simulation.control.state;
  const shownScene = simulation.scene ?? scene; // while simulating: the current step
  useEffect(() => saveLayout(layout), [layout]);
  const resize = (size: Size) => (value: number | null) => setLayout((l) => ({ ...l, [size]: value ?? DEFAULT_LAYOUT[size] }));
  const open = (pane: Pane, value: boolean) => setLayout((l) => ({ ...l, closed: { ...l.closed, [pane]: !value } }));

  const active = useMemo(() => new Set(scene?.active ?? []), [scene]);
  const elements = useMemo(() => new Map(map?.elements.map((e) => [e.id, e]) ?? []), [map]);
  const filtered = useMemo(() => hiddenIds(elements, visibility), [elements, visibility]);
  const drawing = useMemo(
    () => ({ ghost, manuallyHidden, filtered, stationNames: visibility.stationNames, lineNames: visibility.lineNames,
      overhead: visibility.overhead, cable: visibility.cable, junctions: visibility.junctions, transitions: visibility.transitions }),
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
    setDraft(EMPTY_DRAFT); setPlace(null);
    if (!next) setBoard((b) => b === 'table' ? 'map' : b);
    setPendingChanges(null); setSelectedFs(null); setSummary(null); setStartingMeeting(false);
    setPlan(next);
    setScene(null);
    const window = next && defaultWindow(next, today());
    setFilter((f) => ({ ...f, start: window?.start ?? null, end: window?.end ?? null, mode: 'massnahmen', projects: null }));
    setTab('measures');
  };

  useEffect(() => {
    run(async () => {
      const info = await api.meta().catch((error) => {
        if (error?.status === 401) setLost(error.message);
        throw error;
      });
      saveThroughProgram(info.window);
      setMeta(info);
      setRestoreProblem(info.problem ?? null);
      setFilter((f) => ({ ...f, statuses: info.statuses.filter((s) => !INACTIVE.includes(s)) }));
      const restoredMap = await api.map();
      showMap(restoredMap);
      showPlan(await api.plan());
      if (!tourSeen() && !restoredMap) setTouring(true);
    });
  }, [run]);

  // a file dropped beside a field must not replace the program, least of all in its own window
  useEffect(() => {
    const keep = (event: DragEvent) => {
      const types = event.dataTransfer?.types;
      if (!types || types.includes('Files') || types.includes('text/uri-list')) event.preventDefault();
    };
    window.addEventListener('dragover', keep);
    window.addEventListener('drop', keep);
    return () => {
      window.removeEventListener('dragover', keep);
      window.removeEventListener('drop', keep);
    };
  }, []);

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
    if (measure !== undefined && plan) setSelectedFs(fsKey(plan.measures[measure]));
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

  /** A row of the table was chosen: show the equipment of its measure. */
  const pickRow = (row: number) => {
    const position = plan?.measures.findIndex((m) => m.targets.some((t) => t.row === row)) ?? -1;
    if (position < 0) return;
    setHome(false); setBoard('map');
    pick(plan!.measures[position].targets.map((t) => t.element_id), position);
  };
  const openBoard = (view: 'map' | 'table' | 'graph') => { setHome(false); setBoard(view); };
  const planTable = (
    <PlanEditor version={plan} draft={draft} onDraft={setDraft} onSaved={setPlan} show={place}
      onRow={(_, row) => pickRow(row)} />
  );
  const dataGraph = (
    <Loaded load={plan ? api.planGraph : api.mapGraph} version={graphVersion}>{(graph) => <GraphExplorer data={graph}
      onShowOnMap={(id) => { openBoard('map'); pick([id]); }}
      onShowRow={plan ? (sheet, row) => { setPlace({ sheet, row }); setWindows({ table: false, graph: false }); openBoard('table'); } : undefined} />}</Loaded>
  );

  const loadDemo = () => run(async () => { showMap(await api.demo()); showPlan(await api.plan()); setRestoreProblem(null); setHome(false); });
  const showDemo = () => { if (map || plan) setConfirmDemo(true); else loadDemo(); };
  const saveDiscussion = async (entry: DiscussionRequest) => {
    setPlan(await api.discuss(entry));
    if (entry.kind === 'confirmed' && entry.changes?.length) {
      const byId = new Map(plan?.measures.map((m) => [fsKey(m), m]) ?? []);
      const periods = entry.changes.flatMap((c) => {
        const reported = byId.get(c.fs_id);
        return [c.start.slice(0, 10), c.end.slice(0, 10), ...(reported ? [reported.start.slice(0, 10), reported.end!.slice(0, 10)] : [])];
      }).sort();
      setFilter((f) => ({ ...f,
        start: f.start && periods[0] < f.start ? periods[0] : f.start,
        end: f.end && periods[periods.length - 1] > f.end ? periods[periods.length - 1] : f.end,
      }));
    }
  };
  const exportPlan = () => run(async () => download(await api.exportPlan(), plan?.filename ?? 'gridhorizon-myop.xlsx'));

  const chooseImport = (label: string, kind: 'map' | 'plan', primary = false, tour?: string) =>
    chooseFile(label, kind === 'map' ? '.svg,image/svg+xml' : '.xlsx', async (file) => setImporting({ file, kind }), primary, tour);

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

  if (lost) return (
    <div className="app" ref={appRef}>
      <header><Brand /></header>
      <SessionLost reason={lost} />
    </div>
  );

  return (
    <div className="app" ref={appRef}>
      <header>
        <Brand onHome={() => { if (map || plan) { setResetError(null); setConfirmHome(true); } }} />
        <div className="actions">
          {!home && chooseImport('Karte laden', 'map', false, 'load')}
          {problems.length > 0 && !home && <button className="problem-button" onClick={() => setShowProblems(true)}><Icon name="alert" />{problems.length} nicht darstellbar</button>}
          {map && !home && <button data-tour="template" onClick={() => run(async () => download(await api.template(), 'gridhorizon-planvorlage.xlsx'))}>Excel-Vorlage<Icon name="download" /></button>}
          {map && !home && chooseImport('Plan importieren', 'plan', true, 'import')}
          {plan && !home && <button title="Eine Kopie bleibt im Ordner history" onClick={() => run(async () => { await api.closePlan(); showPlan(null); })}>Plan schließen</button>}
          {plan && !home && <button onClick={exportPlan} title="Excel-Tabelle für die SharePoint-Dokumentation exportieren">Plan exportieren<Icon name="download" /></button>}
          {map && !home && (
            <div className="group" role="group" aria-label="Karte exportieren" data-tour="export">
              <button onClick={() => run(() => download(new Blob([exportSvg(svgRef.current!).text], { type: 'image/svg+xml' }), filename('svg')))} aria-label="SVG exportieren" title="Ansicht als SVG exportieren, ohne ausgeblendete Betriebsmittel"><Icon name="download" />SVG</button>
              <button onClick={() => run(async () => download(await exportPng(svgRef.current!), filename('png')))} aria-label="PNG exportieren" title="Ansicht als PNG exportieren">PNG</button>
            </div>
          )}
          {map && <button onClick={() => show('graph', !windows.graph)} aria-pressed={windows.graph} title="Aufbau der SVG-Karte als Graph erkunden">Netzgraph</button>}
          {plan && <button onClick={() => show('table', !windows.table)} aria-pressed={windows.table} title="Den geladenen Plan als Tabelle in einem Fenster öffnen">Plan als Tabelle</button>}
          {(map && !home || fullscreen.active) && <button className="fullscreen-button" onClick={fullscreen.toggle} aria-label={fullscreen.active ? 'Vollbild verlassen' : 'Vollbild aktivieren'} title={fullscreen.active ? 'Vollbild verlassen · Esc' : 'Vollbild aktivieren'}><Icon name={fullscreen.active ? 'shrink' : 'expand'} /></button>}
          <button className="help" data-tour="help" onClick={() => { if (map) setHome(false); setTouring(true); }} aria-label="Einführung zeigen" title="Einführung zeigen">?</button>
        </div>
      </header>

      <LoadedData map={map} plan={plan} workspace={meta?.workspace} location={home
        ? `Hauptseite · Schritt ${preparationStep ?? (map ? plan && !problems.length ? 3 : 2 : 1)} von 3`
        : `Planungsansicht · ${filter.planning_state === 'original' ? 'Gemeldeter Stand' : 'Discussed in MYOP'}`} />

      {plan && !home && <div className={`myop-toolbar${meeting ? ' active' : ''}`}>
        <div><b>MYOP Meeting Mode</b><small>{meeting ? `${meeting.title} · ${meeting.modified_by}` : ''}</small></div>
        <div className="group" role="group" aria-label="Planungsstand">
          <button aria-pressed={filter.planning_state === 'original'} onClick={() => setFilter((f) => ({ ...f, planning_state: 'original' }))}>Gemeldet</button>
          <button aria-pressed={filter.planning_state !== 'original'} onClick={() => setFilter((f) => ({ ...f, planning_state: 'myop' }))}>Discussed in MYOP</button>
        </div>
        <button onClick={() => { setTab('myop'); open('side', true); }}>Discussion History</button>
        {meeting ? <><span className="myop-live">{new Intl.DateTimeFormat('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' }).format(new Date(`${meeting.date}T12:00:00`))} · Besprechung aktiv</span>
          <button className="primary" disabled={busy} onClick={() => run(async () => { const next = await api.endMeeting(meeting.id); setPlan(next); setSummary(meeting.id); })}>Beenden & Summary</button></>
          : <button className="primary" disabled={busy} onClick={() => setStartingMeeting(true)}>Besprechung starten</button>}
        <small className="myop-notice"></small>
      </div>}

      {restoreProblem && <div className="alert" role="alert">{restoreProblem}<button onClick={() => setRestoreProblem(null)} aria-label="Hinweis schließen"><Icon name="close" /></button></div>}
      {message && <div className="alert" role="alert">{message}<button onClick={() => setMessage(null)} aria-label="Meldung schließen"><Icon name="close" /></button></div>}

      {!meta || !map || home ? (
        <div className="welcome">
          {busy ? <p>Wird geladen …</p> : (
            <div className="hero welcome-process-layout">
              <div>
                <p className="eyebrow">{APP_NAME} {APP_SUBTITLE}</p>
                <h1>Planung vorbereiten.</h1>
                <p className="lead">Netzkarte laden, Plan ergänzen und mit geprüften Daten starten.</p>
                <ImportSteps map={map} plan={plan} focusPlan={focusPlanUpload} onImport={(kind, file) => setImporting({ kind, file })} onOpen={() => openBoard('map')} onView={openBoard} onStepChange={setPreparationStep} />
                <div className="actions welcome-actions">
                  <span>Erst einmal ausprobieren?</span><button className="link" onClick={showDemo} disabled={busy}>Beispiel laden</button>
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        <main data-tour="views" style={{
          ['--rail-w' as string]: `${sizes.rail}px`, ['--side-w' as string]: `${sizes.side}px`,
          ['--gantt-h' as string]: `${sizes.gantt}px`, ['--detail-h' as string]: `${layout.detail}px`,
        }}>
          {closed.rail && <PaneToggle title="Filter" collapsed direction="right" className="pane-reopen" onClick={() => open('rail', true)} />}
          <FilterRail meta={meta} plan={displayedPlan} elements={elements} filter={filter} planStart={planStart} ghost={ghost} onCollapse={() => open('rail', false)}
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
            <div className="group board-switch" role="group" aria-label="Ansicht im Board">
              <button type="button" aria-pressed={board === 'map'} onClick={() => setBoard('map')}>Karte</button>
              <button type="button" aria-pressed={board === 'table'} disabled={!plan} onClick={() => setBoard('table')}>Tabelle{unsaved && <span className="badge alert">{pending(draft)}</span>}</button>
              <button type="button" aria-pressed={board === 'graph'} onClick={() => setBoard('graph')}>Netzgraph</button>
            </div>
            <div className="board-body">
            {board !== 'map' && <div className="board-view">{board === 'table' && plan ? planTable : dataGraph}</div>}
            <div className="board-under" inert={board !== 'map'}>
            <MapView map={map} caption={plan ? `${sim ? `Simulation ${label(sim)} · ` : ''}${plan.filename}` : `${map.filename ?? 'SVG geladen'} · noch kein Plan`}
              elements={elements} scene={plan ? shownScene : null} drawing={drawing}
              selected={selected} focus={focus} onSelect={setSelected} svgRef={svgRef} />
            {!closed.gantt && (
              <Splitter axis="y" invert label="Höhe des Zeitplans" value={sizes.gantt} min={LIMITS.gantt[0]} max={sizes.max.gantt}
                onChange={resize('gantt')} onReset={() => resize('gantt')(null)} />
            )}
            {plan ? (
              <Timeline meta={meta} plan={displayedPlan!} originalPlan={plan} elements={elements} filter={filter} active={active}
                toolbar={<SimulationBar simulation={simulation.control} />}
                editable={!!meeting && filter.planning_state !== 'original' && !sim && !busy}
                onChange={setPendingChanges} onReorder={(ids) => run(async () => { setPlan(await api.rowOrder(ids)); })}
                selected={selected} today={today()} simulation={sim} collapsed={closed.gantt} onCollapse={() => open('gantt', closed.gantt)}
                names={sizes.names} namesMax={sizes.max.names} onNames={resize('names')}
                onWindow={(start, end) => setFilter((f) => ({ ...f, start, end }))} onPick={pick} />
            ) : (
              !closed.gantt && <div className="timeline empty" data-tour="gantt">Noch kein Plan. Lade die Excel-Vorlage herunter, fülle das Blatt „Massnahmen“ aus und importiere die Datei.</div>
            )}
            </div>
            </div>
          </div>
          {!closed.side && (
            <Splitter axis="x" invert label="Breite der Details" value={sizes.side} min={LIMITS.side[0]} max={sizes.max.side}
              onChange={resize('side')} onReset={() => resize('side')(null)} />
          )}
          {closed.side && <PaneToggle title="Details" collapsed direction="left" className="pane-reopen" onClick={() => open('side', true)} />}
          <SidePanel meta={meta} plan={displayedPlan} originalPlan={plan} selectedFs={selectedFs} onDiscussion={saveDiscussion} onSummary={setSummary} scene={plan ? shownScene : null} elements={elements} selected={selected}
            onCollapse={() => open('side', false)}
            manuallyHidden={manuallyHidden} filtered={filtered} tab={tab} onTab={setTab} onSelect={setSelected} onFocus={pick}
            hidden={closed.side} detailHeight={layout.detail} onDetailHeight={resize('detail')}
            onToggleHidden={(id) => setManuallyHidden((list) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]))} />
        </main>
      )}
      {windows.table && plan && <SubWindow title={`Plan als Tabelle · ${plan.filename}`} onClose={() => show('table', false)}>
        {planTable}
      </SubWindow>}
      {windows.graph && map && <SubWindow title={`Netzgraph · ${map.filename ?? map.title}`} onClose={() => show('graph', false)}>
        {dataGraph}
      </SubWindow>}
      {showProblems && plan && !home && !importing && (
        <ProblemDialog filename={plan.filename} problems={problems} onClose={() => setShowProblems(false)}
          onDetails={() => { setShowProblems(false); setSelected(null); setTab('import'); open('side', true); }} />
      )}
      {touring && <Tour hasMap={!!map} busy={busy} onDemo={showDemo} onClose={() => setTouring(false)} />}
      {startingMeeting && <StartMeeting today={today()} onClose={() => setStartingMeeting(false)} onStart={async (data) => {
        setPlan(await api.startMeeting(data)); setStartingMeeting(false); setFilter((f) => ({ ...f, planning_state: 'myop' }));
        open('gantt', true); open('side', true); setTab('myop');
      }} />}
      {pendingChanges && plan && meeting && <ConfirmChange plan={plan} changes={pendingChanges} meeting={meeting} onClose={() => setPendingChanges(null)} onSave={saveDiscussion} />}
      {summary && plan && plan.meetings?.some((m) => m.id === summary) && <MeetingSummary plan={plan} meeting={plan.meetings.find((m) => m.id === summary)!} onClose={() => setSummary(null)} onExport={exportPlan} />}
      {importing && <ImportReview file={importing.file} kind={importing.kind} nextStep={home || !plan && importing.kind === 'map'} onClose={() => setImporting(null)} onApply={(result) => {
        showMap({ ...result.map, filename: result.kind === 'map' ? importing.file.name : result.map.filename ?? map?.filename }); showPlan(result.plan); setImporting(null);
        setPreparationStep(null);
        setFocusPlanUpload(result.kind === 'map' && !result.plan);
        if (result.kind === 'map' && !result.plan) setHome(true);
      }} />}
      {confirmDemo && <MyopDialog title="Beispiel laden?" onClose={() => setConfirmDemo(false)}>
        <p>Das Beispiel ersetzt die geladene Netzkarte und den Plan.</p>
        <p className="note">Der bisherige Stand einschließlich MYOP-Dokumentation wird vorher im Ordner history archiviert.</p>
        <div className="actions"><button autoFocus onClick={() => setConfirmDemo(false)}>Abbrechen</button>
          <button className="primary" onClick={() => { setConfirmDemo(false); loadDemo(); }}>Beispiel laden und Stand archivieren</button></div>
      </MyopDialog>}
      {confirmHome && <MyopDialog title="Zur Startseite zurückkehren?" onClose={() => setConfirmHome(false)} busy={resetting}>
        <p>Netzkarte und Plan werden geschlossen. Auf der Startseite wählst du beide Dateien neu aus, beginnend mit der SVG-Netzkarte.</p>
        <p className="note">Der bisherige Stand einschließlich MYOP-Dokumentation wird vorher lokal archiviert.</p>
        {resetError && <p role="alert" className="missing">{resetError}</p>}
        <div className="actions"><button autoFocus disabled={resetting} onClick={() => setConfirmHome(false)}>Abbrechen</button>
          <button className="primary" disabled={resetting} onClick={async () => {
            setResetting(true); setResetError(null);
            try {
              await api.resetWorkspace();
              simulation.control.stop(); showMap(null); showPlan(null);
              setFilter({ ...NO_FILTER, statuses: meta?.statuses.filter((s) => !INACTIVE.includes(s)) ?? [] });
              setImporting(null); setFocusPlanUpload(false); setPreparationStep(null); setRestoreProblem(null);
              setWindows({ table: false, graph: false }); setBoard('map');
              setTouring(false); setMessage(null); setHome(true); setConfirmHome(false);
              if (document.fullscreenElement) await document.exitFullscreen().catch(() => {});
            } catch (error) { setResetError(error instanceof Error ? error.message : String(error)); }
            finally { setResetting(false); }
          }}>{resetting ? 'Wird geschlossen …' : 'Zur Startseite · Neu beginnen'}</button></div>
      </MyopDialog>}
      <footer>
        <span>{home ? 'SVG laden → Plan laden → Planung öffnen' : 'Neu beginnen: GridHorizon-Logo oben links anklicken · nach Bestätigung Dateien neu wählen'}</span>
        <span>{APP_NAME} {APP_SUBTITLE}</span>
      </footer>
    </div>
  );
}
