import { describe, expect, it } from 'vitest';
import { arrange, neighbourhood, networkView, structureView } from './model';
import type { GraphData, GraphNode } from '../types';

const node = (key: string, type: string | null, over: Partial<GraphNode> = {}): GraphNode => ({ key, id: key, type, code: key, name: '',
  voltage: null, line: 1, x: null, y: null, state: 'ok', attributes: {}, problems: [], ...over });
const data: GraphData = {
  title: '', problems: [],
  nodes: [node('A', 'UA', { x: 0, y: 0 }), node('SSA', 'SS'), node('B', 'UA', { x: 100, y: 0 }), node('SSB', 'SS'), node('C', 'UA'),
    node('SK', 'SK', { voltage: 380 }), node('LEG', 'BEIN'), node('Z1', 'SKZ'), node('Z2', 'SKZ'), node('V', 'VS')],
  edges: [{ source: 'SSA', target: 'A', kind: 'teil' }, { source: 'SSB', target: 'B', kind: 'teil' },
    { source: 'Z1', target: 'SK', kind: 'stromkreis' }, { source: 'Z1', target: 'SSA', kind: 'von' }, { source: 'Z1', target: 'V', kind: 'nach' },
    { source: 'Z2', target: 'SK', kind: 'stromkreis' }, { source: 'Z2', target: 'V', kind: 'von' }, { source: 'Z2', target: 'SSB', kind: 'nach' }],
};

describe('views of a map graph', () => {
  it('joins three independent legs to a shared schematic junction without a parent circuit', () => {
    const graph: GraphData = { title: '', problems: [],
      nodes: [node('V', 'VS', { id: null }), ...[1, 2, 3].flatMap((n) => [
        node(`S${n}`, 'UA'), node(`B${n}`, 'SK', { voltage: 380 }),
      ])],
      edges: [1, 2, 3].flatMap((n) => [
        { source: `B${n}`, target: `S${n}`, kind: 'von' },
        { source: `B${n}`, target: 'V', kind: 'nach' },
      ]),
    };
    const view = networkView(graph);
    expect(view.links.map((l) => [l.a, l.b, l.via, l.circuit, l.voltage])).toEqual(
      [1, 2, 3].map((n) => [`S${n}`, 'V', `B${n}`, `B${n}`, 380]));
    expect(view.vertices.map((v) => v.key).sort()).toEqual(['S1', 'S2', 'S3', 'V']);
  });

  it('joins stations and nodes by the sections between them', () => {
    const view = networkView(data);
    expect(view.vertices.map((v) => v.key).sort()).toEqual(['A', 'B', 'C', 'V']);
    expect(view.links.map((l) => [l.a, l.b, l.via, l.voltage])).toEqual([['A', 'V', 'Z1', 380], ['V', 'B', 'Z2', 380]]);
  });

  it('keeps every group and reference in the structure view', () => {
    const view = structureView(data);
    expect(view.vertices).toHaveLength(data.nodes.length);
    expect(view.links).toHaveLength(data.edges.length);
  });

  it('cuts out the surroundings of one vertex', () => {
    const view = networkView(data);
    expect(neighbourhood(view, 'A', 1).vertices.map((v) => v.key).sort()).toEqual(['A', 'V']);
    expect(neighbourhood(view, 'A', 2).vertices.map((v) => v.key).sort()).toEqual(['A', 'B', 'V']);
  });

  it('places vertices as in the map, and those without a place between their neighbours', () => {
    const view = networkView(data);
    const places = arrange(view);
    expect(places.get('A')).toEqual({ x: 0, y: 0 });
    expect(places.get('V')!.x).toBeCloseTo(50, 0);
    for (const vertex of view.vertices) expect(Number.isFinite(places.get(vertex.key)!.x + places.get(vertex.key)!.y)).toBe(true);
  });

  it('handles very large nets without recursion limits', () => {
    const nodes = Array.from({ length: 60_000 }, (_, n) => node(`n${n}`, 'VS'));
    const edges = nodes.slice(1).flatMap((_, n) => [
      { source: `z${n}`, target: `n${n}`, kind: 'von' as const }, { source: `z${n}`, target: `n${n + 1}`, kind: 'nach' as const }]);
    const sections = nodes.slice(1).map((_, n) => node(`z${n}`, 'SKZ'));
    const view = networkView({ title: '', problems: [], nodes: [...nodes, ...sections], edges });
    expect(view.links).toHaveLength(59_999);
    expect(neighbourhood(view, 'n0', 100_000).vertices).toHaveLength(60_000);
    expect(arrange(view).size).toBe(60_000);
  });
});
