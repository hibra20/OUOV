"""The planning model: measures and projects on equipment of a map.

Planning status only. Nothing here states or implies the electrical switching state.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

TIMEZONE = ZoneInfo("Europe/Berlin")

MeasureType = Literal["FS", "ABN", "IBN"]
Kind = Literal["FS", "ABN", "IBN", "PROJECT"]

MEASURE_STATUSES = ("Draft", "Requested", "Under Coordination", "Coordinated", "Confirmed",
                    "In Progress", "Completed", "Postponed", "Rejected", "Cancelled")
# not part of a view unless asked for: these do not happen as dated
INACTIVE_STATUSES = ("Postponed", "Rejected", "Cancelled")
PROJECT_STATUSES = ("Proposed", "In Planning", "In Approval", "Approved", "In Execution",
                    "On Hold", "Completed", "Cancelled")

COLOURS: dict[str, str] = {"FS": "#F59E0B", "ABN": "#D6249F", "IBN": "#A3E635", "PROJECT": "#7C3AED"}
PROJECT_PALETTE = ("#7C3AED", "#0891B2", "#BE123C", "#4D7C0F", "#C2410C", "#4338CA", "#0F766E")
RING_ORDER: tuple[str, ...] = ("FS", "ABN", "IBN", "PROJECT")  # from the inside out


class Issue(BaseModel):
    """Something in an imported file that needs attention."""

    severity: Literal["error", "warning"]
    sheet: str
    row: Optional[int] = None
    column: Optional[str] = None
    message: str
    # set where equipment could not be highlighted: not in the map, not part of the circuit
    # given, or in the map without a symbol
    kind: Optional[Literal["missing", "mismatch", "undrawn"]] = None
    reference: Optional[str] = None  # the id as written in the file
    entry: Optional[str] = None  # measure or project id of the row
    # what is needed to correct the file
    cell: Optional[str] = None  # of a workbook, e.g. "E7"
    line: Optional[int] = None  # of a map file
    found: Optional[str] = None  # what stands there
    expected: Optional[str] = None  # what belongs there
    fix: Optional[str] = None  # what to do


class Target(BaseModel):
    element_id: str
    row: int


class Measure(BaseModel):
    id: str
    type: MeasureType
    status: str
    start: datetime
    end: Optional[datetime] = None  # ABN and IBN may be a point in time
    project_id: Optional[str] = None
    tso: Optional[str] = None
    reason: Optional[str] = None
    responsible: Optional[str] = None
    comment: Optional[str] = None
    targets: list[Target] = Field(default_factory=list)
    fs_id: str = ""
    myop_start: Optional[datetime] = None
    myop_end: Optional[datetime] = None
    myop_status: str = ""
    revision: int = 0


class Project(BaseModel):
    id: str
    name: str
    color: str
    status: str = "In Planning"
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    element_ids: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    filename: str
    imported_at: datetime
    measures: list[Measure] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)
    discussion_history: list[DiscussionEntry] = Field(default_factory=list)
    meetings: list[Meeting] = Field(default_factory=list)
    row_order: list[str] = Field(default_factory=list)


class DiscussionEntry(BaseModel):
    id: str
    fs_id: Optional[str] = None
    project_id: Optional[str] = None
    meeting_id: Optional[str] = None
    meeting_date: date
    recorded_at: datetime
    modified_by: str
    kind: Literal["original", "proposal", "confirmed", "open", "comment"]
    previous_start: Optional[datetime] = None
    previous_end: Optional[datetime] = None
    new_start: Optional[datetime] = None
    new_end: Optional[datetime] = None
    comment: str = ""
    revision: int = 0


class Meeting(BaseModel):
    id: str
    date: date
    title: str
    participants: str = ""
    modified_by: str
    ended_at: Optional[datetime] = None


Plan.model_rebuild()


def planning_view(plan: Plan, discussed: bool = True) -> Plan:
    """Use discussed dates for rendering, leaving the reported baseline intact."""
    if not discussed:
        return plan
    return plan.model_copy(update={"measures": [m.model_copy(update={
        "start": m.myop_start or m.start, "end": m.myop_end or m.end,
    }) for m in plan.measures]})
