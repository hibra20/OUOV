import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import type { Equipment, Meta } from '../types';
import { FilterRail } from './FilterRail';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const ID = '_550e8400-e29b-41d4-a716-446655440380';
const line = { id: ID, type: 'SK', code: 'SK-380-AB', name: 'Station A – Station B' } as unknown as Equipment;
const meta = { statuses: [], colours: {} } as unknown as Meta;

let host: HTMLDivElement;
let root: Root;
beforeEach(() => {
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
  act(() => root.render(<FilterRail meta={meta} plan={null} elements={new Map([[ID, line]])}
    filter={{ kinds: [], statuses: [], projects: null, operators: null, mode: 'massnahmen' } as never} planStart={null} ghost={false}
    onChange={() => {}} onGhost={() => {}} onPick={() => {}} />));
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const search = (value: string) => act(() => {
  const input = host.querySelector<HTMLInputElement>('input[type=search]')!;
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, value);
  input.dispatchEvent(new Event('input', { bubbles: true }));
});

describe('equipment search', () => {
  it('finds and shows equipment with a UUID id by its readable code', () => {
    search('sk-380-ab');
    expect(Array.from(host.querySelectorAll('.results code'), (c) => c.textContent)).toEqual(['SK-380-AB']);
  });

  it('still finds it by its id', () => {
    search('550e8400');
    expect(host.querySelectorAll('.results li')).toHaveLength(1);
  });
});
