import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { beforeEach, afterEach, describe, it, expect, vi } from 'vitest';
import { api } from '../api';
import { ImportReview } from './ImportReview';
import type { ImportReport } from '../types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const file = new File(['data'], 'SharePoint.xlsx');
const report: ImportReport = { id: 'checked', kind: 'plan', filename: file.name, valid: true, errors: 0, warnings: 0,
  checks: [{ label: 'Data check', state: 'passed', detail: "All data is in order" }], issues: [], summary: ["8 Measures"] };
let root: Root, host: HTMLDivElement;
beforeEach(() => {
  host = document.body.appendChild(document.createElement('div')); root = createRoot(host);
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  vi.spyOn(api, 'discardImport').mockResolvedValue();
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); });
const button = (name: string) => [...host.querySelectorAll('button')].find((b) => b.textContent === name)!;

describe('review before import', () => {
  it('keeps processing indeterminate until real validation finishes and never imports automatically', async () => {
    let finish!: (r: ImportReport) => void;
    vi.spyOn(api, 'validateImport').mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
    const apply = vi.spyOn(api, 'applyImport');
    await act(async () => root.render(<ImportReview file={file} kind="plan" onClose={vi.fn()} onApply={vi.fn()} />));
    expect(host.querySelector('[aria-busy=true]')).not.toBeNull();
    expect(button("Open validated data")).toBeUndefined();
    await act(async () => finish(report));
    expect(host.textContent).toContain("All data is in order");
    expect(button("Open validated data")).toBeDefined();
    expect(apply).not.toHaveBeenCalled();
  });
  it('shows row errors and blocks application of invalid files', async () => {
    vi.spyOn(api, 'validateImport').mockResolvedValue({ ...report, id: null, valid: false, errors: 1,
      checks: [{ label: 'Data check', state: 'failed', detail: "1 error" }],
      issues: [{ severity: 'error', sheet: 'Measures', row: 5, column: 'End', message: 'End is before start.', kind: null, reference: null, entry: null }] });
    const apply = vi.spyOn(api, 'applyImport');
    await act(async () => root.render(<ImportReview file={file} kind="plan" onClose={vi.fn()} onApply={vi.fn()} />));
    expect(host.textContent).toContain("Row 5"); expect(host.textContent).toContain('End is before start.');
    expect(button("Open validated data")).toBeUndefined(); expect(apply).not.toHaveBeenCalled();
  });
  it('applies only the checked token after an explicit click', async () => {
    vi.spyOn(api, 'validateImport').mockResolvedValue(report);
    const result = { kind: 'plan' as const, map: {} as never, plan: null };
    const apply = vi.spyOn(api, 'applyImport').mockResolvedValue(result), ready = vi.fn();
    await act(async () => root.render(<ImportReview file={file} kind="plan" onClose={vi.fn()} onApply={ready} />));
    await act(async () => button("Open validated data").click());
    expect(apply).toHaveBeenCalledWith('checked'); expect(ready).toHaveBeenCalledWith(result);
    act(() => root.unmount()); root = createRoot(host);
    expect(api.discardImport).not.toHaveBeenCalled();
  });
  it('discards the pending approval when the review is cancelled', async () => {
    vi.spyOn(api, 'validateImport').mockResolvedValue(report);
    const close = vi.fn();
    await act(async () => root.render(<ImportReview file={file} kind="plan" onClose={close} onApply={vi.fn()} />));
    act(() => button("Cancel").click()); expect(close).toHaveBeenCalledOnce();
    act(() => root.unmount()); root = createRoot(host);
    expect(api.discardImport).toHaveBeenCalledWith('checked');
  });
});

it('explains that adopting the SVG unlocks the plan step', async () => {
  vi.spyOn(api, 'validateImport').mockResolvedValue({ ...report, kind: 'map' });
  await act(async () => root.render(<ImportReview file={file} kind="map" nextStep onClose={vi.fn()} onApply={vi.fn()} />));
  expect(host.textContent).toContain("Step 2 – Load Excel plan");
  expect(button("Import SVG · Continue to step 2")).toBeDefined();
});
