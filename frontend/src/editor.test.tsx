import { act, useState } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from './api';
import { GraphExplorer } from './components/GraphExplorer';
import { EMPTY_DRAFT, pending, PlanEditor, type Draft } from './components/PlanEditor';
import { networkView } from './graph/model';
import type { EditorView, GraphData, GraphNode, Issue, Plan } from './types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let host: HTMLDivElement, root: Root;
beforeEach(() => {
  vi.stubGlobal('ResizeObserver', undefined);
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const render = (node: React.ReactNode) => act(async () => root.render(node));
const button = (text: string) => [...host.querySelectorAll('button')].find((b) => (b.getAttribute('aria-label') ?? b.textContent!).trim().startsWith(text))!;
const click = (element: Element) => act(async () => (element as HTMLElement).click());
const type = (input: HTMLInputElement, value: string) => act(async () => {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value);
  input.dispatchEvent(new Event('input', { bubbles: true }));
});
const press = (element: Element, key: string) => act(async () => { element.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })); });

const view: EditorView = {
  filename: 'p.xlsx', version: 7, meeting: null, issues: [],
  sheets: [{ name: 'Massnahmen', kind: 'measures', measures: true,
    columns: [{ key: 'c0', title: 'Massnahme_ID' }, { key: 'c4', title: 'Beginn' }, { key: 'myop_start', title: 'Besprochen Beginn' }, { key: 'c9', title: 'Grund' }],
    rows: [[2, ['FS-1', '01.03.2027 07:00', '', 'alt'], { '1': 'Der gemeldete Termin bleibt stehen.' }], [3, ['FS-2', '02.03.2027 07:00', '', ''], {}]] }],
};
const cell = (row: number, column: number) => host.querySelector<HTMLElement>(`.sheet-row[data-row="${row}"] [data-column="${column}"]`)!;
const editing = () => host.querySelector<HTMLInputElement>('.sheet-input')!;

function Editor({ saved = () => {} }: { saved?: (plan: Plan) => void }) {
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  return <PlanEditor version={1} draft={draft} onDraft={setDraft} onSaved={saved} />;
}
async function change(row: number, column: number, value: string) {
  await click(cell(row, column));
  await type(editing(), value);
  await press(editing(), 'Enter');
}

