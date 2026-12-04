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
    changes: list[DateChange] = Field(default_factory=list, max_length=20_000)
    fs_id: Optional[str] = None
    project_id: Optional[str] = None


def initialize(plan: Plan) -> None:
    seen = set()
    for m in plan.measures:
        if not m.fs_id:
            signature = f"{m.id}|{m.status}|{m.start.isoformat()}|{m.end}|{m.project_id}"
            m.fs_id = str(uuid5(NAMESPACE_URL, signature))
        if m.fs_id in seen:
            raise ValueError(f"FS-ID {m.fs_id} ist mehrfach vergeben.")
        seen.add(m.fs_id)
    originals = {h.fs_id or f"project:{h.project_id}" for h in plan.discussion_history if h.kind == "original"}
    for m in plan.measures:
        if m.type == "FS" and m.fs_id not in originals:
            plan.discussion_history.append(DiscussionEntry(
                id=str(uuid5(NAMESPACE_URL, f"original:{m.fs_id}")), fs_id=m.fs_id, project_id=m.project_id,
                meeting_date=plan.imported_at.date(), recorded_at=plan.imported_at,
                modified_by=m.responsible or "Excel-Import", kind="original", new_start=m.start,
                new_end=m.end, comment=m.comment or "Ursprüngliche Meldung"))
    for p in plan.projects:
        if f"project:{p.id}" not in originals:
            plan.discussion_history.append(DiscussionEntry(
                id=str(uuid5(NAMESPACE_URL, f"original:project:{p.id}")), project_id=p.id,
                meeting_date=plan.imported_at.date(), recorded_at=plan.imported_at,
                modified_by="Excel-Import", kind="original", new_start=p.start, new_end=p.end,
                comment="Ursprüngliche Projektmeldung"))


def active_meeting(plan: Plan, identifier: str) -> Meeting:
    meeting = next((m for m in plan.meetings if m.id == identifier), None)
    if meeting is None or meeting.ended_at is not None:
        raise ValueError("Die Besprechung ist nicht aktiv. Bitte den Plan neu laden.")
    return meeting


def start_meeting(plan: Plan, request: MeetingRequest) -> None:
    if any(m.ended_at is None for m in plan.meetings):
        raise ValueError("Es läuft bereits eine MYOP-Besprechung.")
    if not request.title.strip() or not request.modified_by.strip():
        raise ValueError("Titel und Bearbeiter sind erforderlich.")
    plan.meetings.append(Meeting(id=str(uuid4()), **request.model_dump()))


def discuss(plan: Plan, request: DiscussionRequest) -> None:
    meeting = active_meeting(plan, request.meeting_id)
    measures = {m.fs_id: m for m in plan.measures}
    if not request.changes and not request.comment.strip():
        raise ValueError("Bitte einen Kommentar ergänzen.")
    if request.changes and request.kind not in ("confirmed", "proposal"):
        raise ValueError("Terminänderungen benötigen eine Bestätigung oder einen Vorschlag.")
    if not request.changes:
        if request.fs_id not in measures and request.project_id not in {p.id for p in plan.projects}:
            raise ValueError("Freischaltung oder Projekt fehlt.")
        if request.kind not in ("comment", "open"):
            raise ValueError("Ohne Terminänderung sind Kommentar oder Klärungsbedarf möglich.")
    if len({c.fs_id for c in request.changes}) != len(request.changes):
        raise ValueError("Eine FS-ID darf je Änderung nur einmal vorkommen.")
    # Validate the complete batch before changing any measure.
    normalized = []
    for c in request.changes:
        m = measures.get(c.fs_id)
        if m is None or m.type != "FS":
            raise ValueError("Unbekannte Freischaltung.")
        if m.revision != c.revision:
            raise ValueError("Der Plan wurde inzwischen geändert. Bitte neu laden und erneut prüfen.")
        if c.start.tzinfo is None or c.end.tzinfo is None:
            raise ValueError("Termine benötigen eine Zeitzone.")
        start, end = c.start.astimezone(TIMEZONE), c.end.astimezone(TIMEZONE)
        if end < start:
            raise ValueError("Das Ende liegt vor dem Beginn.")
        if start == (m.myop_start or m.start) and end == (m.myop_end or m.end):
            raise ValueError("Der Zeitraum ist unverändert.")
        normalized.append((m, start, end))
    now = datetime.now(TIMEZONE)
    for m, start, end in normalized:
        revision = m.revision + (request.kind == "confirmed")
        plan.discussion_history.append(DiscussionEntry(
            id=str(uuid4()), fs_id=m.fs_id, project_id=m.project_id, meeting_id=meeting.id,
            meeting_date=meeting.date, recorded_at=now, modified_by=meeting.modified_by, kind=request.kind,
            previous_start=m.myop_start or m.start, previous_end=m.myop_end or m.end,
            new_start=start, new_end=end, comment=request.comment.strip(), revision=revision))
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
            modified_by=meeting.modified_by, kind=request.kind, comment=request.comment.strip(),
            previous_start=start, previous_end=end, new_start=start, new_end=end,
            revision=m.revision if m else 0))


