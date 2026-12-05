import { useMemo, useState } from 'react';
import { api } from '../api';
import type { EditorSheet, EditorView, Issue, Plan, PlanChanges, TableSheet } from '../types';
import { IssueList, where } from './IssueList';
import { Loaded } from './Loaded';
import { SheetTable, type Editing, type Place } from './SheetTable';

/** What was entered in the table and not yet taken over. Rows added have numbers below zero. */
export interface Draft {
  cells: Record<string, PlanChanges['cells'][number]>;
  added: { id: number; sheet: string; values: Record<string, string> }[];
  deleted: Record<string, { sheet: string; row: number }>;
  by: string;
  comment: string;
  refused: { message: string; issues: Issue[]; rows: number[]; ids: number[] } | null;
  /** The version of the table these changes were taken over from, until the saved one has been read. */
  saved?: number;
}
export const EMPTY_DRAFT: Draft = { cells: {}, added: [], deleted: {}, by: '', comment: '', refused: null };
export const pending = (draft: Draft) => draft.saved === undefined
  ? Object.keys(draft.cells).length + draft.added.length + Object.keys(draft.deleted).length : 0;

const cellKey = (sheet: string, row: number, key: string) => `${sheet}\u0000${row}\u0000${key}`;
const rowKey = (sheet: string, row: number) => `${sheet}\u0000${row}`;

interface Props {
  draft: Draft;
  onDraft: (draft: Draft) => void;
  onSaved: (plan: Plan) => void;
  onRow?: (sheet: string, row: number) => void;
  show?: Place | null;
}

/** The loaded plan as one table, to read and to change. */
export function PlanEditor({ version, ...props }: Props & { version: unknown }) {
  return <Loaded load={api.planEditor} version={version}>{(view) => <Editor view={view} {...props} />}</Loaded>;
}

