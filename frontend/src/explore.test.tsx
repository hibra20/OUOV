import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { GraphExplorer } from './components/GraphExplorer';
import { SheetTable } from './components/SheetTable';
import { SubWindow } from './components/SubWindow';
import type { GraphData, GraphNode, Issue, TableSheet } from './types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let host: HTMLDivElement, root: Root;
beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  vi.stubGlobal('ResizeObserver', undefined);
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const render = (node: React.ReactNode) => act(async () => root.render(node));
const button = (text: string) => [...host.querySelectorAll('button')].find((b) => (b.getAttribute('aria-label') ?? b.textContent!).trim().startsWith(text))!;
const type = (input: HTMLInputElement, value: string) => act(async () => {
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value);
  input.dispatchEvent(new Event('input', { bubbles: true }));
});

const sheets: TableSheet[] = [
  { name: 'Massnahmen', headers: ['Massnahme_ID', 'Beginn', 'Extra'], rows: Array.from({ length: 10_000 }, (_, n) => [n + 2, [`FS-${String(n).padStart(5, '0')}`, n === 3 ? 'bald' : '01.03.2027', `x${n}`]] as [number, string[]]) },
  { name: 'Projekte', headers: ['Projekt_ID'], rows: [[2, ['P1']]] },
];
const wrong = { severity: 'error', sheet: 'Massnahmen', row: 5, column: 'Beginn', cell: 'B5', message: "'bald' ist kein Datum." } as Issue;
const bodyRows = () => [...host.querySelectorAll('.sheet-row')];

describe('the plan as a table', () => {
  it('draws only what is looked at, however many rows there are', async () => {
    await render(<SheetTable sheets={sheets} issues={[]} />);
    expect(host.textContent).toContain('10.000 Zeilen');
    expect(bodyRows().length).toBeLessThan(120);
    expect(bodyRows()[0].textContent).toContain('FS-00000');
    const scroller = host.querySelector<HTMLElement>('.sheet-scroll')!;
    await act(async () => { scroller.scrollTop = 9_990 * 28; scroller.dispatchEvent(new Event('scroll')); });
    expect(bodyRows().at(-1)!.textContent).toContain('FS-09999');
  });

  it('marks the wrong cell and can show only the rows with messages', async () => {
    await render(<SheetTable sheets={sheets} issues={[wrong]} />);
    const marked = host.querySelector('.sheet-cell.error')!;
    expect(marked.textContent).toBe('bald');
    expect(marked.getAttribute('title')).toContain('kein Datum');
    await act(async () => host.querySelector<HTMLInputElement>('input[type=checkbox]')!.click());
    expect(bodyRows()).toHaveLength(1);
  });

  it('searches all columns, sorts, and switches sheets', async () => {
    const pick = vi.fn();
    await render(<SheetTable sheets={sheets} issues={[]} onRow={pick} />);
    await type(host.querySelector('input[type=search]')!, 'x9999');
    expect(bodyRows()).toHaveLength(1);
    await act(async () => (bodyRows()[0] as HTMLElement).click());
    expect(pick).toHaveBeenCalledWith('Massnahmen', 10_001);
    await type(host.querySelector('input[type=search]')!, '');
    await act(async () => button('Massnahme_ID').click());
    await act(async () => button('Massnahme_ID').click());
    expect(bodyRows()[0].textContent).toContain('FS-09999');
    await act(async () => button('Projekte').click());
    expect(bodyRows()[0].textContent).toContain('P1');
  });
});

const node = (key: string, type: string | null, over: Partial<GraphNode> = {}): GraphNode => ({ key, id: key, type, code: key, name: '',
  voltage: 380, line: 3, x: null, y: null, state: 'ok', attributes: { id: key }, problems: [], ...over });
const data: GraphData = {
  title: 'Netz',
  nodes: [node('UA-A', 'UA', { name: 'Nordhafen', x: 0, y: 0 }), node('SS-A', 'SS'), node('UA-B', 'UA', { name: 'Weidenfeld', x: 100, y: 0 }), node('SS-B', 'SS'),
    node('SK-1', 'SK'), node('Z1', 'SKZ'), node('fehlt:WEG', null, { id: null, code: 'WEG', state: 'fehlt', problems: ['Auf WEG wird verwiesen.'] })],
  edges: [{ source: 'SS-A', target: 'UA-A', kind: 'teil' }, { source: 'SS-B', target: 'UA-B', kind: 'teil' }, { source: 'Z1', target: 'SK-1', kind: 'teil' },
    { source: 'Z1', target: 'SK-1', kind: 'stromkreis' }, { source: 'Z1', target: 'SS-A', kind: 'von' }, { source: 'Z1', target: 'SS-B', kind: 'nach' }],
  problems: [{ severity: 'warning', sheet: 'Netzkarte', message: 'Auf WEG wird verwiesen.', line: 9 } as Issue],
};

describe('the graph of a map', () => {
  it('summarises the network and lists the problems of the file', async () => {
    await render(<GraphExplorer data={data} />);
    expect(host.querySelector('.graph-stats')!.textContent).toContain('2 Stationen');
    expect(host.querySelector('.graph-stats')!.textContent).toContain('1 Verbindung');
    expect(host.textContent).toContain('Auf WEG wird verwiesen.');
  });

  it('finds equipment, shows its attributes and neighbours, and walks to them', async () => {
    await render(<GraphExplorer data={data} />);
    await type(host.querySelector('input[type=search]')!, 'nordhafen');
    await act(async () => button('Nordhafen').click());
    const details = () => host.querySelector('.graph-details')!.textContent!;
    expect(details()).toContain('Umspannanlage');
    expect(details()).toContain('Weidenfeld');
    await act(async () => [...host.querySelectorAll<HTMLButtonElement>('.graph-details .neighbour')].find((b) => b.textContent!.includes('Weidenfeld'))!.click());
    expect(host.querySelector('.graph-details h3')!.textContent).toContain('Weidenfeld');
  });
});

describe('a sub window', () => {
  it('can be enlarged and closed', async () => {
    const close = vi.fn();
    await render(<SubWindow title="Plan" onClose={close}>Inhalt</SubWindow>);
    const frame = host.querySelector('.subwindow')!;
    await act(async () => button('Fenster vergrößern').click());
    expect(frame.classList.contains('maximized')).toBe(true);
    await act(async () => button('Fenster schließen').click());
    expect(close).toHaveBeenCalled();
  });
});
