import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { VisibilityPanel } from './VisibilityPanel';
import { EVERYTHING, type Visibility } from '../map/visibility';

let host: HTMLDivElement, root: Root;
beforeEach(() => {
  (globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;
  host = document.createElement('div'); document.body.append(host); root = createRoot(host);
});
afterEach(() => { act(() => root.unmount()); host.remove(); });

function show(visibility: Visibility, onChange = vi.fn()) {
  act(() => root.render(<VisibilityPanel elements={new Map()} visibility={visibility} manual={0} onChange={onChange} onReset={vi.fn()} />));
  return onChange;
}
const chip = (name: string) => [...host.querySelectorAll<HTMLButtonElement>('.quick button')].find((b) => b.textContent === name)!;

it('hides every line kind and the line names for substations only, and brings them back', () => {
  const change = show(EVERYTHING);
  expect(chip('Substations only').getAttribute('aria-pressed')).toBe('false');
  act(() => chip('Substations only').click());
  const hidden = change.mock.calls[0][0] as Visibility;
  expect(hidden).toMatchObject({ overhead: false, cable: false, junctions: false, transitions: false, lineNames: false, transformers: true, stationNames: true });
  show(hidden, change);
  expect(chip('Substations only').getAttribute('aria-pressed')).toBe('true');
  act(() => chip('Substations only').click());
  expect(change.mock.calls[1][0]).toEqual(EVERYTHING);
});

it('switches transformers and each voltage level off and on from the quick filters', () => {
  const change = show(EVERYTHING);
  act(() => chip('No transformers').click());
  expect(change.mock.calls[0][0].transformers).toBe(false);
  act(() => chip('No 380 kV').click());
  expect(change.mock.calls[1][0].levels).toEqual({ '380': false, '380/220': true, '220': true });
  const off = { ...EVERYTHING, levels: { ...EVERYTHING.levels, '220': false } };
  show(off, change);
  expect(chip('No 220 kV').getAttribute('aria-pressed')).toBe('true');
  act(() => chip('No 220 kV').click());
  expect(change.mock.calls[2][0].levels['220']).toBe(true);
});
