import type { Equipment } from '../types';
import { equipmentAt } from './mapScene';

const OFFSETS: [number, number][] = [[0, 0], ...[4, 9].flatMap((r) =>
  Array.from({ length: 8 }, (_, i): [number, number] => [r * Math.cos(i * Math.PI / 4), r * Math.sin(i * Math.PI / 4)]))];

/** A section belongs to its leg or circuit; retain independently planned legs. */
export function selectable(elements: Map<string, Equipment>, id: string): string | null {
  const element = elements.get(id);
  if (!element) return null;
  return element.type === 'SKZ' && element.parent && elements.has(element.parent) ? element.parent : id;
}

export function directTarget(svg: SVGSVGElement, elements: Map<string, Equipment>, node: Element | null): string | null {
  const id = equipmentAt(svg, node);
  return id ? selectable(elements, id) : null;
}

/** Native hit testing uses the browser's painted geometry, including SVG transforms.
 * No walk of the network, bounding-box index, or path sampling on pointer movement. */
export function hoverTarget(svg: SVGSVGElement, elements: Map<string, Equipment>, target: Element | null, x: number, y: number): string | null {
  const direct = directTarget(svg, elements, target);
  if (direct) return direct;
  for (const [dx, dy] of OFFSETS) {
    const id = directTarget(svg, elements, document.elementFromPoint(x + dx, y + dy));
    if (id) return id;
  }
  return null;
}

/** Enumerate covered shapes only on click. Deduplicate sections of the same equipment.
 * The centre and then the inner ring come first, preserving the closest painted hits. */
export function clickTargets(svg: SVGSVGElement, elements: Map<string, Equipment>, x: number, y: number): string[] {
  const found = new Set<string>();
  for (const [dx, dy] of OFFSETS) {
    const nodes = document.elementsFromPoint(x + dx, y + dy);
    for (const node of nodes) {
      // Ancestor groups in the hit stack are containers, not additional painted targets.
      if (node.localName === 'g' || node.localName === 'svg') continue;
      const id = equipmentAt(svg, node);
      const selected = id ? selectable(elements, id) : null;
      if (selected) found.add(selected);
    }
  }
  return [...found];
}
