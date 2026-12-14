"""MYOP workbook extension. Original sheets, cells and formulas remain in place."""
import io
import posixpath
import re
from bisect import bisect_left, bisect_right
from copy import deepcopy
from datetime import date, datetime
from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET
from defusedxml.ElementTree import fromstring

from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill
from openpyxl.styles.cell_style import StyleArray
from openpyxl.utils.cell import get_column_letter, range_boundaries
from openpyxl.worksheet.table import Table, TableColumn, TableStyleInfo

from pydantic import ValidationError

from .excel import PlanError, measure_sheet_name, shown
from .model import TIMEZONE, DiscussionEntry, Issue, Meeting, Plan
from .openpyxl_fixes import load_full, save_sharing_texts, stored_rows
from .xlsx_parts import NS, shared_strings, sheet_paths

GROUP = "Discussed in MYOP"
COLUMNS = ["FS_ID", *[f"{GROUP} | {name}" for name in (
    "MYOP Start", "MYOP End", "MYOP Status", "Meeting Date", "Comment", "Modified By", "Revision")]]
HISTORY = "MYOP Discussion History"
MEETINGS = "MYOP Meetings"
ORDER = "MYOP Row Order"
SUMMARY = "MYOP Meeting Summary"
_QUERY_PART = re.compile(r"xl/queryTables/(queryTable\d+\.xml|_rels/queryTable\d+\.xml\.rels)")
# the tables of the sheets that are written anew; nothing of the source belongs to them
_OWN_TABLE = re.compile(r"(%s)(_\d+)?" % "|".join(n.replace(" ", "_") for n in (HISTORY, MEETINGS, ORDER, SUMMARY)),
                        re.IGNORECASE)
HISTORY_HEADERS = ["Event ID", "FS_ID", "Project_ID", "Meeting ID", "Meeting Date", "Recorded At",
                   "Modified By", "Type", "Previous Start", "Previous End", "New Start", "New End", "Comment", "Revision"]
HISTORY_FIELDS = list(DiscussionEntry.model_fields)
MEETING_HEADERS = ["Meeting ID", "Meeting Date", "Title", "Participants", "Modified By", "Ended At"]


def _keep_query_parts(old, new) -> dict[str, bytes]:
    """Keep the source connections and query-table relationships used by SharePoint exports."""
    extra = {name: old.read(name) for name in old.namelist()
             if name == 'xl/connections.xml' or _QUERY_PART.fullmatch(name)}
    def tables(archive):
        return {fromstring(archive.read(name)).attrib['displayName']: name for name in archive.namelist()
                if name.startswith('xl/tables/') and name.endswith('.xml') and '/_rels/' not in name}
    before, after = tables(old), tables(new)
    for name in before.keys() & after.keys():
        if _OWN_TABLE.fullmatch(name):
            continue
        original_rels = posixpath.join(posixpath.dirname(before[name]), '_rels', posixpath.basename(before[name]) + '.rels')
        destination_rels = posixpath.join(posixpath.dirname(after[name]), '_rels', posixpath.basename(after[name]) + '.rels')
        if original_rels in old.namelist():
            extra[destination_rels] = old.read(original_rels)
    if not extra:
        return {}
    relationships = 'xl/_rels/workbook.xml.rels'
    root = fromstring(new.read(relationships))
    old_root = fromstring(old.read(relationships))
    ids = {r.attrib['Id'] for r in root}
    for rel in old_root:
        if not rel.attrib['Type'].endswith('/connections') or any(r.attrib['Type'] == rel.attrib['Type'] for r in root):
            continue
        rel = deepcopy(rel)
        number = 1
        while f'rId{number}' in ids:
            number += 1
        rel.set('Id', f'rId{number}')
        ids.add(rel.attrib['Id'])
        root.append(rel)
    extra[relationships] = ET.tostring(root, encoding='utf-8')
    types = fromstring(new.read('[Content_Types].xml'))
    known = {(node.tag, node.attrib.get('PartName', node.attrib.get('Extension'))) for node in types}
    for node in fromstring(old.read('[Content_Types].xml')):
        key = (node.tag, node.attrib.get('PartName', node.attrib.get('Extension')))
        if key not in known and node.attrib.get('PartName', '').lstrip('/') in extra:
            types.append(deepcopy(node))
            known.add(key)
    extra['[Content_Types].xml'] = ET.tostring(types, encoding='utf-8')
    return extra