describe('the plan as a table that can be edited', () => {
  beforeEach(() => { vi.spyOn(api, 'planEditor').mockResolvedValue(view); });

  it('collects changes and sends them together, then takes over the new plan', async () => {
    const edit = vi.spyOn(api, 'editPlan').mockResolvedValue({ saved: true, plan: { filename: 'p.xlsx' } as Plan, added_rows: [] });
    const saved = vi.fn();
    await render(<Editor saved={saved} />);
    await change(2, 3, 'neu');
    await change(2, 2, '05.03.2027 07:00');
    expect(cell(2, 3).textContent).toBe('neu');
    expect(cell(2, 3).classList.contains('changed')).toBe(true);
    expect(host.querySelector('.edit-bar')!.textContent).toContain('2 Änderungen');
    await type(host.querySelector<HTMLInputElement>('input[aria-label="Bearbeiter"]')!, 'Kim');
    await click(button('Prüfen & übernehmen'));
    expect(edit).toHaveBeenCalledWith({ version: 7, modified_by: 'Kim', comment: '', added: [], deleted: [],
      cells: [{ sheet: 'Massnahmen', row: 2, key: 'c9', value: 'neu' }, { sheet: 'Massnahmen', row: 2, key: 'myop_start', value: '05.03.2027 07:00' }] });
    expect(saved).toHaveBeenCalled();
    expect(host.querySelector('.edit-bar')!.textContent).not.toContain('Änderungen');
  });

  it('keeps row number and name in view while scrolling sideways', async () => {
    await render(<Editor />);
    const row = host.querySelector('.sheet-row[data-row="2"]')!;
    expect([...row.children].map((c) => c.classList.contains('frozen'))).toEqual([true, true, false, false, false]);
    expect([...host.querySelector('.sheet-head')!.children].map((c) => c.classList.contains('frozen'))).toEqual([true, true, false, false, false]);
  });

  describe('in a sheet longer than the window', () => {
    const rows: EditorView['sheets'][number]['rows'] = Array.from({ length: 60 }, (_, i) => [i + 2, [`FS-${i}`, '', '', ''], {}]);
    beforeEach(() => {
      vi.mocked(api.planEditor).mockResolvedValue({ ...view, sheets: [{ ...view.sheets[0], rows }] });
      vi.spyOn(Element.prototype, 'clientHeight', 'get').mockImplementation(function (this: Element) {
        return this.classList.contains('sheet-scroll') ? 268 : 0;
      });
    });
    const scrollTo = (top: number) => act(async () => {
      const scroller = host.querySelector('.sheet-scroll')!;
      Object.defineProperty(scroller, 'scrollTop', { value: top, writable: true, configurable: true });
      scroller.dispatchEvent(new Event('scroll'));
    });

    it('shows the last row in full: the head takes its share of the height', async () => {
      await render(<Editor />);
      await scrollTo(30 + 60 * 28 - 268); // as far down as it goes
      const first = Number(host.querySelector<HTMLElement>('.sheet-row')!.dataset.row) - 2;
      expect(host.querySelector<HTMLElement>('.sheet-window')!.style.transform).toBe(`translateY(${first * 28}px)`);
    });

    it('keeps the input open while scrolling and takes the text over once its row is gone', async () => {
      await render(<Editor />);
      await click(cell(3, 3));
      await type(editing(), 'neu');
      await scrollTo(28); // as the browser does to bring the next input into view
      expect(editing().value).toBe('neu');
      await scrollTo(30 * 28);
      expect(editing()).toBeNull();
      expect(host.querySelector('.edit-bar')!.textContent).toContain('1 Änderung');
    });
  });

  it('leaves a sheet that fits the window where it is when a row is added', async () => {
    // such a sheet cannot be scrolled: whatever is asked for, the browser stays at the top
    vi.spyOn(Element.prototype, 'scrollTop', 'get').mockReturnValue(0);
    vi.spyOn(Element.prototype, 'scrollTop', 'set').mockImplementation(() => {});
    vi.mocked(api.planEditor).mockResolvedValue({ ...view, sheets: [{ ...view.sheets[0],
      rows: Array.from({ length: 12 }, (_, i) => [i + 2, [`FS-${i}`, '', '', ''], {}] as EditorView['sheets'][number]['rows'][number]) }] });
    vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(468);
    await render(<Editor />);
    await click(button('Zeile hinzufügen'));
    expect(host.querySelector<HTMLElement>('.sheet-window')!.style.transform).toBe('translateY(0px)');
  });

  it('passes over locked cells with Tab', async () => {
    await render(<Editor />);
    await click(cell(2, 0));
    await press(editing(), 'Tab'); // the reported start after it stays as it is
    expect(editing().getAttribute('aria-label')).toBe('Besprochen Beginn, Zeile 2');
    await act(async () => { editing().dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', shiftKey: true, bubbles: true })); });
    expect(editing().getAttribute('aria-label')).toBe('Massnahme_ID, Zeile 2');
  });

  it('says why a locked cell stays as it is, and typing back the old value is no change', async () => {
    await render(<Editor />);
    await click(cell(2, 1));
    expect(editing()).toBeNull();
    expect(host.querySelector('.sheet-hint')!.textContent).toContain('gemeldete Termin');
    await change(3, 3, 'x');
    await change(3, 3, '');
    expect(button('Prüfen & übernehmen')).toBeUndefined();
  });

  it('keeps showing what was entered until the saved table has been read again', async () => {
    let arrive!: (next: EditorView) => void;
    vi.mocked(api.planEditor).mockResolvedValueOnce(view).mockReturnValueOnce(new Promise((done) => { arrive = done; }));
    vi.spyOn(api, 'editPlan').mockResolvedValue({ saved: true, plan: {} as Plan, added_rows: [] });
    function Saving() {
      const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
      const [version, setVersion] = useState(1);
      return <><span data-pending={pending(draft)} /><PlanEditor version={version} draft={draft} onDraft={setDraft} onSaved={() => setVersion(2)} /></>;
    }
    await render(<Saving />);
    await change(3, 3, 'neu');
    await click(button('Prüfen & übernehmen'));
    expect(cell(3, 3).textContent).toBe('neu');
    expect(host.querySelector('.edit-bar')!.textContent).toContain('wird neu gelesen');
    expect(host.querySelector('[data-pending]')!.getAttribute('data-pending')).toBe('0');
    await click(cell(3, 3));
    expect(editing()).toBeNull();
    const next = structuredClone(view);
    next.version = 8;
    next.sheets[0].rows[1][1][3] = 'neu, gelesen';
    await act(async () => arrive(next));
    expect(cell(3, 3).textContent).toBe('neu, gelesen');
    await change(2, 3, 'weiter');
    expect(host.querySelector('.edit-bar')!.textContent).toContain('1 Änderung');
  });

  it('adds and deletes rows', async () => {
    const edit = vi.spyOn(api, 'editPlan').mockResolvedValue({ saved: true, plan: {} as Plan, added_rows: [4] });
    await render(<Editor />);
    await click(button('Zeile hinzufügen'));
    await change(-1, 0, 'FS-9');
    await click(button('Zeile 3 löschen'));
    expect(host.querySelector('.sheet-row[data-row="3"]')!.classList.contains('gone')).toBe(true);
    await click(button('Prüfen & übernehmen'));
    expect(edit.mock.calls[0][0]).toMatchObject({ added: [{ sheet: 'Massnahmen', values: { c0: 'FS-9' } }], deleted: [{ sheet: 'Massnahmen', row: 3 }], cells: [] });
  });

  it('keeps the changes when they are refused and shows what is wrong where', async () => {
    vi.spyOn(api, 'editPlan').mockResolvedValue({ saved: false, message: 'Datum fehlt.', added_rows: [4],
      issues: [{ severity: 'error', sheet: 'Massnahmen', row: 4, column: 'Beginn', message: 'Datum fehlt.' } as Issue] });
    await render(<Editor />);
    await click(button('Zeile hinzufügen'));
    await change(-1, 0, 'FS-9');
    await click(button('Prüfen & übernehmen'));
    expect(host.querySelector('.edit-refused')!.textContent).toContain('Datum fehlt.');
    expect(cell(-1, 1).classList.contains('error')).toBe(true);
    expect(cell(-1, 0).textContent).toBe('FS-9');
  });

  it('says a single reason once, with its place, and without filters for a handful of messages', async () => {
    vi.spyOn(api, 'editPlan').mockResolvedValue({ saved: false, message: 'Bearbeiter fehlt.', added_rows: [],
      issues: [{ severity: 'error', sheet: 'Massnahmen', row: 2, message: 'Bearbeiter fehlt.' } as Issue] });
    await render(<Editor />);
    await change(3, 3, 'x');
    await click(button('Prüfen & übernehmen'));
    const refused = host.querySelector('.edit-refused')!;
    expect(refused.textContent!.match(/Bearbeiter fehlt/g)).toHaveLength(1);
    expect(refused.textContent).toContain('Massnahmen · Zeile 2');
    expect(host.querySelector('.sheet-messages')!.textContent).toContain('Bearbeiter fehlt.');
    expect(host.querySelector('.issue-tools')).toBeNull();
  });

  it('discards everything on request', async () => {
    await render(<Editor />);
    await change(3, 3, 'x');
    await click(button('Verwerfen'));
    expect(cell(3, 3).textContent).toBe('');
  });
});

const node = (key: string, type: string | null, over: Partial<GraphNode> = {}): GraphNode => ({ key, id: key, type, code: key, name: '',
  voltage: null, line: null, x: null, y: null, state: 'ok', attributes: {}, problems: [], ...over });
const data: GraphData = {
  title: 'Netz',
  nodes: [node('UA-A', 'UA', { x: 0, y: 0 }), node('SS-A', 'SS'), node('UA-B', 'UA', { x: 90, y: 0 }), node('SS-B', 'SS'), node('SK-1', 'SK'), node('Z1', 'SKZ'),
    node('plan:m:FS-1', 'FS', { id: null, code: 'FS-1', sheet: 'Massnahmen', row: 2 }),
    node('plan:m:FS-2', 'FS', { id: null, code: 'FS-2', sheet: 'Massnahmen', row: 3, state: 'problem', problems: ['Zeile 3: unbekannt'] }),
    node('plan:p:P1', 'PROJECT', { id: null, code: 'P1', name: 'Ausbau', sheet: 'Projekte', row: 2 }),
    node('fehlt:NIX', null, { id: null, code: 'NIX', state: 'fehlt' })],
  edges: [{ source: 'SS-A', target: 'UA-A', kind: 'teil' }, { source: 'SS-B', target: 'UA-B', kind: 'teil' },
    { source: 'Z1', target: 'SS-A', kind: 'von' }, { source: 'Z1', target: 'SS-B', kind: 'nach' }, { source: 'Z1', target: 'SK-1', kind: 'stromkreis' },
    { source: 'plan:m:FS-1', target: 'SK-1', kind: 'betrifft' }, { source: 'plan:m:FS-2', target: 'fehlt:NIX', kind: 'betrifft' },
    { source: 'plan:m:FS-1', target: 'plan:p:P1', kind: 'projekt' }],
  problems: [],
};
const drawn = () => host.querySelector('canvas')!.getAttribute('aria-label');

describe('map and plan as a database graph', () => {
  it('opens with every node and says how the types are joined and where that fails', async () => {
    await render(<GraphExplorer data={data} />);
    expect(button('Datenbank').getAttribute('aria-pressed')).toBe('true');
    expect(drawn()).toContain('10 Knoten');
    const overview = host.querySelector('.graph-schema')!.textContent!;
    expect(overview).toContain('Freischaltung betrifft Stromkreis');
    expect(overview).toContain('Freischaltung gehört zu Projekt');
    expect(overview).toContain('Abschnitt zugeordnet zu Stromkreis');
    expect(overview).toContain('1 ohne Ziel');
    await click(button('1 ohne Ziel'));
    expect(host.querySelector('.graph-details')!.textContent).toContain('FS-2');
  });

  it('shows and hides node types, and can show only what is wrong', async () => {
    await render(<GraphExplorer data={data} />);
    await click(button('Freischaltung'));
    expect(drawn()).toContain('8 Knoten');
    await click(button('Freischaltung'));
    await click(host.querySelector('.graph-wrong input')!);
    expect(drawn()).toContain('2 Knoten'); // the measure that leads nowhere, and where it leads
  });

  it('says so when nothing is wrong instead of leaving the picture empty', async () => {
    await render(<GraphExplorer data={{ ...data, nodes: data.nodes.map((n) => ({ ...n, state: 'ok' as const })) }} />);
    await click(host.querySelector('.graph-wrong input')!);
    expect(host.querySelector('.graph-area .graph-empty')!.textContent).toContain('Nichts Auffälliges');
  });

  it('leads from a measure to its row', async () => {
    const row = vi.fn();
    await render(<GraphExplorer data={data} onShowRow={row} />);
    await type(host.querySelector('input[type=search]')!, 'FS-2');
    await click(button('FS-2'));
    expect(host.querySelector('.graph-details')!.textContent).toContain('Zeile 3: unbekannt');
    await click(button('Zur Zeile in der Tabelle'));
    expect(row).toHaveBeenCalledWith('Massnahmen', 3);
  });

  it('keeps the plan out of the network view', () => {
    const net = networkView(data);
    expect(net.links).toHaveLength(1);
    expect(net.vertices.map((v) => v.key)).toEqual(['UA-A', 'UA-B']);
  });
});
