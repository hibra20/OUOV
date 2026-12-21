import { beforeEach, describe, expect, it } from 'vitest';
import type { Kind, Scene } from '../types';
import { applyScene, setMapNames, blend, boundsOf, byId, createMap, drawComparison, drawContext, drawHover, drawSelection, equipmentAt, exportSvg } from './mapScene';
import { around, toMap, zoomAt } from './viewbox';

const MAP = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" width="400" height="200" data-line-width="3">
<rect id="background" width="400" height="200" fill="#FFFFFF"/><g id="highlights"></g>
<g id="circuits" fill="none">
 <g id="SK-1" data-code="SK-1" data-type="SK">
  <g id="SK-1_B1" data-code="SK-1_B1" data-type="BEIN"><g id="SK-1_1" data-code="SK-1/1" data-type="SKZ"><path d="M10 10 L50 50" stroke="#D62027" stroke-width="3" stroke-dasharray="8 5"/></g></g>
  <g id="SK-1_B2" data-code="SK-1_B2" data-type="BEIN"><g id="SK-1_2" data-code="SK-1/2" data-type="SKZ"><path d="M50 50 L90 10" stroke="#D62027" stroke-width="3"/></g></g>
  <g id="VS-1" data-code="VS-1" data-type="VS"><circle cx="50" cy="50" r="8" fill="#D62027"/></g>
 </g>
