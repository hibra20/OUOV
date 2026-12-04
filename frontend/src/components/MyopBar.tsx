import { useRef, type PointerEvent } from 'react';
import { dayNumber, showPeriod } from '../format';
import { changeDates, currentEnd, currentStart, deviation, signed } from '../myop';
import type { DateChange, Measure } from '../types';
import type { Range } from '../timescale';

type Operation = 'move' | 'start' | 'end';
interface Props {
  measure: Measure;
  group: Measure[];
  range: Range;
  color: string;
  preview?: DateChange;
  onPreview: (changes: DateChange[]) => void;
  onChange: (changes: DateChange[]) => void;
  onPick: () => void;
  onSelect: () => void;
}
const place = ([a, b]: Range, start: string, end: string) => {
  const left = Math.max(a, dayNumber(start)), right = Math.min(b, dayNumber(end));
  return { left: `${100 * (left - a) / (b - a)}%`, width: `${100 * Math.max(0, right - left) / (b - a)}%` };
};

export function MyopBar({ measure: m, group, range, color, preview, onPreview, onChange, onPick, onSelect }: Props) {
  const drag = useRef<{ x: number; width: number; operation: Operation; group: Measure[]; days: number } | null>(null);
  const changed = Boolean(m.myop_start && (m.myop_start !== m.start || m.myop_end !== m.end));
  const start = preview?.start ?? currentStart(m), end = preview?.end ?? currentEnd(m)!;
  const delta = dayNumber(start) - dayNumber(m.start);
  const title = `${m.id}\nGemeldet: ${showPeriod(m.start, m.end)}\nMYOP: ${showPeriod(start, end)}\nAbweichung: ${signed(delta)}\nZiehen: verschieben · Balkenenden: Dauer ändern · Pfeiltasten: ein Tag`;
  const begin = (e: PointerEvent<HTMLButtonElement>, operation: Operation) => {
    if (e.button !== 0) return;
    e.preventDefault(); e.stopPropagation();
    const width = e.currentTarget.closest('.tl-track')!.getBoundingClientRect().width;
    e.currentTarget.setPointerCapture(e.pointerId);
    onSelect();
    drag.current = { x: e.clientX, width, operation, group: operation === 'move' ? group : [m], days: 0 };
  };
  const changes = (days: number, operation: Operation, items: Measure[]) => items.map((item) => changeDates(item, days, operation));
  const events = (operation: Operation) => ({
    onPointerDown: (e: PointerEvent<HTMLButtonElement>) => begin(e, operation),
    onPointerMove: (e: PointerEvent<HTMLButtonElement>) => {
      const d = drag.current;
      if (!d || d.width <= 0) return;
      const days = Math.round((e.clientX - d.x) / d.width * (range[1] - range[0]));
      if (days !== d.days) { d.days = days; onPreview(changes(days, d.operation, d.group)); }
    },
    onPointerUp: () => {
      const d = drag.current; drag.current = null;
      if (d?.days) onChange(changes(d.days, d.operation, d.group));
      else if (d?.operation === 'move') onPick();
      onPreview([]);
    },
    onPointerCancel: () => { drag.current = null; onPreview([]); },
    onLostPointerCapture: () => { if (drag.current) { drag.current = null; onPreview([]); } },
    onKeyDown: (e: React.KeyboardEvent<HTMLButtonElement>) => {
      if (e.key === 'Escape') { drag.current = null; onPreview([]); return; }
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      e.preventDefault();
      onChange(changes((e.key === 'ArrowRight' ? 1 : -1) * (e.shiftKey ? 7 : 1), operation, operation === 'move' ? group : [m]));
    },
  });
  const visible = dayNumber(start) < range[1] && dayNumber(end) >= range[0];
  return <>
    {changed && dayNumber(m.start) < range[1] && dayNumber(m.end!) >= range[0] && <span className="myop-reference" style={place(range, m.start, m.end!)} title={`Gemeldet: ${showPeriod(m.start, m.end)}`} />}
    {visible && <div className={`myop-bar${preview ? ' preview' : ''}${changed ? ' updated' : ''}`} style={{ ...place(range, start, end), ['--bar' as string]: color }} title={title}>
      <button className="myop-resize start" aria-label={`${m.id}: Beginn anpassen`} {...events('start')} />
      <button className="myop-move" aria-label={`${m.id}: Zeitraum verschieben`} {...events('move')} onClick={(e) => { if (e.detail === 0) onPick(); }}>
        <span>{changed || preview ? deviation(m, start, end) : m.id}</span></button>
      <button className="myop-resize end" aria-label={`${m.id}: Ende anpassen`} {...events('end')} />
    </div>}
  </>;
}
