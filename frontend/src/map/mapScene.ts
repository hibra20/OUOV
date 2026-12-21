/**
 * Drawing a view onto a map: shadows in the highlight layer behind the equipment, removal
 * through `display`, grey paint for what does not exist at the time shown. All of it is
 * undone before the next view is drawn.
 */
import { bounds } from '../timescale';
import type { Scene } from '../types';
import { movingViewport, type Box } from './viewbox';

const NS = 'http://www.w3.org/2000/svg';
const DRAWABLE = 'path,line,circle,rect,polygon,polyline,ellipse';
const SPREAD = 5; // how far a shadow reaches beyond the equipment, at line width 3
const RING = 3; // every further shadow reaches this much further
const STRENGTH = 0.45;
const SELECTION = '#9CC3E6';
const ABSENT = '#9AA0A8';
const ABSENT_SHADOW = '#D5D8DD';
const PAINTS = ['stroke', 'fill'] as const;
const WHITE = /^(white|#fff|#ffffff)$/i;
// what a remembered colour may look like; a map file could carry anything in a data attribute
const PLAIN_PAINT = /^(#[0-9a-f]{3,8}|[a-z]+|(rgb|hsl)a?\([\d\s.,%]+\)|url\(#[\w.-]+\))$/i;

export function blend(colour: string): string {
  const channel = (i: number) => Math.round(255 + (parseInt(colour.slice(i, i + 2), 16) - 255) * STRENGTH);
  return `#${[1, 3, 5].map((i) => channel(i).toString(16).padStart(2, '0')).join('')}`.toUpperCase();
}

function make(tag: string, attributes: Record<string, string>): SVGElement {
  const node = document.createElementNS(NS, tag) as SVGElement;
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

export function viewBoxOf(svg: Element): Box {
  const moving = movingViewport.get(svg);
  if (moving) return moving;
  const [x, y, w, h] = (svg.getAttribute('viewBox') ?? '0 0 100 100').trim().split(/[\s,]+/).map(Number);
  return { x, y, w, h };
}

const lineScale = (svg: Element) => Number(svg.getAttribute('data-line-width') || 3) / 3;

const INDEX = new WeakMap<Element, Map<string, Element>>();
const REFERENCES = new WeakMap<Element, Map<string, Element>>();
const PARENTS = new WeakMap<Element, Map<string, Element[]>>();

function byIdFromIndex(svg: Element, id: string): Element | undefined {
  let index = INDEX.get(svg);
  if (!index) {
    index = new Map(Array.from(svg.querySelectorAll('[id]'), (e) => [e.id, e]));
    INDEX.set(svg, index);
  }
  const found = index.get(id);
  return found && svg.contains(found) ? found : undefined;
}

export function byId(svg: Element, id: string): Element | null {
  // Interaction/rendering layers can be added after indexing.
  return byIdFromIndex(svg, id) ?? svg.querySelector(`[id="${CSS_ESCAPE(id)}"]`);
}

/** For a quoted attribute selector: quotes, backslashes and line breaks would end it. */
const CSS_ESCAPE = (value: string) => value.replace(/["\\\u0000-\u001f\u007f]/g,
  (c) => (c === '"' || c === '\\' ? `\\${c}` : `\\${c.charCodeAt(0).toString(16)} `));

function referenced(svg: Element, value: string): Element | null {
  let aliases = REFERENCES.get(svg);
  if (!aliases) {
    aliases = new Map();
    for (const node of svg.querySelectorAll('g[data-code]')) {
      for (const key of [node.id, node.getAttribute('data-code'), node.getAttribute('data-uuid')]) if (key) aliases.set(key, node);
    }
    REFERENCES.set(svg, aliases);
  }
  // Equipment aliases include IDs. Avoid a full SVG selector miss for every code/UUID.
  return byIdFromIndex(svg, value) ?? aliases.get(value) ?? null;
}

/** A logical parent may live in another paint layer, for example a transformer above its station. */
function drawingRoots(svg: Element, id: string): Element[] {
  let children = PARENTS.get(svg);
  if (!children) {
    children = new Map();
    for (const node of svg.querySelectorAll('g[data-parent]')) {
      const parent = node.getAttribute('data-parent')!;
      const known = children.get(parent);
      if (known) known.push(node);
      else children.set(parent, [node]);
    }
    PARENTS.set(svg, children);
  }
  const first = byId(svg, id);
  if (!first) return [];
  const roots = [first], seen = new Set<Element>();
  for (let i = 0; i < roots.length; i++) {
    const root = roots[i];
    for (const node of [root, ...root.querySelectorAll('g[data-code]')]) {
      if (seen.has(node)) continue;
      seen.add(node);
      for (const child of children.get(node.id) ?? []) if (!seen.has(child)) roots.push(child);
    }
  }
  // without those that lie inside another one; walking up is quick also with many parts
  const chosen = new Set(roots);
  return Array.from(chosen).filter((node) => {
    for (let above = node.parentElement; above; above = above.parentElement) if (chosen.has(above)) return false;
    return true;
  });
}

/** Turn the (server sanitised) text of a map into an element ready for drawing. */
export function createMap(text: string): SVGSVGElement {
  const parsed = new DOMParser().parseFromString(text, 'image/svg+xml');
  const svg = document.importNode(parsed.documentElement, true) as unknown as SVGSVGElement;
  const box = viewBoxOf(svg);
  svg.setAttribute('data-full-view', svg.getAttribute('viewBox')!);
  svg.setAttribute('data-size', `${svg.getAttribute('width') ?? ''} ${svg.getAttribute('height') ?? ''}`);
  svg.removeAttribute('width');
  svg.removeAttribute('height');
  svg.removeAttribute('class'); // a map must not borrow the styles of the program
  // An exported map may already contain the renderer's definitions.
  byId(svg, 'outage-visualisation-selection')?.remove();
  byId(svg, 'outage-visualisation-hover')?.remove();
  byId(svg, 'outage-visualisation-comparison')?.remove();
  byId(svg, 'outage-visualisation-defs')?.remove();
  byId(svg, 'outage-visualisation-abn')?.remove();
  byId(svg, 'outage-visualisation-abn-markers')?.remove();
  let layer = byId(svg, 'highlights');
  if (!layer) {
    layer = make('g', { id: 'highlights' });
    const background = byId(svg, 'background');
    svg.insertBefore(layer, background?.parentNode === svg ? background.nextSibling : svg.firstChild);
  }
  layer.setAttribute('pointer-events', 'none');
  layer.parentNode!.insertBefore(make('g', { id: 'outage-visualisation-selection', 'pointer-events': 'none' }), layer);
  layer.parentNode!.insertBefore(make('g', { id: 'outage-visualisation-abn', 'pointer-events': 'none' }), layer.nextSibling);
  svg.appendChild(make('g', { id: 'outage-visualisation-abn-markers', 'pointer-events': 'none' }));
  svg.insertBefore(make('g', { id: 'outage-visualisation-comparison', 'pointer-events': 'none' }),
    byId(svg, 'outage-visualisation-abn-markers'));
  svg.insertBefore(make('g', { id: 'outage-visualisation-hover', 'pointer-events': 'none', 'aria-hidden': 'true' }),
    byId(svg, 'outage-visualisation-abn-markers'));
  const scale = lineScale(svg);
  const filter = make('filter', {
    id: 'outage-visualisation-soft', filterUnits: 'userSpaceOnUse',
    x: String(box.x - box.w * 0.05), y: String(box.y - box.h * 0.05),
    width: String(box.w * 1.1), height: String(box.h * 1.1),
  });
  filter.appendChild(make('feGaussianBlur', { stdDeviation: String(1.5 * scale) }));
  const defs = make('defs', { id: 'outage-visualisation-defs' });
  defs.appendChild(filter);
  svg.insertBefore(defs, svg.firstChild);
  INDEX.delete(svg); // include the newly created interaction/rendering layers on the first lookup
  // Imported labels can be outlined shapes, nested text, or text in a station frame.
  // Classify once while detached. A linked frame remains selectable with its text off.
  for (const label of svg.querySelectorAll('text, [data-part="label"], [data-part="text"]')) {
    const link = label.closest('[data-for]') ?? label.querySelector('[data-for]');
    const owner = (link && referenced(svg, link.getAttribute('data-for')!)) ?? label.closest('[data-type]');
    const station = owner?.getAttribute('data-type') === 'UA' ||
      (owner?.getAttribute('data-type') === 'SS' && !!owner.closest('[data-type="UA"]')) ||
      (!owner && !!label.closest('[data-layer="station-frames"]'));
    label.setAttribute('data-map-name', station ? 'station' : 'line');
  }
  return svg;
}

function transformsAbove(node: Element, root: Element): string {
  const found: string[] = [];
  for (let current: Element | null = node; current && current !== root; current = current.parentElement) {
    const value = current.getAttribute('transform');
    if (value) found.unshift(value);
  }
  return found.join(' ');
}

/** The outline of one drawn shape, widened by `spread` on every side. */
function band(shape: Element, spread: number, colour: string, root: Element): SVGElement {
  const copy = shape.cloneNode(false) as SVGElement;
  for (const name of ['id', 'class', 'stroke-dasharray', 'opacity', 'transform', 'data-name-off']) copy.removeAttribute(name);
  const fill = shape.getAttribute('fill');
  const filled = shape.localName !== 'line' && fill !== null && fill !== 'none';
  const own = filled ? 0 : Number(shape.getAttribute('stroke-width') || 0);
  copy.setAttribute('fill', filled ? colour : 'none');
  copy.setAttribute('stroke', colour);
  copy.setAttribute('stroke-width', String(own + 2 * spread));
  copy.setAttribute('stroke-linecap', 'round');
  copy.setAttribute('stroke-linejoin', 'round');
  const transform = transformsAbove(shape, root);
  if (!transform) return copy;
  const wrapper = make('g', { transform });
  wrapper.appendChild(copy);
  return wrapper;
}

/** Parts of an object that only name it (see backend figma_tree.py); a shadow follows the equipment. */
// "mastknoten" is what earlier versions called the tower node
const ANNOTATION = '[data-part="label"],[data-part="tower-node"],[data-part="mastknoten"]';

function visibleShapes(svg: Element, id: string): Element[] {
  return drawingRoots(svg, id).flatMap((element) => Array.from(element.querySelectorAll(DRAWABLE)))
    .filter((shape) => !shape.closest(`[data-outage-visualisation-hidden],${ANNOTATION}`));
}

/** `append(...nodes)` overflows the stack when there are very many. */
function appendAll(parent: Element, nodes: Node[]) {
  for (const node of nodes) parent.appendChild(node);
}

function bands(svg: Element, id: string, spread: number, colour: string): SVGElement[] {
  return visibleShapes(svg, id).map((shape) => band(shape, spread, colour, svg));
}

/** Use the actual path midpoint, including curves, rather than the centre of its bounding box. */
function abnAnchor(shape: Element): { x: number; y: number; length: number } | null {
  const geometry = shape as SVGGeometryElement;
  const n = (name: string) => Number(shape.getAttribute(name) || 0);
  if (shape.localName === 'line') {
    return { x: (n('x1') + n('x2')) / 2, y: (n('y1') + n('y2')) / 2,
      length: Math.hypot(n('x2') - n('x1'), n('y2') - n('y1')) };
  }
  if (['path', 'polyline', 'polygon'].includes(shape.localName) && typeof geometry.getTotalLength === 'function') {
    try {
      const length = geometry.getTotalLength();
      if (length > 0) {
        const point = geometry.getPointAtLength(length / 2);
        return { x: point.x, y: point.y, length };
      }
    } catch { return null; }
  }
  if (shape.localName === 'circle' || shape.localName === 'ellipse') {
    return { x: n('cx'), y: n('cy'), length: 0 };
  }
  if (shape.localName === 'rect') return { x: n('x') + n('width') / 2, y: n('y') + n('height') / 2, length: 0 };
  return null;
}

function drawAbn(svg: Element, id: string, colour: string, sources: string[], scale: number) {
  const shapes = visibleShapes(svg, id);
  if (!shapes.length) return;
  const attributes = { 'data-target': id, 'data-kind': 'ABN', 'data-sources': sources.join(' ') };
  const dots = make('g', attributes);
  for (const shape of shapes) {
    const copy = band(shape, 0, colour, svg);
    const outline = copy.matches(DRAWABLE) ? copy : copy.querySelector(DRAWABLE)!;
    outline.setAttribute('fill', 'none');
    outline.removeAttribute('stroke-opacity');
    outline.setAttribute('stroke-width', String(9 * scale));
    outline.setAttribute('stroke-dasharray', `0 ${14 * scale}`);
    dots.appendChild(copy);
  }
  byId(svg, 'outage-visualisation-abn')!.appendChild(dots);
  const anchors = shapes.flatMap((shape) => {
    const at = abnAnchor(shape);
    return at ? [{ shape, ...at }] : [];
  }).sort((a, b) => b.length - a.length);
  const anchor = anchors[0];
  if (!anchor) return;
  const marker = make('g', { ...attributes, 'data-outage-visualisation-abn-marker': '',
    transform: `${transformsAbove(anchor.shape, svg)} translate(${anchor.x} ${anchor.y}) scale(${scale})`,
    'pointer-events': 'all', role: 'img', 'aria-label': `ABN · Decommissioning · ${sources.join(', ')}` });
  const title = make('title', {});
  title.textContent = `ABN · Decommissioning · ${sources.join(', ')}`;
  marker.append(title,
    make('circle', { r: '12', fill: '#FFFFFF', stroke: '#D62027', 'stroke-width': '1.8' }),
    make('path', { d: 'M-4.5 -4.5 L4.5 4.5 M-4.5 4.5 L4.5 -4.5', fill: 'none', stroke: '#D62027',
      'stroke-width': '3.2', 'stroke-linecap': 'round' }));
  byId(svg, 'outage-visualisation-abn-markers')!.appendChild(marker);
}

function restore(svg: Element) {
  for (const node of Array.from(svg.querySelectorAll('[data-outage-visualisation-hidden]'))) {
    const before = node.getAttribute('data-outage-visualisation-opacity');
    if (before) node.setAttribute('opacity', before);
    else node.removeAttribute('opacity');
    for (const name of ['display', 'data-outage-visualisation-hidden', 'data-outage-visualisation-opacity']) node.removeAttribute(name);
  }
  for (const paint of PAINTS) {
    const memory = `data-outage-visualisation-grey-${paint}`;
    for (const node of Array.from(svg.querySelectorAll(`[${memory}]`))) {
      const before = node.getAttribute(memory)!;
      if (PLAIN_PAINT.test(before)) node.setAttribute(paint, before);
      else node.removeAttribute(paint);
      node.removeAttribute(memory);
    }
  }
}

function conceal(node: Element, ghost: boolean) {
  if (node.hasAttribute('data-outage-visualisation-hidden')) return;
  node.setAttribute('data-outage-visualisation-hidden', '');
  if (!ghost) {
    node.setAttribute('display', 'none');
    return;
  }
  const before = node.getAttribute('opacity');
  if (before) node.setAttribute('data-outage-visualisation-opacity', before);
  node.setAttribute('opacity', '0.15');
}

/** The groups that draw the equipment, with its names. */
function belonging(svg: Element, ids: Iterable<string>) {
  const roots: Element[] = [];
  const codes = new Set<string>();
  const inside = new Set<string>();
  for (const id of ids) {
    for (const element of drawingRoots(svg, id)) {
      for (const group of [element, ...Array.from(element.querySelectorAll('g[data-code]'))]) {
        inside.add(group.id);
        codes.add(group.getAttribute('data-code')!);
        const uuid = group.getAttribute('data-uuid');
        if (uuid) codes.add(uuid);
      }
      roots.push(element);
    }
  }
  if (!inside.size) return { roots, labels: [] };
  const labels = Array.from(svg.querySelectorAll('[data-for]'))
    .filter((label) => codes.has(label.getAttribute('data-for')!) || inside.has(label.getAttribute('data-for')!));
  return { roots, labels };
}

/** Remove equipment from the picture, together with its names. */
function hide(svg: Element, ids: Iterable<string>, ghost: boolean) {
  const { roots, labels } = belonging(svg, ids);
  for (const node of [...roots, ...labels]) conceal(node, ghost);
}

/** The colour a node is painted with, taking what it inherits into account. */
function paintOf(node: Element, paint: 'stroke' | 'fill'): string {
  for (let current: Element | null = node; current; current = current.parentElement) {
    const value = current.getAttribute(paint);
    if (value) return value;
  }
  return paint === 'fill' ? '#000000' : 'none';
}

/** Draw equipment that does not exist at the time shown in grey, with its names. */
function grey(svg: Element, ids: Iterable<string>) {
  const { roots, labels } = belonging(svg, ids);
  const painted = `${DRAWABLE},text,tspan`;
  for (const node of [...roots, ...labels]) {
    for (const shape of [node, ...node.querySelectorAll(painted)].filter((e) => e.matches(painted))) {
      for (const paint of PAINTS) {
        const memory = `data-outage-visualisation-grey-${paint}`;
        const colour = paintOf(shape, paint);
        // white keeps symbols hollow
        if (shape.hasAttribute(memory) || colour === 'none' || WHITE.test(colour)) continue;
        shape.setAttribute(memory, shape.getAttribute(paint) ?? '');
        shape.setAttribute(paint, ABSENT);
      }
    }
  }
}

export interface DrawOptions {
  ghost: boolean; // fade instead of removing what the plan or the user took out
  manuallyHidden: string[];
  filtered: string[]; // switched off in the visibility settings
  overhead?: boolean;
  cable?: boolean;
  junctions?: boolean;
  transitions?: boolean;
}

export function setMapNames(svg: Element, stationNames: boolean, lineNames: boolean) {
  svg.toggleAttribute('data-hide-station-names', !stationNames);
  svg.toggleAttribute('data-hide-line-names', !lineNames);
}

export function applyScene(svg: Element, scene: Scene | null, options: DrawOptions) {
  const layer = byId(svg, 'highlights')!;
  layer.replaceChildren();
  byId(svg, 'outage-visualisation-abn')!.replaceChildren();
  byId(svg, 'outage-visualisation-abn-markers')!.replaceChildren();
  layer.removeAttribute('filter');
  restore(svg);
  hide(svg, options.filtered, false); // first: switched off wins over faded
  for (const shape of svg.querySelectorAll('[data-conductor],[data-symbol]')) {
    const conductor = shape.getAttribute('data-conductor');
    const symbol = shape.getAttribute('data-symbol');
    if ((conductor === 'overhead' && options.overhead === false) ||
        (conductor === 'cable' && options.cable === false) ||
        (symbol === 'junction' && options.junctions === false) ||
        (symbol === 'transition' && options.transitions === false)) conceal(shape, false);
  }
  hide(svg, [...(scene?.hidden.map((h) => h.element_id) ?? []), ...options.manuallyHidden], options.ghost);
  grey(svg, scene?.absent.map((a) => a.element_id) ?? []);
  const scale = lineScale(svg);
  const drawn: { spread: number; node: SVGElement }[] = [];
  // what is still to be commissioned is marked grey; its project colour only comes with the IBN
  const unbuilt = scene?.absent.filter((a) => a.reason === 'not_yet_commissioned').map((a) => a.element_id) ?? [];
  const unbuiltRoots = belonging(svg, unbuilt).roots;
  const isUnbuilt = (element: Element) => unbuiltRoots.some((root) => root.contains(element));
  for (const id of unbuilt) {
    const shadows = bands(svg, id, SPREAD * scale, ABSENT_SHADOW);
    if (!shadows.length) continue;
    const group = make('g', { 'data-target': id, 'data-kind': 'ABSENT' });
    appendAll(group, shadows);
    drawn.push({ spread: SPREAD * scale, node: group });
  }
  for (const highlight of scene?.highlights ?? []) {
    const element = byId(svg, highlight.element_id);
    if (!element || element.closest('[data-outage-visualisation-hidden]')) continue;
    const grey = isUnbuilt(element);
    const rings = grey ? highlight.rings.filter((ring) => ring.kind !== 'PROJECT') : highlight.rings;
    rings.forEach((ring, position) => {
      const spread = (SPREAD + RING * (position + (grey ? 1 : 0))) * scale;
      const group = make('g', {
        'data-target': highlight.element_id, 'data-kind': ring.kind, 'data-sources': ring.sources.join(' '),
      });
      appendAll(group, bands(svg, highlight.element_id, spread, blend(ring.color)));
      drawn.push({ spread, node: group });
    });
    const abn = highlight.rings.find((ring) => ring.kind === 'ABN');
    if (abn) drawAbn(svg, highlight.element_id, abn.color, abn.sources, scale);
  }
  // widest first, so that no outer ring covers the inner ring of a neighbouring line
  drawn.sort((a, b) => b.spread - a.spread);
  appendAll(layer, drawn.map((d) => d.node));
  if (drawn.length) layer.setAttribute('filter', 'url(#outage-visualisation-soft)');
}

export function drawSelection(svg: Element, id: string | null) {
  const layer = byId(svg, 'outage-visualisation-selection')!;
  layer.replaceChildren();
  if (id) appendAll(layer, bands(svg, id, 12 * lineScale(svg), SELECTION));
}

/** A crisp, constant screen-width outline, built only when the settled target changes.
 * No blur/filter: those repaint large areas of a dense network. */
export function drawHover(svg: Element, id: string | null) {
  const layer = byId(svg, 'outage-visualisation-hover')!;
  layer.replaceChildren();
  if (!id) return;
  for (const shape of visibleShapes(svg, id)) {
    const copy = band(shape, 0, '#0369A1', svg);
    const outline = copy.matches(DRAWABLE) ? copy : copy.querySelector(DRAWABLE)!;
    outline.setAttribute('fill', 'none');
    outline.setAttribute('stroke-width', '5');
    outline.setAttribute('stroke-opacity', '0.8');
    outline.setAttribute('vector-effect', 'non-scaling-stroke');
    layer.appendChild(copy);
  }
}

const CONTEXT = new WeakMap<Element, Map<Element, string | null>>();
export interface ChangeMark { id: string; color: string; change: string }
export function drawComparison(svg: Element, marks: ChangeMark[]) {
  const layer = byId(svg, 'outage-visualisation-comparison')!;
  layer.replaceChildren();
  for (const mark of marks) {
    if (!byId(svg, mark.id)) continue;
    const group = make('g', { 'data-target': mark.id, 'data-change': mark.change });
    for (const shape of visibleShapes(svg, mark.id)) {
      const copy = band(shape, 0, mark.color, svg), outline = copy.matches(DRAWABLE) ? copy : copy.querySelector(DRAWABLE)!;
      outline.setAttribute('fill', 'none'); outline.setAttribute('stroke-width', '4'); outline.setAttribute('vector-effect', 'non-scaling-stroke');
      if (mark.change === 'removed') outline.setAttribute('stroke-dasharray', '7 4');
      group.appendChild(copy);
    }
    layer.appendChild(group);
  }
}
/** Context changes are occasional selection actions, never pointer-move work. */
export function drawContext(svg: Element, ids: ReadonlySet<string> | null) {
  for (const [node, opacity] of CONTEXT.get(svg) ?? []) {
    if (opacity === null) node.removeAttribute('opacity'); else node.setAttribute('opacity', opacity);
  }
  const changed = new Map<Element, string | null>();
  CONTEXT.set(svg, changed);
  if (!ids) return;
  const identity = (node: Element) => node.getAttribute('data-target') ?? (node.hasAttribute('data-for') ? equipmentAt(svg, node) : node.id);
  for (const node of svg.querySelectorAll('g[data-code],g[data-target],[data-for]')) {
    const id = identity(node);
    if (!id) continue;
    if (ids.has(id)) continue;
    const parent = node.parentElement?.closest('g[data-code],g[data-target],[data-for]');
    if (parent && !ids.has(identity(parent) ?? '')) continue;
    changed.set(node, node.getAttribute('opacity')); node.setAttribute('opacity', '0.12');
  }
}

/** The map rectangle the given equipment covers. */
export function boundsOf(svg: Element, ids: string[]): Box | null {
  const xs: number[] = [];
  const ys: number[] = [];
  const add = (x: number, y: number) => {
    xs.push(x);
    ys.push(y);
  };
  const screen = (svg as SVGSVGElement).getScreenCTM?.();
  const inverse = screen?.inverse();
  for (const id of ids) {
    for (const shape of drawingRoots(svg, id).flatMap((root) => Array.from(root.querySelectorAll(DRAWABLE)))) {
      if (shape.closest('[data-name-off]')) continue; // not laid out: it has no position to read
      const graphics = shape as SVGGraphicsElement;
      if (inverse && graphics.getBBox && graphics.getScreenCTM) {
        try {
          const box = graphics.getBBox(), matrix = graphics.getScreenCTM();
          if (matrix) {
            const transform = inverse.multiply(matrix);
            for (const x of [box.x, box.x + box.width]) for (const y of [box.y, box.y + box.height]) {
              const point = new DOMPoint(x, y).matrixTransform(transform); add(point.x, point.y);
            }
            continue;
          }
        } catch { /* detached geometry: use the literal coordinates below */ }
      }
      const n = (name: string) => Number(shape.getAttribute(name) || 0);
      if (shape.localName === 'line') {
        add(n('x1'), n('y1'));
        add(n('x2'), n('y2'));
      } else if (shape.localName === 'circle') {
        add(n('cx') - n('r'), n('cy') - n('r'));
        add(n('cx') + n('r'), n('cy') + n('r'));
      } else if (shape.localName === 'rect') {
        add(n('x'), n('y'));
        add(n('x') + n('width'), n('y') + n('height'));
      } else {
        const values = (shape.getAttribute('d') ?? shape.getAttribute('points') ?? '').match(/-?\d+(\.\d+)?/g) ?? [];
        for (let i = 0; i + 1 < values.length; i += 2) add(Number(values[i]), Number(values[i + 1]));
      }
    }
  }
  if (!xs.length) return null;
  const [x, right] = bounds(xs);
  const [y, bottom] = bounds(ys);
  return { x, y, w: right - x, h: bottom - y };
}

/** The id of the equipment (or of what a name belongs to) that a DOM node is part of. */
export function equipmentAt(svg: Element, node: Element | null): string | null {
  if (!node || !svg.contains(node)) return null;
  if (node.closest('[data-outage-visualisation-hidden]')) return null;
  const marker = node.closest('[data-outage-visualisation-abn-marker]');
  if (marker) return referenced(svg, marker.getAttribute('data-target') ?? '')?.id ?? null;
  const label = node.closest('[data-for]');
  if (label) return referenced(svg, label.getAttribute('data-for')!)?.id ?? null;
  return node.closest('g[data-code]')?.id ?? null;
}

/** The map as shown, with the current highlights, as a stand-alone SVG file. */
export function exportSvg(svg: Element): { text: string; width: number; height: number } {
  const copy = svg.cloneNode(true) as Element;
  byId(copy, 'outage-visualisation-selection')?.remove();
  byId(copy, 'outage-visualisation-hover')?.remove();
  // a picture of the view: what is not shown does not travel along with its names and data
  for (const node of copy.querySelectorAll('[data-outage-visualisation-hidden][display="none"]')) node.remove();
  for (const node of copy.querySelectorAll('[data-sources]')) node.removeAttribute('data-sources');
  for (const label of copy.querySelectorAll('[data-map-name]')) {
    if (svg.hasAttribute(`data-hide-${label.getAttribute('data-map-name')}-names`)) label.remove();
    else { label.removeAttribute('data-map-name'); label.removeAttribute('data-name-off'); }
  }
  copy.removeAttribute('data-hide-station-names');
  copy.removeAttribute('data-hide-line-names');
  copy.setAttribute('viewBox', copy.getAttribute('data-full-view')!);
  const box = viewBoxOf(copy);
  const given = Number((copy.getAttribute('data-size') ?? '').split(' ')[0]);
  const width = Math.round(given || box.w);
  const height = Math.round((width * box.h) / box.w);
  copy.setAttribute('width', String(width));
  copy.setAttribute('height', String(height));
  for (const name of ['data-full-view', 'data-size', 'class', 'style', 'preserveAspectRatio']) copy.removeAttribute(name);
  return { text: new XMLSerializer().serializeToString(copy), width, height };
}