def merge_existing(incoming: Plan, previous: Plan) -> None:
    """Keep the known audit trail when an older workbook of the same plan is imported."""
    old_measures = {m.fs_id: m for m in previous.measures}
    fs_ids = {m.fs_id for m in incoming.measures}
    project_ids = {p.id for p in incoming.projects}
    for m in incoming.measures:
        old = old_measures.get(m.fs_id)
        if old is None:
            continue
        if (m.id, m.type, m.start, m.end) != (old.id, old.type, old.start, old.end):
            raise ValueError(f"Die ursprüngliche Meldung von {m.id} wurde unter derselben FS-ID geändert.")
        if m.revision == old.revision and (m.myop_start, m.myop_end) != (old.myop_start, old.myop_end):
            raise ValueError(f"Widersprüchliche MYOP-Termine in Revision {m.revision} von {m.id}.")
        if old.revision > m.revision:
            m.myop_start, m.myop_end = old.myop_start, old.myop_end
            m.myop_status, m.revision = old.myop_status, old.revision
    kept = [e for e in previous.discussion_history if e.fs_id in fs_ids or e.project_id in project_ids]
    known = {e.id: e for e in kept}
    for event in incoming.discussion_history:
        old = known.get(event.id)
        if old is not None and old != event and event.kind != 'original':
            raise ValueError(f"Historieneintrag {event.id} wurde verändert. Der bestehende Eintrag bleibt erhalten.")
        if old is None:
            kept.append(event)
            known[event.id] = event
    incoming.discussion_history = kept
    needed = {e.meeting_id for e in kept if e.meeting_id}
    if fs_ids.intersection(old_measures) or project_ids.intersection(p.id for p in previous.projects):
        needed.update(m.id for m in previous.meetings)
    meetings = {m.id: m for m in incoming.meetings}
    for old in previous.meetings:
        if old.id not in needed:
            continue
        found = meetings.get(old.id)
        if found and found.model_dump(exclude={'ended_at'}) != old.model_dump(exclude={'ended_at'}):
            raise ValueError(f"Widersprüchliche Besprechungsdaten für {old.title}.")
        if found is None or old.ended_at is not None:
            meetings[old.id] = old.model_copy(deep=True)
    incoming.meetings = list(meetings.values())
    if sum(m.ended_at is None for m in incoming.meetings) > 1:
        raise ValueError("Der Import würde mehrere aktive MYOP-Besprechungen erzeugen.")
    if not incoming.row_order and previous.row_order:
        incoming.row_order = [i for i in previous.row_order if i in fs_ids]
        incoming.row_order.extend(m.fs_id for m in incoming.measures if m.fs_id not in incoming.row_order)