</g>
<g id="labels"><text data-for="VS-1">VS</text><text data-for="SK-1/2">Name</text></g>
</svg>`;

const scene = (over: Partial<Scene>): Scene =>
  ({ highlights: [], hidden: [], absent: [], active: [], active_projects: [], hints: [], ...over });
const ring = (kind: Kind, color: string) => ({ kind, color, sources: ['x'] });
const options = { ghost: false, manuallyHidden: [], filtered: [] };

describe('map drawing', () => {
  let svg: SVGSVGElement;
  const layer = () => byId(svg, 'highlights')!;
  beforeEach(() => {
    svg = createMap(MAP);
  });

  it('shades only the leg that is meant, without its dashes, behind the equipment', () => {
    applyScene(svg, scene({ highlights: [{ element_id: 'SK-1_B1', rings: [ring('FS', '#F59E0B')] }] }), options);
    const paths = layer().querySelectorAll('path');
    expect(paths).toHaveLength(1);
    expect(paths[0].getAttribute('d')).toBe('M10 10 L50 50');
    expect(paths[0].getAttribute('stroke')).toBe(blend('#F59E0B'));
    expect(paths[0].getAttribute('stroke-width')).toBe('13');
    expect(paths[0].hasAttribute('stroke-dasharray')).toBe(false);
    expect(layer().compareDocumentPosition(byId(svg, 'circuits')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(byId(svg, 'SK-1_1')!.querySelector('path')!.getAttribute('stroke')).toBe('#D62027');
  });

  it('draws further shadows as wider rings underneath', () => {
    applyScene(svg, scene({ highlights: [{ element_id: 'SK-1', rings: [ring('FS', '#F59E0B'), ring('PROJECT', '#7C3AED')] }] }), options);
    expect(Array.from(layer().children, (g) => g.getAttribute('data-kind'))).toEqual(['PROJECT', 'FS']);
    expect(layer().querySelector('circle')!.getAttribute('stroke-width')).toBe('16');
  });

  it('removes equipment with its names, and brings everything back', () => {
    const hidden = [{ element_id: 'SK-1_B2', reason: 'decommissioned' as const, measure_id: 'm', since: '' }];
    applyScene(svg, scene({ hidden, highlights: [{ element_id: 'SK-1_2', rings: [ring('FS', '#F59E0B')] }] }), options);
    expect(byId(svg, 'SK-1_B2')!.getAttribute('display')).toBe('none');
    expect(byId(svg, 'SK-1_B1')!.hasAttribute('display')).toBe(false);
    expect(Array.from(svg.querySelectorAll('text[display="none"]'), (t) => t.textContent)).toEqual(['Name']);
    expect(layer().children).toHaveLength(0);
    applyScene(svg, scene({}), options);
    expect(svg.querySelectorAll('[display]')).toHaveLength(0);
  });

  it('can fade removed equipment instead', () => {
    applyScene(svg, null, { ...options, ghost: true, manuallyHidden: ['VS-1'] });
    expect(byId(svg, 'VS-1')!.getAttribute('opacity')).toBe('0.15');
    applyScene(svg, null, options);
    expect(byId(svg, 'VS-1')!.hasAttribute('opacity')).toBe(false);
  });

  it('draws no shadow for parts that are switched off, and can switch off names', () => {
    applyScene(svg, scene({ highlights: [{ element_id: 'SK-1', rings: [ring('FS', '#F59E0B')] }] }),
      { ...options, ghost: true, filtered: ['SK-1_B2'] });
    setMapNames(svg, true, false);
    expect(layer().querySelectorAll('path')).toHaveLength(1);
    expect(byId(svg, 'SK-1_B2')!.getAttribute('display')).toBe('none'); // switched off is never just faded
    expect(exportSvg(svg).text).not.toContain('<text');
  });

  it('finds equipment from a clicked shape or name and measures it', () => {
    expect(equipmentAt(svg, byId(svg, 'SK-1_1')!.querySelector('path'))).toBe('SK-1_1');
    expect(equipmentAt(svg, svg.querySelector('text[data-for="SK-1/2"]'))).toBe('SK-1_2');
    expect(equipmentAt(svg, byId(svg, 'background'))).toBeNull();
    expect(boundsOf(svg, ['SK-1_B1'])).toEqual({ x: 10, y: 10, w: 40, h: 40 });
  });

  it('exports the whole map with highlights and without the selection', () => {
    applyScene(svg, scene({ highlights: [{ element_id: 'SK-1', rings: [ring('FS', '#F59E0B')] }] }), options);
    drawSelection(svg, 'SK-1');
    drawHover(svg, 'SK-1_B1');
    svg.setAttribute('viewBox', '0 0 10 10');
    const { text, width, height } = exportSvg(svg);
    expect([width, height]).toEqual([400, 200]);
    expect(text).toContain('viewBox="0 0 400 200"');
    expect(text).toContain('data-kind="FS"');
    expect(text).not.toContain('outage-visualisation-selection');
    expect(text).not.toContain('outage-visualisation-hover');
  });
  it('draws a screen-width hover outline only for visible geometry and preserves the map paints', () => {
    applyScene(svg, null, { ...options, filtered: ['SK-1_B2'] });
    drawHover(svg, 'SK-1');
    const hover = byId(svg, 'outage-visualisation-hover')!;
    expect(hover.getAttribute('pointer-events')).toBe('none');
    expect(hover.querySelectorAll('path')).toHaveLength(1);
    expect(hover.querySelector('path')!.getAttribute('vector-effect')).toBe('non-scaling-stroke');
    expect(hover.querySelector('path')!.getAttribute('stroke-width')).toBe('5');
    expect(hover.querySelector('[filter]')).toBeNull();
    expect(byId(svg, 'SK-1_1')!.querySelector('path')!.getAttribute('stroke')).toBe('#D62027');
    drawHover(svg, null);
    expect(hover.children).toHaveLength(0);
  });
  it('restores context fading without losing the underlying scene opacity and exports comparison outlines', () => {
    applyScene(svg, null, { ...options, ghost: true, manuallyHidden: ['VS-1'] });
    const target = byId(svg, 'VS-1')!;
    expect(target.getAttribute('opacity')).toBe('0.15');
    drawComparison(svg, [{ id: 'SK-1_B1', color: '#DC2626', change: 'removed' }]);
    drawContext(svg, new Set(['SK-1', 'SK-1_B1', 'SK-1_1']));
    expect(target.getAttribute('opacity')).toBe('0.12');
    expect(svg.querySelector('text[data-for="SK-1/2"]')!.getAttribute('opacity')).toBe('0.12');
    drawContext(svg, null);
    expect(target.getAttribute('opacity')).toBe('0.15');
    expect(exportSvg(svg).text).toContain('data-change="removed"');
    expect(exportSvg(svg).text).toContain('stroke-dasharray="7 4"');
    applyScene(svg, null, options);
    expect(target.hasAttribute('opacity')).toBe(false);
  });
  it('can repeatedly reopen an exported SVG without duplicating renderer ids', () => {
    let map = svg;
    for (let i = 0; i < 3; i++) {
      map = createMap(exportSvg(map).text);
      const ids = [...map.querySelectorAll('[id]')].map((node) => node.id);
      expect(new Set(ids).size).toBe(ids.length);
      expect(map.querySelectorAll('#outage-visualisation-defs')).toHaveLength(1);
      expect(map.querySelectorAll('#outage-visualisation-selection')).toHaveLength(1);
      expect(map.querySelectorAll('#outage-visualisation-abn')).toHaveLength(1);
      expect(map.querySelectorAll('#outage-visualisation-abn-markers')).toHaveLength(1);
    }
  });
});

describe('voltage vectors', () => {
  it.each(['direct', 'grouped'])('highlights, selects and exports %s vectors', (structure) => {
    const vector = '<path id="vector" data-name=".380kV" d="M10 10 L90 10" stroke="#D62027" stroke-width="3"/>';
    const content = structure === 'direct' ? vector : `<g data-name="380kV" data-part="voltage">${vector}</g>`;
    const svg = createMap(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><g id="line" data-type="SK" data-code="L">${content}</g></svg>`);
    for (const kind of ['FS', 'ABN', 'IBN', 'PROJECT'] as const) {
      applyScene(svg, scene({ highlights: [{ element_id: 'line', rings: [ring(kind, '#F59E0B')] }] }), options);
      const layer = byId(svg, kind === 'ABN' ? 'outage-visualisation-abn' : 'highlights')!;
      expect(layer.querySelector('path')!.getAttribute('d')).toBe('M10 10 L90 10');
      expect(equipmentAt(svg, byId(svg, 'vector'))).toBe('line');
      drawSelection(svg, 'line');
      expect(byId(svg, 'outage-visualisation-selection')!.querySelector('path')).not.toBeNull();
      const text = exportSvg(svg).text;
      expect(text).toContain(`data-kind="${kind}"`);
      expect(text).not.toContain('id="outage-visualisation-selection"');
      expect(byId(svg, 'vector')!.getAttribute('stroke')).toBe('#D62027');
      expect(byId(svg, 'vector')!.getAttribute('stroke-width')).toBe('3');
    }
  });
});

