import type { Equipment } from '../types';
import { hoverInfo } from './hover';
import { drawHover, viewBoxOf } from './mapScene';
import { clickTargets, directTarget, hoverTarget, PROBE_STEPS } from './picking';
import { scaleOf, type Box } from './viewbox';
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

/** Install once per map. Pointer coordinates, tooltip movement and panning never enter
 * React state. Only opening/closing the explicit equipment chooser renders React. */
export function mapInteraction(svg: SVGSVGElement, host: HTMLElement, tooltip: HTMLElement,
  elements: Map<string, Equipment>, onSelect: (id: string | null) => void, onChoices: (choices: Choices | null) => void,
  surface: HTMLElement, composite: boolean) {
  const motion = mapMotion(svg, surface, host, fullView(svg), composite, () => {
    // The mouse may already lie on something: name it without waiting for another movement.
    if (resting && !drag && !choicesOpen) { pointer = resting; hover(pointer); }
    resting = null;
  });
  let frame = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let pointer: Pointer | null = null;
  let resting: Pointer | null = null; // where the mouse is while a gesture is settling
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
  const resetInput = () => {
    cancelFrame(); pointer = null; resting = null; wheelDelta = 0;
    if (drag && svg.hasPointerCapture?.(drag.pointerId)) svg.releasePointerCapture(drag.pointerId);
    drag = null;
    hideHover(); closeChoices();
  };
  const clear = () => { resetInput(); motion.finish(); };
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
      const probe = (step: number) => {
        timer = undefined;
        if (!pointer || drag || choicesOpen) { nearby = null; return; }
        const found = hoverTarget(svg, elements, null, p.x, p.y, step);
        if (!found && step + 1 < PROBE_STEPS) { timer = setTimeout(() => probe(step + 1), 0); return; }
        nearby = null;
        if (found) showHover(found);
        else miss = pointer;
      };
      timer = setTimeout(() => probe(0), 150);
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
    motion.preview(box, true);
  };
  const schedule = () => {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      if (wheelDelta) {
        motion.zoom(Math.exp(wheelDelta * 0.0015), wheelX, wheelY);
        wheelDelta = 0;
      } else if (drag) pan();
      else if (pointer && !choicesOpen) hover(pointer);
    });
  };
  const wheel = (event: WheelEvent) => {
    event.preventDefault();
    hideHover(); closeChoices(); pointer = null;
    // Do not mix the original pan coordinates with a changed zoom transform.
    if (drag) resetInput();
    resting = { x: event.clientX, y: event.clientY, target: null };
    wheelDelta += event.deltaY; wheelX = event.clientX; wheelY = event.clientY;
    schedule();
  };
  const down = (event: PointerEvent) => {
    if (event.button !== 0 || drag) return;
    resetInput();
    const box = viewBoxOf(svg);
    drag = { x: event.clientX, y: event.clientY, box, scale: scaleOf(box, motion.bounds()),
      moved: false, pointerId: event.pointerId };
    svg.setPointerCapture?.(event.pointerId);
  };
  const move = (event: PointerEvent) => {
    if (drag && drag.pointerId !== event.pointerId) return;
    if (!drag && motion.active && event.pointerType !== 'touch') resting = { x: event.clientX, y: event.clientY, target: null };
    if (!drag && (wheelDelta || motion.active || choicesOpen || event.pointerType === 'touch')) return;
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
    if (moved) {
      pan(); resetInput(); motion.settle();
      if (event.pointerType !== 'touch') resting = { x: event.clientX, y: event.clientY, target: null };
      return;
    }
    clear();
    const ids = clickTargets(svg, elements, event.clientX, event.clientY);
    if (ids.length <= 1) { onSelect(ids[0] ?? null); return; }
    const box = host.getBoundingClientRect();
    choicesOpen = true;
    onChoices({ ids, x: Math.max(12, Math.min(event.clientX - box.left + 12, box.width - 332)),
      y: Math.max(12, Math.min(event.clientY - box.top + 12, box.height - 332)) });
  };
  const leave = (event: PointerEvent) => {
    // The cover shown during a gesture also takes the pointer from the SVG; only the field counts here.
    if (event.currentTarget === host) resting = null;
    if (!drag) { pointer = null; if (!wheelDelta) cancelFrame(); }
    // A chooser preview belongs to the chooser, not to the underlying SVG.
    if (!choicesOpen) hideHover();
  };
  const lostCapture = (event: PointerEvent) => {
    if (drag?.pointerId === event.pointerId) clear();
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
  const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => { clear(); motion.refreshNames(); });
  resize?.observe(host);
  host.addEventListener('wheel', wheel, { passive: false, capture: true });
  host.addEventListener('pointerdown', down, true);
  host.addEventListener('pointermove', move, true);
  host.addEventListener('pointerup', up, true);
  host.addEventListener('pointerleave', leave);
  svg.addEventListener('pointerleave', leave);
  host.addEventListener('pointercancel', clear, true);
  svg.addEventListener('lostpointercapture', lostCapture);
  document.addEventListener('pointerdown', outside);
  document.addEventListener('keydown', key);
  window.addEventListener('blur', clear);
  window.addEventListener('scroll', scroll, true);
  return {
    clear, resetInput, namesChanged: motion.refreshNames,
    zoom(factor: number) { resetInput(); motion.zoom(factor); },
    fit() { resetInput(); motion.preview(fullView(svg)); },
    preview: highlight,
    destroy() {
      clear(); motion.destroy(); resize?.disconnect();
      host.removeEventListener('wheel', wheel, true);
      host.removeEventListener('pointerdown', down, true);
      host.removeEventListener('pointermove', move, true);
      host.removeEventListener('pointerup', up, true);
      host.removeEventListener('pointerleave', leave);
      svg.removeEventListener('pointerleave', leave);
      host.removeEventListener('pointercancel', clear, true);
      svg.removeEventListener('lostpointercapture', lostCapture);
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', key);
      window.removeEventListener('blur', clear);
      window.removeEventListener('scroll', scroll, true);
    },
  };
}
