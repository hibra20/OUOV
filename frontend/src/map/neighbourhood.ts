import type { Equipment } from '../types';

/** Index once per network. A hop follows a drawn circuit between stations. */
export function networkIndex(elements: Map<string, Equipment>) {
  const at = new Map<string, Set<string>>(), children = new Map<string, string[]>();
  for (const e of elements.values()) {
    if (e.parent) { const list = children.get(e.parent) ?? []; list.push(e.id); children.set(e.parent, list); }
    if (e.type === 'SK') for (const station of e.stations) {
      const lines = at.get(station) ?? new Set<string>(); lines.add(e.id); at.set(station, lines);
    }
  }
  return (selected: string, depth: number): Set<string> => {
    const root = (id: string) => {
      const seen = new Set<string>();
      let e = elements.get(id);
      while (e?.parent && !seen.has(e.id) && e.type !== 'SK' && e.type !== 'UA') { seen.add(e.id); e = elements.get(e.parent); }
      return e;
    };
    const chosen = root(selected), inside = new Set<string>([selected]);
    if (!chosen) return inside;
    inside.add(chosen.id);
    let stations = chosen.type === 'UA' ? [chosen.id] : [...chosen.stations];
    for (const id of stations) inside.add(id);
    // A selected circuit already accounts for the first connection.
    for (let step = chosen.type === 'SK' ? 1 : 0; step < depth; step++) {
      const next = new Set<string>();
      for (const station of stations) for (const line of at.get(station) ?? []) {
        if (inside.has(line)) continue;
        inside.add(line);
        for (const end of elements.get(line)!.stations) if (!inside.has(end)) { inside.add(end); next.add(end); }
      }
      stations = [...next];
    }
    // Include equipment inside the selected network groups and their logical ancestors.
    const queue = [...inside];
    for (let i = 0; i < queue.length; i++) for (const child of children.get(queue[i]) ?? []) {
      if (!inside.has(child)) { inside.add(child); queue.push(child); }
    }
    for (const id of [...inside]) {
      const seen = new Set<string>();
      for (let e = elements.get(id); e?.parent && !seen.has(e.id); e = elements.get(e.parent)) { seen.add(e.id); inside.add(e.parent); }
    }
    return inside;
  };
}
