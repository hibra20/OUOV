import { useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import type { Plan, PlanNotice } from '../types';
import { noticeKey, reviewedNotices, reviewKey, saveReviewed } from '../notices';
import { showDay } from '../format';
import { Growing } from './Growing';

export function NoticeReview({ plan, state, onInspect }: { plan: Plan; state: string; onInspect: (hint: PlanNotice) => void }) {
  const key = useMemo(() => reviewKey(plan, state), [plan, state]);
  const [hints, setHints] = useState<PlanNotice[]>([]), [at, setAt] = useState(0);
  const [reviewed, setReviewed] = useState(() => reviewedNotices(key));
  const [busy, setBusy] = useState(true), [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let active = true; setBusy(true); setAt(0); setError(null); setReviewed(reviewedNotices(key));
    api.planNotices(state).then((r) => { if (active) setHints(r.hints); }).catch((e) => { if (active) setError(e.message); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [plan, state, key]);
  const jump = (index: number) => { setAt(index); onInspect(hints[index]); };
  const mark = (value: boolean) => {
    const next = new Set(reviewed), id = noticeKey(hints[at]);
    if (value) next.add(id); else next.delete(id);
    setReviewed(next); saveReviewed(key, next);
  };
  const done = hints.filter((h) => reviewed.has(noticeKey(h))).length;
  const current = hints[at];
  return <section className="notice-review" aria-label="Notice review">
    <h2>Full-plan review</h2>
    <p className="note">Opening a notice sets its date range and clears map filters. Reviewed means inspected here; it does not resolve a network conflict or alter MYOP records.</p>
    {busy ? <p role="status">Checking the full plan …</p> : error ? <p role="alert" className="missing">{error}</p> : <>
      <p>{hints.length} notices · {done} reviewed · {hints.length - done} remaining</p>
      {!current ? <p className="note">No notices in the full plan.</p> : <>
        <div className="notice-navigation"><button disabled={at === 0} onClick={() => jump(at - 1)}>Previous notice</button>
          <span>{at + 1} / {hints.length}</span><button disabled={at === hints.length - 1} onClick={() => jump(at + 1)}>Next notice</button></div>
        <article className="notice-current"><b>{current.message}</b>
          {current.start && <p>{showDay(current.start)}{current.end && current.end !== current.start ? ` – ${showDay(current.end)}` : ''}</p>}
          <small>{current.measure_ids.join(' · ')}</small>
          <div className="actions"><button onClick={() => onInspect(current)}>Show notice</button>
            <label className="check"><input type="checkbox" checked={reviewed.has(noticeKey(current))} onChange={(e) => mark(e.target.checked)} />Reviewed</label></div>
          <button onClick={() => { mark(true);
            for (let offset = 1; offset < hints.length; offset++) { const next = (at + offset) % hints.length;
              if (!reviewed.has(noticeKey(hints[next]))) { jump(next); break; } }
          }}>Review & next</button>
        </article>
        {done === hints.length && <p role="status">All notices have been reviewed.</p>}
        <ul className="cards"><Growing items={hints} resetKey={hints} render={(h, i) => <li className="card warn">
          <button aria-current={i === at ? 'true' : undefined} onClick={() => jump(i)}><span>{reviewed.has(noticeKey(h)) ? '✓ ' : ''}{h.message}</span></button>
        </li>} /></ul>
      </>}
    </>}
  </section>;
}
