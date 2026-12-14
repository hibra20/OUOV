import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { dayNumber, isoDay } from '../format';
import { Overview } from './Timeline';
import type { Meta, Plan } from '../types';
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const first = dayNumber('2027-01-01');
const onWindow = vi.fn();
let root: Root, host: HTMLDivElement, track: HTMLElement;

// a strip of 100 days, 10 px each; the window covers days 20 to 29 (200 to 300 px)
function show(shown: [number, number] | null) {
  act(() => root.render(<Overview meta={{ colours: {} } as Meta} plan={{ measures: [] } as unknown as Plan}
    full={[first, first + 100]} shown={shown} playhead={null} width={1000} onWindow={onWindow} />));
  track = host.querySelector('[role=slider]')!;
  track.getBoundingClientRect = () => ({ left: 0, width: 1000 }) as DOMRect;
  track.setPointerCapture = vi.fn();
}
const pointer = (type: string, clientX: number) =>
  act(() => { track.dispatchEvent(new MouseEvent(type, { bubbles: true, clientX, button: 0 })); });
const drag = (from: number, to: number) => { pointer('pointerdown', from); pointer('pointermove', to); pointer('pointerup', to); };
const days = (a: number, b: number) => [isoDay(first + a), isoDay(first + b)];

beforeEach(() => { onWindow.mockClear(); host = document.body.appendChild(document.createElement('div')); root = createRoot(host); });
afterEach(() => { act(() => root.unmount()); host.remove(); });

describe('date range in the full plan', () => {
  it('is moved, with its length, when it is held and dragged', () => {
    show([first + 20, first + 30]);
    drag(250, 550);
    expect(onWindow).toHaveBeenCalledWith(...days(50, 59));
  });
  it('follows the pointer while held and stays inside the plan', () => {
    show([first + 20, first + 30]);
    pointer('pointerdown', 250);
    pointer('pointermove', 450);
    expect(host.querySelector<HTMLElement>('.tl-window')!.style.left).toBe('40%');
    pointer('pointermove', 2000);
    pointer('pointerup', 2000);
    expect(onWindow).toHaveBeenCalledWith(...days(90, 99));
  });
  it('shows a hand over the window and a crosshair next to it', () => {
    show([first + 20, first + 30]);
    pointer('pointermove', 250);
    expect(track.style.cursor).toBe('grab');
    pointer('pointerdown', 250);
    expect(track.style.cursor).toBe('grabbing');
    pointer('pointerup', 250);
    expect(onWindow).not.toHaveBeenCalled(); // only held: nothing changes
    pointer('pointermove', 700);
    expect(track.style.cursor).toBe('');
  });
  it('is still drawn anew by dragging next to the window, and moved there by a click', () => {
    show([first + 20, first + 30]);
    drag(600, 800);
    expect(onWindow).toHaveBeenLastCalledWith(...days(60, 80));
    drag(700, 700);
    expect(onWindow).toHaveBeenLastCalledWith(...days(70, 79));
  });
  it('can be drawn inside a window that covers the whole strip', () => {
    show([first, first + 100]);
    drag(200, 400);
    expect(onWindow).toHaveBeenCalledWith(...days(20, 40));
  });
});
