import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { HeaderMenu } from './HeaderMenu';

let host: HTMLDivElement, root: Root;
beforeEach(() => {
  (globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;
  host = document.createElement('div'); document.body.append(host); root = createRoot(host);
});
afterEach(() => { act(() => root.unmount()); host.remove(); });

const opener = () => host.querySelector<HTMLButtonElement>('[aria-haspopup]')!;
const items = () => [...host.querySelectorAll<HTMLButtonElement>('[role^="menuitem"]')];
const key = (name: string) => act(() => { document.activeElement!.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true, cancelable: true })); });

it('opens, moves with the arrow keys and gives the focus back on Escape', () => {
  act(() => root.render(<HeaderMenu label="File" items={[{ label: 'One', run: vi.fn() }, false, { label: 'Two', run: vi.fn() }]} />));
  expect(items()).toHaveLength(0);
  act(() => opener().click());
  expect(opener().getAttribute('aria-expanded')).toBe('true');
  expect(document.activeElement).toBe(items()[0]);
  key('ArrowUp'); expect(document.activeElement).toBe(items()[1]);
  key('ArrowDown'); expect(document.activeElement).toBe(items()[0]);
  key('Escape');
  expect(items()).toHaveLength(0);
  expect(document.activeElement).toBe(opener());
});

it('runs an action once and closes, and closes on a press outside', () => {
  const run = vi.fn();
  act(() => root.render(<HeaderMenu label="Windows" items={[{ label: 'Plan table', on: true, run }]} />));
  expect(opener().className).toBe('active');
  act(() => opener().click());
  expect(items()[0].getAttribute('aria-checked')).toBe('true');
  act(() => items()[0].click());
  expect(run).toHaveBeenCalledTimes(1);
  expect(items()).toHaveLength(0);
  act(() => opener().click());
  act(() => { document.body.dispatchEvent(new Event('pointerdown', { bubbles: true })); });
  expect(items()).toHaveLength(0);
});

it('leaves out a category without actions', () => {
  act(() => root.render(<HeaderMenu label="Review" items={[false, null]} />));
  expect(host.childElementCount).toBe(0);
});
