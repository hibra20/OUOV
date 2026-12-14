import { useEffect, useMemo, useRef, useState } from 'react';
import type { Issue, TableSheet } from '../types';
import { IssueList } from './IssueList';

const ROW = 28;
const HEAD = 30; // the column titles stay on top and take this much of the height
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

/** What makes a table editable. Rows added and not yet saved have numbers below zero. */
export interface Editing {
  locked: (sheet: string, row: number, column: number) => string | undefined;
  changed: (sheet: string, row: number, column: number) => boolean;
  change: (sheet: string, row: number, column: number, value: string) => void;
  deleted: (sheet: string, row: number) => boolean;
  toggleDelete: (sheet: string, row: number) => void;
  add: (sheet: string) => number; // the number of the new row
}

const named = (row: number) => row < 0 ? 'new' : String(row);

export function SheetTable({ sheets, issues, onRow, show, edit }: {
  sheets: TableSheet[]; issues: Issue[]; onRow?: (sheet: string, row: number) => void; show?: Place | null; edit?: Editing;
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
  const [typing, setTyping] = useState<{ sheet: string; row: number; column: number; text: string } | null>(null);
  const [hint, setHint] = useState('');
  const [reveal, setReveal] = useState<number | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const marked = marks.get(sheet?.name ?? '');

  const rows = useMemo(() => {
    if (!sheet) return [];
    const wanted = query.trim().toLocaleLowerCase('de');
    const found = sheet.rows.filter(([number, cells]) => number < 0 || ((!onlyMarked || marked?.has(number))
      && (!wanted || cells.some((c) => c.toLocaleLowerCase('de').includes(wanted)))));
    if (!sort) return found;
    const direction = sort.down ? -1 : 1;
    return found.slice().sort((a, b) => direction * collator.compare(sortable(a[1][sort.column] ?? ''), sortable(b[1][sort.column] ?? '')));
  }, [sheet, query, onlyMarked, sort, marked]);

  const widths = useMemo(() => (sheet?.headers ?? []).map((header, column) => {
    let longest = header.length + 2;
    for (const [, cells] of sheet!.rows.slice(0, 300)) longest = Math.max(longest, cells[column]?.length ?? 0);
    return Math.min(340, Math.max(86, longest * 7 + 22));
  }), [sheet]);

  const height = Math.max(ROW, (scroller.current?.clientHeight || SCREEN) - HEAD);
  const full = rows.length * ROW;
  const content = Math.min(full, TALLEST);
  const scale = content > height && full > content ? (full - height) / (content - height) : 1;
  const virtual = Math.min(top * scale, Math.max(0, full - height));
  const first = Math.max(0, Math.floor(virtual / ROW) - 10);
  const visible = rows.slice(first, first + Math.ceil(height / ROW) + 24);
  const offset = top - (virtual - first * ROW);

  const restart = () => { commit(); setTop(0); if (scroller.current) scroller.current.scrollTop = 0; };
  const textOf = (row: number, column: number) => sheet?.rows.find(([number]) => number === row)?.[1][column] ?? '';
  function commit() {
    if (!typing) return;
    setTyping(null);
    if (typing.text !== textOf(typing.row, typing.column)) edit?.change(typing.sheet, typing.row, typing.column, typing.text);
  }
  const start = (row: number, column: number) => {
    const reason = edit!.deleted(sheet!.name, row) ? "This row will be deleted." : edit!.locked(sheet!.name, row, column);
    setHint(reason ?? '');
    setSelected(row);
    setTyping(reason ? null : { sheet: sheet!.name, row, column, text: textOf(row, column) });
  };
  const keys = (event: React.KeyboardEvent) => {
    if (!typing) return;
    if (event.key === 'Escape') { event.stopPropagation(); setTyping(null); return; }
    if (event.key !== 'Enter' && event.key !== 'Tab') return;
    event.preventDefault();
    commit();
    // on to the next cell, as in Excel: Tab sideways past locked cells, Enter down
    const step = event.shiftKey ? -1 : 1;
    const open = (row: number, column: number) => !edit!.locked(sheet!.name, row, column);
    if (event.key === 'Tab') {
      let column = typing.column + step;
      while (column >= 0 && column < sheet!.headers.length && !open(typing.row, column)) column += step;
      if (column >= 0 && column < sheet!.headers.length) start(typing.row, column);
    } else {
      const row = rows[rows.findIndex(([number]) => number === typing.row) + step]?.[0];
      if (row !== undefined && open(row, typing.column)) start(row, typing.column);
    }
  };
  /** Brings a row into the upper third. What counts is where the browser ends up: a sheet that fits cannot be scrolled. */
  function scrollTo(position: number) {
    scroller.current!.scrollTop = Math.max(0, position * ROW - height / 3) / scale;
    setTop(scroller.current!.scrollTop);
  }

  // scrolled so far that the row being typed in is no longer drawn: take the text over
  useEffect(() => {
    if (typing && !visible.some(([number]) => number === typing.row)) commit();
  }, [first]);

  // a message was chosen: bring its row into view
  useEffect(() => {
    if (!show || !sheet || sheet.name !== show.sheet) return;
    const position = rows.findIndex(([number]) => number === show.row);
    setSelected(show.row);
    if (position >= 0 && scroller.current) {
      scrollTo(position);
    }
  }, [show, sheet?.name]);

  // a row was added: bring it into view
  useEffect(() => {
    const position = rows.findIndex(([number]) => number === reveal);
    if (reveal === null || position < 0 || !scroller.current) return;
    scrollTo(position);
    setReveal(null);
  }, [reveal, rows]);

  if (!sheet) return <p className="note window-note">The workbook contains no sheets.</p>;
  const first_width = edit ? 92 : 58;
  const columns = `${first_width}px ${widths.map((w) => `${w}px`).join(' ')}`;
  const width = first_width + widths.reduce((a, b) => a + b, 0);
  // row number and first column stay in view while scrolling sideways, unless that column is very wide
  const frozen = widths[0] <= 220;
  const pinned = { left: first_width };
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
        {sheets.length > 1 && <div className="group" role="group" aria-label="Sheets">
          {sheets.map((s) => {
            const errors = [...(marks.get(s.name)?.values() ?? [])].flat().filter((i) => i.severity === 'error').length;
            return <button type="button" key={s.name} aria-pressed={s.name === sheet.name}
              onClick={() => { restart(); setChosen(s.name); setSort(null); setSelected(null); setHint(''); }}>
              {s.name}{errors > 0 && <span className="badge alert">{errors}</span>}</button>;
          })}
        </div>}
        <input type="search" placeholder="Search all columns" aria-label="Search table" value={query}
          onChange={(e) => { setQuery(e.target.value); restart(); }} />
        <label className="sheet-only"><input type="checkbox" checked={onlyMarked} onChange={(e) => { setOnlyMarked(e.target.checked); restart(); }} />only rows with messages</label>
        <small>{rows.length === sheet.rows.length ? `${rows.length.toLocaleString("en-GB")} rows` : `${rows.length.toLocaleString("en-GB")} of ${sheet.rows.length.toLocaleString("en-GB")} rows`}</small>
        {edit && <button type="button" onClick={() => { commit(); setReveal(edit.add(sheet.name)); }}>Add row</button>}
      </div>
      {above.length > 0 && <div className="sheet-above">{above.map((i, n) => <p key={n} className={i.severity === 'error' ? 'missing' : ''}>Row 1: {i.message}{i.fix ? ` ${i.fix}` : ''}</p>)}</div>}
      <div className="sheet-scroll" ref={scroller} onScroll={(e) => setTop(e.currentTarget.scrollTop)}
        style={{ scrollPaddingTop: HEAD, scrollPaddingLeft: frozen ? first_width + widths[0] : first_width }}>
        <div className="sheet-head" style={{ gridTemplateColumns: columns, width }}>
          <button type="button" className="frozen" onClick={() => { setSort(null); restart(); }} title="File order">Row</button>
          {sheet.headers.map((header, column) => (
            <button type="button" key={column} title={`Column ${letters(column)} · sort`}
              className={frozen && column === 0 ? 'frozen' : undefined} style={frozen && column === 0 ? pinned : undefined}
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
                <div key={number} data-row={number} className={`sheet-row${found ? ` marked ${worst}` : ''}${selected === number ? ' selected' : ''}${edit?.deleted(sheet.name, number) ? ' gone' : ''}${number < 0 ? ' new' : ''}`}
                  style={{ gridTemplateColumns: columns }} onClick={edit ? undefined : () => { setSelected(number); onRow?.(sheet.name, number); }}>
                  <span className="sheet-number frozen" title={found ? [...found.values()].flat().join('\n') : undefined}>
                    {edit ? <>
                      <button type="button" className="sheet-delete" onClick={() => { setTyping(null); edit.toggleDelete(sheet.name, number); }}
                        aria-label={`${edit.deleted(sheet.name, number) ? 'Keep' : 'Delete'} row ${named(number)}`}
                        title={edit.deleted(sheet.name, number) ? "Keep row" : "Delete row"}>{edit.deleted(sheet.name, number) ? '↺' : '✕'}</button>
                      {onRow && number > 0 && sheet.measures
                        ? <button type="button" className="sheet-goto" title="Show on map" onClick={() => { setSelected(number); onRow(sheet.name, number); }}>{number}</button>
                        : named(number)}
                    </> : number}
                  </span>
                  {sheet.headers.map((_, column) => {
                    const cell = cells[column] ?? ''; // a row ends with its last text
                    const active = typing?.sheet === sheet.name && typing.row === number && typing.column === column;
                    const locked = edit?.locked(sheet.name, number, column);
                    return (
                      <span key={column} data-column={column} style={frozen && column === 0 ? pinned : undefined} className={`sheet-cell${frozen && column === 0 ? ' frozen' : ''}${found?.has(column) ? ` ${worst}` : ''}${locked ? ' locked' : ''}${edit?.changed(sheet.name, number, column) ? ' changed' : ''}`}
                        title={found?.has(column) ? found.get(column)!.join('\n') : locked ?? cell}
                        onClick={edit && !active ? () => start(number, column) : undefined}>
                        {active ? <input className="sheet-input" autoFocus value={typing.text} aria-label={`${sheet.headers[column]}, row ${named(number)}`}
                          onChange={(e) => setTyping({ ...typing, text: e.target.value })} onKeyDown={keys} onBlur={commit} /> : cell}
                      </span>
                    );
                  })}
                </div>
              );
            })}
          </div>
        </div>
      </div>
      {hint && <p className="sheet-hint" role="status">{hint}</p>}
      {selected !== null && marked?.has(selected) && <div className="sheet-messages"><IssueList key={`${sheet.name}:${selected}`} issues={marked.get(selected)!} compact /></div>}
    </div>
  );
}
