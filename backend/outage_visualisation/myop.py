"""Append-only meeting records and atomic planning changes."""
from datetime import date, datetime
from typing import Literal, Optional
from uuid import uuid4, uuid5, NAMESPACE_URL

from pydantic import BaseModel, Field

from .model import DiscussionEntry, Meeting, Plan, TIMEZONE


class MeetingRequest(BaseModel):
    date: date
    title: str = Field(min_length=1, max_length=200)
    participants: str = Field(default="", max_length=4000)
    modified_by: str = Field(min_length=1, max_length=200)


class DateChange(BaseModel):
    fs_id: str
    revision: int
    start: datetime
    end: datetime


class DiscussionRequest(BaseModel):
    meeting_id: str
    kind: Literal["confirmed", "proposal", "open", "comment"] = "confirmed"
    comment: str = Field(default="", max_length=12000)
    changes: list[DateChange] = Field(default_factory=list)
    fs_id: Optional[str] = None
    project_id: Optional[str] = None


def _lines(text: str) -> str:
    """As a workbook gives the text back: trimmed, with plain line ends."""
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def initialize(plan: Plan) -> None:
    seen = set()
    for m in plan.measures:
        if not m.fs_id:
            signature = f"{m.id}|{m.status}|{m.start.isoformat()}|{m.end}|{m.project_id}"
            m.fs_id = str(uuid5(NAMESPACE_URL, signature))
        if m.fs_id in seen:
            raise ValueError(f"FS ID {m.fs_id} is used more than once.")
        seen.add(m.fs_id)
    originals = {h.fs_id or f"project:{h.project_id}" for h in plan.discussion_history if h.kind == "original"}
    for m in plan.measures:
        if m.type == "FS" and m.fs_id not in originals:
            plan.discussion_history.append(DiscussionEntry(
                id=str(uuid5(NAMESPACE_URL, f"original:{m.fs_id}")), fs_id=m.fs_id, project_id=m.project_id,
                meeting_date=plan.imported_at.date(), recorded_at=plan.imported_at,
                modified_by=m.responsible or "Excel-Import", kind="original", new_start=m.start,
                new_end=m.end, comment=m.comment or "Original report"))
    for p in plan.projects:
        if f"project:{p.id}" not in originals:
            plan.discussion_history.append(DiscussionEntry(
                id=str(uuid5(NAMESPACE_URL, f"original:project:{p.id}")), project_id=p.id,
                meeting_date=plan.imported_at.date(), recorded_at=plan.imported_at,
                modified_by="Excel-Import", kind="original", new_start=p.start, new_end=p.end,
                comment="Original project report"))


def has_records(plan: Plan) -> bool:
    """Whether the plan holds more than its import."""
    return (bool(plan.meetings) or any(e.kind != "original" for e in plan.discussion_history)
            or any(m.revision for m in plan.measures))


def active_meeting(plan: Plan, identifier: str) -> Meeting:
    meeting = next((m for m in plan.meetings if m.id == identifier), None)
    if meeting is None or meeting.ended_at is not None:
        raise ValueError("The meeting is not active. Please reload the plan.")
    return meeting


def start_meeting(plan: Plan, request: MeetingRequest) -> None:
    if any(m.ended_at is None for m in plan.meetings):
        raise ValueError("A MYOP meeting is already running.")
    if not request.title.strip() or not request.modified_by.strip():
        raise ValueError("A title and an editor are required.")
    given = {k: _lines(v) if isinstance(v, str) else v for k, v in request.model_dump().items()}
    plan.meetings.append(Meeting(id=str(uuid4()), **given))


