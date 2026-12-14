"""The loaded plan as one table that can be edited.

The table shows the data sheets of the stored workbook, without the sheets of records that
the program writes itself. Beside the reported dates of the measures stand two columns for
the discussed ones: a reported date of an outage is never overwritten, what is entered
there is recorded in the history like a change made in a meeting. Changes are applied to a
copy of the workbook, checked like an import, and only then replace the stored one.
"""

from __future__ import annotations

from bisect import bisect_left
from copy import copy
from datetime import date, datetime
from typing import Optional
from uuid import uuid4

from openpyxl.utils.cell import column_index_from_string, get_column_letter
from openpyxl.utils.exceptions import IllegalCharacterError
from pydantic import BaseModel, Field

from .excel import (LINK_COLUMNS, MEASURE_COLUMNS, PROJECT_COLUMNS, PlanError, _key, _moment, _status,
                    measure_sheet_name, read_plan, shown, spellings)
from .import_validation import rejection
from .model import MEASURE_STATUSES, TIMEZONE, DiscussionEntry, Issue, Measure, Plan
from .myop import check_records
from .openpyxl_fixes import load_full, save_sharing_texts
from .myop_excel import COLUMNS, _extent, _keep_formula_values, export
from .tables import workbook_tables
from .workspace import Workspace

_PROJECT_SHEETS = ("Projects", "Projekte", "Outage_Visualisation_Projects")
_LINK_SHEETS = ("Projekt_Equipment", "Project_Equipment")
AGREED = {"myop_start": "Discussed Start", "myop_end": "Discussed End"}
_RECORD_NAMES = {COLUMNS[1]: AGREED["myop_start"], COLUMNS[2]: AGREED["myop_end"]}
# cells that say which measure a row belongs to: they change for all of its rows
_SHARED = ("id", "type", "start", "end", "status", "project")

_REPORTED = "The reported date stays. Enter changes under “Discussed Start / End”."
_ONLY_OUTAGES = "Discussed dates exist only for outages. For ABN and IBN change the date itself."
_DISCUSSED = "This measure has already been discussed: its code and type stay."
_NO_MEASURE = "This row belongs to no measure."
_NOT_YET = "Apply new rows before entering discussed dates."


class CellEdit(BaseModel):
    sheet: str
    row: int
    key: str
    value: str


class NewRow(BaseModel):
    sheet: str
    values: dict[str, str]


class RowRef(BaseModel):
    sheet: str
    row: int


class EditRequest(BaseModel):
    version: int
    modified_by: str = Field(default="", max_length=200)
    comment: str = Field(default="", max_length=12000)
    cells: list[CellEdit] = Field(default_factory=list)
    added: list[NewRow] = Field(default_factory=list)
    deleted: list[RowRef] = Field(default_factory=list)


class Outdated(Exception):
    """The plan has changed since the table was read."""


class Refused(Exception):
    def __init__(self, issues: list[Issue], message: Optional[str] = None) -> None:
        errors = [i for i in issues if i.severity == "error"]
        more = len(errors) - 1
        self.message = message or (errors[0].message + (f" (and {more} more errors)" if more > 0 else ""))
        self.issues = issues
        super().__init__(self.message)


def _fault(sheet: str, message: str, row: Optional[int] = None, column: Optional[str] = None, **about) -> Issue:
    return Issue(severity="error", sheet=sheet, row=row, column=column, message=message, **about)


