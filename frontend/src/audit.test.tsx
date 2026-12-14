import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api } from './api';
import { SheetTable } from './components/SheetTable';
import { kindOf, TYPE_COLOURS, typeName } from './graph/model';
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

it('gives elements the texts that were sent once', async () => {
  const map = { title: 't', elements: [{ id: 'a', operator: null, operator_ref: 0 }, { id: 'b', operator: 'short' }], texts: ['long'] };
  vi.stubGlobal('fetch', vi.fn().mockImplementation(async () => new Response(JSON.stringify(map), {
    status: 200, headers: { 'Content-Type': 'application/json' },
  })));
  for (const read of [api.map, api.demo, () => api.uploadMap(new File([''], 'a.svg'))]) {
    expect((await read())!.elements.map((e) => e.operator)).toEqual(['long', 'short']);
  }
});

it('does the same for the map that comes with an applied import', async () => {
  const map = { elements: [{ id: 'a', operator: null, operator_ref: 0 }], texts: ['long'] };
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ kind: 'map', map, plan: null }), {
    status: 200, headers: { 'Content-Type': 'application/json' },
  })));
  expect((await api.applyImport('1')).map.elements[0].operator).toBe('long');
});
