"""MYOP workbook extension. Original sheets, cells and formulas remain in place."""
import io
import posixpath
import re
from copy import deepcopy
from datetime import date, datetime
from zipfile import ZipFile, ZIP_DEFLATED
from xml.etree import ElementTree as ET
from defusedxml.ElementTree import fromstring

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill
from openpyxl.utils.cell import get_column_letter, range_boundaries
from openpyxl.worksheet.table import Table, TableColumn, TableStyleInfo

from .excel import MAX_COLUMNS, MAX_ROWS, measure_sheet_name
from .model import TIMEZONE, DiscussionEntry, Meeting, Plan
from .xlsx_parts import NS, shared_strings, sheet_paths

GROUP = "Discussed in MYOP"
COLUMNS = ["FS_ID", *[f"{GROUP} | {name}" for name in (
    "MYOP Start", "MYOP End", "MYOP Status", "Meeting Date", "Comment", "Modified By", "Revision")]]
HISTORY = "MYOP Discussion History"
MEETINGS = "MYOP Meetings"
ORDER = "MYOP Row Order"
SUMMARY = "MYOP Meeting Summary"
MAX_HISTORY = 100_000
MAX_MEETINGS = 2_000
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
            old_cells = {c.attrib['r']: c for c in fromstring(old.read(before[title])).iter(f'{NS}c') if c.find(f'{NS}f') is not None}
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
            raise ValueError(f"Tabelle {existing.displayName}: Die Datentabelle muss in Spalte A beginnen.")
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
    if any(not isinstance(h, str) or not h.strip() for h in headers) or len(set(headers)) != len(headers):
        raise ValueError(f"Blatt {sheet.title}: Für eine Excel-Tabelle sind eindeutige, nicht leere Spaltenüberschriften erforderlich.")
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
        raise ValueError(f"Das Blatt {name!r} ist mehrfach vorhanden.")
    return book[found[0]] if found else None


def _entries(sheet, width: int, limit: int):
    count = 0
    for row in sheet.iter_rows(min_row=2, max_col=width, values_only=True):
        if any(v is not None for v in row):
            count += 1
            if count > limit:
                raise ValueError(f"Blatt {sheet.title}: mehr als {limit} Einträge.")
            yield row


def _in_berlin(model, *fields: str) -> None:
    for field in fields:
        value = getattr(model, field)
        if value is not None:
            if value.tzinfo is None:
                raise ValueError(f"Zeitangaben in den MYOP-Blättern benötigen eine Zeitzone ({field}).")
            setattr(model, field, value.astimezone(TIMEZONE))


def _measure_rows(sheet, plan: Plan) -> tuple[dict, dict]:
    """The MYOP cells of the rows that measures came from, and nothing else of the sheet."""
    headers = [c.value for c in sheet[1]]
    positions = {c: headers.index(c) for c in COLUMNS if c in headers}
    needed = {t.row for m in plan.measures for t in m.targets}
    found: dict[int, tuple] = {}
    if positions and needed:
        rows = sheet.iter_rows(min_row=2, max_row=max(needed), max_col=max(positions.values()) + 1, values_only=True)
        for number, row in enumerate(rows, 2):
            if number in needed:
                found[number] = tuple(row[positions[c]] if c in positions and positions[c] < len(row) else None
                                      for c in COLUMNS)
    return found, positions


def restore(book, plan: Plan, measure_sheet: str | None) -> None:
    from .myop import initialize
    if measure_sheet:
        rows, _ = _measure_rows(book[measure_sheet], plan)
        for m in plan.measures:
            snapshots = [rows.get(t.row, (None,) * len(COLUMNS)) for t in m.targets]
            if any(s != snapshots[0] for s in snapshots):
                raise ValueError(f"Widersprüchliche MYOP-Daten für {m.id}.")
            if not snapshots:
                continue
            fs_id, start, end, status, _, _, _, revision = snapshots[0]
            m.fs_id = str(fs_id or "")
            m.myop_start = datetime.fromisoformat(str(start)) if start else None
            m.myop_end = datetime.fromisoformat(str(end)) if end else None
            m.myop_status, m.revision = str(status or ""), int(revision or 0)
            if bool(start) != bool(end) or (start and (m.myop_start.tzinfo is None or m.myop_end.tzinfo is None or m.myop_end < m.myop_start)):
                raise ValueError(f"Ungültiger MYOP-Zeitraum für {m.id}.")
            if start:
                if m.type != "FS" or m.end is None:
                    raise ValueError(f"MYOP-Termine sind nur für Freischaltungen mit Ende möglich ({m.id}).")
                _in_berlin(m, "myop_start", "myop_end")
    if (history := _record_sheet(book, HISTORY)) is not None:
        for row in _entries(history, len(HISTORY_FIELDS), MAX_HISTORY):
            values = dict(zip(HISTORY_FIELDS, row))
            values['comment'] = values.get('comment') or ''
            entry = DiscussionEntry.model_validate(values)
            _in_berlin(entry, "recorded_at", "previous_start", "previous_end", "new_start", "new_end")
            plan.discussion_history.append(entry)
    if (meetings := _record_sheet(book, MEETINGS)) is not None:
        for row in _entries(meetings, len(Meeting.model_fields), MAX_MEETINGS):
            if row[0]:
                values = dict(zip(Meeting.model_fields, row))
                values['participants'] = values.get('participants') or ''
                meeting = Meeting.model_validate(values)
                _in_berlin(meeting, "ended_at")
                plan.meetings.append(meeting)
        if len({m.id for m in plan.meetings}) != len(plan.meetings):
            raise ValueError("Eine Besprechungs-ID ist mehrfach vergeben.")
        if sum(m.ended_at is None for m in plan.meetings) > 1:
            raise ValueError("Die Datei enthält mehrere offene Besprechungen.")
    if (order := _record_sheet(book, ORDER)) is not None:
        plan.row_order = [str(row[0]) for row in _entries(order, 1, MAX_ROWS) if row[0]]
    initialize(plan)
    # after initialize: it adds entries with ids that a file could have used itself
    if len({e.id for e in plan.discussion_history}) != len(plan.discussion_history):
        raise ValueError("Doppelte MYOP-Historieneinträge.")
    # Historic records may refer to equipment absent from the current map. Keep them intact.
    if any(m.revision < 0 for m in plan.measures):
        raise ValueError("Eine MYOP-Revision darf nicht negativ sein.")


