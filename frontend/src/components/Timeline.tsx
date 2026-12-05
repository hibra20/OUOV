import { useEffect, useMemo, useRef, useState } from 'react';
import { STATUS_DE, dayNumber, isoDay, shift, showDay, showPeriod } from '../format';
import { LIMITS } from '../layout';
import { current, runs, type Simulation } from '../simulation';
import { axisRange, extent, nameTexts, rowsInRange, ticks, weekends, type Range } from '../timescale';
import type { DateChange, Equipment, Measure, Meta, Plan, ViewFilter } from '../types';
import { fsKey, deviation } from '../myop';
import { MyopBar } from './MyopBar';
import { PaneToggle } from './PaneToggle';
import { ColumnFilter, type Option } from './ColumnFilter';
import { Growing } from './Growing';
import { Liquid } from './Liquid';
import { Splitter } from './Splitter';

interface Props {
  toolbar?: React.ReactNode;
  meta: Meta;
  plan: Plan;
  elements: Map<string, Equipment>;
  filter: ViewFilter;
  active: Set<number>; // positions of the measures in view
  selected: string | null;
  today: string;
  simulation: Simulation | null;
  collapsed: boolean;
  names: number; // width of the name column
  namesMax: number;
  onNames: (width: number | null) => void;
  onCollapse: () => void;
  onWindow: (start: string | null, end: string | null) => void;
  onPick: (ids: string[], measure: number) => void;
  originalPlan?: Plan;
  editable?: boolean;
  onChange?: (changes: DateChange[]) => void;
  onReorder?: (ids: string[]) => void;
}

const collator = new Intl.Collator('de', { numeric: true });
const SPANS: [string, number][] = [['Tag', 1], ['Woche', 7], ['Monat', 30], ['Quartal', 91], ['Jahr', 365]];

function useWidth() {
  const [width, setWidth] = useState(600);
  const [node, setNode] = useState<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!node || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(node);
    return () => observer.disconnect();
  }, [node]);
  return [setNode, width] as const;
}

/** Keeps what is being typed to itself until the year is complete. */
function DateField({ label, value, onCommit }: { label: string; value: string | null; onCommit: (value: string) => void }) {
  const [draft, setDraft] = useState(value ?? '');
  useEffect(() => setDraft(value ?? ''), [value]);
  return (
    <label>{label}
      <input type="date" value={draft} onBlur={() => setDraft(value ?? '')}
        onChange={(e) => {
          setDraft(e.target.value);
          if (!e.target.value || /^(19|20|21)\d\d-/.test(e.target.value)) onCommit(e.target.value);
        }} />
    </label>
  );
}

/** A mark's text, unless it would be cut off at the right edge. */
const fitting = (label: string, [first, end]: Range, at: number, width: number) =>
  ((end - at) / (end - first)) * width >= label.length * 6 + 6 ? label : '';

const place = ([first, end]: Range, from: number, to: number) => ({
  left: `${((from - first) / (end - first)) * 100}%`,
  width: `${(Math.max(to - from, 0) / (end - first)) * 100}%`,
});

/** One short stroke per measure. Painted, not built from elements: a plan has thousands. */
function Marks({ marks, range: [first, end], width, colours }: {
  marks: { type: Measure['type']; from: number; to: number }[]; range: Range; width: number; colours: Meta['colours'];
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const target = canvas.current!;
    const scale = window.devicePixelRatio || 1;
    target.width = Math.round(width * scale);
    target.height = Math.round(34 * scale);
    const context = target.getContext('2d');
    if (!context) return;
    context.scale(scale, scale);
    marks.forEach((m, i) => {
      context.fillStyle = colours[m.type];
      context.fillRect(((m.from - first) / (end - first)) * width, 3 + (i % 4) * 4, Math.max(((m.to - m.from) / (end - first)) * width, 3), 3);
    });
  }, [marks, first, end, width, colours]);
  return <canvas ref={canvas} aria-hidden="true" />;
}

