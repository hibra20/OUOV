import { describe, it, expect } from 'vitest';
import type { Equipment } from '../types';
import { hoverInfo } from './hover';

const item = (id: string, type: string, name: string, more: Partial<Equipment> = {}): Equipment => ({
  id, type, code: id, name, voltage: 380, uuid: null, operator: null, conductor: null,
  parent: null, circuit: null, stations: [], drawn: true, ...more,
});
const elements = new Map([
  item('_uuid-line', 'SK', 'Nordhafen – Weidenfeld', { code: 'SK-380-001' }),
  item('part', 'SKZ', 'Abschnitt 1', { parent: '_uuid-line', circuit: '_uuid-line' }),
  item('leg', 'BEIN', 'Bein 2 → Weidenfeld', { parent: '_uuid-line' }),
  item('station', 'UA', 'Nordhafen'),
].map((e) => [e.id, e]));

describe('line names on hover', () => {
  it('shows the readable circuit name rather than a section id', () => {
    expect(hoverInfo(elements, 'part')).toEqual({ name: 'Nordhafen – Weidenfeld', detail: 'SK-380-001 · 380 kV · part' });
    expect(hoverInfo(elements, 'leg')!.name).toBe('Nordhafen – Weidenfeld');
    expect(hoverInfo(elements, '_uuid-line')!.name).toBe('Nordhafen – Weidenfeld');
  });
  it('keeps station names and ignores unknown equipment', () => {
    expect(hoverInfo(elements, 'station')!.name).toBe('Nordhafen');
    expect(hoverInfo(elements, 'missing')).toBeNull();
  });
});
