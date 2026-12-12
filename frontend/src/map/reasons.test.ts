import { describe, expect, it } from 'vitest';
import type { Equipment } from '../types';
import { whyNotShown, type Seen } from './reasons';

const item = (id: string, type: string, parent: string | null = null): Equipment => ({
  id, type, code: id, name: id, uuid: null, voltage: 380, operator: null, parent, circuit: null, stations: [],
  conductor: null, drawn: true,
});
const elements = new Map([item('line', 'SK'), item('leg', 'BEIN', 'line'), item('section', 'SKZ', 'leg')].map((e) => [e.id, e]));
const seen = (more: Partial<Seen> = {}): Seen =>
  ({ elements, filtered: new Set(), manual: new Set(), removed: new Map(), ghost: false, ...more });

describe('reasons a highlight cannot be seen', () => {
  it('has none for visible equipment', () => {
    expect(whyNotShown('leg', seen())).toBeNull();
  });
  it('names equipment that is not in the map', () => {
    expect(whyNotShown('SK-NIX', seen())).toBe("SK-NIX is not present in the map");
  });
  it('notices that a containing group or all sections are switched off', () => {
    expect(whyNotShown('leg', seen({ filtered: new Set(['line']) }))).toContain('is hidden under');
    expect(whyNotShown('line', seen({ filtered: new Set(['section']) }))).toContain('is hidden under');
  });
  it('names the network state and manual hiding, unless shown faded', () => {
    const removed = new Map([['line', { element_id: 'line', reason: 'decommissioned' as const, measure_id: 'ABN-1', since: '' }]]);
    expect(whyNotShown('leg', seen({ removed }))).toBe("leg is, on the selected date, decommissioned (ABN-1)");
    expect(whyNotShown('leg', seen({ manual: new Set(['leg']) }))).toBe("leg is manually hidden");
    expect(whyNotShown('leg', seen({ removed, ghost: true }))).toBeNull();
  });
});