def _extent(sheet) -> tuple[int, int]:
    """The last row and column that hold a value; formatting alone does not count."""
    filled = [position for position, cell in sheet._cells.items() if cell.value is not None]
    return max((r for r, _ in filled), default=1), max((c for _, c in filled), default=1)


def export(data: bytes, plan: Plan) -> bytes:
    book = load_workbook(io.BytesIO(data), data_only=False)
    name = measure_sheet_name(book.sheetnames)
    sheet = book[name] if name else None
    if sheet is not None:
        last_row, last_column = _extent(sheet)
        if last_row > MAX_ROWS + 1:
            raise ValueError(f"Blatt {sheet.title}: mehr als {MAX_ROWS} Zeilen.")
        if last_column > MAX_COLUMNS:
            raise ValueError(f"Blatt {sheet.title}: mehr als {MAX_COLUMNS} Spalten.")
        headers = [sheet.cell(1, c).value for c in range(1, last_column + 1)]
        positions = {}
        for header in COLUMNS:
            if header not in headers:
                headers.append(header)
            col = headers.index(header) + 1
            positions[header] = col
            cell = sheet.cell(1, col, header)
            cell.font = Font(name="Arial", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="49443C")
            cell.comment = Comment(GROUP + ". Planungsabstimmung; keine betriebliche Freigabe.", "GridHorizon")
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
                comments = comments[:32600] + '\n… Vollständige Kommentare: MYOP Discussion History'
            values = [m.fs_id, m.myop_start, m.myop_end, m.myop_status,
                      last.meeting_date if last else None, comments,
                      last.modified_by if last else None, m.revision]
            for target in m.targets:
                for header, value in zip(COLUMNS, values):
                    _set(sheet.cell(target.row, positions[header]), value)
        _structured_table(book, sheet, "GridHorizon_Massnahmen", len(headers), last_row)
    def records(name, headers, rows):
        for title in [t for t in book.sheetnames if t.casefold() == name.casefold()]:
            del book[title]
        ws = book.create_sheet(name)
        if ws.title != name:
            raise ValueError(f"Das Blatt {name!r} kann nicht angelegt werden.")
        ws.append(headers)
        for row_number, row in enumerate(rows, 2):
            for column, value in enumerate(row, 1):
                cell = ws.cell(row_number, column)
                _set(cell, value)
                cell.font = Font(name="Arial", size=11)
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
            period = (f"{event.previous_start:%d.%m.%Y %H:%M} – {event.previous_end:%d.%m.%Y %H:%M} → "
                      f"{event.new_start:%d.%m.%Y %H:%M} – {event.new_end:%d.%m.%Y %H:%M}") if event.previous_start and event.previous_end else ''
            lines.append(f"{target}: {period} {event.comment}".strip())
        text = '\n'.join(lines)
        return text if len(text) < 32700 else text[:32600] + '\n… Vollständig: MYOP Discussion History'
    records(SUMMARY, ["Meeting Date", "Title", "Participants", "Modified By", "Status",
        "Freischaltungen", "Terminänderungen", "Kommentare", "Offene Punkte", "Projekte", "Hinweis",
        "Besprochene Freischaltungen", "Terminänderungen – Details", "Kommentare – Details", "Offene Punkte – Details"], (
        [m.date, m.title, m.participants, m.modified_by, "Beendet" if m.ended_at else "Aktiv",
         len({e.fs_id for e in meeting_events.get(m.id, []) if e.fs_id}),
         sum(e.kind == "confirmed" for e in meeting_events.get(m.id, [])),
         sum(bool(e.comment) for e in meeting_events.get(m.id, [])),
         sum(e.kind == "open" for e in meeting_events.get(m.id, [])),
         ', '.join(sorted({e.project_id for e in meeting_events.get(m.id, []) if e.project_id})),
         "MYOP-Abstimmung ist keine verbindliche betriebliche Freigabe.",
         ', '.join(sorted({measures_by_id.get(e.fs_id, e.fs_id) for e in meeting_events.get(m.id, []) if e.fs_id})),
         details(meeting_events.get(m.id, []), {'confirmed', 'proposal'}),
         details(meeting_events.get(m.id, []), {'comment'}),
         details(meeting_events.get(m.id, []), {'open'})] for m in plan.meetings))
    output = io.BytesIO()
    book.save(output)
    book.close()
    return _keep_formula_values(data, output.getvalue())
