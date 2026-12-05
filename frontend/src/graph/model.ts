import type { GraphData, GraphEdge, GraphNode } from '../types';

export interface Vertex { key: string; node: GraphNode }
export interface Link { a: string; b: string; kind: GraphEdge['kind'] | 'leitung'; via: string | null; circuit: string | null; voltage: number | null }
export interface View { vertices: Vertex[]; links: Link[] }
export interface Point { x: number; y: number }

export const TYPES: Record<string, string> = { UA: 'Umspannanlage', SS: 'Sammelschiene', TR: 'Transformator', SK: 'Stromkreis',
  BEIN: 'Bein', SKZ: 'Abschnitt', VS: 'Virtuelle Station', KUE: 'Kabelübergang', END: 'Offenes Ende' };

export const kindOf = (node: GraphNode) => node.state === 'fehlt' ? 'Fehlt in der Karte' : node.type ? TYPES[node.type] ?? `Unbekannter Typ ${node.type}` : 'Ohne data-type';
export const nameOf = (node: GraphNode) => node.name || node.code || node.id || node.key;

export const byKey = (data: GraphData) => new Map(data.nodes.map((n) => [n.key, n]));

/** Stations and nodes of the net, joined by the sections of the circuits between them. */
export function networkView(data: GraphData): View {
  const nodes = byKey(data);
  const parent = new Map<string, string>(), circuit = new Map<string, string>();
  const ends = new Map<string, { von?: string; nach?: string }>();
  for (const edge of data.edges) {
    if (edge.kind === 'teil') parent.set(edge.source, edge.target);
    else if (edge.kind === 'stromkreis') circuit.set(edge.source, edge.target);
    else ends.set(edge.source, { ...ends.get(edge.source), [edge.kind]: edge.target });
  }
  /** What stands for an end of a section: a busbar is part of its station. */
  const place = (key: string) => {
    if (nodes.get(key)?.type !== 'SS') return key;
    const seen = new Set<string>();
    for (let current = parent.get(key); current && !seen.has(current); current = parent.get(current)) {
      if (nodes.get(current)?.type === 'UA') return current;
      seen.add(current);
    }
    return key;
  };
  const used = new Set<string>();
  for (const n of data.nodes) if (n.type === 'UA' || n.type === 'VS' || n.type === 'KUE' || n.type === 'END') used.add(n.key);
  const links: Link[] = [];
  for (const [section, { von, nach }] of ends) {
    if (!von || !nach) continue;
    const a = place(von), b = place(nach), of = circuit.get(section) ?? null;
    used.add(a); used.add(b);
    links.push({ a, b, kind: 'leitung', via: section, circuit: of, voltage: nodes.get(section)?.voltage ?? (of ? nodes.get(of)?.voltage ?? null : null) });
  }
  return { vertices: data.nodes.filter((n) => used.has(n.key)).map((n) => ({ key: n.key, node: n })), links };
}

/** Every group of the file and every reference between them. */
export function structureView(data: GraphData): View {
  const nodes = byKey(data);
  return {
    vertices: data.nodes.map((n) => ({ key: n.key, node: n })),
    links: data.edges.map((e) => ({ a: e.source, b: e.target, kind: e.kind, via: null, circuit: null, voltage: nodes.get(e.source)?.voltage ?? null })),
  };
}

export function adjacency(view: View): Map<string, string[]> {
  const found = new Map<string, string[]>(view.vertices.map((v) => [v.key, []]));
  for (const { a, b } of view.links) { found.get(a)?.push(b); found.get(b)?.push(a); }
  return found;
}

/** The vertex and what is at most `depth` links away from it. */
export function neighbourhood(view: View, key: string, depth: number): View {
  const next = adjacency(view);
  if (!next.has(key)) return { vertices: [], links: [] };
  const inside = new Set([key]);
  let ring = [key];
  for (let step = 0; step < depth && ring.length; step++) {
    const further: string[] = [];
    for (const from of ring) for (const to of next.get(from)!) if (!inside.has(to) && next.has(to)) { inside.add(to); further.push(to); }
    ring = further;
  }
  return { vertices: view.vertices.filter((v) => inside.has(v.key)), links: view.links.filter((l) => inside.has(l.a) && inside.has(l.b)) };
}

/** Places as in the map; what has none there goes between its neighbours, the rest below. */
export function arrange(view: View): Map<string, Point> {
  const places = new Map<string, Point>();
  for (const { key, node } of view.vertices) if (node.x !== null && node.y !== null) places.set(key, { x: node.x, y: node.y });
  const next = adjacency(view);
  let left = Infinity, right = -Infinity, top = Infinity, bottom = -Infinity;
  for (const p of places.values()) { left = Math.min(left, p.x); right = Math.max(right, p.x); top = Math.min(top, p.y); bottom = Math.max(bottom, p.y); }
  const beside = places.size > 1 ? Math.max(24, Math.max(right - left, bottom - top) * 0.06) : 24;
  const queue = view.vertices.map((v) => v.key).filter((k) => !places.has(k) && next.get(k)!.some((n) => places.has(n)));
  for (let at = 0; at < queue.length; at++) {
    const key = queue[at];
    if (places.has(key)) continue;
    let x = 0, y = 0, count = 0;
    for (const other of next.get(key)!) {
      const found = places.get(other);
      if (found) { x += found.x; y += found.y; count++; } else queue.push(other);
    }
    if (!count) continue;
    // with a single neighbour it would lie on it: spread them around
    const turn = at * 2.39996, away = count === 1 ? beside : 0;
    places.set(key, { x: x / count + Math.cos(turn) * away, y: y / count + Math.sin(turn) * away });
  }
  const rest = view.vertices.filter((v) => !places.has(v.key));
  if (rest.length) {
    const wide = Math.max(1, Math.ceil(Math.sqrt(rest.length)));
    const step = places.size ? Math.max(20, (right - left) / wide) : 40;
    rest.forEach((v, n) => places.set(v.key, {
      x: (places.size ? left : 0) + (n % wide) * step, y: (places.size ? bottom + 80 : 0) + Math.floor(n / wide) * step,
    }));
  }
  return places;
}
