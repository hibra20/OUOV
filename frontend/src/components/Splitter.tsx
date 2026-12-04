import { useRef } from 'react';
import { clamp } from '../layout';

interface Props {
  axis: 'x' | 'y'; // the direction the handle moves in
  label: string;
  value: number;
  min: number;
  max: number;
  invert?: boolean; // the area lies right of or below the handle
  className?: string;
  onChange: (value: number) => void;
  onReset: () => void;
}

/** A handle between two areas: drag it, use the arrow keys, double-click for the default. */
export function Splitter({ axis, label, value, min, max, invert, className, onChange, onReset }: Props) {
  const drag = useRef<{ at: number; value: number } | null>(null);
  const sign = invert ? -1 : 1;
  const set = (next: number) => onChange(clamp(next, [min, max]));
  const position = (e: React.PointerEvent) => (axis === 'x' ? e.clientX : e.clientY);
  return (
    <div className={`splitter ${axis}${className ? ` ${className}` : ''}`} role="separator" tabIndex={0}
      aria-label={label} aria-orientation={axis === 'x' ? 'vertical' : 'horizontal'}
      aria-valuenow={value} aria-valuemin={min} aria-valuemax={max}
      title={`${label} · ziehen, Doppelklick setzt zurück`}
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        e.preventDefault();
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { at: position(e), value };
      }}
      onPointerMove={(e) => drag.current && set(drag.current.value + sign * (position(e) - drag.current.at))}
      onPointerUp={() => (drag.current = null)}
      onPointerCancel={() => (drag.current = null)}
      onDoubleClick={onReset}
      onKeyDown={(e) => {
        const step = e.shiftKey ? 64 : 16;
        const keys = axis === 'x' ? ['ArrowLeft', 'ArrowRight'] : ['ArrowUp', 'ArrowDown'];
        if (keys.includes(e.key)) set(value + sign * (e.key === keys[0] ? -step : step));
        else if (e.key === 'Home') set(min);
        else if (e.key === 'End') set(max);
        else if (e.key === 'Enter') onReset();
        else return;
        e.preventDefault();
      }} />
  );
}
