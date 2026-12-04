import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { STEPS, Tour, place, tourSeen } from './Tour';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let page: HTMLDivElement;
let root: Root;
const closed = vi.fn();
const demo = vi.fn();

beforeEach(() => {
  closed.mockReset();
  demo.mockReset();
  localStorage.clear();
  page = document.body.appendChild(document.createElement('div'));
  page.innerHTML = '<button data-tour="load"></button><div data-tour="map"></div><button data-tour="help"></button>';
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  page.remove();
});

const show = (hasMap = true, busy = false) => act(() => root.render(<Tour hasMap={hasMap} busy={busy} onDemo={demo} onClose={closed} />));
const title = () => host.querySelector('h2')?.textContent;
const button = (text: string) => Array.from(host.querySelectorAll('button')).find((b) => b.textContent === text);
const press = (text: string) => act(() => button(text)!.click());
const key = (name: string) => act(() => {
  host.querySelector('[role=dialog]')!.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true }));
});
const titleOf = (target: string) => STEPS.find((s) => s.target === target)!.title;

describe('introduction', () => {
  it('walks through the parts that are on the screen and no others', () => {
    show();
    expect(title()).toBe(STEPS[0].title);
    expect(button('Zurück')).toBeUndefined();
    press('Weiter');
    expect(title()).toBe(titleOf('load'));
    press('Weiter');
    expect(title()).toBe(titleOf('map'));
    press('Zurück');
    expect(title()).toBe(titleOf('load'));
    press('Weiter');
    press('Weiter');
    expect(title()).toBe(titleOf('help'));
    expect(button('Überspringen')).toBeUndefined();
    press('Fertig');
    expect(closed).toHaveBeenCalledOnce();
    expect(tourSeen()).toBe(true);
  });

  it('can be skipped at any step, by button or Escape, and stays away then', () => {
    expect(tourSeen()).toBe(false);
    show();
    press('Weiter');
    press('Überspringen');
    expect(closed).toHaveBeenCalledOnce();
    expect(tourSeen()).toBe(true);
    key('Escape');
    expect(closed).toHaveBeenCalledTimes(2);
  });

  it('moves with the arrow keys', () => {
    show();
    key('ArrowRight');
    expect(title()).toBe(titleOf('load'));
    key('ArrowLeft');
    expect(title()).toBe(STEPS[0].title);
  });

  it('offers the example if no map is there to point at, and goes on once it is', () => {
    show(false);
    expect(button('Überspringen')).toBeDefined();
    press('Mit Beispiel zeigen');
    expect(demo).toHaveBeenCalledOnce();
    show(false, true);
    expect(host.querySelector('[role=dialog]')).toBeNull(); // loading
    show(true);
    expect(title()).toBe(titleOf('load'));
  });

  it('comes back to the offer if the example could not be loaded', () => {
    show(false);
    press('Mit Beispiel zeigen');
    show(false, true);
    show(false);
    expect(button('Mit Beispiel zeigen')).toBeDefined();
  });
});

describe('where the explanation stands', () => {
  const view = { width: 1440, height: 900 };
  const card = { width: 360, height: 220 };
  const box = (left: number, top: number, width: number, height: number) => ({ left, top, width, height });

  it('stands below, above or beside what it explains', () => {
    expect(place(box(800, 10, 100, 40), card, view)).toEqual({ left: 670, top: 64 });
    expect(place(box(800, 850, 100, 40), card, view)).toEqual({ left: 670, top: 616 });
    expect(place(box(0, 60, 280, 830), card, view)).toEqual({ left: 294, top: 60 });
    expect(place(box(1080, 60, 360, 830), card, view)).toEqual({ left: 706, top: 60 });
  });

  it('never leaves the window', () => {
    for (const target of [null, box(0, 0, 1440, 900), box(1430, 10, 10, 10), box(-50, 890, 20, 20)]) {
      const { left, top } = place(target, card, view);
      expect(left).toBeGreaterThanOrEqual(10);
      expect(top).toBeGreaterThanOrEqual(10);
      expect(left + card.width).toBeLessThanOrEqual(view.width - 10);
      expect(top + card.height).toBeLessThanOrEqual(view.height - 10);
    }
  });
});

it('explains the logo shortcut and its confirmation in the software tour', () => {
  const logo = document.createElement('button'); logo.dataset.tour = 'home'; page.appendChild(logo);
  show(); press('Weiter'); press('Weiter'); press('Weiter');
  expect(title()).toBe('Zur Startseite zurück');
  expect(host.textContent).toContain('GridHorizon-Logo');
  expect(host.textContent).toContain('Nach deiner Bestätigung');
  expect(host.textContent).toContain('lokal archiviert');
  expect(host.textContent).toContain('beide Dateien neu aus');
});
