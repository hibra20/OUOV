import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ColumnFilter, type Option } from './ColumnFilter';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const option = (id: string, names: string): Option => ({ id, names, text: `${id}\n${names}`.toLowerCase() });
const options = [option('FS-1', 'Nordhafen'), option('FS-2', 'Erlenbach'), option('IBN-3', 'Nordhafen')];
const inWindow = new Set(['FS-1', 'FS-2']);

let host: HTMLDivElement;
let root: Root;
const applied = vi.fn();

beforeEach(() => {
  applied.mockReset();
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const show = (chosen: Set<string> | null = null) => act(() => root.render(<ColumnFilter options={options} listed={inWindow} chosen={chosen} onApply={applied} />));
const menu = () => document.querySelector<HTMLElement>('.column-menu');
const open = () => act(() => host.querySelector('button')!.click());
const button = (text: string) => Array.from(menu()!.querySelectorAll('button')).find((b) => b.textContent === text)!;
const boxes = () => Array.from(menu()!.querySelectorAll<HTMLInputElement>('li input'));
const all = () => menu()!.querySelector<HTMLInputElement>('.all input')!;
const listed = () => Array.from(menu()!.querySelectorAll('li code'), (e) => e.textContent);
const click = (element: HTMLElement) => act(() => element.click());
const search = (value: string) => act(() => {
  const input = menu()!.querySelector<HTMLInputElement>('input[type=search]')!;
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value);
  input.dispatchEvent(new Event('input', { bubbles: true }));
});

describe('filter of the name column', () => {
  it('lists every measure, ticked, and says nothing is filtered if it stays so', () => {
    show();
    expect(menu()).toBeNull();
    open();
    expect(listed()).toEqual(['FS-1', 'FS-2', 'IBN-3']);
    expect(boxes().every((b) => b.checked)).toBe(true);
    expect(Array.from(menu()!.querySelectorAll('li'), (li) => li.className)).toEqual(['', '', 'outside']);
    click(button('OK'));
    expect(applied).toHaveBeenCalledWith(null);
    expect(menu()).toBeNull();
  });

  it('shows the ticked ones', () => {
    show();
    open();
    click(boxes()[1]);
    expect(all().indeterminate).toBe(true);
    click(button('OK'));
    expect(applied).toHaveBeenCalledWith(new Set(['FS-1', 'IBN-3']));
  });

  it('picks several out of none', () => {
    show();
    open();
    click(all());
    expect(button('OK').disabled).toBe(true); // nothing ticked would show nothing
    click(boxes()[0]);
    click(boxes()[1]);
    click(button('OK'));
    expect(applied).toHaveBeenCalledWith(new Set(['FS-1', 'FS-2']));
  });

  it('takes what the search found, as Excel does', () => {
    show(new Set(['FS-2']));
    open();
    search('nordhafen');
    expect(listed()).toEqual(['FS-1', 'IBN-3']);
    expect(boxes().every((b) => b.checked)).toBe(true);
    click(boxes()[1]);
    click(button('OK'));
    expect(applied).toHaveBeenCalledWith(new Set(['FS-1']));
  });

  it('opens with the present choice and leaves it alone on cancel and Escape', () => {
    show(new Set(['FS-2']));
    open();
    expect(boxes().map((b) => b.checked)).toEqual([false, true, false]);
    click(boxes()[0]);
    click(button('Abbrechen'));
    expect(menu()).toBeNull();
    open();
    act(() => menu()!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })));
    expect(menu()).toBeNull();
    expect(applied).not.toHaveBeenCalled();
  });

  it('can be taken off again', () => {
    show(new Set(['FS-2']));
    open();
    click(button('Filter löschen'));
    expect(applied).toHaveBeenCalledWith(null);
  });
});
