import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, expect, test, vi } from 'vitest';
import { Growing } from './Growing';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
afterEach(() => vi.unstubAllGlobals());

const items = Array.from({ length: 250 }, (_, i) => i);
const list = (resetKey: string) => <ul><Growing items={items} resetKey={resetKey} render={(i) => <li className="item">{i}</li>} /></ul>;

test('draws a part, more when the end comes into sight, and everything in the end', async () => {
  let seen: () => void = () => {};
  vi.stubGlobal('IntersectionObserver', class {
    constructor(callback: (entries: { isIntersecting: boolean }[]) => void) { seen = () => callback([{ isIntersecting: true }]); }
    observe() {}
    disconnect() {}
  });
  const host = document.createElement('div');
  const root = createRoot(host);
  const count = () => host.querySelectorAll('.item').length;
  await act(async () => root.render(list('a')));
  expect(count()).toBe(100);
  await act(async () => seen());
  expect(count()).toBe(200);
  await act(async () => seen());
  expect(count()).toBe(250);
  expect(host.querySelector('.more')).toBeNull();
  await act(async () => root.render(list('b')));
  expect(count()).toBe(100);
});

test('without the browser support everything is drawn', async () => {
  vi.stubGlobal('IntersectionObserver', undefined);
  const host = document.createElement('div');
  await act(async () => createRoot(host).render(list('a')));
  expect(host.querySelectorAll('.item').length).toBe(250);
});
