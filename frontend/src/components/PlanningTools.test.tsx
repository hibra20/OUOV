import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { api } from '../api';
import { NoticeReview } from './NoticeReview';
import { ExportReview } from './ExportReview';
import { PlanComparison } from './PlanComparison';
import { noticeKey, reviewedNotices, reviewKey } from '../notices';
import type { Plan, PlanComparison as Comparison, PlanNotice } from '../types';
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const plan: Plan = { filename: 'plan.xlsx', imported_at: '2027-01-01', measures: [], projects: [], issues: [] };
const hints: PlanNotice[] = [0, 1].map((i) => ({ kind: 'overlap', message: `Overlap ${i}`, measure_ids: ['FS1', 'FS2'], element_ids: [`line${i}`], start: '2027-03-15', end: '2027-03-19' }));
let host: HTMLDivElement, root: Root;
beforeEach(() => {
  host = document.body.appendChild(document.createElement('div')); root = createRoot(host); localStorage.clear();
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); });
const button = (text: string) => [...host.querySelectorAll('button')].find((b) => b.textContent!.trim() === text)!;
it('navigates notices with precise dates, persists review marks and wraps to remaining notices', async () => {
  vi.spyOn(api, 'planNotices').mockResolvedValue({ hints, version: 1 }); const inspect = vi.fn();
  await act(async () => root.render(<NoticeReview plan={plan} state="myop" onInspect={inspect} />));
  act(() => button('Next notice').click()); expect(inspect).toHaveBeenLastCalledWith(hints[1]);
  act(() => button('Review & next').click()); expect(inspect).toHaveBeenLastCalledWith(hints[0]);
  expect(reviewedNotices(reviewKey(plan, 'myop')).has(noticeKey(hints[1]))).toBe(true);
  act(() => button('Review & next').click()); expect(host.textContent).toContain('All notices have been reviewed.');
});
it('shows notice-check failure and requires an explicit export of the saved state', async () => {
  vi.spyOn(api, 'planNotices').mockRejectedValue(new Error('Unavailable')); const exported = vi.fn().mockResolvedValue(undefined);
  const table = vi.fn();
  await act(async () => root.render(<ExportReview kind="plan" plan={plan} state="myop" unsaved={2} viewNotes={[]} onClose={vi.fn()}
    onExport={exported} onIssue={vi.fn()} onNotices={vi.fn()} onHistory={vi.fn()} onTable={table} />));
  expect(host.textContent).toContain('2 unapplied table changes'); expect(host.textContent).toContain('Check unavailable');
  expect(exported).not.toHaveBeenCalled(); act(() => button('Open table').click()); expect(table).toHaveBeenCalledOnce();
  await act(async () => button('Export without notice check').click()); expect(exported).toHaveBeenCalledOnce();
});
it('compares an archive read-only and exposes the selected change for map navigation', async () => {
  vi.spyOn(api, 'planVersions').mockResolvedValue([{ id: 'old.xlsx', name: 'Old plan', bytes: 42, saved_at: '2027-01-01' }]);
  const comparison: Comparison = { before: 'old.xlsx', after: 'plan.xlsx', planning_state: 'myop', notes: [], issues: [], version: 1,
    changes: [{ key: 'm1', id: 'FS1', kind: 'measure', change: 'removed', fields: ['start'], element_ids: ['line1'], before: { start: '2027-03-01', end: null, status: 'Confirmed', element_ids: ['line1'] }, after: null }] };
  const load = vi.spyOn(api, 'compareVersion').mockResolvedValue(comparison), inspect = vi.fn();
  function Harness() { return <PlanComparison plan={plan} state="myop" result={comparison} onResult={vi.fn()} onInspect={inspect} />; }
  await act(async () => root.render(<Harness />));
  act(() => { const select = host.querySelector('select')!; select.value = 'old.xlsx'; select.dispatchEvent(new Event('change', { bubbles: true })); });
  await act(async () => button('Compare archived plan').click()); expect(load).toHaveBeenCalledWith('old.xlsx', 'myop');
  act(() => host.querySelector<HTMLButtonElement>('.card button')!.click()); expect(inspect).toHaveBeenCalledWith(comparison.changes[0]);
});