def discuss(plan: Plan, request: DiscussionRequest) -> None:
    meeting = active_meeting(plan, request.meeting_id)
    measures = {m.fs_id: m for m in plan.measures}
    if not request.changes and not request.comment.strip():
        raise ValueError("Please add a comment.")
    if request.changes and request.kind not in ("confirmed", "proposal"):
        raise ValueError("Date changes need a confirmation or a proposal.")
    if not request.changes:
        if request.fs_id not in measures and request.project_id not in {p.id for p in plan.projects}:
            raise ValueError("An outage or a project is missing.")
        if request.kind not in ("comment", "open"):
            raise ValueError("Without a date change, only a comment or an open point is possible.")
    if len({c.fs_id for c in request.changes}) != len(request.changes):
        raise ValueError("An FS ID may appear only once per change.")
    # Validate the complete batch before changing any measure.
    normalized = []
    for c in request.changes:
        m = measures.get(c.fs_id)
        if m is None or m.type != "FS":
            raise ValueError("Unknown outage.")
        if m.revision != c.revision:
            raise ValueError("The plan has changed in the meantime. Please reload and check again.")
        if c.start.tzinfo is None or c.end.tzinfo is None:
            raise ValueError("Dates need a time zone.")
        start, end = c.start.astimezone(TIMEZONE), c.end.astimezone(TIMEZONE)
        if end < start:
            raise ValueError("The end is before the start.")
        if start == (m.myop_start or m.start) and end == (m.myop_end or m.end):
            raise ValueError("The period is unchanged.")
        normalized.append((m, start, end))
    now = datetime.now(TIMEZONE)
    for m, start, end in normalized:
        revision = m.revision + (request.kind == "confirmed")
        plan.discussion_history.append(DiscussionEntry(
            id=str(uuid4()), fs_id=m.fs_id, project_id=m.project_id, meeting_id=meeting.id,
            meeting_date=meeting.date, recorded_at=now, modified_by=meeting.modified_by, kind=request.kind,
            previous_start=m.myop_start or m.start, previous_end=m.myop_end or m.end,
            new_start=start, new_end=end, comment=_lines(request.comment), revision=revision))
        if request.kind == "confirmed":
            m.myop_start, m.myop_end, m.revision = start, end, revision
            m.myop_status = "Discussed in MYOP"
    if not normalized:
        m = measures.get(request.fs_id)
        project = next((p for p in plan.projects if p.id == request.project_id), None)
        start = (m.myop_start or m.start) if m else project.start
        end = (m.myop_end or m.end) if m else project.end
        plan.discussion_history.append(DiscussionEntry(
            id=str(uuid4()), fs_id=m.fs_id if m else None, project_id=m.project_id if m else request.project_id,
            meeting_id=meeting.id, meeting_date=meeting.date, recorded_at=now,
            modified_by=meeting.modified_by, kind=request.kind, comment=_lines(request.comment),
            previous_start=start, previous_end=end, new_start=start, new_end=end,
            revision=m.revision if m else 0))


def same_plan(incoming: Plan, previous: Plan) -> bool:
    """Whether two workbooks are states of one plan: they share an outage, not merely the
    name of a project. Plans without measures have to list the same projects."""
    if incoming.measures or previous.measures:
        return bool({m.fs_id for m in incoming.measures} & {m.fs_id for m in previous.measures})
    return {p.id for p in incoming.projects} == {p.id for p in previous.projects}


def merge_existing(incoming: Plan, previous: Plan) -> None:
    """Keep the known audit trail when an older workbook of the same plan is imported."""
    if not same_plan(incoming, previous):
        return  # nothing of one plan goes into the file of another
    old_measures = {m.fs_id: m for m in previous.measures}
    fs_ids = {m.fs_id for m in incoming.measures}
    project_ids = {p.id for p in incoming.projects}
    for m in incoming.measures:
        old = old_measures.get(m.fs_id)
        if old is None:
            continue
        if (m.id, m.type, m.start, m.end) != (old.id, old.type, old.start, old.end):
            raise ValueError(f"The original report of {m.id} was changed under the same FS ID.")
        if m.revision == old.revision and (m.myop_start, m.myop_end) != (old.myop_start, old.myop_end):
            raise ValueError(f"Conflicting MYOP dates in revision {m.revision} of {m.id}.")
        if old.revision > m.revision:
            m.myop_start, m.myop_end = old.myop_start, old.myop_end
            m.myop_status, m.revision = old.myop_status, old.revision
    recorded = {e.id: e for e in previous.discussion_history}
    ended = {m.id: m for m in previous.meetings if m.ended_at is not None}
    for event in incoming.discussion_history:
        # by content, not by id alone: the id of an entry that is not kept is free to reuse
        old = recorded.get(event.id)
        if old is not None and old != event and not old.kind == event.kind == "original":
            raise ValueError(f"History entry {event.id} was changed. The existing entry is kept.")
        if old is None and event.meeting_id in ended:
            raise ValueError(f"The file adds entries to a meeting that has ended "
                             f"(“{ended[event.meeting_id].title}”).")
    kept = [e for e in previous.discussion_history if e.fs_id in fs_ids or e.project_id in project_ids]
    known = {e.id: e for e in kept}
    for event in incoming.discussion_history:
        if event.id not in known:
            kept.append(event)
            known[event.id] = event
    incoming.discussion_history = kept
    # meetings of this plan: those with an entry that is kept, and those without any entry
    used = {e.meeting_id for e in previous.discussion_history if e.meeting_id}
    needed = {e.meeting_id for e in kept if e.meeting_id}
    meetings = {m.id: m for m in incoming.meetings}
    for old in previous.meetings:
        found = meetings.get(old.id)
        if found and found.model_dump(exclude={'ended_at'}) != old.model_dump(exclude={'ended_at'}):
            raise ValueError(f"Conflicting meeting data for {old.title}.")
        if found is None and old.id not in needed and old.id in used:
            continue
        if found is None or old.ended_at is not None:
            meetings[old.id] = old.model_copy(deep=True)
    incoming.meetings = list(meetings.values())
    if sum(m.ended_at is None for m in incoming.meetings) > 1:
        raise ValueError("The import would create several active MYOP meetings.")
    if not incoming.row_order and previous.row_order:
        incoming.row_order = [i for i in previous.row_order if i in fs_ids]
        listed = set(incoming.row_order)
        incoming.row_order.extend(m.fs_id for m in incoming.measures if m.fs_id not in listed)


