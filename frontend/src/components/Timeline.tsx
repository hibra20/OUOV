import { useEffect, useMemo, useRef, useState } from 'react';
import { STATUS_DE, dayNumber, isoDay, shift, showDay, showPeriod } from '../format';
import { LIMITS } from '../layout';
import { axisRange, extent, rowsInRange, ticks, weekends, type Range } from '../timescale';
import type { Equipment, Measure, Meta, Plan, ViewFilter } from '../types';
import { Liquid } from './Liquid';
import { Splitter } from './Splitter';

interface Props {
  meta: Meta;
  plan: Plan;
  elements: Map<string, Equipment>;
  filter: ViewFilter;
  active: Set<number>; // positions of the measures in view
  selected: string | null;
  today: string;
  collapsed: boolean;
  names: number; // width of the name column
  namesMax: number;
  onNames: (width: number | null) => void;
  onCollapse: () => void;
  onWindow: (start: string | null, end: string | null) => void;
  onPick: (ids: string[], measure: number) => void;
}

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

/** The whole plan in one strip: shows where the window lies, and moves it. */
function Overview({ meta, plan, full, shown, width, onWindow }: {
  meta: Meta; plan: Plan; full: Range; shown: Range | null; width: number; onWindow: Props['onWindow'];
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
  const marks = useMemo(() => plan.measures.map((m, i) => ({ i, type: m.type, from: dayNumber(m.start), to: dayNumber(m.end ?? m.start) })), [plan]);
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
      {marks.map((m) => <i key={m.i} style={{ ...place(range, m.from, m.to), top: `${3 + (m.i % 4) * 4}px`, background: meta.colours[m.type] }} />)}
      {marked && <span className="tl-window" style={place(range, marked[0], marked[1])} />}
    </div>
  );
}

function Bar({ measure, range, width, color, title, onClick }: {
  measure: Measure; range: Range; width: number; color: string; title: string; onClick: () => void;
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
      {pixels > 92 && <span>{showDay(measure.start).slice(0, 6)} – {showDay(measure.end).slice(0, 6)}</span>}
    </button>
  );
}

export function Timeline({ meta, plan, elements, filter, active, selected, today, collapsed, names, namesMax, onNames, onCollapse, onWindow, onPick }: Props) {
  const full = useMemo(() => extent(plan), [plan]);
  const [axis, width] = useWidth();
  const range = full ? axisRange(filter.start, filter.end, full) : null;
  const rows = range ? rowsInRange(plan, active, range) : [];
  const windowed = Boolean(filter.start || filter.end);
  const length = range ? range[1] - range[0] : 30;
  const anchor = filter.start ?? plan.measures.map((m) => m.start.slice(0, 10)).sort()[0] ?? today;

  const span = (days: number) => onWindow(anchor, shift(anchor, days - 1));
  const step = (direction: number) => {
    if (!range) return;
    onWindow(isoDay(range[0] + direction * length), isoDay(range[1] - 1 + direction * length));
  };
  const setFrom = (value: string) => onWindow(value || null, filter.end && value > filter.end ? shift(value, length - 1) : filter.end);
  const setTo = (value: string) => onWindow(filter.start && value && value < filter.start ? value : filter.start, value || null);
  // where to go when the window holds nothing: the next measure after it, else the last before
  const sorted = [...plan.measures].sort((a, b) => a.start.localeCompare(b.start));
  const next = range && (sorted.find((m) => dayNumber(m.start) >= range[1]) ?? [...sorted].reverse().find((m) => dayNumber(m.end ?? m.start) < range[0]));

  const count = new Set(rows.map((i) => plan.measures[i].id)).size;
  const total = new Set(plan.measures.map((m) => m.id)).size;
  const now = dayNumber(today) + 0.5;
  const marks = range ? ticks(range, width) : [];

  return (
    <section className={`timeline${collapsed ? ' collapsed' : ''}`} style={{ ['--names' as string]: `${names}px` }} aria-label="Zeitplan">
      <div className="tl-toolbar">
        <button className="fold" onClick={onCollapse} aria-expanded={!collapsed}>{collapsed ? '▸' : '▾'} Zeitplan</button>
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
      </div>
      {!collapsed && (!full || !range ? <p className="note tl-none">Der Plan enthält keine Termine.</p> : (
        <div className="tl-main">
          <div className="tl-row tl-over">
            <span className="tl-label">Gesamtplan</span>
            <Overview meta={meta} plan={plan} full={full} shown={windowed ? range : null} width={width} onWindow={onWindow} />
          </div>
          <div className="tl-row tl-scale">
            <span className="tl-label" title="Maßnahmen, die in den Zeitraum fallen und zu den Filtern passen"><b>{count}</b> von {total} im Zeitraum</span>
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
                </div>
              </div>
              {rows.map((i) => {
                const m = plan.measures[i];
                const ids = m.targets.map((t) => t.element_id);
                const what = ids.map((id) => elements.get(id)?.name ?? id).join(', ');
                const title = `${m.type} ${m.id} · ${STATUS_DE[m.status] ?? m.status}\n${showPeriod(m.start, m.end)}\n${what}${m.reason ? `\n${m.reason}` : ''}`;
                const pick = () => onPick(ids, i);
                return (
                  <div key={i} className={`tl-row item${selected && ids.includes(selected) ? ' selected' : ''}`}>
                    <button className="tl-name" onClick={pick} title={title}>
                      <i style={{ background: meta.colours[m.type] }} />
                      <code>{m.id}</code>
                      <span>{what}</span>
                    </button>
                    <div className="tl-track">
                      <Bar measure={m} range={range} width={width} color={meta.colours[m.type]} title={title} onClick={pick} />
                    </div>
                  </div>
                );
              })}
              {rows.length === 0 && (
                <p className="tl-none">
                  Keine Maßnahme in diesem Zeitraum, die zu den Filtern passt.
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
