import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ConfirmChange } from './Myop';
import { MyopBar } from './MyopBar';
import type { Measure, Plan } from '../types';

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const m: Measure = { id: 'FS-1', fs_id: 'one', type: 'FS', status: 'Confirmed', start: '2027-03-01T07:00:00+01:00', end: '2027-03-05T18:00:00+01:00',
  project_id: null, tso: null, reason: null, responsible: null, comment: null, targets: [], revision: 0 };
const second = { ...m, id: 'FS-2', fs_id: 'two' };
const meeting = { id: 'meeting', date: '2027-02-01', title: 'Abstimmung', participants: '', modified_by: 'Anna', ended_at: null };
const plan: Plan = { filename: 'plan.xlsx', imported_at: '2027-01-01', measures: [m, second], projects: [], issues: [] };
let root: Root, host: HTMLDivElement;
beforeEach(() => {
  host = document.body.appendChild(document.createElement('div')); root = createRoot(host);
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  HTMLElement.prototype.setPointerCapture = vi.fn();
});
afterEach(() => { act(() => root.unmount()); host.remove(); vi.restoreAllMocks(); });
const button = (text: string) => [...host.querySelectorAll('button')].find((b) => b.textContent === text)!;
function pointer(node: Element, type: string, x: number) {
  const event = new MouseEvent(type, { bubbles: true, clientX: x, button: 0 });
  Object.defineProperty(event, 'pointerId', { value: 1 });
  act(() => node.dispatchEvent(event));
}
const from = Date.UTC(2027, 2, 1) / 86400000;

describe('MYOP interaction', () => {
  it('previews group movement and proposes it only on release', () => {
    const preview = vi.fn(), change = vi.fn();
    act(() => root.render(<div className="tl-track"><MyopBar measure={m} group={[m, second]} range={[from, from + 30]} color="#ff9900" onPreview={preview} onChange={change} onPick={vi.fn()} onSelect={vi.fn()} /></div>));
    vi.spyOn(host.querySelector('.tl-track')!, 'getBoundingClientRect').mockReturnValue({ width: 600 } as DOMRect);
    const move = host.querySelector('.myop-move')!;
    pointer(move, 'pointerdown', 100); pointer(move, 'pointermove', 260);
    expect(change).not.toHaveBeenCalled();
    expect(preview.mock.calls.at(-1)![0]).toHaveLength(2);
    pointer(move, 'pointerup', 260);
    expect(change.mock.calls[0][0]).toEqual([
      { fs_id: 'one', revision: 0, start: '2027-03-09T07:00:00+01:00', end: '2027-03-13T18:00:00+01:00' },
      { fs_id: 'two', revision: 0, start: '2027-03-09T07:00:00+01:00', end: '2027-03-13T18:00:00+01:00' },
    ]);
    expect(m.start).toBe('2027-03-01T07:00:00+01:00');
  });
  it('cancels a resize without proposing or persisting anything', () => {
    const preview = vi.fn(), change = vi.fn();
    act(() => root.render(<div className="tl-track"><MyopBar measure={m} group={[m]} range={[from, from + 30]} color="#ff9900" onPreview={preview} onChange={change} onPick={vi.fn()} onSelect={vi.fn()} /></div>));
    vi.spyOn(host.querySelector('.tl-track')!, 'getBoundingClientRect').mockReturnValue({ width: 600 } as DOMRect);
    const end = host.querySelector('.myop-resize.end')!;
    pointer(end, 'pointerdown', 100); pointer(end, 'pointermove', 140); pointer(end, 'pointercancel', 140);
    expect(change).not.toHaveBeenCalled(); expect(preview).toHaveBeenLastCalledWith([]);
  });
  it('shows before/after, shift and duration; discarding never calls save', () => {
    const save = vi.fn(), close = vi.fn();
    act(() => root.render(<ConfirmChange plan={plan} meeting={meeting} changes={[{ fs_id: 'one', revision: 0, start: '2027-03-09T07:00:00+01:00', end: '2027-03-13T18:00:00+01:00' }]} onSave={save} onClose={close} />));
    expect(host.textContent).toContain('+8 Tage'); expect(host.textContent).toContain('Unverändert');
    expect(host.textContent).toContain('01.03.2027'); expect(host.textContent).toContain('09.03.2027');
    act(() => button('Verwerfen').click()); expect(close).toHaveBeenCalledOnce(); expect(save).not.toHaveBeenCalled();
  });
  it('retains the dialog and reports a failed save', async () => {
    const close = vi.fn(), save = vi.fn().mockRejectedValue(new Error('Plan wurde geändert'));
    act(() => root.render(<ConfirmChange plan={plan} meeting={meeting} changes={[{ fs_id: 'one', revision: 0, start: '2027-03-09T07:00:00+01:00', end: '2027-03-13T18:00:00+01:00' }]} onSave={save} onClose={close} />));
    await act(async () => button('Änderung bestätigen').click());
    expect(host.querySelector('[role=alert]')!.textContent).toBe('Plan wurde geändert'); expect(close).not.toHaveBeenCalled();
  });
});
