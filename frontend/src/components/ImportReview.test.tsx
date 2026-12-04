import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { beforeEach, afterEach, describe, it, expect, vi } from 'vitest';
import { api } from '../api';
import { ImportReview } from './ImportReview';
import type { ImportReport } from '../types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const file = new File(['data'], 'SharePoint.xlsx');
const report: ImportReport = { id: 'checked', kind: 'plan', filename: file.name, valid: true, errors: 0, warnings: 0,
  checks: [{ label: 'Datenabgleich', state: 'passed', detail: 'Alle Daten in Ordnung' }], issues: [], summary: ['8 Maßnahmen'] };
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
    expect(button('Validierte Daten öffnen')).toBeUndefined();
    await act(async () => finish(report));
    expect(host.textContent).toContain('Alle Daten in Ordnung');
    expect(button('Validierte Daten öffnen')).toBeDefined();
    expect(apply).not.toHaveBeenCalled();
  });
  it('shows row errors and blocks application of invalid files', async () => {
    vi.spyOn(api, 'validateImport').mockResolvedValue({ ...report, id: null, valid: false, errors: 1,
      checks: [{ label: 'Datenabgleich', state: 'failed', detail: '1 Fehler' }],
      issues: [{ severity: 'error', sheet: 'Massnahmen', row: 5, column: 'Ende', message: 'Ende liegt vor Beginn.', kind: null, reference: null, entry: null }] });
    const apply = vi.spyOn(api, 'applyImport');
    await act(async () => root.render(<ImportReview file={file} kind="plan" onClose={vi.fn()} onApply={vi.fn()} />));
    expect(host.textContent).toContain('Zeile 5'); expect(host.textContent).toContain('Ende liegt vor Beginn.');
    expect(button('Validierte Daten öffnen')).toBeUndefined(); expect(apply).not.toHaveBeenCalled();
  });
  it('applies only the checked token after an explicit click', async () => {
    vi.spyOn(api, 'validateImport').mockResolvedValue(report);
    const result = { kind: 'plan' as const, map: {} as never, plan: null };
    const apply = vi.spyOn(api, 'applyImport').mockResolvedValue(result), ready = vi.fn();
    await act(async () => root.render(<ImportReview file={file} kind="plan" onClose={vi.fn()} onApply={ready} />));
    await act(async () => button('Validierte Daten öffnen').click());
    expect(apply).toHaveBeenCalledWith('checked'); expect(ready).toHaveBeenCalledWith(result);
    act(() => root.unmount()); root = createRoot(host);
    expect(api.discardImport).not.toHaveBeenCalled();
  });
  it('discards the pending approval when the review is cancelled', async () => {
    vi.spyOn(api, 'validateImport').mockResolvedValue(report);
    const close = vi.fn();
    await act(async () => root.render(<ImportReview file={file} kind="plan" onClose={close} onApply={vi.fn()} />));
    act(() => button('Abbrechen').click()); expect(close).toHaveBeenCalledOnce();
    act(() => root.unmount()); root = createRoot(host);
    expect(api.discardImport).toHaveBeenCalledWith('checked');
  });
});

it('explains that adopting the SVG unlocks the plan step', async () => {
  vi.spyOn(api, 'validateImport').mockResolvedValue({ ...report, kind: 'map' });
  await act(async () => root.render(<ImportReview file={file} kind="map" nextStep onClose={vi.fn()} onApply={vi.fn()} />));
  expect(host.textContent).toContain('Schritt 2 – Excel-Plan laden');
  expect(button('SVG übernehmen · Weiter zu Schritt 2')).toBeDefined();
});
