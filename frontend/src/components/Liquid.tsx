import { useCallback, useEffect, useLayoutEffect, useRef } from 'react';

const ACTIVE = ':scope > [aria-checked="true"], :scope > [aria-pressed="true"], :scope > [aria-selected="true"]';
const STIFFNESS = 360;
const DAMPING = 30;

/** A pill group whose raised pill follows the active button on a damped spring. */
export function Liquid({ className, children, ...rest }: React.HTMLAttributes<HTMLDivElement>) {
  const host = useRef<HTMLDivElement>(null);
  const pill = useRef<HTMLSpanElement>(null);
  const motion = useRef({ x: 0, w: 0, vx: 0, vw: 0, toX: 0, toW: 0, frame: 0, time: 0, shown: false });

  const follow = useCallback((immediate: boolean) => {
    const group = host.current;
    const mark = pill.current;
    if (!group || !mark) return;
    const m = motion.current;
    const active = group.querySelector<HTMLElement>(ACTIVE);
    mark.style.opacity = active ? '1' : '0';
    if (!active) {
      m.shown = false;
      return;
    }
    m.toX = active.offsetLeft;
    m.toW = active.offsetWidth;
    mark.style.top = `${active.offsetTop}px`;
    mark.style.height = `${active.offsetHeight}px`;
    const draw = () => {
      mark.style.transform = `translateX(${m.x}px)`;
      mark.style.width = `${Math.max(1, m.w)}px`;
    };
    const settle = () => {
      cancelAnimationFrame(m.frame);
      Object.assign(m, { x: m.toX, w: m.toW, vx: 0, vw: 0, frame: 0 });
      draw();
    };
    if (immediate || !m.shown || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      m.shown = true;
      settle();
      return;
    }
    if (m.frame) return; // already running: it heads for the new target
    m.time = performance.now();
    const step = (time: number) => {
      const dt = Math.min(Math.max((time - m.time) / 1000, 0), 1 / 30);
      m.time = time;
      m.vx += ((m.toX - m.x) * STIFFNESS - m.vx * DAMPING) * dt;
      m.vw += ((m.toW - m.w) * STIFFNESS - m.vw * DAMPING) * dt;
      m.x += m.vx * dt;
      m.w += m.vw * dt;
      draw();
      if (Math.abs(m.x - m.toX) + Math.abs(m.w - m.toW) + Math.abs(m.vx) + Math.abs(m.vw) > 0.15) m.frame = requestAnimationFrame(step);
      else settle();
    };
    m.frame = requestAnimationFrame(step);
  }, []);

  useLayoutEffect(() => follow(false));
  useEffect(() => {
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => follow(true));
    if (host.current) observer?.observe(host.current);
    document.fonts?.ready.then(() => follow(true));
    const state = motion.current;
    return () => {
      observer?.disconnect();
      cancelAnimationFrame(state.frame);
      state.frame = 0;
    };
  }, [follow]);

  return (
    <div ref={host} className={`liquid${className ? ` ${className}` : ''}`} {...rest}>
      <span ref={pill} className="liquid-pill" aria-hidden="true" />
      {children}
    </div>
  );
}
