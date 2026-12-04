import { describe, expect, it } from 'vitest';
import type { Equipment } from '../types';
import { EVERYTHING, hiddenIds, type Visibility } from './visibility';

const item = (id: string, type: string, more: Partial<Equipment> = {}): Equipment => ({
  id, type, code: id, name: id, uuid: null, voltage: null, operator: 'A', parent: null, circuit: null,
  stations: [], conductor: null, drawn: true, ...more,
});
// a 380 kV station, a 380/220 coupling station, a 220 kV station and a line of each level
const elements = new Map(
  [
    item('only380', 'UA', { voltage: 380 }),
    item('only380-ss', 'SS', { voltage: 380, parent: 'only380' }),
    item('both', 'UA', { voltage: 380 }),
    item('both-380', 'SS', { voltage: 380, parent: 'both' }),
    item('both-220', 'SS', { voltage: 220, parent: 'both' }),
    item('trafo', 'TR', { voltage: 380, parent: 'both' }),
    item('only220', 'UA', { voltage: 220, operator: 'B' }),
    item('only220-ss', 'SS', { voltage: 220, parent: 'only220', operator: 'B' }),
    item('line380', 'SK', { voltage: 380, stations: ['only380', 'both'] }),
    item('line220', 'SK', { voltage: 220, stations: ['both', 'only220'] }),
    item('cable', 'SKZ', { voltage: 220, parent: 'line220', conductor: 'cable' }),
    item('vs', 'VS', { voltage: 380, parent: 'line380' }),
  ].map((e) => [e.id, e]),
);
const without = (change: Partial<Visibility>, levels: Partial<Visibility['levels']> = {}) =>
  hiddenIds(elements, { ...EVERYTHING, ...change, levels: { ...EVERYTHING.levels, ...levels } }).sort();

describe('visibility', () => {
  it('shows everything by default', () => {
    expect(without({})).toEqual([]);
  });
  it('without 380 kV keeps the 380/220 stations complete and all of 220 kV', () => {
    expect(without({}, { '380': false })).toEqual(['line380', 'only380']);
  });
  it('without 380/220 keeps the busbars that shown lines end on, but no transformers', () => {
    expect(without({}, { '380/220': false })).toEqual(['trafo']);
    expect(without({}, { '380/220': false, '380': false })).toEqual(['both-380', 'line380', 'only380', 'trafo']);
  });
  it('can show the coupling stations alone', () => {
    expect(without({}, { '380': false, '220': false })).toEqual(['line220', 'line380', 'only220', 'only380']);
  });
  it('switches kinds of equipment', () => {
    expect(without({ cable: false, transformers: false, junctions: false })).toEqual(['cable', 'trafo', 'vs']);
  });
  it('hides an operator but keeps a station where a shown line ends', () => {
    expect(without({ hiddenOperators: ['B'] })).toEqual([]);
    expect(without({ hiddenOperators: ['A'] })).toEqual(['both', 'line220', 'line380', 'only380']);
  });
});
