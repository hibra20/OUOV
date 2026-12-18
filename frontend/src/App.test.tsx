import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from './api';
import { App } from './App';
import type { MapData, Meta, Plan } from './types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const meta = { statuses: ['Confirmed'], colours: {}, window: false } as unknown as Meta;
const map = { title: "Network", schema_id: 'gridplanner-svg/1', revision: null, line_width: 3, elements: [],
  svg: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>' } as MapData;

let host: HTMLDivElement, root: Root;
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('gridhorizon.tour.v1', '1');
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  vi.stubGlobal('ResizeObserver', undefined);
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

async function start(over: { problem?: string; loaded?: boolean; plan?: Plan }) {
  vi.spyOn(api, 'meta').mockResolvedValue({ ...meta, problem: over.problem ?? null });
  vi.spyOn(api, 'map').mockResolvedValue(over.loaded ? map : null);
  vi.spyOn(api, 'plan').mockResolvedValue(over.plan ?? null);
  await act(async () => root.render(<App />));
}
const button = (text: string) => [...host.querySelectorAll('button')].find((b) => b.textContent!.trim() === text);

describe('start page', () => {
  it('starts with project highlighting off and lets the user enable it', async () => {
    const scene = vi.spyOn(api, 'scene').mockResolvedValue({
      highlights: [], hidden: [], absent: [], active: [], active_projects: [], hints: [],
    });
    await start({ loaded: true, plan: {
      filename: 'plan.xlsx', imported_at: '2027-01-01', measures: [], issues: [],
      projects: [{ id: 'P1', name: 'Expansion', color: '#7C3AED', status: 'Approved',
        start: null, end: null, element_ids: [] }],
    } });
    await act(async () => button('Open planning view ↗')!.click());
    const checks = [...host.querySelectorAll<HTMLInputElement>('.rail input[type=checkbox]')];
    const project = checks.find((input) => input.closest('label')!.textContent!.startsWith('Project'))!;
    expect(project.checked).toBe(false);
    expect(scene.mock.lastCall![0].kinds).toEqual(['FS', 'ABN', 'IBN']);
    await act(async () => project.click());
    expect(project.checked).toBe(true);
    expect(scene.mock.lastCall![0].kinds).toEqual(['FS', 'ABN', 'IBN', 'PROJECT']);
    await act(async () => project.click());
    expect(project.checked).toBe(false);
    expect(scene.mock.lastCall![0].kinds).toEqual(['FS', 'ABN', 'IBN']);
  });

  it('says why stored data is missing', async () => {
    await start({ problem: "The saved plan could not be loaded: broken" });
    expect(host.querySelector('[role=alert]')!.textContent).toContain("The saved plan could not be loaded");
  });

  it('asks before the example takes the place of loaded data', async () => {
    const demo = vi.spyOn(api, 'demo').mockResolvedValue(map);
    await start({ loaded: true });
    await act(async () => button("Load example")!.click());
    expect(demo).not.toHaveBeenCalled();
    expect(host.querySelector('dialog')!.textContent).toContain('history');
    await act(async () => button("Load example and archive current work")!.click());
    expect(demo).toHaveBeenCalledOnce();
  });

  it('loads the example at once when nothing is loaded', async () => {
    const demo = vi.spyOn(api, 'demo').mockResolvedValue(map);
    await start({});
    await act(async () => button("Load example")!.click());
    expect(demo).toHaveBeenCalledOnce();
  });

  it('keeps a file dropped beside the fields from replacing the program', async () => {
    await start({});
    for (const type of ['dragover', 'drop']) {
      const event = new Event(type, { cancelable: true, bubbles: true });
      act(() => { document.body.dispatchEvent(event); });
      expect(event.defaultPrevented, type).toBe(true);
    }
  });
});
