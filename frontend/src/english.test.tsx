// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it } from 'vitest';
import { PaneToggle } from './components/PaneToggle';
import { ProblemDialog } from './components/ProblemDialog';
import { SPEEDS } from './simulation';
import type { Issue } from './types';

it('names the buttons that show and hide a pane in English', () => {
  const host = document.createElement('div');
  const root = createRoot(host);
  const label = () => host.querySelector('button')!.getAttribute('aria-label');
  act(() => root.render(<PaneToggle title="Filter" direction="left" onClick={() => {}} />));
  expect(label()).toBe('Hide Filter');
  act(() => root.render(<PaneToggle title="Filter" direction="right" collapsed onClick={() => {}} />));
  expect(label()).toBe('Show Filter');
  act(() => root.unmount());
});

it('names the simulation speeds in English', () => {
  expect(SPEEDS.map(([name]) => name)).toEqual(['slow', 'normal', 'fast']);
});

it('says in English that equipment or rows could not be taken over', () => {
  const host = document.createElement('div');
  const root = createRoot(host);
  const problem = (kind: Issue['kind'], row: number) => ({ severity: 'error', sheet: 'Measures', row, column: null, message: 'x', kind, reference: 'SK-1', entry: 'FS-1' }) as Issue;
  const show = (problems: Issue[]) => act(() => root.render(<ProblemDialog filename="p.xlsx" problems={problems} onClose={() => {}} onDetails={() => {}} />));
  show([problem('missing', 2)]);
  expect(host.querySelector('h2')!.textContent).toBe('⚠ 1 piece of equipment cannot be highlighted');
  show([problem('missing', 2), problem('missing', 3), problem(null, 4)]);
  expect(host.querySelector('h2')!.textContent).toBe('⚠ 2 pieces of equipment cannot be highlighted');
  expect(host.textContent).toContain('Also 1 row with other errors:');
  expect(host.textContent).toContain('Measures, row 4');
  act(() => root.unmount());
});
