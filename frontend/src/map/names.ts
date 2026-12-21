import { scaleOf, type Box } from './viewbox';

export const NAME_BATCH = 2000; // elements per step; one step stays below about 45 ms on 80,000 SVG nodes
const PAUSE_MS = 50; // between steps, so that waiting input is handled first
const OFF = 'data-name-off';

interface Name { node: Element; category: string; place: { x: number; y: number; reach: number } | null }

/** Where a name is drawn, in map units, or null if that takes more than reading its coordinates. */
function placeOf(node: Element, svg: Element): Name['place'] {
  const texts = node.localName === 'text' ? [node] : [...node.querySelectorAll('text')];
  // Outlined names and frames are not described by their text alone.
  if (texts.length !== 1 || (node !== texts[0] && node.querySelector('path,rect,circle,ellipse,line,polygon,polyline,image,[transform]'))) return null;
  const text = texts[0];
  if (text.querySelector('[x],[y],[dx],[dy],[font-size]')) return null;
  for (let e: Element | null = text; e && e !== svg; e = e.parentElement) if (e.hasAttribute('transform')) return null;
  const read = (name: string) => { const value = text.getAttribute(name); return value && /^-?[\d.]+$/.test(value.trim()) ? Number(value) : NaN; };
  const x = read('x'), y = read('y'), size = read('font-size') || 16;
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
  // Generous in every direction: independent of anchor, letter widths and rotation of glyphs.
  return { x, y, reach: size * (2 + (text.textContent?.length ?? 0)) };
}

/** Takes the names out of the drawing during navigation and brings back those in view.
 * Every element is switched by itself: a selector on a common ancestor makes the browser
 * restyle the whole network, and showing thousands of names at once blocks it. */
export function mapNames(svg: Element) {
  let all: Name[] | null = null; // read on first use: mounting does not wait for it
  const names = () => all ??= Array.from(svg.querySelectorAll('[data-map-name]'), (node) => (
    { node, category: node.getAttribute('data-map-name')!, place: placeOf(node, svg) }));
  let shown: Set<Name> | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const cancel = () => { clearTimeout(timer); timer = undefined; };
  const drawn = () => shown ??= new Set(names());

  const hide = () => {
    cancel();
    const now = drawn();
    for (const name of now) name.node.setAttribute(OFF, '');
    now.clear();
  };
  /** Shows the first batch at once and the others in later tasks. `screen` is the size of the map field; a view box of another shape shows more than itself. */
  const restore = (box: Box, screen: { left: number; top: number; width: number; height: number }) => {
    cancel();
    const now = drawn(), scale = scaleOf(box, screen);
    const known = screen.width > 0 && screen.height > 0;
    const halfW = screen.width / scale / 2, halfH = screen.height / scale / 2;
    const cx = box.x + box.w / 2, cy = box.y + box.h / 2;
    const missing: Name[] = [];
    for (const name of names()) {
      const { place } = name;
      const wanted = !svg.hasAttribute(`data-hide-${name.category}-names`) && (!known || !place ||
        (Math.abs(place.x - cx) <= halfW + place.reach && Math.abs(place.y - cy) <= halfH + place.reach));
      if (!wanted && now.delete(name)) name.node.setAttribute(OFF, '');
      else if (wanted && !now.has(name)) missing.push(name);
    }
    let at = 0;
    const step = () => {
      timer = undefined;
      for (const end = Math.min(at + NAME_BATCH, missing.length); at < end; at++) {
        missing[at].node.removeAttribute(OFF);
        now.add(missing[at]);
      }
      if (at < missing.length) timer = setTimeout(step, PAUSE_MS);
    };
    step();
  };
  return { hide, restore, destroy: cancel };
}
