import { viewBoxOf } from './mapScene';
import { mapNames } from './names';
import { movingViewport, scaleOf, toMap, zoomAt, type Box } from './viewbox';

export const NAVIGATION_IDLE_MS = 700;
const NAMES_AFTER_MS = 50; // the exact view is painted first, the names follow in later frames
type Motion = ReturnType<typeof mapMotion>;
const motions = new WeakMap<Element, Motion>();
export function motionFor(svg: Element) { return motions.get(svg); }

/** All navigation uses the logical box. On dense maps the compositor moves a
 * permanently overscanned surface around an SVG of the exact host dimensions. */
export function mapMotion(svg: SVGSVGElement, surface: HTMLElement, host: HTMLElement, full: Box, composite = true, onRest?: () => void) {
  let base: Box | null = null, screen: DOMRect | null = null;
  let idle: ReturnType<typeof setTimeout> | undefined, naming: ReturnType<typeof setTimeout> | undefined;
  const names = mapNames(svg);
  /** Bring the names in line with the view and the switches, unless a gesture is under way. */
  const refreshNames = () => {
    clearTimeout(naming);
    if (!base) naming = setTimeout(() => names.restore(viewBoxOf(svg), host.getBoundingClientRect()), NAMES_AFTER_MS);
  };
  const publish = (box: Box) => svg.dispatchEvent(new CustomEvent('map-viewport', { detail: box }));
  const write = (box: Box) => {
    const value = `${box.x} ${box.y} ${box.w} ${box.h}`;
    if (svg.getAttribute('viewBox') !== value) svg.setAttribute('viewBox', value);
  };
  surface.toggleAttribute('data-overscan', composite);
  const bounds = () => screen ??= host.getBoundingClientRect();
  const finish = () => {
    clearTimeout(idle);
    screen = null;
    if (!base) return;
    const box = viewBoxOf(svg);
    base = null;
    movingViewport.delete(svg);
    write(box);
    surface.style.removeProperty('transform');
    surface.removeAttribute('data-moving');
    refreshNames();
  };
  const settle = () => {
    clearTimeout(idle);
    idle = setTimeout(() => { finish(); onRest?.(); }, NAVIGATION_IDLE_MS);
  };
  const preview = (box: Box, held = false) => {
    if (!base) {
      base = viewBoxOf(svg);
      clearTimeout(naming);
      names.hide();
      surface.setAttribute('data-moving', '');
    }
    if (composite) {
      const rect = bounds(), scale = scaleOf(box, rect), ratio = scale / scaleOf(base, rect);
      const dx = (base.x + base.w / 2 - box.x - box.w / 2) * scale;
      const dy = (base.y + base.h / 2 - box.y - box.h / 2) * scale;
      // The surface has 25% of the host size in spare pixels on each side.
      if (Math.abs(dx) > rect.width * (.75 * ratio - .5) || Math.abs(dy) > rect.height * (.75 * ratio - .5)) {
        base = box;
        write(box);
        surface.style.removeProperty('transform');
      } else {
        surface.style.transform = `translate3d(${dx}px,${dy}px,0) scale(${ratio})`;
      }
      movingViewport.set(svg, box);
    } else write(box);
    publish(box);
    if (held) clearTimeout(idle); else settle();
  };
  const motion = {
    preview, finish, settle, bounds, refreshNames,
    get active() { return base !== null; },
    zoom(factor: number, x?: number, y?: number) {
      const box = viewBoxOf(svg), rect = bounds();
      const at = toMap(box, rect, x ?? rect.left + rect.width / 2, y ?? rect.top + rect.height / 2);
      preview(zoomAt(box, at, factor, full));
    },
    destroy() {
      finish(); clearTimeout(naming); names.destroy(); motions.delete(svg);
      svg.removeEventListener('map-before-viewport', finish);
      svg.removeEventListener('map-viewport', refreshNames);
    },
  };
  svg.addEventListener('map-before-viewport', finish);
  svg.addEventListener('map-viewport', refreshNames); // focus, saved views
  motions.set(svg, motion);
  return motion;
}
