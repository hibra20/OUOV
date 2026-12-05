import { useEffect, useRef, useState, type ReactNode } from 'react';
import { dayNumber, showDay, showPeriod } from '../format';
import { currentEnd, currentStart, durationDays, fsKey, signed } from '../myop';
import type { DateChange, DiscussionEntry, DiscussionRequest, Meeting, Plan } from '../types';

export const ENTRY_LABELS: Record<DiscussionEntry['kind'], string> = {
  original: 'Ursprüngliche Meldung', proposal: 'Verschiebungsvorschlag', confirmed: 'Bestätigte Änderung',
  open: 'Offener Klärungsbedarf', comment: 'Kommentar',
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
      <button onClick={onClose} disabled={busy} aria-label="Dialog schließen">×</button></div>
    {children}
  </dialog>;
}

export function StartMeeting({ today, onStart, onClose }: {
  today: string; onStart: (meeting: Omit<Meeting, 'id' | 'ended_at'>) => Promise<void>; onClose: () => void;
}) {
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  return <MyopDialog title="MYOP-Besprechung starten" onClose={onClose} busy={busy}>
    <form onSubmit={async (e) => {
      e.preventDefault();
      const data = new FormData(e.currentTarget);
      setBusy(true); setError('');
      try { await onStart({ date: String(data.get('date')), title: String(data.get('title')).trim(),
        modified_by: String(data.get('author')).trim(), participants: String(data.get('participants')) }); }
      catch (err) { setError((err as Error).message); } finally { setBusy(false); }
    }}>
      <div className="myop-fields"><label>Besprechungsdatum<input name="date" type="date" defaultValue={today} required /></label>
        <label>Titel<input name="title" placeholder="MYOP Terminabstimmung" maxLength={200} required autoFocus /></label>
        <label>Bearbeiter<input name="author" required maxLength={200} autoComplete="name" /></label>
        <label>Teilnehmer (optional)<input name="participants" maxLength={4000} /></label></div>
      <p className="note">Bestätigte MYOP-Termine dokumentieren die Planungsabstimmung. Sie sind keine verbindliche betriebliche Freigabe.</p>
      {error && <p role="alert" className="missing">{error}</p>}
      <div className="actions"><button type="button" onClick={onClose} disabled={busy}>Abbrechen</button>
        <button className="primary" disabled={busy}>{busy ? 'Wird gestartet …' : 'Besprechung starten'}</button></div>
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
  return <MyopDialog title="Terminänderung prüfen" onClose={onClose} busy={busy}>
    <p className="note">{showDay(meeting.date)} · {meeting.title} · {meeting.modified_by}</p>
    <div className="myop-comparisons">{changes.map((c) => {
      const m = plan.measures.find((m) => fsKey(m) === c.fs_id)!;
      const from = currentStart(m), to = currentEnd(m)!;
      const delta = dayNumber(c.start) - dayNumber(from);
      const duration = Number((durationDays(c.start, c.end) - durationDays(from, to)).toFixed(6));
      return <div key={c.fs_id} className="myop-comparison"><b>{m.id}</b>
        <dl><dt>Bisher</dt><dd>{showPeriod(from, to)}</dd><dt>Neu</dt><dd>{showPeriod(c.start, c.end)}</dd>
          <dt>Verschiebung</dt><dd>{signed(delta)}</dd><dt>Dauer</dt><dd>{duration ? `${signed(duration)} · ` : 'Unverändert · '}{Number(durationDays(c.start, c.end).toFixed(2)).toLocaleString('de-DE')} Tage</dd></dl>
      </div>;
    })}</div>
    <label className="myop-field">Kommentar (optional)<textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={12000} rows={3} /></label>
    <p className="note">Erst „Änderung bestätigen“ übernimmt den Zeitraum. Ein gespeicherter Vorschlag ändert den Planungsstand nicht. Keine betriebliche Freigabe.</p>
    {error && <p role="alert" className="missing">{error}</p>}
    <div className="actions"><button onClick={onClose} disabled={busy}>Verwerfen</button>
      <button onClick={() => save('proposal')} disabled={busy}>Als Vorschlag protokollieren</button>
      <button className="primary" onClick={() => save('confirmed')} disabled={busy}>{busy ? 'Wird gespeichert …' : 'Änderung bestätigen'}</button></div>
  </MyopDialog>;
}

