import { useEffect, useRef, useState, type ReactNode } from 'react';
import { dayNumber, showDay, showPeriod } from '../format';
import { currentEnd, currentStart, durationDays, fsKey, signed } from '../myop';
import type { DateChange, DiscussionEntry, DiscussionRequest, Meeting, Plan } from '../types';

export const ENTRY_LABELS: Record<DiscussionEntry['kind'], string> = {
  original: "Original report", proposal: "Schedule proposal", confirmed: "Confirmed change",
  open: "Open issue", comment: "Comment",
};

export function MyopDialog({ title, children, onClose, busy = false, className }: {
  title: string; children: ReactNode; onClose: () => void; busy?: boolean; className?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  return <dialog ref={dialog} className={`dialog myop-dialog${className ? ` ${className}` : ''}`} aria-labelledby="myop-dialog-title"
    onCancel={(e) => { e.preventDefault(); if (!busy) onClose(); }}>
    <div className="myop-dialog-head"><h2 id="myop-dialog-title">{title}</h2>
      <button onClick={onClose} disabled={busy} aria-label="Close dialog">×</button></div>
    {children}
  </dialog>;
}

export function StartMeeting({ today, onStart, onClose }: {
  today: string; onStart: (meeting: Omit<Meeting, 'id' | 'ended_at'>) => Promise<void>; onClose: () => void;
}) {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  return <MyopDialog title="Start MYOP meeting" onClose={onClose} busy={busy}>
    <form onSubmit={async (e) => {
      e.preventDefault();
      const data = new FormData(e.currentTarget);
      setBusy(true); setError('');
      try { await onStart({ date: String(data.get('date')), title: String(data.get('title')).trim(),
        modified_by: String(data.get('author')).trim(), participants: String(data.get('participants')) }); }
      catch (err) { setError((err as Error).message); } finally { setBusy(false); }
    }}>
      <div className="myop-fields"><label>Meeting date<input name="date" type="date" defaultValue={today} required /></label>
        <label>Title<input name="title" placeholder="MYOP schedule coordination" maxLength={200} required autoFocus /></label>
        <label>Modified by<input name="author" required maxLength={200} autoComplete="name" /></label>
        <label>Participants (optional)<input name="participants" maxLength={4000} /></label></div>
      <p className="note">Confirmed MYOP dates record planning coordination. They do not constitute operational authorisation.</p>
      {error && <p role="alert" className="missing">{error}</p>}
      <div className="actions"><button type="button" onClick={onClose} disabled={busy}>Cancel</button>
        <button className="primary" disabled={busy}>{busy ? "Starting …" : "Start meeting"}</button></div>
    </form>
  </MyopDialog>;
}

export function ConfirmChange({ plan, changes, meeting, onSave, onClose }: {
  plan: Plan; changes: DateChange[]; meeting: Meeting; onSave: (request: DiscussionRequest) => Promise<void>; onClose: () => void;
}) {
  const [comment, setComment] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const save = async (kind: 'confirmed' | 'proposal') => {
    setBusy(true); setError('');
    try { await onSave({ meeting_id: meeting.id, kind, comment, changes }); onClose(); }
    catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  };
  return <MyopDialog title="Review schedule change" onClose={onClose} busy={busy}>
    <p className="note">{showDay(meeting.date)} · {meeting.title} · {meeting.modified_by}</p>
    <div className="myop-comparisons">{changes.map((c) => {
      const m = plan.measures.find((m) => fsKey(m) === c.fs_id)!;
      const from = currentStart(m), to = currentEnd(m)!;
      const delta = dayNumber(c.start) - dayNumber(from);
      const duration = Number((durationDays(c.start, c.end) - durationDays(from, to)).toFixed(6));
      return <div key={c.fs_id} className="myop-comparison"><b>{m.id}</b>
        <dl><dt>Previous</dt><dd>{showPeriod(from, to)}</dd><dt>New</dt><dd>{showPeriod(c.start, c.end)}</dd>
          <dt>Shift</dt><dd>{signed(delta)}</dd><dt>Duration</dt><dd>{duration ? `${signed(duration)} · ` : "Unchanged · "}{Number(durationDays(c.start, c.end).toFixed(2)).toLocaleString("en-GB")} days</dd></dl>
      </div>;
    })}</div>
    <label className="myop-field">Comment (optional)<textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={12000} rows={3} /></label>
    <p className="note">Only “Confirm change” applies the dates. A saved proposal does not change the planning schedule. This is not operational authorisation.</p>
    {error && <p role="alert" className="missing">{error}</p>}
    <div className="actions"><button onClick={onClose} disabled={busy}>Discard</button>
      <button onClick={() => save('proposal')} disabled={busy}>Record as proposal</button>
      <button className="primary" onClick={() => save('confirmed')} disabled={busy}>{busy ? "Saving …" : "Confirm change"}</button></div>
  </MyopDialog>;
}

export function DiscussionTimeline({ entries, plan }: { entries: DiscussionEntry[]; plan: Plan }) {
  const names = new Map(plan.measures.map((m) => [fsKey(m), m.id]));
  return <ol className="discussion-timeline">{[...entries].sort((a, b) => a.meeting_date.localeCompare(b.meeting_date) || a.recorded_at.localeCompare(b.recorded_at)).map((e) =>
    <li key={e.id} className={`discussion-entry ${e.kind}`}>
      <div className="discussion-date"><time dateTime={e.meeting_date}>{showDay(e.meeting_date)}</time><span>{e.modified_by}</span></div>
      <strong>{ENTRY_LABELS[e.kind]}</strong><small>{e.fs_id ? names.get(e.fs_id) ?? e.fs_id : e.project_id}{e.revision > 0 ? ` · Revision ${e.revision}` : ''}</small>
      {e.previous_start && <div className="discussion-period"><span>Previous</span>{showPeriod(e.previous_start, e.previous_end)}</div>}
      {e.new_start && <div className="discussion-period"><span>{e.kind === 'original' ? "Reported" : "New"}</span>{showPeriod(e.new_start, e.new_end)}</div>}
      {e.previous_start && e.previous_end && e.new_start && e.new_end && <small>
        Shift {signed(dayNumber(e.new_start) - dayNumber(e.previous_start))} · Duration change {signed(durationDays(e.new_start, e.new_end) - durationDays(e.previous_start, e.previous_end))}
      </small>}
      {e.comment && <p>{e.comment}</p>}
    </li>)}</ol>;
}

export function MeetingSummary({ plan, meeting, onClose, onExport }: {
  plan: Plan; meeting: Meeting; onClose: () => void; onExport: () => void;
}) {
  const entries = (plan.discussion_history ?? []).filter((e) => e.meeting_id === meeting.id);
  const measures = new Set(entries.map((e) => e.fs_id).filter(Boolean));
  const projects = [...new Set(entries.map((e) => e.project_id).filter(Boolean))];
  return <MyopDialog title="MYOP Meeting Summary" onClose={onClose}>
    <h3>{meeting.title}</h3><p className="note">{showDay(meeting.date)} · {meeting.modified_by}{meeting.participants && ` · ${meeting.participants}`}</p>
    <div className="myop-stats"><span><b>{measures.size}</b>Outages</span>
      <span><b>{entries.filter((e) => e.kind === 'confirmed').length}</b>Schedule changes</span>
      <span><b>{entries.filter((e) => e.comment).length}</b>Comments</span>
      <span><b>{entries.filter((e) => e.kind === 'open').length}</b>Open issues</span></div>
    <p className="note">Affected projects: {projects.map((id) => plan.projects.find((p) => p.id === id)?.name ?? id).join(', ') || "None"}</p>
    {!entries.length && <p className="note">No entries have been recorded in this meeting yet.</p>}
    <DiscussionTimeline entries={entries} plan={plan} />
    <p className="note">MYOP coordination does not constitute operational authorisation.</p>
    <div className="actions"><button onClick={onExport}>Export summary and history as Excel</button><button className="primary" onClick={onClose}>Close</button></div>
  </MyopDialog>;
}

export function DiscussionPanel({ plan, initialFs, onSave, onSummary }: {
  plan: Plan; initialFs: string | null; onSave: (request: DiscussionRequest) => Promise<void>; onSummary: (id: string) => void;
}) {
  const [target, setTarget] = useState(initialFs ? `fs:${initialFs}` : 'all');
  const [comment, setComment] = useState(''), [kind, setKind] = useState<'comment' | 'open'>('comment');
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  useEffect(() => { if (initialFs) setTarget(`fs:${initialFs}`); }, [initialFs]);
  const meeting = plan.meetings?.find((m) => !m.ended_at);
  const fs = target.startsWith('fs:') ? target.slice(3) : undefined;
  const project = target.startsWith('project:') ? target.slice(8) : undefined;
  const measure = plan.measures.find((m) => fsKey(m) === fs);
  const entries = (plan.discussion_history ?? []).filter((e) => target === 'all' || (fs ? e.fs_id === fs : e.project_id === project));
  return <div className="myop-discussion">
    <h2>MYOP Discussion History</h2>
    <label className="myop-field">Outage or project<select value={target} onChange={(e) => setTarget(e.target.value)}>
      <option value="all">Full history</option>
      <optgroup label="Outages">{plan.measures.filter((m) => m.type === 'FS').map((m) => <option key={fsKey(m)} value={`fs:${fsKey(m)}`}>{m.id} · {showDay(m.start)}</option>)}</optgroup>
      <optgroup label="Projects">{plan.projects.map((p) => <option key={p.id} value={`project:${p.id}`}>{p.name}</option>)}</optgroup>
    </select></label>
    {measure && <div className="myop-comparison"><dl><dt>Reported</dt><dd>{showPeriod(measure.start, measure.end)}</dd>
      <dt>MYOP</dt><dd>{showPeriod(currentStart(measure), currentEnd(measure))}</dd></dl><small>FS-ID: {fsKey(measure)}</small></div>}
    {meeting && target !== 'all' && <form className="myop-comment-form" onSubmit={async (e) => {
      e.preventDefault(); setBusy(true); setError('');
      try { await onSave({ meeting_id: meeting.id, fs_id: fs, project_id: project, kind, comment }); setComment(''); }
      catch (err) { setError((err as Error).message); } finally { setBusy(false); }
    }}><label className="myop-field">Entry<select value={kind} onChange={(e) => setKind(e.target.value as 'comment' | 'open')}>
        <option value="comment">General comment</option><option value="open">Open issue</option></select></label>
      <label className="myop-field">Comment<textarea required value={comment} onChange={(e) => setComment(e.target.value)} rows={3} maxLength={12000} /></label>
      <button className="primary" disabled={busy || !comment.trim()}>Record entry</button>
      {error && <p role="alert" className="missing">{error}</p>}
    </form>}
    {!meeting && <p className="note">Start a MYOP meeting to record comments and open issues.</p>}
    <DiscussionTimeline entries={entries} plan={plan} />
    {!entries.length && <p className="note">No entries yet.</p>}
    {!!plan.meetings?.length && <><h2>Meetings</h2><div className="myop-meetings">{[...plan.meetings].reverse().map((m) =>
      <button key={m.id} onClick={() => onSummary(m.id)}>{showDay(m.date)} · {m.title}<small>{m.ended_at ? "Completed" : "Active"} · Open summary</small></button>)}</div></>}
  </div>;
}
