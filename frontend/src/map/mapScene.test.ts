import { beforeEach, describe, expect, it } from 'vitest';
import type { Scene } from '../types';
import { applyScene, blend, boundsOf, byId, createMap, drawSelection, equipmentAt, exportSvg } from './mapScene';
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
<g id="crossings"><g class="crossing" data-over="SK-1_2" data-under="SK-9_1" transform="translate(70 30)"><rect x="-6" y="-2" width="12" height="4" fill="#FFFFFF"/></g></g>
<g id="labels"><text data-for="VS-1">VS</text><text data-for="SK-1/2">Name</text></g>
</svg>`;

const scene = (over: Partial<Scene>): Scene =>
  ({ highlights: [], hidden: [], active: [], active_projects: [], hints: [], ...over });
const ring = (kind: 'FS' | 'PROJECT', color: string) => ({ kind, color, sources: ['x'] });
const options = { ghost: false, manuallyHidden: [], filtered: [], stationNames: true, lineNames: true };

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

  it('removes equipment with its names and crossing, and brings everything back', () => {
    const hidden = [{ element_id: 'SK-1_B2', reason: 'decommissioned' as const, measure_id: 'm', since: '' }];
    applyScene(svg, scene({ hidden, highlights: [{ element_id: 'SK-1_2', rings: [ring('FS', '#F59E0B')] }] }), options);
    expect(byId(svg, 'SK-1_B2')!.getAttribute('display')).toBe('none');
    expect(byId(svg, 'SK-1_B1')!.hasAttribute('display')).toBe(false);
    expect(svg.querySelector('g.crossing')!.getAttribute('display')).toBe('none');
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
      { ...options, ghost: true, filtered: ['SK-1_B2'], lineNames: false });
    expect(layer().querySelectorAll('path')).toHaveLength(1);
    expect(byId(svg, 'SK-1_B2')!.getAttribute('display')).toBe('none'); // switched off is never just faded
    expect(svg.querySelectorAll('text[display="none"]')).toHaveLength(2);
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
    svg.setAttribute('viewBox', '0 0 10 10');
    const { text, width, height } = exportSvg(svg);
    expect([width, height]).toEqual([400, 200]);
    expect(text).toContain('viewBox="0 0 400 200"');
    expect(text).toContain('data-kind="FS"');
    expect(text).not.toContain('outage-visualisation-selection');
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
