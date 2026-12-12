import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ImportSteps } from './ImportSteps';
import type { MapData, Plan } from '../types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const map: MapData = { filename: "My-network.svg", title: 'North network', svg: '', schema_id: 'gridplanner-svg/1', revision: null, line_width: 3, elements: [] };
const plan: Plan = { filename: 'SharePoint.xlsx', imported_at: '2026-12-04', measures: [], projects: [], issues: [] };
let root: Root, host: HTMLDivElement;
const upload = vi.fn(), open = vi.fn();
beforeEach(() => { host = document.body.appendChild(document.createElement('div')); root = createRoot(host); upload.mockReset(); open.mockReset(); });
afterEach(() => { act(() => root.unmount()); host.remove(); });
const render = (data: MapData | null = null, p: Plan | null = null, focusPlan = false) => act(() => root.render(<ImportSteps map={data} plan={p} focusPlan={focusPlan} onImport={upload} onOpen={open} />));
const input = (label: string) => host.querySelector<HTMLInputElement>(`input[aria-label="${label}"]`)!;
const click = (text: string) => act(() => [...host.querySelectorAll('button')].find((b) => b.textContent?.trim() === text)!.click());

describe('guided loading process', () => {
  it('presents one task and locks later stages before SVG adoption', () => {
    render();
    expect(host.querySelectorAll('.process-panel')).toHaveLength(1);
    expect(host.querySelector<HTMLButtonElement>("[aria-label=\"Step 2: Plan · locked\"]")!.disabled).toBe(true);
    expect(host.querySelector<HTMLButtonElement>("[aria-label=\"Step 3: Planning · locked\"]")!.disabled).toBe(true);
    expect(input("Load SVG")).not.toBeNull();
    expect(input("Load plan")).toBeNull();
    const file = new File(['svg'], "My-network.svg");
    Object.defineProperty(input("Load SVG"), 'files', { value: [file] });
    act(() => input("Load SVG").dispatchEvent(new Event('change', { bubbles: true })));
    expect(upload).toHaveBeenCalledWith('map', file);
    expect(host.querySelector('[aria-current=step]')!.textContent).toContain("Network map");
    expect(open).not.toHaveBeenCalled();
  });
  it('advances to the plan task with a compact SVG receipt and focused upload', () => {
    render(); render(map, null, true);
    expect(host.querySelector('.process-file')!.textContent).toContain("My-network.svg");
    expect(host.querySelectorAll('.process-panel')).toHaveLength(1);
    expect(input("Replace SVG")).toBeNull();
    expect(document.activeElement).toBe(input("Load plan"));
    expect(host.querySelector('[aria-current=step]')!.textContent).toContain('Plan');
    expect(host.querySelector('h2')!.textContent).toBe("Now add the matching plan.");
  });
  it('ends at a review stage with one explicit action to open the planning workspace', () => {
    render(map, plan);
    expect(host.querySelector('[aria-current=step]')!.textContent).toContain("Planning");
    expect(host.querySelectorAll('.process-file')).toHaveLength(2);
    expect(host.textContent).toContain("My-network.svg"); expect(host.textContent).toContain('SharePoint.xlsx');
    expect(host.querySelectorAll('input[type=file]')).toHaveLength(0);
    expect(open).not.toHaveBeenCalled();
    click("Open planning view ↗"); expect(open).toHaveBeenCalledOnce();
  });
  it('lets users go back and forward without discarding validated files', () => {
    render(map, plan); click("← Back");
    expect(input("Replace plan")).not.toBeNull();
    expect(host.textContent).toContain("My-network.svg");
    click("← Back"); expect(input("Replace SVG")).not.toBeNull();
    click("Continue to overview →");
    expect(host.querySelectorAll('.process-file')).toHaveLength(2);
    expect(upload).not.toHaveBeenCalled(); expect(open).not.toHaveBeenCalled();
  });
});
