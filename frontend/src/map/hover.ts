import type { Equipment } from '../types';

/** A section or leg always identifies its circuit by the human-readable line name. */
export function hoverInfo(elements: Map<string, Equipment>, id: string): { name: string; detail: string } | null {
  const element = elements.get(id);
  if (!element) return null;
  let circuit = element.circuit ? elements.get(element.circuit) : undefined;
  if (!circuit) {
    const seen = new Set<string>();
    for (let e: Equipment | undefined = element; e && !seen.has(e.id); e = e.parent ? elements.get(e.parent) : undefined) {
      seen.add(e.id);
      if (e.type === 'SK') { circuit = e; break; }
    }
  }
  const named = circuit?.type === 'SK' ? circuit : element;
  const detail = [named.code, named.voltage ? `${named.voltage} kV` : '',
    element.type === 'BEIN' ? element.name : element.type === 'SKZ' ? element.code : ''].filter(Boolean).join(' · ');
  return { name: named.name || named.code, detail };
}
