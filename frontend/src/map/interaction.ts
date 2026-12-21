import type { Equipment } from '../types';
import { hoverInfo } from './hover';
import { drawHover, viewBoxOf } from './mapScene';
import { clickTargets, directTarget, hoverTarget } from './picking';
import { scaleOf, toMap, zoomAt, type Box } from './viewbox';
import { mapMotion } from './motion';

export interface Choices { ids: string[]; x: number; y: number }
interface Pointer { x: number; y: number; target: Element | null }

export function fullView(svg: SVGSVGElement): Box {
  const [x, y, w, h] = svg.getAttribute('data-full-view')!.split(/[\s,]+/).map(Number);
  return { x, y, w, h };
}

export function showBox(svg: SVGSVGElement, box: Box) {
  svg.dispatchEvent(new Event('map-before-viewport'));
  svg.setAttribute('viewBox', `${box.x} ${box.y} ${box.w} ${box.h}`);
  svg.dispatchEvent(new CustomEvent('map-viewport', { detail: box }));
}

export function zoomMap(svg: SVGSVGElement, factor: number, x?: number, y?: number) {
  const screen = svg.getBoundingClientRect();
  const box = viewBoxOf(svg);
  const at = toMap(box, screen, x ?? screen.left + screen.width / 2, y ?? screen.top + screen.height / 2);
  showBox(svg, zoomAt(box, at, factor, fullView(svg)));
}

/** Install once per map. Pointer coordinates, tooltip movement and panning never enter
 * React state. Only opening/closing the explicit equipment chooser renders React. */
