import type { Equipment, Scene } from '../types';

export interface Seen {
  elements: Map<string, Equipment>;
  filtered: Set<string>; // switched off in the visibility settings
  manual: Set<string>; // hidden one by one
  removed: Map<string, Scene['hidden'][number]>; // taken out by the network state
  ghost: boolean; // removed and manually hidden equipment is still shown faded
}

/** Why a highlight on this equipment cannot be seen, or null if it can. */
export function whyNotShown(id: string, seen: Seen): string | null {
  const element = seen.elements.get(id);
  if (!element) return `${id} ist in der Karte nicht vorhanden`;
  if (element.drawn === false) return `${element.name} hat in der Karte kein Symbol`;
  const chain: string[] = [];
  for (let e: Equipment | undefined = element; e; e = e.parent ? seen.elements.get(e.parent) : undefined) chain.push(e.id);
  const sections = [...seen.elements.values()].filter((e) => {
    for (let p: Equipment | undefined = e; p; p = p.parent ? seen.elements.get(p.parent) : undefined) if (p.id === id) return e.type === 'SKZ';
    return false;
  });
  if (chain.some((c) => seen.filtered.has(c)) || (sections.length > 0 && sections.every((s) => seen.filtered.has(s.id)))) {
    return `${element.name} ist unter „Auf der Karte zeigen“ ausgeblendet`;
  }
  if (seen.ghost) return null;
  if (chain.some((c) => seen.manual.has(c))) return `${element.name} ist von Hand ausgeblendet`;
  const gone = chain.map((c) => seen.removed.get(c)).find(Boolean);
  if (gone) {
    return `${element.name} ist zum Stichtag ${gone.reason === 'decommissioned' ? 'außer Betrieb genommen' : 'noch nicht in Betrieb'} (${gone.measure_id})`;
  }
  return null;
}
