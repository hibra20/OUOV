import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { LoadedData } from './LoadedData';
import type { MapData, Plan } from '../types';
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const map = { filename: 'Nordnetz.svg', title: 'Nordnetz', elements: [] } as unknown as MapData;
const plan = { filename: 'MYOP.xlsx', measures: [], issues: [] } as unknown as Plan;
let root: Root, host: HTMLDivElement;
beforeEach(() => { host = document.body.appendChild(document.createElement('div')); root = createRoot(host); });
afterEach(() => { act(() => root.unmount()); host.remove(); });
describe('persistent loaded data overview', () => {
  it('keeps file names and storage locations visible across view changes', () => {
    act(() => root.render(<LoadedData map={map} plan={plan} location="Planungsansicht" workspace="/daten/GridHorizon" />));
    expect(host.textContent).toContain('Nordnetz.svg'); expect(host.textContent).toContain('MYOP.xlsx');
    act(() => root.render(<LoadedData map={map} plan={plan} location="Hauptseite · Schritt 3 von 3" workspace="/daten/GridHorizon" />));
    expect(host.textContent).toContain('Nordnetz.svg'); expect(host.textContent).toContain('MYOP.xlsx');
    expect(host.textContent).toContain('Hauptseite · Schritt 3 von 3');
    expect(host.textContent).toContain('/daten/GridHorizon/map.svg'); expect(host.textContent).toContain('/daten/GridHorizon/plan.xlsx');
    expect(host.textContent).toContain('0 Betriebsmittel'); expect(host.textContent).toContain('0 Maßnahmen');
  });
  it('distinguishes a missing plan from an uploaded plan needing correction', () => {
    act(() => root.render(<LoadedData map={map} plan={null} location="Schritt 2" />));
    expect(host.textContent).toContain('Noch nicht geladen');
    act(() => root.render(<LoadedData map={map} plan={{ ...plan, issues: [{ severity: 'error' } as never] }} location="Schritt 2" />));
    expect(host.textContent).toContain('MYOP.xlsx'); expect(host.textContent).toContain('1 Fehler – erneut prüfen');
  });
});