_FORMULA = re.compile(rb"<(?:[^<>\s/:]+:)?f[\s/>]")


def _may_hold_formulas(sheet_xml: bytes) -> bool:
    """A quick look before a sheet is parsed. Text that cannot be searched this way counts as yes."""
    return b"\0" in sheet_xml or _FORMULA.search(sheet_xml) is not None


def _keep_formula_values(source: bytes, generated: bytes) -> bytes:
    """openpyxl clears cached formula values; retain unchanged formulas' Excel results.

    Date formulas must stay readable on restart without an Excel recalculation.
    MYOP only adds cells and never changes the reported formulas or their inputs.
    """
    with ZipFile(io.BytesIO(source)) as old, ZipFile(io.BytesIO(generated)) as new:
        before, after = sheet_paths(old), sheet_paths(new)
        replacements = _keep_query_parts(old, new)
        strings = None
        for title in before.keys() & after.keys():
            sheet_xml = old.read(before[title])
            if not _may_hold_formulas(sheet_xml):
                continue
            old_cells = {c.attrib['r']: c for c in fromstring(sheet_xml).iter(f'{NS}c') if c.find(f'{NS}f') is not None}
            if not old_cells:
                continue
            root = fromstring(new.read(after[title]))
            for cell in root.iter(f'{NS}c'):
                previous = old_cells.get(cell.attrib['r'])
                if previous is None or cell.find(f'{NS}f') is None:
                    continue
                cached = previous.find(f'{NS}v')
                if cached is None:
                    continue
                kind, cached = previous.get('t'), deepcopy(cached)
                if kind == 's':  # an index into the string table of the source, not of this package
                    if strings is None:
                        strings = shared_strings(old)
                    index = (cached.text or '').strip()
                    if not (index.isdecimal() and int(index) < len(strings)):
                        continue
                    kind, cached.text = 'str', strings[int(index)]
                elif kind not in (None, 'n', 'b', 'e', 'str', 'd'):
                    continue  # Excel calculates it again
                current = cell.find(f'{NS}v')
                if current is not None:
                    cell.remove(current)
                cell.append(cached)
                cell.attrib.pop('t', None)
                if kind:
                    cell.set('t', kind)
            replacements[after[title]] = ET.tostring(root, encoding='utf-8')
        if not replacements:
            return generated
        output = io.BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as result:
            for item in new.infolist():
                result.writestr(item, replacements.get(item.filename, new.read(item.filename)))
            for name in replacements.keys() - set(new.namelist()):
                result.writestr(name, replacements[name])
        return output.getvalue()