export function DiscussionTimeline({ entries, plan }: { entries: DiscussionEntry[]; plan: Plan }) {
  const names = new Map(plan.measures.map((m) => [fsKey(m), m.id]));
  return <ol className="discussion-timeline">{[...entries].sort((a, b) => a.meeting_date.localeCompare(b.meeting_date) || a.recorded_at.localeCompare(b.recorded_at)).map((e) =>
    <li key={e.id} className={`discussion-entry ${e.kind}`}>
      <div className="discussion-date"><time dateTime={e.meeting_date}>{showDay(e.meeting_date)}</time><span>{e.modified_by}</span></div>
      <strong>{ENTRY_LABELS[e.kind]}</strong><small>{e.fs_id ? names.get(e.fs_id) ?? e.fs_id : e.project_id}{e.revision > 0 ? ` · Revision ${e.revision}` : ''}</small>
      {e.previous_start && <div className="discussion-period"><span>Bisher</span>{showPeriod(e.previous_start, e.previous_end)}</div>}
      {e.new_start && <div className="discussion-period"><span>{e.kind === 'original' ? 'Gemeldet' : 'Neu'}</span>{showPeriod(e.new_start, e.new_end)}</div>}
      {e.previous_start && e.previous_end && e.new_start && e.new_end && <small>
        Verschiebung {signed(dayNumber(e.new_start) - dayNumber(e.previous_start))} · Daueränderung {signed(durationDays(e.new_start, e.new_end) - durationDays(e.previous_start, e.previous_end))}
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
    <div className="myop-stats"><span><b>{measures.size}</b>Freischaltungen</span>
      <span><b>{entries.filter((e) => e.kind === 'confirmed').length}</b>Terminänderungen</span>
      <span><b>{entries.filter((e) => e.comment).length}</b>Kommentare</span>
      <span><b>{entries.filter((e) => e.kind === 'open').length}</b>Offene Punkte</span></div>
    <p className="note">Betroffene Projekte: {projects.map((id) => plan.projects.find((p) => p.id === id)?.name ?? id).join(', ') || 'Keine'}</p>
    {!entries.length && <p className="note">In dieser Besprechung wurden noch keine Einträge protokolliert.</p>}
    <DiscussionTimeline entries={entries} plan={plan} />
    <p className="note">MYOP-Abstimmung ist keine verbindliche betriebliche Freigabe.</p>
    <div className="actions"><button onClick={onExport}>Summary und Historie als Excel exportieren</button><button className="primary" onClick={onClose}>Schließen</button></div>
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
    <label className="myop-field">Freischaltung oder Projekt<select value={target} onChange={(e) => setTarget(e.target.value)}>
      <option value="all">Gesamter Verlauf</option>
      <optgroup label="Freischaltungen">{plan.measures.filter((m) => m.type === 'FS').map((m) => <option key={fsKey(m)} value={`fs:${fsKey(m)}`}>{m.id} · {showDay(m.start)}</option>)}</optgroup>
      <optgroup label="Projekte">{plan.projects.map((p) => <option key={p.id} value={`project:${p.id}`}>{p.name}</option>)}</optgroup>
    </select></label>
    {measure && <div className="myop-comparison"><dl><dt>Gemeldet</dt><dd>{showPeriod(measure.start, measure.end)}</dd>
      <dt>MYOP</dt><dd>{showPeriod(currentStart(measure), currentEnd(measure))}</dd></dl><small>FS-ID: {fsKey(measure)}</small></div>}
    {meeting && target !== 'all' && <form className="myop-comment-form" onSubmit={async (e) => {
      e.preventDefault(); setBusy(true); setError('');
      try { await onSave({ meeting_id: meeting.id, fs_id: fs, project_id: project, kind, comment }); setComment(''); }
      catch (err) { setError((err as Error).message); } finally { setBusy(false); }
    }}><label className="myop-field">Eintrag<select value={kind} onChange={(e) => setKind(e.target.value as 'comment' | 'open')}>
        <option value="comment">Allgemeiner Kommentar</option><option value="open">Offener Klärungsbedarf</option></select></label>
      <label className="myop-field">Kommentar<textarea required value={comment} onChange={(e) => setComment(e.target.value)} rows={3} maxLength={12000} /></label>
      <button className="primary" disabled={busy || !comment.trim()}>Eintrag protokollieren</button>
      {error && <p role="alert" className="missing">{error}</p>}
    </form>}
    {!meeting && <p className="note">Starte eine MYOP-Besprechung, um Kommentare und offene Punkte zu erfassen.</p>}
    <DiscussionTimeline entries={entries} plan={plan} />
    {!entries.length && <p className="note">Noch keine Einträge.</p>}
    {!!plan.meetings?.length && <><h2>Besprechungen</h2><div className="myop-meetings">{[...plan.meetings].reverse().map((m) =>
      <button key={m.id} onClick={() => onSummary(m.id)}>{showDay(m.date)} · {m.title}<small>{m.ended_at ? 'Abgeschlossen' : 'Aktiv'} · Summary öffnen</small></button>)}</div></>}
  </div>;
}
