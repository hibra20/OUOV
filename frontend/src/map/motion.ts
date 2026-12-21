import { viewBoxOf } from './mapScene';
import { movingViewport, scaleOf, toMap, zoomAt, type Box } from './viewbox';

const motions = new WeakMap<Element, { preview: (box: Box) => void; finish: () => void }>();
export function previewMotion(svg: Element, box: Box): boolean {
  const motion = motions.get(svg);
  if (!motion) return false;
  motion.preview(box); return true;
}
export function finishMotion(svg: Element) { motions.get(svg)?.finish(); }

/** Large drawings are painted into an overscanned HTML surface once per gesture.
 * Frames move that surface on the compositor; the exact SVG viewport is committed
 * on release/idle. Rebase before the bounded overscan can expose an empty edge. */
export function mapMotion(svg: SVGSVGElement, surface: HTMLElement, host: HTMLElement, full: Box) {
  let base: Box | null = null, screen: DOMRect | null = null;
  let idle: ReturnType<typeof setTimeout> | undefined;
  const publish = (box: Box) => svg.dispatchEvent(new CustomEvent('map-viewport', { detail: box }));
  const write = (box: Box) => svg.setAttribute('viewBox', `${box.x} ${box.y} ${box.w} ${box.h}`);
  const finish = () => {
    clearTimeout(idle); idle = undefined;
    if (!base) return;
    const box = movingViewport.get(svg)!;
    base = null; screen = null; movingViewport.delete(svg);
    surface.removeAttribute('data-moving');
    surface.style.removeProperty('inset');
    surface.style.removeProperty('transform');
    surface.style.removeProperty('will-change');
    write(box); publish(box);
  };
  const begin = () => {
    base = viewBoxOf(svg); screen = host.getBoundingClientRect();
    movingViewport.set(svg, base);
    surface.setAttribute('data-moving', '');
    surface.style.inset = '-25%';
    surface.style.willChange = 'transform';
    write({ x: base.x - base.w / 4, y: base.y - base.h / 4, w: base.w * 1.5, h: base.h * 1.5 });
  };
  const preview = (box: Box) => {
    if (!base) begin();
    const original = base!, rect = screen!, scale = scaleOf(box, rect), ratio = scale / scaleOf(original, rect);
    const dx = (original.x + original.w / 2 - box.x - box.w / 2) * scale;
    const dy = (original.y + original.h / 2 - box.y - box.h / 2) * scale;
    const left = rect.width * (0.5 - ratio * 0.75) + dx;
    const top = rect.height * (0.5 - ratio * 0.75) + dy;
    movingViewport.set(svg, box);
    if (left > 0 || top > 0 || left + rect.width * 1.5 * ratio < rect.width || top + rect.height * 1.5 * ratio < rect.height) {
      finish(); begin();
    } else surface.style.transform = `translate3d(${dx}px,${dy}px,0) scale(${ratio})`;
    publish(box);
    clearTimeout(idle); idle = setTimeout(finish, 160);
  };
  svg.addEventListener('map-before-viewport', finish);
  motions.set(svg, { preview, finish });
  return {
    preview, finish,
    zoom(factor: number, x: number, y: number) {
      const box = viewBoxOf(svg), rect = screen ?? host.getBoundingClientRect();
      preview(zoomAt(box, toMap(box, rect, x, y), factor, full));
    },
    destroy() { finish(); motions.delete(svg); svg.removeEventListener('map-before-viewport', finish); },
  };
}
