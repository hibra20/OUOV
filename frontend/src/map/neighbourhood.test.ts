import { expect, it } from 'vitest';
import type { Equipment } from '../types';
import { networkIndex } from './neighbourhood';
it('follows station connections, includes component equipment and preserves the boundary', () => {
  const e = (id: string, type: string, stations: string[] = [], parent: string | null = null) => ({ id, type, stations, parent } as Equipment);
  const elements = new Map([e('A', 'UA'), e('B', 'UA'), e('C', 'UA'), e('D', 'UA'), e('bus', 'SS', [], 'A'),
    e('AB', 'SK', ['A', 'B']), e('BC', 'SK', ['B', 'C']), e('CD', 'SK', ['C', 'D']), e('section', 'SKZ', [], 'AB')].map((e) => [e.id, e]));
  const around = networkIndex(elements);
  expect([...around('bus', 1)].sort()).toEqual(['A', 'AB', 'B', 'bus', 'section']);
  expect(around('A', 2).has('BC')).toBe(true);
  expect(around('A', 2).has('CD')).toBe(false);
  expect([...around('section', 1)].sort()).toEqual(['A', 'AB', 'B', 'bus', 'section']);
});
