import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ImportSteps } from './ImportSteps';
import type { MapData, Plan } from '../types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const map: MapData = { filename: 'Mein-Netz.svg', title: 'Nordnetz', svg: '', schema_id: 'gridplanner-svg/1', revision: null, line_width: 3, elements: [] };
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
    expect(host.querySelector<HTMLButtonElement>('[aria-label="Schritt 2: Plan · noch gesperrt"]')!.disabled).toBe(true);
    expect(host.querySelector<HTMLButtonElement>('[aria-label="Schritt 3: Planung · noch gesperrt"]')!.disabled).toBe(true);
    expect(input('SVG laden')).not.toBeNull();
    expect(input('Plan laden')).toBeNull();
    const file = new File(['svg'], 'Mein-Netz.svg');
    Object.defineProperty(input('SVG laden'), 'files', { value: [file] });
    act(() => input('SVG laden').dispatchEvent(new Event('change', { bubbles: true })));
    expect(upload).toHaveBeenCalledWith('map', file);
    expect(host.querySelector('[aria-current=step]')!.textContent).toContain('Netzkarte');
    expect(open).not.toHaveBeenCalled();
  });
  it('advances to the plan task with a compact SVG receipt and focused upload', () => {
    render(); render(map, null, true);
    expect(host.querySelector('.process-file')!.textContent).toContain('Mein-Netz.svg');
    expect(host.querySelectorAll('.process-panel')).toHaveLength(1);
    expect(input('SVG ersetzen')).toBeNull();
    expect(document.activeElement).toBe(input('Plan laden'));
    expect(host.querySelector('[aria-current=step]')!.textContent).toContain('Plan');
    expect(host.querySelector('h2')!.textContent).toBe('Jetzt den passenden Plan.');
  });
  it('ends at a review stage with one explicit action to open the planning workspace', () => {
    render(map, plan);
    expect(host.querySelector('[aria-current=step]')!.textContent).toContain('Planung');
    expect(host.querySelectorAll('.process-file')).toHaveLength(2);
    expect(host.textContent).toContain('Mein-Netz.svg'); expect(host.textContent).toContain('SharePoint.xlsx');
    expect(host.querySelectorAll('input[type=file]')).toHaveLength(0);
    expect(open).not.toHaveBeenCalled();
    click('Planung öffnen ↗'); expect(open).toHaveBeenCalledOnce();
  });
  it('lets users go back and forward without discarding validated files', () => {
    render(map, plan); click('← Zurück');
    expect(input('Plan ersetzen')).not.toBeNull();
    expect(host.textContent).toContain('Mein-Netz.svg');
    click('← Zurück'); expect(input('SVG ersetzen')).not.toBeNull();
    click('Weiter zur Übersicht →');
    expect(host.querySelectorAll('.process-file')).toHaveLength(2);
    expect(upload).not.toHaveBeenCalled(); expect(open).not.toHaveBeenCalled();
  });
});
