import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api } from './api';
import { SheetTable } from './components/SheetTable';
import { kindOf, TYPE_COLOURS, typeName } from './graph/model';
import { keep, restoreSettings } from './settings';
import type { GraphNode, TableSheet } from './types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let host: HTMLDivElement, root: Root;
beforeEach(() => {
  vi.stubGlobal('ResizeObserver', undefined);
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.unstubAllGlobals(); });

it.each(['__proto__', 'constructor', 'toString'])('shows a type named %s of a file as it is written', (type) => {
  expect(typeName(type)).toBe(type);
  expect(kindOf({ type, state: 'ok' } as GraphNode)).toBe(`Unknown type ${type}`);
  expect(TYPE_COLOURS[type]).toBeUndefined();
});

it('draws every column of a row that ends early', async () => {
  const sheets: TableSheet[] = [{ name: 'S', measures: false, headers: ['a', 'b', 'c'], rows: [[2, ['x']]] }];
  await act(async () => root.render(<SheetTable sheets={sheets} issues={[]} />));
  const cells = [...host.querySelectorAll('.sheet-row[data-row="2"] .sheet-cell')];
  expect(cells.map((c) => c.textContent)).toEqual(['x', '', '']);
});

const answering = (body: unknown) => {
  const fetch = vi.fn().mockImplementation(async () => new Response(JSON.stringify(body), {
    status: 200, headers: { 'Content-Type': 'application/json' },
  }));
  vi.stubGlobal('fetch', fetch);
  return fetch;
};

it('puts the texts that were sent once back in their places', async () => {
  answering({ $texts: ['long'], $data: { elements: [{ operator: { $t: 0 } }, { operator: 'short', $t: 'a header' }],
    reason: { $t: 0 } } });
  expect(await api.map()).toEqual({ elements: [{ operator: 'long' }, { operator: 'short', $t: 'a header' }], reason: 'long' });
});

it('leaves an answer without shared texts as it is', async () => {
  answering({ elements: [], note: { $t: 0 } });
  expect(await api.map()).toEqual({ elements: [], note: { $t: 0 } });
});

it('brings back the view settings of earlier starts', async () => {
  answering({ 'gridhorizon.tour': '1' });
  localStorage.clear();
  await restoreSettings();
  expect(localStorage.getItem('gridhorizon.tour')).toBe('1');
});

it('sends changed settings to the program, several changes together', async () => {
  vi.useFakeTimers();
  const fetch = answering({});
  keep('a', '1');
  keep('a', '2');
  keep('b', '3');
  expect(localStorage.getItem('a')).toBe('2');
  await vi.advanceTimersByTimeAsync(500);
  expect(fetch).toHaveBeenCalledTimes(1);
  const [path, init] = fetch.mock.calls[0];
  expect([path, init.method, JSON.parse(init.body)]).toEqual(['/api/settings', 'PUT', { a: '2', b: '3' }]);
  vi.useRealTimers();
});