def _positions(headers: list[str], names: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """Which column of the sheet holds what, by its header."""
    at = {_key(h): i for i, h in enumerate(headers) if h}
    return {key: next(at[_key(n)] for n in spellings(known) if _key(n) in at)
            for key, known in names.items() if any(_key(n) in at for n in known)}


def _when(moment: Optional[datetime]) -> str:
    return f"{moment.astimezone(TIMEZONE):%d.%m.%Y %H:%M}" if moment else ""


def _discussed(plan: Plan) -> set[str]:
    return {e.fs_id for e in plan.discussion_history if e.fs_id and e.kind != "original"}


def _at(cells: list[str], index: int) -> str:
    """A row ends with its last text; what follows is empty."""
    return cells[index] if index < len(cells) else ""


def _measure_sheet(table: dict, plan: Plan) -> dict:
    headers = table["headers"]
    at = _positions(headers, MEASURE_COLUMNS)
    columns = [{"key": f"c{i}", "title": h or f"({get_column_letter(i + 1)})"}
               for i, h in enumerate(headers) if h not in COLUMNS]
    after = at.get("end")
    place = next((n + 1 for n, c in enumerate(columns) if after is not None and c["key"] == f"c{after}"), len(columns))
    columns[place:place] = [{"key": key, "title": title} for key, title in AGREED.items()]
    shown_at = {c["key"]: n for n, c in enumerate(columns)}
    of_row = {t.row: m for m in plan.measures for t in m.targets}
    discussed = _discussed(plan)
    indexes = [int(c["key"][1:]) for c in columns if c["key"] not in AGREED]
    rows = []
    for number, cells in table["rows"]:
        measure = of_row.get(number)
        written = bisect_left(indexes, len(cells))  # columns beyond the last text are not built
        width = written + len(AGREED) if written > place else max(written, place + len(AGREED))
        values = [(_when(getattr(measure, c["key"])) if measure else "") if c["key"] in AGREED
                  else _at(cells, int(c["key"][1:])) for c in columns[:width]]
        while values and not values[-1]:
            values.pop()
        if not values:
            continue  # an emptied row holds nothing but its records
        locks: dict[str, str] = {}

        def lock(keys, reason: str) -> None:
            for key in keys:
                if key in shown_at:
                    locks[str(shown_at[key])] = reason

        if measure is None:
            lock(AGREED, _NO_MEASURE)
        elif measure.type == "FS":
            lock([f"c{at[k]}" for k in ("start", "end") if k in at], _REPORTED)
        else:
            lock(AGREED, _ONLY_OUTAGES)
        if measure is not None and measure.fs_id in discussed and measure.type == "FS":
            lock([f"c{at[k]}" for k in ("id", "type") if k in at], _DISCUSSED)
        rows.append([number, values, locks])
    return {"name": table["name"], "kind": "measures", "measures": True, "columns": columns, "rows": rows}


def _other_sheet(table: dict, kind: str) -> dict:
    columns = [{"key": f"c{i}", "title": h or f"({get_column_letter(i + 1)})"} for i, h in enumerate(table["headers"])]
    return {"name": table["name"], "kind": kind, "measures": False, "columns": columns,
            "rows": [[number, cells, {}] for number, cells in table["rows"] if any(cells)]}


def _sheets(data: bytes, plan: Plan) -> list[dict]:
    found = []
    for table in workbook_tables(data):
        name = _key(table["name"])
        if table["measures"]:
            found.insert(0, _measure_sheet(table, plan))
        elif name in {_key(n) for n in _PROJECT_SHEETS} and table["rows"]:
            found.append(_other_sheet(table, "projects"))
        elif name in {_key(n) for n in _LINK_SHEETS} and table["rows"]:
            found.append(_other_sheet(table, "links"))
    return found


def _for_table(issues: list[Issue], sheets: list[dict]) -> list[Issue]:
    """Messages name their columns as the table does."""
    names = {s["name"] for s in sheets}
    found = []
    for issue in issues:
        if issue.sheet not in names:
            found.append(issue)
            continue
        column = _RECORD_NAMES.get(issue.column or "", issue.column)
        if column is None and issue.cell:
            letters = issue.cell.rstrip("0123456789")
            sheet = next(s for s in sheets if s["name"] == issue.sheet)
            index = column_index_from_string(letters) - 1
            column = next((c["title"] for c in sheet["columns"] if c["key"] == f"c{index}"), None)
        found.append(issue.model_copy(update={"column": column, "cell": None}))
    return found


def view(workspace: Workspace) -> Optional[dict]:
    with workspace.lock:
        stored = workspace.stored_plan()
        if stored is None:
            return None
        plan = workspace.plan
        sheets = _sheets(stored[1], plan)
        meeting = next((m for m in plan.meetings if m.ended_at is None), None)
        return {"filename": plan.filename, "version": workspace.version, "sheets": sheets,
                "meeting": meeting and {"id": meeting.id, "title": meeting.title, "modified_by": meeting.modified_by},
                "issues": [i.model_dump() for i in _for_table(plan.issues, sheets)]}


def _entered(text: str) -> Optional[date]:
    """A date as it is typed, kept as a date in the workbook; None if it is not one."""
    for pattern in ("%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d.%m.%Y", "%Y-%m-%d"):
        try:
            moment = datetime.strptime(text, pattern)
        except ValueError:
            continue
        return moment if "%H" in pattern else moment.date()
    return None


def _write(cell, text: str, is_date: bool) -> None:
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    before = cell.value
    if not text:
        cell.value = None
        return
    if is_date and (moment := _entered(text)) is not None:
        cell.value = moment
        cell.number_format = "DD.MM.YYYY HH:MM" if isinstance(moment, datetime) else "DD.MM.YYYY"
        return
    if isinstance(before, (int, float)) and not isinstance(before, bool):
        try:
            number = float(text.replace(",", "."))
            cell.value = int(number) if number.is_integer() else number
            return
        except ValueError:
            pass
    cell.value = text
    cell.data_type = "s"  # what is typed is text, never a formula


def _names(sheet: dict) -> dict[str, tuple[str, ...]]:
    return {"measures": MEASURE_COLUMNS, "projects": PROJECT_COLUMNS, "links": LINK_COLUMNS}[sheet["kind"]]


def _validate(request: EditRequest, sheets: dict[str, dict]) -> None:
    """Only cells of the table that may be edited."""
    issues: list[Issue] = []
    rows = {name: {r[0]: r for r in sheet["rows"]} for name, sheet in sheets.items()}
    keys = {name: {c["key"]: (n, c["title"]) for n, c in enumerate(sheet["columns"])} for name, sheet in sheets.items()}
    for edit in [*request.cells, *request.deleted]:
        if edit.sheet not in sheets or edit.row not in rows[edit.sheet]:
            issues.append(_fault(edit.sheet, "This row no longer exists.", edit.row))
        elif isinstance(edit, CellEdit):
            if edit.key not in keys[edit.sheet]:
                issues.append(_fault(edit.sheet, "This column does not exist.", edit.row))
                continue
            index, title = keys[edit.sheet][edit.key]
            reason = rows[edit.sheet][edit.row][2].get(str(index))
            if reason:
                issues.append(_fault(edit.sheet, reason, edit.row, title))
    for new in request.added:
        if new.sheet not in sheets or any(k not in keys[new.sheet] for k in new.values):
            issues.append(_fault(new.sheet, "This column does not exist."))
        elif any(k in AGREED and v.strip() for k, v in new.values.items()):
            issues.append(_fault(new.sheet, _NOT_YET))
    if issues:
        raise Refused(issues)


def _spread(edits: dict, sheet: dict, plan: Plan, deleted: set) -> None:
    """A cell that all rows of one measure share is changed in all of them."""
    at = {f"c{i}" for k, i in _positions(_headers(sheet), MEASURE_COLUMNS).items() if k in _SHARED}
    of_row = {t.row: m for m in plan.measures for t in m.targets}
    titles = {c["key"]: c["title"] for c in sheet["columns"]}
    for (name, row, key), value in list(edits.items()):
        if name != sheet["name"] or key not in at or row not in of_row:
            continue
        for target in of_row[row].targets:
            other = (name, target.row, key)
            if (name, target.row) in deleted:
                continue
            if edits.get(other, value) != value:
                raise Refused([_fault(name, f"The rows of {of_row[row].id} get different values.",
                                      target.row, titles[key],
                                      fix="Enter the same value in all rows of one measure.")])
            edits[other] = value


def _headers(sheet: dict) -> list[str]:
    """The headers of the workbook sheet, at their positions."""
    own = {int(c["key"][1:]): c["title"] for c in sheet["columns"] if c["key"] not in AGREED}
    return [own.get(i, "") for i in range(max(own, default=-1) + 1)]


def _joins(values: dict[str, str], plan: Plan) -> Optional[Measure]:
    """The measure a new row is a further piece of equipment of."""
    identifier = values.get("id", "").strip()
    try:
        text = values.get("status", "").strip()
        status = _status(text, MEASURE_STATUSES) if text else "Draft"
        start = _moment(values["start"], False) if values.get("start", "").strip() else None
        end = _moment(values["end"], True) if values.get("end", "").strip() else None
    except ValueError:
        return None
    project = values.get("project", "").strip() or None
    return next((m for m in plan.measures
                 if (m.id, m.status, m.start, m.end, m.project_id) == (identifier, status, start, end, project)), None)


def _changed_workbook(data: bytes, request: EditRequest, sheets: dict[str, dict], plan: Plan) -> tuple[bytes, list[int]]:
    deleted = {(r.sheet, r.row) for r in request.deleted}
    edits = {(e.sheet, e.row, e.key): e.value for e in request.cells
             if e.key not in AGREED and (e.sheet, e.row) not in deleted}
    for sheet in sheets.values():
        if sheet["kind"] == "measures":
            _spread(edits, sheet, plan, deleted)
    book = load_full(data)
    try:
        last = {name: _extent(book[name])[0] for name in sheets}
        issues: list[Issue] = []

        def put(name: str, row: int, key: str, value: str) -> None:
            index = int(key[1:])
            sheet = sheets[name]
            title = next(c["title"] for c in sheet["columns"] if c["key"] == key)
            column = index + 1
            if any(m.min_row <= row <= m.max_row and m.min_col <= column <= m.max_col
                   and (row, column) != (m.min_row, m.min_col) for m in book[name].merged_cells.ranges):
                issues.append(_fault(name, "The cell is part of a merged range. Please change it in Excel.",
                                     row, title))
                return
            cell = book[name].cell(row, column)
            if cell.data_type == "f":
                issues.append(_fault(name, "The cell contains a formula. Please change it in Excel.", row, title,
                                     found=str(cell.value)))
                return
            at = _positions(_headers(sheet), _names(sheet))
            try:
                _write(cell, value, index in {at.get("start"), at.get("end")})
            except IllegalCharacterError:
                issues.append(_fault(name, "The text contains control characters that Excel cannot store.", row, title))

        for (name, row, key), value in edits.items():
            put(name, row, key, value)

        added: list[int] = []
        for new in request.added:
            sheet, target = sheets[new.sheet], book[new.sheet]
            last[new.sheet] += 1
            number = last[new.sheet]
            added.append(number)
            for column in range(1, target.max_column + 1):  # looks like the row above
                if number > 2 and target.cell(number - 1, column).has_style:
                    target.cell(number, column)._style = copy(target.cell(number - 1, column)._style)
            for key, value in new.values.items():
                if key not in AGREED and value.strip():
                    put(new.sheet, number, key, value)
            if sheet["kind"] == "measures":
                headers = [c.value for c in target[1]]
                at = _positions(_headers(sheet), MEASURE_COLUMNS)
                joined = _joins({k: new.values.get(f"c{i}", "") for k, i in at.items()}, plan)
                for header in COLUMNS:
                    if header not in headers:
                        continue
                    column = headers.index(header) + 1
                    if joined is not None:
                        source, copied = target.cell(joined.targets[0].row, column), target.cell(number, column)
                        copied.value = source.value
                        if isinstance(source.value, str):
                            copied.data_type = source.data_type  # "=…" that is a text stays one
                    elif header == COLUMNS[0]:
                        target.cell(number, column).value = str(uuid4())

        for name, row in deleted:
            # emptied rather than removed: rows moving up would break formulas that point at them
            for cell in book[name][row]:
                cell.value = None
                cell.hyperlink = None
                cell.comment = None
        if issues:
            raise Refused(issues)
        out = save_sharing_texts(book)
    finally:
        book.close()
    return _keep_formula_values(data, out), added


def _agree(plan: Plan, request: EditRequest, sheets: dict[str, dict], before: Plan) -> None:
    """Records what was entered as discussed, like a confirmed change of a meeting."""
    of_row = {t.row: m.fs_id for m in before.measures for t in m.targets}
    wanted: dict[str, dict[str, tuple[str, int, str]]] = {}
    for edit in request.cells:
        if edit.key not in AGREED:
            continue
        known = wanted.setdefault(of_row[edit.row], {})
        if edit.key in known and known[edit.key][2].strip() != edit.value.strip():
            raise Refused([_fault(edit.sheet, "The rows of one measure get different dates.",
                                  edit.row, AGREED[edit.key])])
        known[edit.key] = (edit.sheet, edit.row, edit.value)
    measures = {m.fs_id: m for m in plan.measures}
    meeting = next((m for m in plan.meetings if m.ended_at is None), None)
    name = meeting.modified_by if meeting else request.modified_by.strip()
    now = datetime.now(TIMEZONE)
    for fs_id, entered in wanted.items():
        measure = measures.get(fs_id)
        if measure is None:
            continue  # its rows were deleted
        current = (measure.myop_start or measure.start, measure.myop_end or measure.end)
        sheet, row, _ = next(iter(entered.values()))
        if all(not text.strip() for _, _, text in entered.values()) and len(entered) == 2:
            if measure.myop_start is None:
                continue
            start, end = measure.start, measure.end  # back to what was reported
        else:
            period = list(current)
            for number, key in enumerate(AGREED):
                if key not in entered:
                    continue
                _, row, text = entered[key]
                try:
                    period[number] = (_moment(text.strip(), key == "myop_end") if text.strip()
                                      else (measure.start, measure.end)[number])
                except ValueError as error:
                    raise Refused([_fault(sheet, str(error), row, AGREED[key], found=shown(text),
                                          fix="Enter it as a date in the format DD.MM.YYYY or DD.MM.YYYY HH:MM.")]) from error
            start, end = period
        if end < start:
            key = "myop_end" if "myop_end" in entered else "myop_start"
            raise Refused([_fault(sheet, f"{measure.id}: the discussed end is before the start.", row, AGREED[key],
                                  found=f"Start {_when(start)} · End {_when(end)}", fix="Correct the start or the end.")])
        if (start, end) == current:
            continue
        if not name:
            raise Refused([_fault(sheet, "Please name the editor: discussed dates are recorded in the history "
                                         "with a name.", row)])
        measure.revision += 1
        plan.discussion_history.append(DiscussionEntry(
            id=str(uuid4()), fs_id=fs_id, project_id=measure.project_id, meeting_id=meeting.id if meeting else None,
            meeting_date=meeting.date if meeting else now.date(), recorded_at=now, modified_by=name, kind="confirmed",
            previous_start=current[0], previous_end=current[1], new_start=start, new_end=end,
            comment=request.comment.strip() or "Entered in the table", revision=measure.revision))
        measure.myop_start, measure.myop_end, measure.myop_status = start, end, "Discussed in MYOP"


def _note_moved(plan: Plan, before: Plan, name: str, comment: str) -> None:
    """Reported dates that were changed directly (commissioning, decommissioning) leave a trace."""
    old = {m.fs_id: m for m in before.measures}
    now = datetime.now(TIMEZONE)
    for measure in plan.measures:
        known = old.get(measure.fs_id)
        if measure.type == "FS" or known is None or (known.start, known.end) == (measure.start, measure.end):
            continue
        plan.discussion_history.append(DiscussionEntry(
            id=str(uuid4()), fs_id=measure.fs_id, project_id=measure.project_id, meeting_date=now.date(),
            recorded_at=now, modified_by=name or "Table", kind="comment", previous_start=known.start,
            previous_end=known.end, new_start=measure.start, new_end=measure.end,
            comment="Reported date changed in the table" + (f": {comment}" if comment else ""),
            revision=measure.revision))


def apply(workspace: Workspace, request: EditRequest) -> tuple[Plan, list[int]]:
    """The edited plan and the row numbers given to new rows. Nothing changes if refused."""
    with workspace.lock:
        stored = workspace.stored_plan()
        if stored is None or request.version != workspace.version:
            raise Outdated("The plan has changed in the meantime. Reload the table and repeat the changes.")
        before, data = workspace.plan, stored[1]
        sheets = {s["name"]: s for s in _sheets(data, before)}
        _validate(request, sheets)
        rewritten = bool(request.added or request.deleted or any(c.key not in AGREED for c in request.cells))
        edited, added = _changed_workbook(data, request, sheets, before) if rewritten else (data, [])
        try:
            if rewritten:
                try:
                    plan = read_plan(edited, before.filename, workspace.index, imported_at=datetime.now(TIMEZONE))
                except PlanError as error:
                    raise Refused(error.issues, str(error)) from error
                plan.imported_at = before.imported_at
                if rejection(plan):
                    raise Refused(plan.issues, None if any(i.severity == "error" for i in plan.issues) else rejection(plan))
            else:  # only discussed dates: the reported rows stay, and so does what was read from them
                plan = before.model_copy(deep=True)
            _agree(plan, request, sheets, before)
            _note_moved(plan, before, request.modified_by.strip(), request.comment.strip())
            if plan.row_order:
                present = [m.fs_id for m in plan.measures]
                kept = [i for i in plan.row_order if i in set(present)]
                listed = set(kept)
                plan.row_order = kept + [i for i in present if i not in listed]
            try:
                check_records(plan)
                workspace.replace_plan(export(edited, plan), plan)
            except ValueError as error:
                found = getattr(error, "issues", None) or [_fault(next(iter(sheets)), str(error))]
                raise Refused(found, str(error)) from error
        except Refused as refusal:
            refusal.issues = _for_table(refusal.issues, list(sheets.values()))
            refusal.added = added
            raise
        return plan, added