function Editor({ view, draft: kept, onDraft, onSaved, onRow, show }: Props & { view: EditorView }) {
  // after saving, what was entered stays on screen until the table has been read again
  const reading = kept.saved === view.version;
  const draft = useMemo(() => kept.saved === undefined || reading ? kept : { ...EMPTY_DRAFT, by: kept.by }, [kept, reading]);
  const [saving, setSaving] = useState(false);
  const [wanted, setWanted] = useState<Place | null>(null);
  const byName = useMemo(() => new Map(view.sheets.map((s) => [s.name, s])), [view]);
  const original = useMemo(() => new Map(view.sheets.map((s) => [s.name, new Map(s.rows.map((r) => [r[0], r]))])), [view]);

  const sheets: TableSheet[] = useMemo(() => {
    const changed = new Map<string, Map<number, [string, string][]>>();
    for (const { sheet, row, key, value } of Object.values(draft.cells)) {
      const rows = changed.get(sheet) ?? new Map<number, [string, string][]>();
      rows.set(row, [...(rows.get(row) ?? []), [key, value]]);
      changed.set(sheet, rows);
    }
    return view.sheets.map((s: EditorSheet) => {
      const at = new Map(s.columns.map((c, n) => [c.key, n]));
      const rows = s.rows.map(([number, cells]): [number, string[]] => {
        const edits = changed.get(s.name)?.get(number);
        if (!edits) return [number, cells];
        const next = cells.slice();
        for (const [key, value] of edits) next[at.get(key)!] = value;
        return [number, next];
      });
      for (const added of draft.added) {
        if (added.sheet === s.name) rows.push([added.id, s.columns.map((c) => added.values[c.key] ?? '')]);
      }
      return { name: s.name, measures: s.measures, headers: s.columns.map((c) => c.title), rows };
    });
  }, [view, draft.cells, draft.added]);

  /** Messages name new rows by the numbers they would get; the table knows them by its own. */
  const temporary = (row: number | null): number | null => {
    const position = row === null ? -1 : draft.refused?.rows.indexOf(row) ?? -1;
    return position < 0 ? row : draft.refused!.ids[position];
  };
  const marks = useMemo(
    () => draft.refused ? [...draft.refused.issues.map((i) => ({ ...i, row: temporary(i.row) })), ...view.issues] : view.issues,
    [view, draft.refused],
  );

  const column = (sheet: string, n: number) => byName.get(sheet)!.columns[n].key;
  const edit: Editing = {
    locked: (sheet, row, n) => reading ? 'Die Tabelle wird gerade neu gelesen.' : row < 0
      ? column(sheet, n).startsWith('myop') ? 'Neue Zeilen zuerst übernehmen, dann besprochene Termine eintragen.' : undefined
      : original.get(sheet)!.get(row)?.[2][String(n)],
    changed: (sheet, row, n) => row < 0
      ? !!draft.added.find((a) => a.id === row)?.values[column(sheet, n)]
      : cellKey(sheet, row, column(sheet, n)) in draft.cells,
    change: (sheet, row, n, value) => {
      const key = column(sheet, n);
      if (row < 0) {
        onDraft({ ...draft, added: draft.added.map((a) => a.id === row ? { ...a, values: { ...a.values, [key]: value } } : a) });
        return;
      }
      const cells = { ...draft.cells };
      if (value === original.get(sheet)!.get(row)![1][n]) delete cells[cellKey(sheet, row, key)];
      else cells[cellKey(sheet, row, key)] = { sheet, row, key, value };
      onDraft({ ...draft, cells });
    },
    deleted: (sheet, row) => rowKey(sheet, row) in draft.deleted,
    toggleDelete: (sheet, row) => {
      if (reading) return;
      if (row < 0) { onDraft({ ...draft, added: draft.added.filter((a) => a.id !== row) }); return; }
      const deleted = { ...draft.deleted };
      if (rowKey(sheet, row) in deleted) delete deleted[rowKey(sheet, row)];
      else deleted[rowKey(sheet, row)] = { sheet, row };
      onDraft({ ...draft, deleted });
    },
    add: (sheet) => {
      if (reading) return 0;
      const id = Math.min(0, ...draft.added.map((a) => a.id)) - 1;
      onDraft({ ...draft, added: [...draft.added, { id, sheet, values: {} }] });
      return id;
    },
  };

  const goTo = (issue: Issue) => setWanted({ sheet: issue.sheet, row: temporary(issue.row)! });
  const save = async () => {
    setSaving(true);
    const ids = draft.added.map((a) => a.id);
    try {
      const result = await api.editPlan({
        version: view.version, modified_by: draft.by, comment: draft.comment,
        cells: Object.values(draft.cells),
        added: draft.added.map(({ sheet, values }) => ({ sheet, values })),
        deleted: Object.values(draft.deleted),
      });
      if (result.saved) {
        onDraft({ ...draft, refused: null, saved: view.version });
        setWanted(null);
        onSaved(result.plan);
      } else {
        onDraft({ ...draft, refused: { message: result.message, issues: result.issues, rows: result.added_rows, ids } });
        const first = result.issues.find((i) => i.severity === 'error' && i.row);
        if (first) {
          const position = result.added_rows.indexOf(first.row!);
          setWanted({ sheet: first.sheet, row: position < 0 ? first.row! : ids[position] });
        }
      }
    } catch (error) {
      onDraft({ ...draft, refused: { message: (error as Error).message, issues: [], rows: [], ids: [] } });
    } finally {
      setSaving(false);
    }
  };

  const count = pending(draft);
  // a reason that only repeats the headline is said once, with its place
  const only = draft.refused?.issues.length === 1 && draft.refused.issues[0].message === draft.refused.message ? draft.refused.issues[0] : null;
  return (
    <div className="plan-editor">
      <div className="edit-bar">
        {count > 0 ? <>
          <b>{count === 1 ? '1 Änderung' : `${count.toLocaleString('de-DE')} Änderungen`}</b>
          {view.meeting
            ? <small>Besprechung „{view.meeting.title}“ läuft: wird {view.meeting.modified_by} zugeschrieben.</small>
            : <input aria-label="Bearbeiter" placeholder="Bearbeiter" maxLength={200} value={draft.by} onChange={(e) => onDraft({ ...draft, by: e.target.value })} />}
          <input aria-label="Kommentar zur Änderung" placeholder="Kommentar (optional)" maxLength={12000} value={draft.comment} onChange={(e) => onDraft({ ...draft, comment: e.target.value })} />
          <button type="button" className="primary" disabled={saving} onClick={save}>{saving ? 'Wird geprüft …' : 'Prüfen & übernehmen'}</button>
          <button type="button" disabled={saving} onClick={() => { onDraft({ ...EMPTY_DRAFT, by: draft.by }); setWanted(null); }}>Verwerfen</button>
        </> : reading ? <small role="status"><span className="validation-spinner" /> Übernommen. Die Tabelle wird neu gelesen …</small>
          : <small>Zelle anklicken zum Bearbeiten. Gemeldete Termine bleiben stehen, neue kommen unter „Besprochen Beginn / Ende“.</small>}
      </div>
      {draft.refused && <div className="edit-refused" role="alert">
        <b>Nicht übernommen: {draft.refused.message}</b>
        {only ? !!only.row && <button type="button" className="link" title="In der Tabelle zeigen" onClick={() => goTo(only)}>{where({ ...only, row: temporary(only.row) })}</button>
          : draft.refused.issues.length > 0 && <IssueList issues={draft.refused.issues} onShow={goTo} compact />}
      </div>}
      <SheetTable sheets={sheets} issues={marks} edit={edit} onRow={onRow} show={wanted ?? show} />
    </div>
  );
}