export function mapInteraction(svg: SVGSVGElement, host: HTMLElement, tooltip: HTMLElement,
  elements: Map<string, Equipment>, onSelect: (id: string | null) => void, onChoices: (choices: Choices | null) => void,
  surface?: HTMLElement) {
  const motion = surface ? mapMotion(svg, surface, host, fullView(svg)) : null;
  let frame = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let pointer: Pointer | null = null;
  let current: string | null = null, pending: string | null = null, highlighted: string | null = null;
  let nearby: Pointer | null = null, miss: Pointer | null = null;
  let anchor = { x: 0, y: 0 };
  let rect: DOMRect | null = null;
  let tooltipWidth = 0, tooltipHeight = 0;
  let choicesOpen = false;
  let drag: { x: number; y: number; box: Box; scale: number; moved: boolean; pointerId: number } | null = null;
  let wheelDelta = 0, wheelX = 0, wheelY = 0;
  const title = tooltip.querySelector('b')!, detail = tooltip.querySelector('small')!;

  const highlight = (id: string | null) => {
    if (highlighted === id) return;
    highlighted = id;
    drawHover(svg, id);
  };
  const cancelTimer = () => { clearTimeout(timer); timer = undefined; pending = null; nearby = null; };
  const hideHover = () => {
    cancelTimer(); current = null; rect = null; miss = null;
    tooltip.hidden = true;
    highlight(null);
  };
  const closeChoices = () => {
    if (!choicesOpen) return;
    choicesOpen = false;
    onChoices(null);
  };
  const cancelFrame = () => { cancelAnimationFrame(frame); frame = 0; };
  const clear = () => {
    cancelFrame(); pointer = null; wheelDelta = 0;
    motion?.finish();
    if (drag && svg.hasPointerCapture?.(drag.pointerId)) svg.releasePointerCapture(drag.pointerId);
    drag = null;
    hideHover(); closeChoices();
  };
  const positionTooltip = (p: Pointer) => {
    rect ??= host.getBoundingClientRect();
    const x = Math.max(12, Math.min(p.x - rect.left + 16, rect.width - tooltipWidth - 12));
    const y = Math.max(12, Math.min(p.y - rect.top + 16, rect.height - tooltipHeight - 12));
    tooltip.style.transform = `translate3d(${x}px, ${y}px, 0)`;
  };
  const showHover = (id: string) => {
    if (!pointer || drag || choicesOpen) return;
    const info = hoverInfo(elements, id);
    if (!info) return;
    current = id; anchor = pointer;
    title.textContent = info.name; detail.textContent = info.detail;
    tooltip.hidden = false;
    const size = tooltip.getBoundingClientRect();
    tooltipWidth = size.width; tooltipHeight = size.height;
    positionTooltip(pointer);
    highlight(id);
  };
  const hover = (p: Pointer) => {
    const id = directTarget(svg, elements, p.target);
    // Keep the settled target through small hand movements across adjacent lines.
    if (current && id !== current && Math.hypot(p.x - anchor.x, p.y - anchor.y) <= 4) {
      cancelTimer(); positionTooltip(p); return;
    }
    if (!id) {
      // Empty-space hit probing costs more than resolving a painted event target.
      // Wait until the pointer rests, then probe once. Cache an empty result until
      // it moves away; sweeping over a large network performs no native queries.
      if (miss && Math.hypot(p.x - miss.x, p.y - miss.y) <= 4) return;
      if (nearby && Math.hypot(p.x - nearby.x, p.y - nearby.y) <= 4) return;
      hideHover(); nearby = p;
      timer = setTimeout(() => {
        timer = undefined; nearby = null;
        if (!pointer || drag || choicesOpen) return;
        const found = hoverTarget(svg, elements, null, pointer.x, pointer.y);
        if (found) showHover(found);
        else miss = pointer;
      }, 150);
      return;
    }
    miss = null;
    if (id === current) {
      cancelTimer(); anchor = p;
      if (current) positionTooltip(p);
      return;
    }
    if (id === pending) return;
    cancelTimer(); pending = id;
    timer = setTimeout(() => {
      timer = undefined; pending = null;
      showHover(id);
    }, 150);
  };
  const pan = () => {
    if (!drag?.moved || !pointer) return;
    const box = { ...drag.box, x: drag.box.x - (pointer.x - drag.x) / drag.scale,
      y: drag.box.y - (pointer.y - drag.y) / drag.scale };
    if (motion) motion.preview(box); else showBox(svg, box);
  };
  const schedule = () => {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      if (wheelDelta) {
        if (motion) motion.zoom(Math.exp(wheelDelta * 0.0015), wheelX, wheelY);
        else zoomMap(svg, Math.exp(wheelDelta * 0.0015), wheelX, wheelY);
        wheelDelta = 0;
      } else if (drag) pan();
      else if (pointer && !choicesOpen) hover(pointer);
    });
  };
  const wheel = (event: WheelEvent) => {
    event.preventDefault();
    hideHover(); closeChoices(); pointer = null;
    // Do not mix the original pan coordinates with a changed zoom transform.
    if (drag) clear();
    wheelDelta += event.deltaY; wheelX = event.clientX; wheelY = event.clientY;
    schedule();
  };
  const down = (event: PointerEvent) => {
    if (event.button !== 0 || drag) return;
    clear();
    const box = viewBoxOf(svg);
    drag = { x: event.clientX, y: event.clientY, box, scale: scaleOf(box, svg.getBoundingClientRect()),
      moved: false, pointerId: event.pointerId };
    svg.setPointerCapture?.(event.pointerId);
  };
  const move = (event: PointerEvent) => {
    if (drag && drag.pointerId !== event.pointerId) return;
    if (!drag && (choicesOpen || event.pointerType === 'touch')) return;
    if (!drag) motion?.finish();
    pointer = { x: event.clientX, y: event.clientY, target: event.target instanceof Element ? event.target : null };
    if (drag) drag.moved ||= Math.hypot(pointer.x - drag.x, pointer.y - drag.y) > 4;
    schedule();
  };
  const up = (event: PointerEvent) => {
    if (!drag || drag.pointerId !== event.pointerId) return;
    // Include the release position even if all events arrived before the next frame.
    pointer = { x: event.clientX, y: event.clientY, target: null };
    drag.moved ||= Math.hypot(pointer.x - drag.x, pointer.y - drag.y) > 4;
    const moved = drag.moved;
    if (moved) pan();
    clear();
    if (moved) return;
    const ids = clickTargets(svg, elements, event.clientX, event.clientY);
    if (ids.length <= 1) { onSelect(ids[0] ?? null); return; }
    const box = host.getBoundingClientRect();
    choicesOpen = true;
    onChoices({ ids, x: Math.max(12, Math.min(event.clientX - box.left + 12, box.width - 332)),
      y: Math.max(12, Math.min(event.clientY - box.top + 12, box.height - 332)) });
  };
  const leave = () => {
    if (!drag) { pointer = null; if (!wheelDelta) cancelFrame(); }
    // A chooser preview belongs to the chooser, not to the underlying SVG.
    if (!choicesOpen) hideHover();
  };
  const outside = (event: PointerEvent) => {
    if (choicesOpen && !(event.target instanceof Element && event.target.closest('.map-picker'))) clear();
  };
  const scroll = (event: Event) => {
    if (!(event.target instanceof Element && event.target.closest('.map-picker'))) clear();
  };
  const key = (event: KeyboardEvent) => {
    if (event.key !== 'Escape') return;
    const restoreFocus = choicesOpen;
    clear();
    if (restoreFocus) { event.preventDefault(); svg.focus({ preventScroll: true }); }
  };
  const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(clear);
  resize?.observe(host);
  svg.addEventListener('wheel', wheel, { passive: false });
  svg.addEventListener('pointerdown', down);
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerup', up);
  svg.addEventListener('pointerleave', leave);
  svg.addEventListener('pointercancel', clear);
  svg.addEventListener('lostpointercapture', leave);
  document.addEventListener('pointerdown', outside);
  document.addEventListener('keydown', key);
  window.addEventListener('blur', clear);
  window.addEventListener('scroll', scroll, true);
  return {
    clear,
    preview: highlight,
    destroy() {
      clear(); motion?.destroy(); resize?.disconnect();
      svg.removeEventListener('wheel', wheel);
      svg.removeEventListener('pointerdown', down);
      svg.removeEventListener('pointermove', move);
      svg.removeEventListener('pointerup', up);
      svg.removeEventListener('pointerleave', leave);
      svg.removeEventListener('pointercancel', clear);
      svg.removeEventListener('lostpointercapture', leave);
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', key);
      window.removeEventListener('blur', clear);
      window.removeEventListener('scroll', scroll, true);
    },
  };
}