def _text(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def _set(cell, value):
    cell.value = value if isinstance(value, date) and not isinstance(value, datetime) else _text(value)
    if isinstance(value, date) and not isinstance(value, datetime):
        cell.number_format = 'DD.MM.YYYY'
    if isinstance(cell.value, str):
        cell.data_type = "s"


def _structured_table(book, sheet, name, last_column, last_row):
    """Extend an existing data table while keeping its identity and original columns."""
    existing = next((t for t in sheet.tables.values() if range_boundaries(t.ref)[1] == 1), None)
    if existing is not None:
        first_col, first_row, old_last, old_row = range_boundaries(existing.ref)
        if first_col != 1:
            raise ValueError(f"Table {existing.displayName}: the data table must start in column A.")
        new_last = max(old_last, last_column)
        next_id = max((c.id for c in existing.tableColumns), default=0) + 1
        for col in range(old_last + 1, new_last + 1):
            existing.tableColumns.append(TableColumn(id=next_id, name=str(sheet.cell(1, col).value)))
            next_id += 1
        existing.ref = f"A{first_row}:{get_column_letter(new_last)}{max(old_row, last_row)}"
        if existing.autoFilter:
            a, b, _, d = range_boundaries(existing.autoFilter.ref)
            existing.autoFilter.ref = f"{get_column_letter(a)}{b}:{get_column_letter(new_last)}{d}"
        return
    headers = [sheet.cell(1, c).value for c in range(1, last_column + 1)]
    empty = [get_column_letter(c) for c, h in enumerate(headers, 1) if not isinstance(h, str) or not h.strip()]
    seen: set = set()
    twice = sorted({h for h in headers if isinstance(h, str) and (h in seen or seen.add(h))})
    if empty or twice:
        message = f"Sheet {sheet.title}: an Excel table needs unique, non-empty column headings."
        found = "; ".join(filter(None, (
            f"no text in row 1: column(s) {', '.join(empty)}" if empty else "",
            "duplicated: " + ", ".join(repr(h) for h in twice) if twice else "")))
        raise PlanError(message, [Issue(
            severity="error", sheet=sheet.title, row=1, cell=f"{empty[0]}1" if empty else None, message=message,
            found=found, expected="its own heading above every used column",
            fix="Add or rename headings, or delete the surplus columns.")])
    used = {t.displayName.casefold() for ws in book for t in ws.tables.values()}
    candidate, suffix = name, 2
    while candidate.casefold() in used:
        candidate = f"{name}_{suffix}"
        suffix += 1
    table = Table(displayName=candidate, ref=f"A1:{get_column_letter(last_column)}{max(1, last_row)}")
    sheet.auto_filter.ref = None  # the table brings its own; Excel takes two for damage
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    sheet.add_table(table)


def _record_sheet(book, name: str):
    """A sheet of the MYOP records, however its title is written: Excel does not tell the
    spellings apart either."""
    found = [n for n in book.sheetnames if n.casefold() == name.casefold()]
    if len(found) > 1:
        raise ValueError(f"The sheet {name!r} exists more than once.")
    return book[found[0]] if found else None


def _entries(sheet, width: int):
    """(row number, values) of every row that holds something."""
    for number, row in stored_rows(sheet, max_col=width, min_row=2):
        if any(v is not None for v in row):
            yield number, row


_ZONED = "a time with time zone, e.g. 2027-03-01T07:00:00+01:00"
_EXPECTED = {
    "date": "a date, e.g. 2027-03-01", "meeting_date": "a date, e.g. 2027-03-01",
    "revision": "a whole number from 0", "kind": "original, proposal, confirmed, open or comment",
    "recorded_at": _ZONED, "ended_at": _ZONED + " or empty", "previous_start": _ZONED, "previous_end": _ZONED,
    "new_start": _ZONED, "new_end": _ZONED, "id": "a code (text)", "title": "text",
    "modified_by": "text", "participants": "text or empty", "comment": "text or empty",
    "fs_id": "an FS ID (text)", "project_id": "a Project_ID (text) or empty",
    "meeting_id": "a meeting ID (text) or empty",
}
_RECORD_FIX = ("GridHorizon writes these sheets itself. Restore the value or use an unchanged export "
               "(history folder).")


def _broken(sheet: str, message: str, row: int | None = None, column: str | None = None,
            cell: str | None = None, found: str | None = None, expected: str | None = None,
            fix: str = _RECORD_FIX) -> PlanError:
    """A fault in the MYOP records, with the place it is in."""
    place = sheet + (f", row {row}" if row else "") + (f", column “{column}”" if column else "")
    return PlanError(f"MYOP data cannot be read without loss: {place}: {message}",
                     [Issue(severity="error", sheet=sheet, row=row, column=column, cell=cell, message=message,
                            found=found, expected=expected, fix=fix)])


def _record(sheet, row: int, headers: list[str], model, values: dict, *zoned: str):
    """One row of a record sheet as its model; times are brought to Berlin."""

    def fault(field: str, message: str) -> PlanError:
        position = list(model.model_fields).index(field)
        header = headers[position]
        return _broken(sheet.title, message, row, header, f"{get_column_letter(position + 1)}{row}",
                       shown(values.get(field)), _EXPECTED.get(field))

    try:
        entry = model.model_validate(values)
    except ValidationError as error:
        field = str(error.errors()[0]["loc"][0])
        raise fault(field, f"{shown(values.get(field))!r} does not fit this column.") from error
    for field in zoned:
        value = getattr(entry, field)
        if value is not None:
            if value.tzinfo is None:
                raise fault(field, f"Times in the MYOP sheets need a time zone ({field}).")
            setattr(entry, field, value.astimezone(TIMEZONE))
    return entry


def _measure_rows(sheet, plan: Plan) -> tuple[dict, dict]:
    """The MYOP cells of the rows that measures came from, and nothing else of the sheet."""
    headers = [c.value for c in sheet[1]]
    positions = {c: headers.index(c) for c in COLUMNS if c in headers}
    needed = {t.row for m in plan.measures for t in m.targets}
    found: dict[int, tuple] = {}
    if positions and needed:
        rows = stored_rows(sheet, max_col=max(positions.values()) + 1, max_row=max(needed), min_row=2)
        for number, row in rows:
            if number in needed:
                found[number] = tuple(row[positions[c]] if c in positions and positions[c] < len(row) else None
                                      for c in COLUMNS)
    return found, positions


def _agreed(sheet, plan: Plan) -> None:
    """The MYOP cells next to the measures."""
    rows, positions = _measure_rows(sheet, plan)
    empty = (None,) * len(COLUMNS)

    def fault(row: int, number: int, message: str, expected: str, fix: str = _RECORD_FIX) -> PlanError:
        header = COLUMNS[number]
        position = positions.get(header)
        cell = f"{get_column_letter(position + 1)}{row}" if position is not None else None
        return _broken(sheet.title, message, row, header, cell, shown(rows.get(row, empty)[number]), expected, fix)

    for m in plan.measures:
        if not m.targets:
            continue
        row = m.targets[0].row
        snapshot = rows.get(row, empty)
        for target in m.targets[1:]:
            other = rows.get(target.row, empty)
            if other != snapshot:
                number = next(i for i in range(len(COLUMNS)) if other[i] != snapshot[i])
                raise fault(target.row, number, f"Conflicting MYOP data for {m.id}.",
                            f"as in row {row}: {shown(snapshot[number])}",
                            "Enter the same MYOP values in all rows of one measure.")
        fs_id, start, end, status, _, _, _, revision = snapshot
        m.fs_id = str(fs_id or "")
        times = []
        for number, value in ((1, start), (2, end)):
            try:
                moment = datetime.fromisoformat(str(value)) if value else None
            except ValueError as error:
                raise fault(row, number, f"Invalid MYOP period for {m.id}: {shown(value)!r} is not a time.",
                            _ZONED) from error
            if moment is not None and moment.tzinfo is None:
                raise fault(row, number, f"Invalid MYOP period for {m.id}: the time zone is missing.", _ZONED)
            times.append(moment)
        m.myop_start, m.myop_end = times
        m.myop_status = str(status or "")
        try:
            m.revision = int(revision or 0)
        except (ValueError, TypeError) as error:
            raise fault(row, 7, f"The MYOP revision of {m.id} is not a number.", "a whole number from 0") from error
        if m.revision < 0:
            raise fault(row, 7, f"A MYOP revision must not be negative ({m.id}).", "a whole number from 0")
        if bool(start) != bool(end):
            raise fault(row, 2 if start else 1, f"Invalid MYOP period for {m.id}: start and end belong together.",
                        "both cells filled or both empty")
        if start:
            if m.myop_end < m.myop_start:
                raise fault(row, 2, f"Invalid MYOP period for {m.id}: the end is before the start.",
                            f"a time after {shown(m.myop_start)}")
            if m.type != "FS" or m.end is None:
                raise fault(row, 1, f"MYOP dates are only possible for outages with an end ({m.id}).",
                            "empty")
            m.myop_start, m.myop_end = m.myop_start.astimezone(TIMEZONE), m.myop_end.astimezone(TIMEZONE)


def restore(book, plan: Plan, measure_sheet: str | None) -> None:
    from .myop import initialize
    if measure_sheet:
        _agreed(book[measure_sheet], plan)
    seen_entries: dict[str, int] = {}
    if (history := _record_sheet(book, HISTORY)) is not None:
        for number, row in _entries(history, len(HISTORY_FIELDS)):
            values = dict(zip(HISTORY_FIELDS, row))
            values['comment'] = values.get('comment') or ''
            entry = _record(history, number, HISTORY_HEADERS, DiscussionEntry, values,
                            "recorded_at", "previous_start", "previous_end", "new_start", "new_end")
            if entry.id in seen_entries:
                raise _broken(history.title, "Duplicate MYOP history entries.", number, HISTORY_HEADERS[0],
                              f"A{number}", f"{entry.id} is already in row {seen_entries[entry.id]}",
                              "each Event ID once")
            seen_entries[entry.id] = number
            plan.discussion_history.append(entry)
    if (meetings := _record_sheet(book, MEETINGS)) is not None:
        seen_meetings: dict[str, int] = {}
        still_open: int | None = None
        for number, row in _entries(meetings, len(Meeting.model_fields)):
            if row[0]:
                values = dict(zip(Meeting.model_fields, row))
                values['participants'] = values.get('participants') or ''
                meeting = _record(meetings, number, MEETING_HEADERS, Meeting, values, "ended_at")
                if meeting.id in seen_meetings:
                    raise _broken(meetings.title, "A meeting ID is used more than once.", number,
                                  MEETING_HEADERS[0], f"A{number}",
                                  f"{meeting.id} is already in row {seen_meetings[meeting.id]}", "each ID once")
                seen_meetings[meeting.id] = number
                if meeting.ended_at is None:
                    if still_open:
                        raise _broken(meetings.title, "The file contains several open meetings.", number,
                                      MEETING_HEADERS[5], f"F{number}",
                                      f"open in row {still_open} and row {number}", "at most one without Ended At")
                    still_open = number
                plan.meetings.append(meeting)
    if (order := _record_sheet(book, ORDER)) is not None:
        plan.row_order = [str(row[0]) for _, row in _entries(order, 1) if row[0]]
    try:
        initialize(plan)
    except ValueError as error:
        raise _broken(measure_sheet or "Measures", str(error), expected="each FS_ID belongs to exactly one measure",
                      fix="Clear the FS_ID column of the copied row, or keep the values different.") from error
    # after initialize: it adds entries with ids that a file could have used itself
    if len({e.id for e in plan.discussion_history}) != len(plan.discussion_history):
        raise _broken(HISTORY, "Duplicate MYOP history entries.", expected="each Event ID once")
    # Historic records may refer to equipment absent from the current map. Keep them intact.


def _extent(sheet) -> tuple[int, int]:
    """The last row and column that hold a value; formatting alone does not count."""
    filled = [position for position, cell in sheet._cells.items() if cell.value is not None]
    return max((r for r, _ in filled), default=1), max((c for _, c in filled), default=1)


def _unmerge(sheet, last_row: int, last_column: int) -> None:
    """An Excel table cannot hold merged cells: dissolve those in its area. The value of a
    merged range stays in its first cell."""
    dissolved = [m for m in sheet.merged_cells.ranges if m.min_row <= last_row and m.min_col <= last_column]
    if not dissolved:
        return
    columns: dict[int, list[int]] = {}  # row -> columns of the cells that exist
    for row, column in sheet._cells:
        columns.setdefault(row, []).append(column)
    rows = sorted(columns)
    for merged in dissolved:
        sheet.merged_cells.ranges.remove(merged)
        for row in rows[bisect_left(rows, merged.min_row):bisect_right(rows, merged.max_row)]:
            for column in columns[row]:
                if merged.min_col <= column <= merged.max_col and (row, column) != (merged.min_row, merged.min_col):
                    sheet._cells[row, column].value = None


_CELL = 32767  # characters Excel holds in one cell


def _in_cells(names: list[str]) -> list[str]:
    """The names, joined into as many cells as they need."""
    cells: list[list[str]] = [[]]
    length = 0
    for name in names:
        if cells[-1] and length + 2 + len(name) > _CELL:
            cells.append([])
            length = 0
        length += len(name) + (2 if cells[-1] else 0)
        cells[-1].append(name)
    return [", ".join(found) for found in cells]


def export(data: bytes, plan: Plan) -> bytes:
    book = load_full(data)
    name = measure_sheet_name(book.sheetnames)
    sheet = book[name] if name else None
    if sheet is not None:
        last_row, last_column = _extent(sheet)
        headers = [sheet.cell(1, c).value for c in range(1, last_column + 1)]
        headers += [c for c in COLUMNS if c not in headers]
        _unmerge(sheet, last_row, len(headers))
        positions = {}
        for header in COLUMNS:
            col = headers.index(header) + 1
            positions[header] = col
            cell = sheet.cell(1, col, header)
            cell.font = Font(name="Arial", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="49443C")
            cell.comment = Comment(GROUP + ". Planning coordination; not an operational clearance.", "GridHorizon")
            sheet.column_dimensions[cell.column_letter].width = 28
        history = {}
        for e in plan.discussion_history:
            if e.fs_id and e.kind != 'original':
                history.setdefault(e.fs_id, []).append(e)
        for m in plan.measures:
            events = sorted(history.get(m.fs_id, []), key=lambda e: (e.meeting_date, e.recorded_at))
            last = events[-1] if events else None
            comments = '\n'.join(f"{e.meeting_date:%d.%m.%Y} · {e.modified_by}: {e.comment}" for e in events if e.comment)
            # Excel limits one cell to 32767 characters; overflow remains in the history sheet.
            if len(comments) > 32700:
                comments = comments[:32600] + '\n… Full comments: MYOP Discussion History'
            values = [m.fs_id, m.myop_start, m.myop_end, m.myop_status,
                      last.meeting_date if last else None, comments,
                      last.modified_by if last else None, m.revision]
            for target in m.targets:
                for header, value in zip(COLUMNS, values):
                    _set(sheet.cell(target.row, positions[header]), value)
        _structured_table(book, sheet, "GridHorizon_Measures", len(headers), last_row)
    def records(name, headers, rows):
        for title in [t for t in book.sheetnames if t.casefold() == name.casefold()]:
            del book[title]
        ws = book.create_sheet(name)
        if ws.title != name:
            raise ValueError(f"The sheet {name!r} cannot be created.")
        ws.append(headers)
        body = book._fonts.add(Font(name="Arial", size=11))  # one for all cells: histories get long
        for row_number, row in enumerate(rows, 2):
            for column, value in enumerate(row, 1):
                cell = ws.cell(row_number, column)
                _set(cell, value)
                if not cell._style:
                    cell._style = StyleArray()
                cell._style.fontId = body
        ws.freeze_panes = "A2"
        for cell in ws[1]:
            cell.font = Font(name="Arial", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="49443C")
            ws.column_dimensions[cell.column_letter].width = 24
        _structured_table(book, ws, name.replace(' ', '_'), len(headers), ws.max_row)
        return ws
    records(HISTORY, HISTORY_HEADERS, ([getattr(e, f) for f in HISTORY_FIELDS] for e in plan.discussion_history))
    records(MEETINGS, MEETING_HEADERS, ([getattr(m, f) for f in Meeting.model_fields] for m in plan.meetings))
    records(ORDER, ["FS_ID"], ([v] for v in plan.row_order))
    meeting_events = {}
    for event in plan.discussion_history:
        if event.meeting_id:
            meeting_events.setdefault(event.meeting_id, []).append(event)
    measures_by_id = {m.fs_id: m.id for m in plan.measures}
    def details(events, kinds):
        lines = []
        for event in events:
            if event.kind not in kinds:
                continue
            target = measures_by_id.get(event.fs_id, event.fs_id) or event.project_id or ''
            dates = (event.previous_start, event.previous_end, event.new_start, event.new_end)
            period = "{:%d.%m.%Y %H:%M} – {:%d.%m.%Y %H:%M} → {:%d.%m.%Y %H:%M} – {:%d.%m.%Y %H:%M}".format(
                *dates) if all(dates) else ''
            lines.append(f"{target}: {period} {event.comment}".strip())
        text = '\n'.join(lines)
        return text if len(text) < 32700 else text[:32600] + '\n… Full text: MYOP Discussion History'
    def summary():
        for m in plan.meetings:
            events = meeting_events.get(m.id, [])
            projects = _in_cells(sorted({e.project_id for e in events if e.project_id}))
            outages = _in_cells(sorted({measures_by_id.get(e.fs_id, e.fs_id) for e in events if e.fs_id}))
            yield [m.date, m.title, m.participants, m.modified_by, "Ended" if m.ended_at else "Active",
                   len({e.fs_id for e in events if e.fs_id}),
                   sum(e.kind == "confirmed" for e in events),
                   sum(bool(e.comment) for e in events),
                   sum(e.kind == "open" for e in events),
                   projects[0], "MYOP coordination is not a binding operational clearance.", outages[0],
                   details(events, {'confirmed', 'proposal'}), details(events, {'comment'}), details(events, {'open'})]
            # what does not fit into one cell goes on in further rows
            for n in range(1, max(len(projects), len(outages))):
                yield [m.date, m.title, '', '', "Continued", None, None, None, None,
                       projects[n] if n < len(projects) else '', '', outages[n] if n < len(outages) else '', '', '', '']
    records(SUMMARY, ["Meeting Date", "Title", "Participants", "Modified By", "Status",
        "Outages", "Date Changes", "Comments", "Open Points", "Projects", "Note",
        "Discussed Outages", "Date Changes – Details", "Comments – Details", "Open Points – Details"], summary())
    output = save_sharing_texts(book)
    book.close()
    return _keep_formula_values(data, output)