/** The whole plan in one strip: shows where the window lies, and moves it. */
function Overview({ meta, plan, full, shown, playhead, width, onWindow }: {
  meta: Meta; plan: Plan; full: Range; shown: Range | null; playhead: Range | null; width: number; onWindow: Props['onWindow'];
}) {
  const track = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<[number, number] | null>(null);
  const range: Range = shown ? [Math.min(full[0], shown[0]), Math.max(full[1], shown[1])] : full;
  const length = shown ? shown[1] - shown[0] : 30;
  const dayAt = (clientX: number) => {
    const box = track.current!.getBoundingClientRect();
    const share = Math.min(Math.max(clientX - box.left, 0), box.width - 1) / box.width;
    return Math.floor(range[0] + share * (range[1] - range[0]));
  };
  const from = (day: number) => onWindow(isoDay(day), isoDay(day + length - 1));
  const marked = drag ? [Math.min(...drag), Math.max(...drag) + 1] : shown;
  const marks = useMemo(() => plan.measures.map((m) => ({ type: m.type, from: dayNumber(m.start), to: dayNumber(m.end ?? m.start) })), [plan]);
  return (
    <div ref={track} className="tl-track overview" role="slider" tabIndex={0} aria-label="Zeitraum im Gesamtplan"
      aria-valuemin={range[0]} aria-valuemax={range[1]} aria-valuenow={shown?.[0] ?? range[0]}
      aria-valuetext={shown ? `${showDay(isoDay(shown[0]))} bis ${showDay(isoDay(shown[1] - 1))}` : 'gesamter Plan'}
      title="Klick verschiebt den Zeitraum, Ziehen wählt ihn neu"
      onKeyDown={(e) => {
        const direction = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
        if (!direction) return;
        e.preventDefault();
        from((shown?.[0] ?? range[0]) + direction * (e.shiftKey ? 7 : 1));
      }}
      onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); const d = dayAt(e.clientX); setDrag([d, d]); }}
      onPointerMove={(e) => drag && setDrag([drag[0], dayAt(e.clientX)])}
      onPointerUp={() => {
        if (drag && drag[0] !== drag[1]) onWindow(isoDay(Math.min(...drag)), isoDay(Math.max(...drag)));
        else if (drag) from(drag[0]);
        setDrag(null);
      }}
      onPointerCancel={() => setDrag(null)}>
      {ticks(range, width).map((t) => <span key={t.at} className="year" style={{ left: place(range, t.at, t.at).left }}>{fitting(t.label, range, t.at, width)}</span>)}
      <Marks marks={marks} range={range} width={width} colours={meta.colours} />
      {marked && <span className="tl-window" style={place(range, marked[0], marked[1])} />}
      {playhead && <span className="playhead" style={place(range, playhead[0], playhead[1])} />}
    </div>
  );
}

function Bar({ measure, range, width, color, title, onClick, badge }: {
  measure: Measure; range: Range; width: number; color: string; title: string; onClick: () => void; badge?: string;
}) {
  const from = dayNumber(measure.start);
  if (!measure.end) {
    return <button className="tl-point" style={{ left: place(range, from, from).left, background: color }} title={title} aria-label={title} onClick={onClick} />;
  }
  const to = dayNumber(measure.end);
  const left = Math.max(from, range[0]);
  const right = Math.min(to, range[1]);
  const pixels = ((right - left) / (range[1] - range[0])) * width;
  const cut = `${from < range[0] ? ' cut-left' : ''}${to > range[1] ? ' cut-right' : ''}`;
  return (
    <button className={`tl-bar${cut}`} style={{ ...place(range, left, right), ['--bar' as string]: color }} title={title} aria-label={title} onClick={onClick}>
      {badge ? <span>{badge}</span> : pixels > 92 && <span>{showDay(measure.start).slice(0, 6)} – {showDay(measure.end).slice(0, 6)}</span>}
    </button>
  );
}

