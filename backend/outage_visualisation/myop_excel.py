"""MYOP workbook extension. Original sheets, cells and formulas remain in place."""
import io
import posixpath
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

from .model import DiscussionEntry, Meeting, Plan

GROUP = "Discussed in MYOP"
COLUMNS = ["FS_ID", *[f"{GROUP} | {name}" for name in (
    "MYOP Start", "MYOP End", "MYOP Status", "Meeting Date", "Comment", "Modified By", "Revision")]]
HISTORY = "MYOP Discussion History"
MEETINGS = "MYOP Meetings"
ORDER = "MYOP Row Order"
HISTORY_HEADERS = ["Event ID", "FS_ID", "Project_ID", "Meeting ID", "Meeting Date", "Recorded At",
                   "Modified By", "Type", "Previous Start", "Previous End", "New Start", "New End", "Comment", "Revision"]
HISTORY_FIELDS = list(DiscussionEntry.model_fields)
MEETING_HEADERS = ["Meeting ID", "Meeting Date", "Title", "Participants", "Modified By", "Ended At"]


def _keep_query_parts(old, new) -> dict[str, bytes]:
    """Keep the source connections and query-table relationships used by SharePoint exports."""
    extra = {name: old.read(name) for name in old.namelist()
             if name == 'xl/connections.xml' or name.startswith('xl/queryTables/')}
    def tables(archive):
        return {fromstring(archive.read(name)).attrib['displayName']: name for name in archive.namelist()
                if name.startswith('xl/tables/') and name.endswith('.xml') and '/_rels/' not in name}
    before, after = tables(old), tables(new)
    for name in before.keys() & after.keys():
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
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    rel = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
    def paths(archive):
        relationships = {r.attrib['Id']: r.attrib['Target'] for r in fromstring(archive.read('xl/_rels/workbook.xml.rels'))}
        return {s.attrib['name']: posixpath.normpath(posixpath.join('xl', relationships[s.attrib[rel]]))
                .lstrip('/') for s in fromstring(archive.read('xl/workbook.xml')).find(f'{ns}sheets')}
    with ZipFile(io.BytesIO(source)) as old, ZipFile(io.BytesIO(generated)) as new:
        before, after = paths(old), paths(new)
        replacements = _keep_query_parts(old, new)
        for title in before.keys() & after.keys():
            old_cells = {c.attrib['r']: c for c in fromstring(old.read(before[title])).iter(f'{ns}c') if c.find(f'{ns}f') is not None}
            if not old_cells:
                continue
            root = fromstring(new.read(after[title]))
            for cell in root.iter(f'{ns}c'):
                previous = old_cells.get(cell.attrib['r'])
                if previous is None or cell.find(f'{ns}f') is None:
                    continue
                cached = previous.find(f'{ns}v')
                if cached is not None:
                    current = cell.find(f'{ns}v')
                    if current is not None:
                        cell.remove(current)
                    cell.append(deepcopy(cached))
                    if 't' in previous.attrib:
                        cell.set('t', previous.attrib['t'])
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
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    sheet.add_table(table)


def restore(book, plan: Plan, measure_sheet: str | None) -> None:
    from .myop import initialize
    if measure_sheet:
        sheet = book[measure_sheet]
        headers = [c.value for c in sheet[1]]
        positions = {c: headers.index(c) for c in COLUMNS if c in headers}
        rows = {i: row for i, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), 2)}
        for m in plan.measures:
            snapshots = []
            for t in m.targets:
                row = rows[t.row]
                snapshots.append(tuple(row[positions[c]] if c in positions and positions[c] < len(row) else None for c in COLUMNS))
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
    if HISTORY in book.sheetnames:
        for row in book[HISTORY].iter_rows(min_row=2, values_only=True):
            if any(v is not None for v in row):
                values = dict(zip(HISTORY_FIELDS, row))
                values['comment'] = values.get('comment') or ''
                plan.discussion_history.append(DiscussionEntry.model_validate(values))
        ids = [e.id for e in plan.discussion_history]
        if len(set(ids)) != len(ids):
            raise ValueError("Doppelte MYOP-Historieneinträge.")
    if MEETINGS in book.sheetnames:
        for row in book[MEETINGS].iter_rows(min_row=2, values_only=True):
            if row[0]:
                values = dict(zip(Meeting.model_fields, row))
                values['participants'] = values.get('participants') or ''
                plan.meetings.append(Meeting.model_validate(values))
    if ORDER in book.sheetnames:
        plan.row_order = [str(row[0]) for row in book[ORDER].iter_rows(min_row=2, values_only=True) if row[0]]
    initialize(plan)
    # Historic records may refer to equipment absent from the current map. Keep them intact.
    if any(m.revision < 0 for m in plan.measures):
        raise ValueError("Eine MYOP-Revision darf nicht negativ sein.")


def export(data: bytes, plan: Plan) -> bytes:
    from .excel import _key
    book = load_workbook(io.BytesIO(data), data_only=False)
    sheet = next((s for s in book if _key(s.title) in {_key(n) for n in (
        "Massnahmen", "Maßnahmen", "Outage_Visualisation_Outages", "Measures")}), None)
    if sheet is not None:
        headers = [c.value for c in sheet[1]]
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
        _structured_table(book, sheet, "GridHorizon_Massnahmen", len(headers), sheet.max_row)
    def records(name, headers, rows):
        if name in book.sheetnames:
            del book[name]
        ws = book.create_sheet(name)
        ws.append(headers)
        for row_number, row in enumerate(rows, 2):
            for column, value in enumerate(row, 1):
                cell = ws.cell(row_number, column)
                _set(cell, value)
                cell.font = Font(name="Arial", size=11)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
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
    records("MYOP Meeting Summary", ["Meeting Date", "Title", "Participants", "Modified By", "Status",
        "Freischaltungen", "Terminänderungen", "Kommentare", "Offene Punkte", "Projekte", "Hinweis",
        "Besprochene Freischaltungen", "Terminänderungen – Details", "Kommentare – Details", "Offene Punkte – Details"], (
        [m.date, m.title, m.participants, m.modified_by, "Beendet" if m.ended_at else "Aktiv",
         len({e.fs_id for e in plan.discussion_history if e.meeting_id == m.id and e.fs_id}),
         sum(e.kind == "confirmed" for e in plan.discussion_history if e.meeting_id == m.id),
         sum(bool(e.comment) for e in plan.discussion_history if e.meeting_id == m.id),
         sum(e.kind == "open" for e in plan.discussion_history if e.meeting_id == m.id),
         ', '.join(sorted({e.project_id for e in plan.discussion_history if e.meeting_id == m.id and e.project_id})),
         "MYOP-Abstimmung ist keine verbindliche betriebliche Freigabe.",
         ', '.join(sorted({measures_by_id.get(e.fs_id, e.fs_id) for e in meeting_events.get(m.id, []) if e.fs_id})),
         details(meeting_events.get(m.id, []), {'confirmed', 'proposal'}),
         details(meeting_events.get(m.id, []), {'comment'}),
         details(meeting_events.get(m.id, []), {'open'})] for m in plan.meetings))
    output = io.BytesIO()
    book.save(output)
    book.close()
    return _keep_formula_values(data, output.getvalue())
