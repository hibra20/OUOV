import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError } from './api';
import { App } from './App';
import { ImportReview } from './components/ImportReview';
import type { ImportReport, Issue } from './types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement, root: Root;
beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('gridhorizon.tour.v1', '1');
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  vi.stubGlobal('ResizeObserver', undefined);
  host = document.body.appendChild(document.createElement('div'));
  root = createRoot(host);
  vi.spyOn(api, 'discardImport').mockResolvedValue();
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const button = (text: string) => [...host.querySelectorAll('button')].find((b) => b.textContent!.trim().startsWith(text));
const issue = (over: Partial<Issue>): Issue => ({ severity: 'error', sheet: 'Measures', row: 5, column: 'Start', message: 'x',
  kind: null, reference: null, entry: null, cell: null, line: null, found: null, expected: null, fix: null, ...over });
const refused = (issues: Issue[]): ImportReport => ({ id: null, kind: 'plan', filename: 'p.xlsx', valid: false,
  errors: issues.filter((i) => i.severity === 'error').length, warnings: issues.filter((i) => i.severity === 'warning').length,
  checks: [{ label: 'Datenabgleich', state: 'failed', detail: "Errors" }], issues, summary: [] });
const review = (kind: 'map' | 'plan' = 'plan') => act(async () => root.render(
  <ImportReview file={new File(['x'], kind === 'map' ? 'k.svg' : 'p.xlsx')} kind={kind} onClose={vi.fn()} onApply={vi.fn()} />));

describe('why a file is refused', () => {
  it('states the first reason up front, with place, content, expectation and remedy', async () => {
    vi.spyOn(api, 'validateImport').mockResolvedValue(refused([
      issue({ message: "'soon' is not a date.", cell: 'E5', found: 'soon', expected: 'A date, e.g. 01.03.2027', fix: 'Enter it as a date.' }),
      issue({ severity: 'warning', row: 9, message: 'No status.' }),
    ]));
    await review();
    const reason = host.querySelector('.validation-reason')!.textContent!;
    expect(reason).toContain("'soon' is not a date.");
    expect(reason).toContain("Cell E5");
    const entry = host.querySelector('.issue-list li')!.textContent!;
    for (const part of ['Measures', "Row 5", "Cell E5", 'Start', "Found", 'soon', "Expected", '01.03.2027', "Remedy", 'Enter it as a date.'])
      expect(entry).toContain(part);
  });

  it('names the line of a map file', async () => {
    vi.spyOn(api, 'validateImport').mockResolvedValue(refused([issue({ sheet: "Network map", row: null, column: null, line: 34, reference: 'UA-1', message: 'duplicate id' })]));
    await review('map');
    expect(host.querySelector('.issue-list li')!.textContent).toContain("SVG line 34");
    expect(host.querySelector('.issue-list li')!.textContent).toContain('UA-1');
    expect(button("View structure as a graph")).toBeDefined();
  });

  it('keeps every entry reachable: further ones are shown on request, and they can be searched', async () => {
    const many = Array.from({ length: 450 }, (_, n) => issue({ row: n + 2, message: `Error number ${n}` }));
    vi.spyOn(api, 'validateImport').mockResolvedValue(refused(many));
    await review();
    const shown = () => host.querySelectorAll('.issue-list li').length;
    expect(shown()).toBe(200);
    await act(async () => button("More")!.click());
    expect(shown()).toBe(400);
    const search = host.querySelector<HTMLInputElement>('input[type=search]')!;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(search, 'number 449');
      search.dispatchEvent(new Event('input', { bubbles: true }));
    });
    expect(shown()).toBe(1);
  });

  it('copies the whole report as text', async () => {
    const write = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal('navigator', { clipboard: { writeText: write } });
    vi.spyOn(api, 'validateImport').mockResolvedValue(refused([issue({ message: 'End before start', cell: 'F5', fix: 'correct it' })]));
    await review();
    await act(async () => button("Copy report")!.click());
    expect(write.mock.calls[0][0]).toContain("Cell F5");
    expect(write.mock.calls[0][0]).toContain('correct it');
  });

  it('does not blame the file when it could not be checked at all', async () => {
    vi.spyOn(api, 'validateImport').mockRejectedValue(new ApiError(500, "Unexpected program error (OSError: full)."));
    await review();
    expect(host.textContent).toContain("Validation unavailable");
    expect(host.textContent).toContain('OSError: full');
    expect(host.textContent).toContain("The file was not validated");
    expect(host.textContent).not.toContain("Please correct the data");
  });
});

describe('a page without a session', () => {
  it('says so at once instead of offering uploads that cannot work', async () => {
    vi.spyOn(api, 'meta').mockRejectedValue(new ApiError(401, "This page is not connected to the running GridHorizon."));
    await act(async () => root.render(<App />));
    expect(host.querySelector('[role=alert]')!.textContent).toContain("not connected to the running GridHorizon");
    expect(host.textContent).toContain("Ctrl+C");
    expect(host.querySelector('input[type=file]')).toBeNull();
  });

  it('is noticed at any later request', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ detail: 'Session not valid' }), { status: 401 }));
    const lost = vi.fn();
    const { onSessionLost } = await import('./api');
    const stop = onSessionLost(lost);
    await expect(api.plan()).rejects.toThrow('Session not valid');
    expect(lost).toHaveBeenCalledWith('Session not valid');
    stop();
  });

  it('is told apart from a program that no longer answers', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'));
    await expect(api.plan()).rejects.toThrow(/is not responding/);
  });
});