export function Timeline({ meta, plan, elements, filter, active, selected, today, simulation: sim, collapsed, names, namesMax, onNames, onCollapse, onWindow, onPick, originalPlan = plan, editable = false, onChange, onReorder, toolbar }: Props) {
  const [selection, setSelection] = useState<Set<string>>(new Set());
  const [preview, setPreview] = useState<DateChange[]>([]);
  const dragRow = useRef<string | null>(null);
  const order = useMemo(() => {
    const known = new Set(plan.measures.map(fsKey));
    const listed = new Set(plan.row_order ?? []);
    return [...(plan.row_order ?? []).filter((id) => known.has(id)), ...plan.measures.map(fsKey).filter((id) => !listed.has(id))];
  }, [plan]);
  const selectedGroup = useMemo(() => originalPlan.measures.filter((m) => m.type === 'FS' && selection.has(fsKey(m))), [originalPlan, selection]);
  const previews = useMemo(() => new Map(preview.map((c) => [c.fs_id, c])), [preview]);
  const reorder = (source: string, target: string) => {
    if (source === target) return;
    const next = order.filter((id) => id !== source);
    next.splice(order.indexOf(target), 0, source);
    onReorder?.(next);
  };
  useEffect(() => { setPreview([]); }, [editable]);
  const full = useMemo(() => {
    const current = extent(plan), reported = extent(originalPlan);
    return current && reported ? [Math.min(current[0], reported[0]), Math.max(current[1], reported[1])] as Range : current;
  }, [plan, originalPlan]);
  const [axis, width] = useWidth();
  // while simulating, the axis shows what is walked through
  const range: Range | null = full ? (sim ? [sim.from, sim.to] : axisRange(filter.start, filter.end, full)) : null;
  const playhead = sim ? current(sim) : null;
  const [first, end] = range ?? [0, 0];
  const inWindow = useMemo(() => (end > first ? rowsInRange(plan, active, [first, end]) : []), [plan, active, first, end]);
  // the filter of the name column; it narrows this list only, the map keeps showing everything
  const [chosen, setChosen] = useState<Set<string> | null>(null); // measure ids
  useEffect(() => { setChosen(null); setSelection(new Set()); }, [plan.filename, plan.imported_at]);
  const rows = useMemo(() => {
    const visible = chosen ? inWindow.filter((i) => chosen.has(plan.measures[i].id)) : inWindow;
    const rank = new Map(order.map((id, i) => [id, i]));
    return plan.row_order?.length ? [...visible].sort((a, b) => rank.get(fsKey(plan.measures[a]))! - rank.get(fsKey(plan.measures[b]))!) : visible;
  }, [plan, inWindow, chosen, order]);
  const texts = useMemo(() => nameTexts(plan, elements), [plan, elements]);
  // one entry per measure, however many dated parts it has; built and sorted once per plan
  const options = useMemo(() => {
    const found = new Map<string, { names: Set<string>; text: string }>();
    plan.measures.forEach((m, i) => {
      const entry = found.get(m.id) ?? { names: new Set<string>(), text: '' };
      for (const t of m.targets) entry.names.add(elements.get(t.element_id)?.name ?? t.element_id);
      entry.text += `${texts[i]}\n`;
      found.set(m.id, entry);
    });
    return Array.from(found, ([id, { names, text }]): Option => ({ id, names: [...names].join(', '), text }))
      .sort((a, b) => collator.compare(a.id, b.id));
  }, [plan, elements, texts]);
  const listed = useMemo(() => new Set(inWindow.map((i) => plan.measures[i].id)), [plan, inWindow]);
  const windowed = Boolean(filter.start || filter.end);
  const length = range ? range[1] - range[0] : 30;
  const sorted = useMemo(() => [...plan.measures].sort((a, b) => (a.start < b.start ? -1 : a.start > b.start ? 1 : 0)), [plan]);
  const anchor = filter.start ?? sorted[0]?.start.slice(0, 10) ?? today;

  const span = (days: number) => onWindow(anchor, shift(anchor, days - 1));
  const step = (direction: number) => {
    if (!range) return;
    onWindow(isoDay(range[0] + direction * length), isoDay(range[1] - 1 + direction * length));
  };
  const setFrom = (value: string) => onWindow(value || null, filter.end && value > filter.end ? shift(value, length - 1) : filter.end);
  const setTo = (value: string) => onWindow(filter.start && value && value < filter.start ? value : filter.start, value || null);
  // where to go when the window holds nothing: the next measure after it, else the last before
  const candidates = useMemo(() => (chosen ? sorted.filter((m) => chosen.has(m.id)) : sorted), [sorted, chosen]);
  const next = range && (candidates.find((m) => dayNumber(m.start) >= range[1]) ?? [...candidates].reverse().find((m) => dayNumber(m.end ?? m.start) < range[0]));

  const count = useMemo(() => new Set(rows.map((i) => plan.measures[i].id)).size, [plan, rows]);
  const total = useMemo(() => new Set(plan.measures.map((m) => m.id)).size, [plan]);
  const now = dayNumber(today) + 0.5;
  const marks = range ? ticks(range, width) : [];

  return (
    <section className={`timeline${collapsed ? ' collapsed' : ''}`} style={{ ['--names' as string]: `${names}px` }} aria-label="Zeitplan" data-tour="gantt">
      <div className="tl-toolbar">
        <div className="tl-heading"><PaneToggle title="Zeitplan" collapsed={collapsed} direction={collapsed ? 'up' : 'down'} onClick={onCollapse} /><b>Zeitplan</b></div>
        {!collapsed && <>
        <DateField label="von" value={filter.start} onCommit={setFrom} />
        <DateField label="bis" value={filter.end} onCommit={setTo} />
        <div className="group">
          <button onClick={() => step(-1)} aria-label="Zeitraum zurück" disabled={!windowed}>◀</button>
          <button onClick={() => step(1)} aria-label="Zeitraum vor" disabled={!windowed}>▶</button>
        </div>
        <Liquid role="group" aria-label="Länge des Zeitraums">
          {SPANS.map(([label, days]) => (
            <button key={label} aria-pressed={Boolean(filter.start && filter.end) && length === days} onClick={() => span(days)}>{label}</button>
          ))}
          <button aria-pressed={!windowed} onClick={() => onWindow(null, null)}>Gesamt</button>
        </Liquid>
        {toolbar}
        </>}
      </div>
      {editable && !collapsed && <div className="myop-gantt-help"><span>Balken ziehen · Enden anpassen · Zeilengriff ↕ ziehen</span>
        <span>{selection.size} ausgewählt <button onClick={() => setSelection(new Set(rows.filter((i) => plan.measures[i].type === 'FS').map((i) => fsKey(plan.measures[i]))))}>Sichtbare wählen</button>
          <button onClick={() => setSelection(new Set())}>Auswahl aufheben</button></span><small>Grau: gemeldet · Farbe: MYOP</small></div>}
      {!collapsed && (!full || !range ? <p className="note tl-none">Der Plan enthält keine Termine.</p> : (
        <div className="tl-main">
          <div className="tl-row tl-over">
            <span className="tl-label">Gesamtplan</span>
            <Overview meta={meta} plan={plan} full={full} shown={windowed ? range : null} playhead={playhead} width={width} onWindow={onWindow} />
          </div>
          <div className="tl-row tl-scale">
            <span className="tl-label tl-search">
              <ColumnFilter options={options} listed={listed} chosen={chosen} onApply={setChosen} />
              <span title={`${count} von ${total} Maßnahmen: im Zeitraum, passend zu den Filtern${chosen ? ' und zur Auswahl' : ''}`}><b>{count}</b>/{total}</span>
            </span>
            <div ref={axis} className="tl-track axis">
              {marks.map((t) => <span key={t.at} className="tick" style={{ left: place(range, t.at, t.at).left }}>{fitting(t.label, range, t.at, width)}</span>)}
            </div>
          </div>
          <div className="tl-scroll">
            <div className="tl-rows">
              <div className="tl-grid" aria-hidden="true">
                <div className="tl-track">
                  {weekends(range, width).map(([a, b]) => <span key={a} className="weekend" style={place(range, a, b)} />)}
                  {marks.map((t) => <span key={t.at} className="rule" style={{ left: place(range, t.at, t.at).left }} />)}
                  {now >= range[0] && now < range[1] && <span className="today" style={{ left: place(range, now, now).left }} title="heute" />}
                  {playhead && <span className="playhead" style={place(range, playhead[0], playhead[1])} />}
                </div>
              </div>
              <Growing as="div" items={rows} resetKey={rows} render={(i) => {
                const m = plan.measures[i];
                const original = originalPlan.measures[i];
                const key = fsKey(m);
                const group = selection.has(key) ? selectedGroup : [original];
                const ids = m.targets.map((t) => t.element_id);
                const what = ids.map((id) => elements.get(id)?.name ?? id).join(', ');
                const title = `${m.type} ${m.id} · ${STATUS_DE[m.status] ?? m.status}\n${showPeriod(m.start, m.end)}\n${what}${m.reason ? `\n${m.reason}` : ''}`;
                const pick = () => onPick(ids, i);
                return (
                  <div className={`tl-row item${editable ? ' myop-row' : ''}${selection.has(key) && editable ? ' batch-selected' : ''}${selected && ids.includes(selected) ? ' selected' : ''}${sim && runs(sim, m.start, m.end) ? ' running' : ''}`}
                    onDragOver={(e) => { if (editable) e.preventDefault(); }}
                    onDrop={(e) => { if (editable && dragRow.current) { e.preventDefault(); reorder(dragRow.current, key); dragRow.current = null; } }}>
                    <div className="tl-name-cell">
                    {editable && <><button className="myop-row-grip" draggable aria-label={`${m.id}: Zeile verschieben`} title="Zeile ziehen oder Pfeil auf/ab"
                      onDragStart={(e) => { dragRow.current = key; e.dataTransfer.setData('text/plain', key); }} onDragEnd={() => { dragRow.current = null; }}
                      onKeyDown={(e) => { if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); const to = order.indexOf(key) + (e.key === 'ArrowUp' ? -1 : 1); if (order[to]) reorder(key, order[to]); } }}>↕</button>
                    {m.type === 'FS' && <input type="checkbox" aria-label={`${m.id} gemeinsam verschieben`} checked={selection.has(key)}
                      onChange={(e) => setSelection((previous) => { const next = new Set(previous); if (e.target.checked) next.add(key); else next.delete(key); return next; })} />}</>}
                    <button className="tl-name" onClick={pick} title={title}>
                      <i style={{ background: meta.colours[m.type] }} />
                      <code>{m.id}</code>
                      <span>{what}</span>
                    </button>
                    </div>
                    <div className="tl-track">
                      {editable && m.type === 'FS' ? <MyopBar measure={original} group={group} range={range} color={meta.colours[m.type]}
                        preview={previews.get(key)} onPreview={setPreview} onChange={(changes) => onChange?.(changes)} onPick={pick}
                        onSelect={() => { if (!selection.has(key)) setSelection(new Set([key])); }} /> : <>
                        {filter.planning_state !== 'original' && original.myop_start && original.end && dayNumber(original.start) < range[1] && dayNumber(original.end) >= range[0] && <span className="myop-reference" style={place(range, Math.max(dayNumber(original.start), range[0]), Math.min(dayNumber(original.end), range[1]))} />}
                        <Bar measure={m} range={range} width={width} color={meta.colours[m.type]} title={`${title}\nGemeldet: ${showPeriod(original.start, original.end)}\nMYOP: ${showPeriod(original.myop_start ?? original.start, original.myop_end ?? original.end)}`} onClick={pick}
                          badge={filter.planning_state !== 'original' && original.myop_start && original.end && m.end ? deviation(original, m.start, m.end) : undefined} />
                      </>}
                    </div>
                  </div>
                );
              }} />
              {rows.length === 0 && (
                <p className="tl-none">
                  {chosen ? 'Keine der ausgewählten Maßnahmen liegt in diesem Zeitraum oder passt zu den Filtern.' : 'Keine Maßnahme in diesem Zeitraum, die zu den Filtern passt.'}
                  {chosen && <button onClick={() => setChosen(null)}>Auswahl aufheben</button>}
                  {next && <button onClick={() => { const day = next.start.slice(0, 10); onWindow(day, shift(day, length - 1)); }}>Zu {next.id} springen</button>}
                </p>
              )}
            </div>
          </div>
          <Splitter axis="x" className="names" label="Breite der Namensspalte" value={names} min={LIMITS.names[0]} max={namesMax}
            onChange={onNames} onReset={() => onNames(null)} />
        </div>
      ))}
    </section>
  );
}
