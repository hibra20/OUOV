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
    act(() => root.render(<LoadedData map={map} plan={plan} location="Planning view" workspace="/data/GridHorizon" />));
    expect(host.textContent).toContain('Nordnetz.svg'); expect(host.textContent).toContain('MYOP.xlsx');
    act(() => root.render(<LoadedData map={map} plan={plan} location="Home · Step 3 of 3" workspace="/data/GridHorizon" />));
    expect(host.textContent).toContain('Nordnetz.svg'); expect(host.textContent).toContain('MYOP.xlsx');
    expect(host.textContent).toContain("Home · Step 3 of 3");
    expect(host.textContent).toContain('/data/GridHorizon/map.svg'); expect(host.textContent).toContain('/data/GridHorizon/plan.xlsx');
    expect(host.textContent).toContain("0 equipment"); expect(host.textContent).toContain("0 Measures");
  });
  it('distinguishes a missing plan from an uploaded plan needing correction', () => {
    act(() => root.render(<LoadedData map={map} plan={null} location="Step 2" />));
    expect(host.textContent).toContain("Not loaded yet");
    act(() => root.render(<LoadedData map={map} plan={{ ...plan, issues: [{ severity: 'error' } as never] }} location="Step 2" />));
    expect(host.textContent).toContain('MYOP.xlsx'); expect(host.textContent).toContain("1 Errors – validate again");
  });
});
