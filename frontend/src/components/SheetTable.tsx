import { useEffect, useMemo, useRef, useState } from 'react';
import type { Issue, TableSheet } from '../types';
import { IssueList } from './IssueList';

const ROW = 28;
const TALLEST = 8_000_000; // browsers cannot make a page much taller; longer sheets scroll faster instead
const SCREEN = 600; // assumed until the height is known
const collator = new Intl.Collator('de', { numeric: true, sensitivity: 'base' });

function letters(column: number): string {
  let name = '';
  for (let n = column + 1; n > 0; n = Math.floor((n - 1) / 26)) name = String.fromCharCode(65 + ((n - 1) % 26)) + name;
  return name;
}

/** A date written as in Excel sorts by year first. */
const sortable = (text: string) => text.replace(/^(\d\d)\.(\d\d)\.(\d{4})/, '$3-$2-$1');

export interface Place { sheet: string; row: number }

export function SheetTable({ sheets, issues, onRow, show }: {
  sheets: TableSheet[]; issues: Issue[]; onRow?: (sheet: string, row: number) => void; show?: Place | null;
}) {
  const marks = useMemo(() => {
    const bySheet = new Map<string, Map<number, Issue[]>>();
    for (const issue of issues) {
      const rows = bySheet.get(issue.sheet) ?? new Map<number, Issue[]>();
      const row = issue.row ?? 1;
      const list = rows.get(row);
      if (list) list.push(issue); else rows.set(row, [issue]);
      bySheet.set(issue.sheet, rows);
    }
    return bySheet;
  }, [issues]);
  const [chosen, setChosen] = useState<string | null>(null);
  const sheet = sheets.find((s) => s.name === chosen) ?? sheets.find((s) => s.name === show?.sheet)
    ?? sheets.find((s) => issues.some((i) => i.sheet === s.name && i.severity === 'error')) ?? sheets[0];
  const [query, setQuery] = useState('');
  const [onlyMarked, setOnlyMarked] = useState(false);
  const [sort, setSort] = useState<{ column: number; down: boolean } | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [top, setTop] = useState(0);
  const scroller = useRef<HTMLDivElement>(null);
  const marked = marks.get(sheet?.name ?? '');

  const rows = useMemo(() => {
    if (!sheet) return [];
    const wanted = query.trim().toLocaleLowerCase('de');
    const found = sheet.rows.filter(([number, cells]) => (!onlyMarked || marked?.has(number))
      && (!wanted || cells.some((c) => c.toLocaleLowerCase('de').includes(wanted))));
    if (!sort) return found;
    const direction = sort.down ? -1 : 1;
    return found.slice().sort((a, b) => direction * collator.compare(sortable(a[1][sort.column] ?? ''), sortable(b[1][sort.column] ?? '')));
  }, [sheet, query, onlyMarked, sort, marked]);

  const widths = useMemo(() => (sheet?.headers ?? []).map((header, column) => {
    let longest = header.length + 2;
    for (const [, cells] of sheet!.rows.slice(0, 300)) longest = Math.max(longest, cells[column]?.length ?? 0);
    return Math.min(340, Math.max(86, longest * 7 + 22));
  }), [sheet]);

  const height = scroller.current?.clientHeight || SCREEN;
  const full = rows.length * ROW;
  const content = Math.min(full, TALLEST);
  const scale = content > height && full > content ? (full - height) / (content - height) : 1;
  const virtual = Math.min(top * scale, Math.max(0, full - height));
  const first = Math.max(0, Math.floor(virtual / ROW) - 10);
  const visible = rows.slice(first, first + Math.ceil(height / ROW) + 24);
  const offset = top - (virtual - first * ROW);

  const restart = () => { setTop(0); if (scroller.current) scroller.current.scrollTop = 0; };
  // a message was chosen: bring its row into view
  useEffect(() => {
    if (!show || !sheet || sheet.name !== show.sheet) return;
    const position = rows.findIndex(([number]) => number === show.row);
    setSelected(show.row);
    if (position >= 0 && scroller.current) {
      const target = Math.max(0, position * ROW - height / 3) / scale;
      scroller.current.scrollTop = target;
      setTop(target);
    }
  }, [show, sheet?.name]);

  if (!sheet) return <p className="note window-note">Die Arbeitsmappe enthält keine Blätter.</p>;
  const columns = `58px ${widths.map((w) => `${w}px`).join(' ')}`;
  const width = 58 + widths.reduce((a, b) => a + b, 0);
  const above = marked?.get(1) ?? [];
  const wrong = (number: number) => {
    const found = new Map<number, string[]>();
    for (const issue of marked?.get(number) ?? []) {
      const column = issue.cell ? sheet.headers.findIndex((_, n) => `${letters(n)}${number}` === issue.cell)
        : issue.column ? sheet.headers.findIndex((h) => h.trim() === issue.column) : -1;
      found.set(column, [...(found.get(column) ?? []), issue.message]);
    }
    return found;
  };

  return (
    <div className="sheet">
      <div className="sheet-tools">
        <div className="group" role="group" aria-label="Blätter">
          {sheets.map((s) => {
            const errors = [...(marks.get(s.name)?.values() ?? [])].flat().filter((i) => i.severity === 'error').length;
            return <button type="button" key={s.name} aria-pressed={s.name === sheet.name}
              onClick={() => { setChosen(s.name); setSort(null); setSelected(null); restart(); }}>
              {s.name}{errors > 0 && <span className="badge alert">{errors}</span>}</button>;
          })}
        </div>
        <input type="search" placeholder="In allen Spalten suchen" aria-label="In der Tabelle suchen" value={query}
          onChange={(e) => { setQuery(e.target.value); restart(); }} />
        <label className="sheet-only"><input type="checkbox" checked={onlyMarked} onChange={(e) => { setOnlyMarked(e.target.checked); restart(); }} />nur Zeilen mit Meldungen</label>
        <small>{rows.length === sheet.rows.length ? `${rows.length.toLocaleString('de-DE')} Zeilen` : `${rows.length.toLocaleString('de-DE')} von ${sheet.rows.length.toLocaleString('de-DE')} Zeilen`}</small>
      </div>
      {above.length > 0 && <div className="sheet-above">{above.map((i, n) => <p key={n} className={i.severity === 'error' ? 'missing' : ''}>Zeile 1: {i.message}{i.fix ? ` ${i.fix}` : ''}</p>)}</div>}
      <div className="sheet-scroll" ref={scroller} onScroll={(e) => setTop(e.currentTarget.scrollTop)}>
        <div className="sheet-head" style={{ gridTemplateColumns: columns, width }}>
          <button type="button" onClick={() => { setSort(null); restart(); }} title="Reihenfolge der Datei">Zeile</button>
          {sheet.headers.map((header, column) => (
            <button type="button" key={column} title={`Spalte ${letters(column)} · sortieren`}
              onClick={() => { setSort((s) => ({ column, down: s?.column === column ? !s.down : false })); restart(); }}>
              {header || `(${letters(column)})`}{sort?.column === column ? sort.down ? ' ▼' : ' ▲' : ''}
            </button>
          ))}
        </div>
        <div className="sheet-space" style={{ height: content, width }}>
          <div className="sheet-window" style={{ transform: `translateY(${offset}px)` }}>
            {visible.map(([number, cells]) => {
              const found = marked?.has(number) ? wrong(number) : null;
              const worst = marked?.get(number)?.some((i) => i.severity === 'error') ? 'error' : 'warning';
              return (
                <div key={number} className={`sheet-row${found ? ` marked ${worst}` : ''}${selected === number ? ' selected' : ''}`}
                  style={{ gridTemplateColumns: columns }} onClick={() => { setSelected(number); onRow?.(sheet.name, number); }}>
                  <span className="sheet-number" title={found ? [...found.values()].flat().join('\n') : undefined}>{number}</span>
                  {cells.map((cell, column) => (
                    <span key={column} className={`sheet-cell${found?.has(column) ? ` ${worst}` : ''}`}
                      title={found?.has(column) ? found.get(column)!.join('\n') : cell}>{cell}</span>
                  ))}
                </div>
              );
            })}
          </div>
        </div>
      </div>
      {selected !== null && marked?.has(selected) && <div className="sheet-messages"><IssueList key={`${sheet.name}:${selected}`} issues={marked.get(selected)!} /></div>}
    </div>
  );
}