def check_records(plan: Plan) -> None:
    """What an imported plan claims about meetings and agreed dates has to be backed by its
    own records, as everything written by this program is."""
    meetings = {m.id: m for m in plan.meetings}
    for e in plan.discussion_history:
        if not e.meeting_id:
            continue
        meeting = meetings.get(e.meeting_id)
        if meeting is None:
            raise ValueError(f"History entry {e.id} refers to an unknown meeting.")
        late = meeting.ended_at is not None and e.recorded_at > meeting.ended_at
        if (e.meeting_date, e.modified_by) != (meeting.date, meeting.modified_by) or late:
            raise ValueError(f"History entry {e.id} does not fit the meeting “{meeting.title}” "
                             "(date, editor or time).")
    confirmed = {(e.fs_id, e.revision, e.new_start, e.new_end)
                 for e in plan.discussion_history if e.kind == "confirmed"}
    for m in plan.measures:
        claimed = m.revision or m.myop_start or m.myop_end
        if claimed and (m.fs_id, m.revision, m.myop_start, m.myop_end) not in confirmed:
            raise ValueError(f"MYOP revision {m.revision} of {m.id} is not backed by a confirmed "
                             "history entry with these dates.")


def differences(incoming: Plan, previous: Optional[Plan]) -> list[str]:
    """What importing changes in the agreed state, in words for the check before it."""
    notes: list[str] = []
    before = previous if previous is not None else Plan(filename="", imported_at=incoming.imported_at)
    old = {m.fs_id: m for m in before.measures}
    continued = previous is not None and same_plan(incoming, previous)
    if previous is not None and not continued and has_records(previous):
        notes.append("The file does not belong to the loaded plan: its meetings and history are not taken "
                     "over (a copy remains in the history folder).")
    shown = lambda start, end: f"{start:%d.%m.%Y %H:%M} – {end:%d.%m.%Y %H:%M}" if start and end else "as reported"
    for m in incoming.measures:
        known = old.get(m.fs_id)
        agreed = (known.myop_start, known.myop_end) if known else (None, None)
        if (m.myop_start, m.myop_end) != agreed:
            notes.append(f"{m.id}: MYOP date {shown(*agreed)} → {shown(m.myop_start, m.myop_end)}")
        if known and known.revision and {t.element_id for t in known.targets} != {t.element_id for t in m.targets}:
            notes.append(f"{m.id}: the discussed measure now concerns other equipment.")
    if continued:
        present = {m.fs_id for m in incoming.measures}
        discussed = {e.fs_id for e in previous.discussion_history if e.kind != "original"}
        for m in previous.measures:
            if m.fs_id not in present and m.fs_id in discussed:
                notes.append(f"{m.id}: the discussed measure is missing in the new file; its MYOP state "
                             "is not taken over.")
    recorded = {e.id for e in before.discussion_history}
    subject = lambda e: e.fs_id or f"project:{e.project_id}"
    reported = {subject(e) for e in before.discussion_history if e.kind == "original"}
    added = 0
    for event in incoming.discussion_history:
        if event.id in recorded:
            continue
        if event.kind != "original" or subject(event) in reported:
            added += 1  # a new outage brings its one original report, anything beyond is named
        else:
            reported.add(subject(event))
    if added:
        notes.append(f"New history entries brought by the file: {added}.")
    meetings = {m.id: m for m in before.meetings}
    for m in incoming.meetings:
        known = meetings.get(m.id)
        if m.ended_at is None and (known is None or known.ended_at is not None):
            notes.append(f"The file brings an open meeting: “{m.title}” ({m.modified_by}). "
                         "Later changes are attributed to this name.")
        elif known is None:
            notes.append(f"New meeting from the file: “{m.title}” ({m.modified_by}).")
        elif known.ended_at is None and m.ended_at is not None:
            notes.append(f"The file ends the meeting “{m.title}”.")
    if continued and previous.row_order and incoming.row_order != previous.row_order:
        notes.append("The file changes the order of the rows in the schedule.")
    return notes