describe('independent legs in one LK', () => {
  const drawing = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><g id="LK1">
    ${[1, 2, 3].map((n) => `<g id="leg${n}" data-type="SK" data-code="B${n}">
      <circle data-name=".380kV" data-symbol="junction" cx="100" cy="50" r="8" fill="#D62027"/>
      <path data-name=".380kV" data-conductor="overhead" d="M${n * 20} 10 L100 50" stroke="#D62027" stroke-width="3"/>
      ${n === 3 ? '<path data-name=".380kV" data-conductor="cable" d="M100 50 L160 90" stroke="#D62027" stroke-width="3" stroke-dasharray="8 5"/>' : ''}
    </g>`).join('')}</g></svg>`;

  it.each(['FS', 'ABN', 'IBN', 'PROJECT'] as const)('handles %s for one leg independently', (kind) => {
    const svg = createMap(drawing);
    applyScene(svg, scene({ highlights: [{ element_id: 'leg2', rings: [ring(kind, '#F59E0B')] }] }), options);
    const layer = byId(svg, kind === 'ABN' ? 'outage-visualisation-abn' : 'highlights')!;
    expect(layer.querySelectorAll('circle')).toHaveLength(1);
    expect(layer.querySelectorAll('path')).toHaveLength(1);
    expect(layer.querySelector('path')!.getAttribute('d')).toBe('M40 10 L100 50');
    expect(equipmentAt(svg, byId(svg, 'leg2')!.querySelector('circle'))).toBe('leg2');
    drawSelection(svg, 'leg2');
    expect(byId(svg, 'outage-visualisation-selection')!.querySelectorAll('circle,path')).toHaveLength(2);
    expect(exportSvg(svg).text).toContain(`data-kind="${kind}"`);
    applyScene(svg, scene({ hidden: [{ element_id: 'leg2', reason: 'decommissioned', measure_id: 'm', since: '' }] }), options);
    expect(byId(svg, 'leg2')!.getAttribute('display')).toBe('none');
    expect(byId(svg, 'leg1')!.hasAttribute('display')).toBe(false);
    expect(byId(svg, 'leg3')!.hasAttribute('display')).toBe(false);
  });

  it('filters individual cable, overhead and circle vectors and restores them', () => {
    const svg = createMap(drawing);
    const view = scene({ highlights: [{ element_id: 'leg3', rings: [ring('FS', '#F59E0B')] }] });
    applyScene(svg, view, { ...options, cable: false, junctions: false });
    expect(byId(svg, 'leg3')!.querySelector('[data-conductor="cable"]')!.getAttribute('display')).toBe('none');
    expect(byId(svg, 'leg3')!.querySelector('circle')!.getAttribute('display')).toBe('none');
    expect(byId(svg, 'highlights')!.querySelectorAll('path')).toHaveLength(1);
    expect(byId(svg, 'highlights')!.querySelector('circle')).toBeNull();
    applyScene(svg, view, { ...options, overhead: false });
    expect(byId(svg, 'highlights')!.querySelector('path')!.getAttribute('d')).toBe('M100 50 L160 90');
    applyScene(svg, view, options);
    expect(svg.querySelectorAll('#LK1 [display="none"]')).toHaveLength(0);
    expect(byId(svg, 'highlights')!.querySelectorAll('path')).toHaveLength(2);
  });
});

describe('ABN emphasis', () => {
  const abn = scene({ highlights: [{ element_id: 'line', rings: [ring('ABN', '#D6249F'), ring('PROJECT', '#7C3AED')] }] });
  const drawing = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" data-line-width="3">
    <g transform="translate(10 20)"><g id="line" data-code="SK-1" data-type="SK"><line x1="20" y1="30" x2="180" y2="30" stroke="#008A45" stroke-width="3"/></g></g>
  </svg>`;

  it('draws crisp dots below equipment and a selectable red X above it, without changing its voltage colour', () => {
    const svg = createMap(drawing);
    applyScene(svg, abn, options);
    const dots = byId(svg, 'outage-visualisation-abn')!;
    const outline = dots.querySelector('line')!;
    expect(dots.hasAttribute('filter')).toBe(false);
    expect(outline.getAttribute('stroke-dasharray')).toBe('0 14');
    expect(outline.getAttribute('stroke-width')).toBe('9');
    expect(outline.getAttribute('stroke')).toBe('#D6249F');
    expect(dots.compareDocumentPosition(byId(svg, 'line')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const marker = svg.querySelector('[data-outage-visualisation-abn-marker]')!;
    expect(marker.getAttribute('transform')).toBe('translate(10 20) translate(100 30) scale(1)');
    expect(marker.querySelector('path')!.getAttribute('stroke')).toBe('#D62027');
    expect(marker.querySelector('circle')!.getAttribute('fill')).toBe('#FFFFFF');
    expect(equipmentAt(svg, marker.querySelector('path'))).toBe('line');
    expect(svg.lastElementChild!.id).toBe('outage-visualisation-abn-markers');
    expect(byId(svg, 'line')!.querySelector('line')!.getAttribute('stroke')).toBe('#008A45');
  });

  it('anchors an X on the actual curved path and preserves its transforms', () => {
    const svg = createMap(drawing.replace('<line x1="20" y1="30" x2="180" y2="30"', '<path d="M20 30 C40 90 120 90 180 30"'));
    const path = byId(svg, 'line')!.querySelector('path')! as SVGGeometryElement;
    path.getTotalLength = () => 240;
    path.getPointAtLength = (length) => ({ x: length - 20, y: 75 }) as DOMPoint;
    applyScene(svg, abn, options);
    expect(svg.querySelector('[data-outage-visualisation-abn-marker]')!.getAttribute('transform'))
      .toBe('translate(10 20) translate(100 75) scale(1)');
  });

  it('removes all ABN annotations on a new scene or when the equipment is hidden, including ghost mode', () => {
    const svg = createMap(drawing);
    applyScene(svg, abn, options);
    expect(svg.querySelector('[data-outage-visualisation-abn-marker]')).not.toBeNull();
    for (const hidden of [{ filtered: ['line'] }, { manuallyHidden: ['line'], ghost: true }]) {
      applyScene(svg, abn, { ...options, ...hidden });
      expect(byId(svg, 'outage-visualisation-abn')!.children).toHaveLength(0);
      expect(svg.querySelector('[data-outage-visualisation-abn-marker]')).toBeNull();
    }
    applyScene(svg, abn, options);
    expect(svg.querySelectorAll('[data-outage-visualisation-abn-marker]')).toHaveLength(1);
    applyScene(svg, null, options);
    expect(byId(svg, 'outage-visualisation-abn')!.children).toHaveLength(0);
    expect(svg.querySelector('[data-outage-visualisation-abn-marker]')).toBeNull();
  });

  it('exports dots and the red X and clears them when the exported map is opened with another scene', () => {
    const svg = createMap(drawing);
    applyScene(svg, abn, options);
    const exported = exportSvg(svg).text;
    expect(exported).toContain('stroke-dasharray="0 14"');
    expect(exported).toContain("ABN · Decommissioning · x");
    const reopened = createMap(exported);
    applyScene(reopened, null, options);
    expect(reopened.querySelector('[data-outage-visualisation-abn-marker]')).toBeNull();
    expect(byId(reopened, 'outage-visualisation-abn')!.children).toHaveLength(0);
  });
});

describe('equipment that does not exist yet or any more', () => {
  const drawing = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" data-line-width="3">
    <g stroke="#008A45" fill="none"><g id="line" data-code="SK-1" data-type="SK">
      <line x1="20" y1="30" x2="180" y2="30"/><circle cx="20" cy="30" r="8" fill="#FFFFFF" stroke="#D62027"/></g></g>
    <g id="other" data-code="SK-2" data-type="SK"><line x1="20" y1="90" x2="180" y2="90" stroke="#008A45"/></g>
    <text data-for="SK-1" fill="#1A1F27">Line</text>
  </svg>`;
  const gone = scene({ absent: [{ element_id: 'line', reason: 'not_yet_commissioned', measure_id: 'IBN-1', since: '2027-07-01T07:00:00+02:00' }] });
  const paint = (svg: Element, selector: string, name: string) => svg.querySelector(selector)!.getAttribute(name);

  it('paints it grey with its name, and gives the colours back from the next view', () => {
    const svg = createMap(drawing);
    const before = svg.innerHTML;
    applyScene(svg, gone, options);
    expect(paint(svg, '#line line', 'stroke')).toBe('#9AA0A8'); // inherited from a group
    expect(paint(svg, '#line circle', 'stroke')).toBe('#9AA0A8');
    expect(paint(svg, '#line circle', 'fill')).toBe('#FFFFFF');
    expect(paint(svg, '#line line', 'fill')).toBeNull();
    expect(paint(svg, 'text', 'fill')).toBe('#9AA0A8');
    expect(paint(svg, '#other line', 'stroke')).toBe('#008A45');
    expect(equipmentAt(svg, svg.querySelector('#line line'))).toBe('line'); // still there to be selected
    applyScene(svg, gone, options);
    applyScene(svg, scene({}), options);
    expect(svg.innerHTML).toBe(before);
  });

  it('marks what is still to be commissioned in grey, in its project colour only from the IBN on', () => {
    const svg = createMap(drawing);
    const highlights = [{ element_id: 'line', rings: [ring('FS', '#F59E0B'), ring('PROJECT', '#7C3AED')] }];
    const kinds = () => Array.from(byId(svg, 'highlights')!.children, (g) => g.getAttribute('data-kind'));
    applyScene(svg, scene({ absent: gone.absent, highlights }), options);
    expect(kinds()).toEqual(['FS', 'ABSENT']); // the outage stays visible around the grey
    expect(byId(svg, 'highlights')!.querySelector('[data-kind="ABSENT"] line')!.getAttribute('stroke')).toBe('#D5D8DD');
    applyScene(svg, scene({ highlights }), options);
    expect(kinds()).toEqual(['PROJECT', 'FS']);
  });

  it('keeps the ABN marking on the grey equipment', () => {
    const svg = createMap(drawing);
    applyScene(svg, scene({ absent: [{ ...gone.absent[0], reason: 'decommissioned' }],
      highlights: [{ element_id: 'line', rings: [ring('ABN', '#D6249F')] }] }), options);
    expect(paint(svg, '#line line', 'stroke')).toBe('#9AA0A8');
    expect(byId(svg, 'outage-visualisation-abn')!.querySelector('line')!.getAttribute('stroke')).toBe('#D6249F');
    expect(svg.querySelector('[data-outage-visualisation-abn-marker]')).not.toBeNull();
  });

  it('can restore an exported map, but takes over no address from a data attribute', () => {
    const svg = createMap(drawing);
    applyScene(svg, gone, options);
    const reopened = createMap(exportSvg(svg).text);
    applyScene(reopened, null, options);
    expect(paint(reopened, 'text', 'fill')).toBe('#1A1F27');
    const forged = createMap(drawing.replace('<line x1="20" y1="90"', '<line data-outage-visualisation-grey-stroke="url(https://example.invalid/x)" x1="20" y1="90"'));
    applyScene(forged, null, options);
    expect(paint(forged, '#other line', 'stroke')).toBeNull();
  });
});

describe('view box', () => {
  const screen = { left: 0, top: 0, width: 800, height: 400 };
  const full = { x: 0, y: 0, w: 400, h: 200 };
  it('keeps the point under the pointer while zooming', () => {
    const at = toMap(full, screen, 200, 100);
    expect(at).toEqual([100, 50]);
    expect(toMap(zoomAt(full, at, 0.5, full), screen, 200, 100)).toEqual(at);
  });
  it('shows a target with room around it', () => {
    expect(around({ x: 100, y: 100, w: 0, h: 0 }, 100)).toEqual({ x: 50, y: 70, w: 100, h: 60 });
  });
});

const FIGMA = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200">
<g id="Werke_380"><g id="_station" data-type="UA" data-code="UA-A" data-uuid="uuid-station">
 <g id="ss380" data-type="SS" data-code="SS-380"><line x1="10" y1="20" x2="90" y2="20" stroke="#D62027" stroke-width="3"/></g>
</g></g>
<g id="Werke_220"><g id="ss220" data-type="SS" data-code="SS-220" data-parent="_station"><line x1="10" y1="60" x2="90" y2="60" stroke="#008A45" stroke-width="3"/></g></g>
<g id="Grossgeraete"><g id="trafo" data-type="TR" data-code="TR-A" data-parent="_station"><circle cx="50" cy="40" r="8" fill="none" stroke="#D62027" stroke-width="3"/></g></g>
<g id="Werke_frame"><g id="frame" data-for="UA-A"><rect x="5" y="5" width="100" height="70" fill="none" stroke="#ccc"/></g></g>
<text id="name" data-for="UA-A">Station A</text><text id="uuid-label" data-for="uuid-station">Station A</text>
</svg>`;

describe('Figma paint layers and logical parents', () => {
  it('hides external busbars, transformers, frames and labels with their station', () => {
    const svg = createMap(FIGMA);
    applyScene(svg, null, { ...options, manuallyHidden: ['_station'] });
    for (const id of ['_station', 'ss220', 'trafo', 'frame', 'name', 'uuid-label']) expect(byId(svg, id)!.getAttribute('display')).toBe('none');
    applyScene(svg, null, options);
    expect(svg.querySelectorAll('[data-outage-visualisation-hidden]')).toHaveLength(0);
  });
  it('highlights and measures station parts without moving them out of their layers', () => {
    const svg = createMap(FIGMA);
    applyScene(svg, scene({ highlights: [{ element_id: '_station', rings: [ring('FS', '#F59E0B')] }] }), options);
    expect(byId(svg, 'highlights')!.querySelectorAll('line,circle')).toHaveLength(3);
    expect(boundsOf(svg, ['_station'])).toEqual({ x: 10, y: 20, w: 80, h: 40 });
    expect(byId(svg, 'trafo')!.parentElement!.id).toBe('Grossgeraete');
    applyScene(svg, scene({ highlights: [{ element_id: '_station', rings: [ring('FS', '#F59E0B')] }] }), { ...options, filtered: ['trafo'] });
    expect(byId(svg, 'highlights')!.querySelectorAll('circle')).toHaveLength(0);
  });
  it('exports the chosen categories for frame text, outlined names and bare nested text', () => {
    const svg = createMap(FIGMA.replace('</svg>', `
      <g data-for="uuid-station"><rect id="station-frame"/><text id="frame-name"><tspan>Full name</tspan></text></g>
      <g data-code="L" data-type="SK"><g data-part="label"><path id="outlined"/></g>
        <text id="inline">Circuit</text><path id="conductor"/></g></svg>`));
    const exported = () => new DOMParser().parseFromString(exportSvg(svg).text, 'image/svg+xml');
    setMapNames(svg, true, false);
    const stations = exported();
    expect(stations.getElementById('frame-name')?.textContent).toBe('Full name');
    expect(stations.getElementById('inline')).toBeNull();
    expect(stations.getElementById('outlined')).toBeNull();
    expect(stations.getElementById('conductor')).not.toBeNull();
    setMapNames(svg, false, true);
    const lines = exported();
    expect(lines.getElementById('outlined')).not.toBeNull();
    expect(lines.getElementById('frame-name')).toBeNull();
    expect(lines.getElementById('station-frame')).not.toBeNull();
    expect(lines.querySelector('[data-map-name]')).toBeNull();
  });
  it('resolves frame and label references by code and UUID even when the SVG id differs', () => {
    const svg = createMap(FIGMA);
    for (const id of ['frame', 'name', 'uuid-label']) expect(equipmentAt(svg, byId(svg, id)!.querySelector('rect') ?? byId(svg, id))).toBe('_station');
    applyScene(svg, null, options);
    setMapNames(svg, true, false);
    expect(byId(svg, 'name')!.hasAttribute('display')).toBe(false);
    setMapNames(svg, false, true);
    expect(exportSvg(svg).text).not.toContain('id="name"');
    expect(exportSvg(svg).text).toContain('id="frame"');
  });
});

// maps sorted by an earlier version call the mast box "mastknoten"
describe.each(['tower-node', 'mastknoten'])('objects with their parts, as the Figma layer tree holds them (%s)', (node) => {
  const PARTS = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" data-line-width="3">
  <g id="Network map-Network1-SVG"><g id="Leitungen_380"><g id="_aa" data-type="SK" data-code="A">
    <g id="_380kV" data-name="380kV" data-part="voltage"><path d="M0 10 L90 10" stroke="#D62027" stroke-width="3"/></g>
    <g id="label" data-part="label"><rect x="1" y="1" width="9" height="9" fill="#FFFFFF"/></g>
    <g id="${node}" data-part="${node}"><g id="Rectangle" data-part="rectangle"><rect x="40" y="5" width="12" height="10" fill="#FFFFFF" stroke="#D62027"/></g></g>
  </g></g></g></svg>`;

  it('shades and selects the line itself, not its label or mast box', () => {
    const svg = createMap(PARTS);
    applyScene(svg, scene({ highlights: [{ element_id: '_aa', rings: [ring('FS', '#F59E0B')] }] }), options);
    drawSelection(svg, '_aa');
    for (const layer of ['highlights', 'outage-visualisation-selection']) {
      expect(Array.from(byId(svg, layer)!.querySelectorAll('path,rect'), (e) => e.localName)).toEqual(['path']);
    }
    expect(equipmentAt(svg, svg.querySelector('#Rectangle rect'))).toBe('_aa');
  });

  it('still removes label and mast box together with the line', () => {
    const svg = createMap(PARTS);
    applyScene(svg, null, { ...options, manuallyHidden: ['_aa'] });
    expect(byId(svg, '_aa')!.getAttribute('display')).toBe('none');
  });
});
