"""The Excel interface: import of a planning workbook and the matching template.

Sheets: ``Massnahmen`` (one row per measure and equipment), ``Projekte``,
``Projekt_Equipment``, plus ``Betriebsmittel`` (reference list of the loaded map) and
``Anleitung``. A row that has an error is reported and left out; nothing is guessed.
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date, datetime, time
from typing import Any, Iterable, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .model import (MEASURE_STATUSES, PROJECT_PALETTE, PROJECT_STATUSES, TIMEZONE, Issue, Measure, Plan,
                    Project, Target)
from .svg_map import MapIndex

# column key: (header written to the template, other accepted headers)
MEASURE_COLUMNS: dict[str, tuple[str, ...]] = {
    "id": ("Massnahme_ID", "Maßnahme_ID", "Measure_ID"),
    "type": ("Typ", "Measure_Type", "Maßnahmenart"),
    "circuit": ("Stromkreis_ID", "Circuit_ID"),
    "equipment": ("Equipment_ID", "Equipment", "Betriebsmittel_ID"),
    "start": ("Beginn", "Start_Date", "Start"),
    "end": ("Ende", "End_Date"),
    "status": ("Status",),
    "project": ("Projekt_ID", "Project", "Project_ID", "Projekt"),
    "tso": ("UENB", "ÜNB", "TSO"),
    "reason": ("Grund", "Reason"),
    "responsible": ("Verantwortlich", "Responsible"),
    "comment": ("Kommentar", "Comment"),
}
PROJECT_COLUMNS: dict[str, tuple[str, ...]] = {
    "id": ("Projekt_ID", "Project_ID"),
    "name": ("Projektname", "Name", "Project_Name"),
    "color": ("Farbe", "Color"),
    "status": ("Status",),
    "start": ("Beginn", "Start_Date"),
    "end": ("Ende", "End_Date"),
}
LINK_COLUMNS: dict[str, tuple[str, ...]] = {
    "project": ("Projekt_ID", "Project_ID"),
    "circuit": ("Stromkreis_ID", "Circuit_ID"),
    "equipment": ("Equipment_ID", "Equipment", "Betriebsmittel_ID"),
}
_TYPES = {"fs": "FS", "freischaltung": "FS", "abn": "ABN", "außerbetriebnahme": "ABN",
          "ausserbetriebnahme": "ABN", "ibn": "IBN", "inbetriebnahme": "IBN"}
_STATUS_GERMAN = {
    "entwurf": "Draft", "beantragt": "Requested", "in abstimmung": "Under Coordination",
    "abgestimmt": "Coordinated", "bestätigt": "Confirmed", "in durchführung": "In Progress",
    "abgeschlossen": "Completed", "verschoben": "Postponed", "abgelehnt": "Rejected", "storniert": "Cancelled",
}
MAX_ROWS = 20_000
_MAX_UNPACKED = 80 * 1024 * 1024


class PlanError(ValueError):
    """The workbook cannot be read at all."""


def _key(value: Any) -> str:
    return re.sub(r"[\s_\-]+", "", str(value or "")).casefold()


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


class _Sheet:
    """A worksheet addressed by column keys; collects issues with their position."""

    def __init__(self, worksheet, columns: dict[str, tuple[str, ...]], issues: list[Issue]) -> None:
        self.name, self.issues = worksheet.title, issues
        self.titles = {k: names[0] for k, names in columns.items()}
        rows = worksheet.iter_rows(values_only=True)
        header = next(rows, ()) or ()
        positions = {_key(cell): i for i, cell in enumerate(header) if cell is not None}
        self.positions = {}
        for key, names in columns.items():
            found = next((positions[_key(n)] for n in names if _key(n) in positions), None)
            if found is not None:
                self.positions[key] = found
        self.rows = []
        for number, row in enumerate(rows, start=2):
            if number > MAX_ROWS + 1:
                self.report("error", number, None, f"Mehr als {MAX_ROWS} Zeilen; der Rest wurde nicht gelesen.")
                break
            values = {k: row[i] if i < len(row) else None for k, i in self.positions.items()}
            if any(_clean(v) for v in values.values()):
                self.rows.append((number, values))

    def require(self, *keys: str) -> bool:
        missing = [self.titles[k] for k in keys if k not in self.positions]
        if missing:
            self.report("error", 1, None, "Pflichtspalte fehlt: " + ", ".join(missing))
        return not missing

    def report(self, severity: str, row: Optional[int], key: Optional[str], message: str, **about) -> None:
        self.issues.append(Issue(severity=severity, sheet=self.name, row=row,
                                 column=self.titles.get(key) if key else None, message=message, **about))


class _Resolver:
    """Finds the equipment a row means. Ids are matched exactly, never by similarity."""

    def __init__(self, index: MapIndex) -> None:
        self.index = index
        self.lookup: dict[str, str] = {}
        for element in index.elements.values():
            for alias in (element.id, element.code, element.uuid):
                if alias:
                    self.lookup[alias.casefold()] = element.id

    def find(self, text: str) -> Optional[str]:
        wanted = text.casefold()
        return self.lookup.get(wanted) or self.lookup.get(wanted.replace("/", "_"))

    def target(self, sheet: _Sheet, row: int, values: dict) -> Optional[str]:
        circuit_text, equipment_text = _clean(values.get("circuit")), _clean(values.get("equipment"))
        entry = _clean(values.get("id") or values.get("project")) or None

        def fail(kind: str, key: str, text: str, message: str) -> None:
            sheet.report("error", row, key, message, kind=kind, reference=text, entry=entry)

        if not circuit_text and not equipment_text:
            sheet.report("error", row, "equipment", "Weder Stromkreis_ID noch Equipment_ID angegeben.", entry=entry)
            return None
        circuit = None
        if circuit_text:
            circuit = self.find(circuit_text)
            if circuit is None:
                return fail("missing", "circuit", circuit_text,
                            f"{circuit_text!r} ist in der geladenen Karte nicht vorhanden.")
            if self.index.elements[circuit].type != "SK":
                return fail("mismatch", "circuit", circuit_text, f"{circuit_text!r} ist kein Stromkreis.")
        found, key, text = circuit, "circuit", circuit_text
        if equipment_text:
            found, key, text = self.find(equipment_text), "equipment", equipment_text
            if found is None:
                return fail("missing", key, text, f"{text!r} ist in der geladenen Karte nicht vorhanden.")
            if circuit and self.index.elements[found].circuit != circuit:
                return fail("mismatch", key, text, f"{text!r} gehört nicht zum Stromkreis {circuit_text!r}.")
        if not self.index.elements[found].drawn:
            return fail("undrawn", key, text, f"{text!r} steht in der Karte, hat dort aber kein Symbol.")
        return found


def _moment(value: Any, end: bool) -> datetime:
    """A point in time in Europe/Berlin. A plain date (or midnight as an end) covers the
    whole day."""
    if isinstance(value, datetime):
        moment, whole_day = value, end and value.time() == time(0)
    elif isinstance(value, date):
        moment, whole_day = datetime.combine(value, time(0)), end
    else:
        text = _clean(value)
        for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d.%m.%Y %H:%M", "%Y-%m-%d", "%d.%m.%Y"):
            try:
                moment = datetime.strptime(text, pattern)
            except ValueError:
                continue
            whole_day = end and "%H" not in pattern
            break
        else:
            raise ValueError(f"{text!r} ist kein Datum (erwartet z. B. 01.03.2027 07:00).")
    if whole_day:
        moment = moment.replace(hour=23, minute=59, second=59)
    return moment.replace(tzinfo=TIMEZONE) if moment.tzinfo is None else moment.astimezone(TIMEZONE)


def _status(text: str, allowed: Iterable[str]) -> Optional[str]:
    german = _STATUS_GERMAN.get(text.casefold())
    return next((s for s in allowed if _key(s) == _key(german or text)), None)


def _dates(sheet: _Sheet, row: int, values: dict, need_start: bool, need_end: bool):
    found: dict[str, Optional[datetime]] = {"start": None, "end": None}
    for key, required in (("start", need_start), ("end", need_end)):
        if not _clean(values.get(key)):
            if required:
                sheet.report("error", row, key, "Datum fehlt.")
                return None
            continue
        try:
            found[key] = _moment(values[key], key == "end")
        except ValueError as error:
            sheet.report("error", row, key, str(error))
            return None
    if found["start"] and found["end"] and found["end"] < found["start"]:
        sheet.report("error", row, "end", "Ende liegt vor Beginn.")
        return None
    return found


def _open(data: bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > _MAX_UNPACKED:
                raise PlanError("Die Arbeitsmappe ist entpackt zu groß.")
        return load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except PlanError:
        raise
    except Exception as error:
        raise PlanError("Die Datei ist keine lesbare Excel-Arbeitsmappe (.xlsx).") from error


def read_plan(data: bytes, filename: str, index: MapIndex, imported_at: Optional[datetime] = None) -> Plan:
    book = _open(data)
    sheets = {_key(name): name for name in book.sheetnames}
    issues: list[Issue] = []

    def sheet(columns, *names) -> Optional[_Sheet]:
        name = next((sheets[_key(n)] for n in names if _key(n) in sheets), None)
        return _Sheet(book[name], columns, issues) if name else None

    measures_sheet = sheet(MEASURE_COLUMNS, "Massnahmen", "Maßnahmen", "Outage_Visualisation_Outages", "Measures")
    projects_sheet = sheet(PROJECT_COLUMNS, "Projekte", "Outage_Visualisation_Projects", "Projects")
    links_sheet = sheet(LINK_COLUMNS, "Projekt_Equipment", "Project_Equipment")
    if measures_sheet is None and projects_sheet is None:
        raise PlanError("Die Arbeitsmappe enthält weder ein Blatt 'Massnahmen' noch 'Projekte'.")
    resolver = _Resolver(index)
    projects = _read_projects(projects_sheet, links_sheet, resolver)
    measures = _read_measures(measures_sheet, resolver, {p.id for p in projects})
    plan = Plan(filename=filename, imported_at=imported_at or datetime.now(TIMEZONE), measures=measures, projects=projects,
                issues=issues)
    try:
        from .myop_excel import restore
        restore(book, plan, measures_sheet.name if measures_sheet else None)
    except (ValueError, TypeError, KeyError) as error:
        raise PlanError(f"MYOP-Daten können nicht verlustfrei gelesen werden: {error}") from error
    finally:
        book.close()
    return plan


def _read_measures(sheet: Optional[_Sheet], resolver: _Resolver, project_ids: set[str]) -> list[Measure]:
    if sheet is None or not sheet.require("id", "type", "start"):
        return []
    if "circuit" not in sheet.positions and "equipment" not in sheet.positions:
        sheet.report("error", 1, None, "Es fehlt die Spalte Stromkreis_ID oder Equipment_ID.")
        return []
    measures: dict[tuple, Measure] = {}
    types: dict[str, str] = {}
    for row, values in sheet.rows:
        identifier = _clean(values.get("id"))
        if not identifier:
            sheet.report("error", row, "id", "Massnahme_ID fehlt.")
            continue
        kind = _TYPES.get(_clean(values.get("type")).casefold())
        if kind is None:
            sheet.report("error", row, "type", f"Unbekannter Typ {_clean(values.get('type'))!r} (FS, ABN oder IBN).")
            continue
        if types.setdefault(identifier, kind) != kind:
            sheet.report("error", row, "type", f"{identifier} ist bereits als {types[identifier]} geführt.")
            continue
        text = _clean(values.get("status"))
        status = _status(text, MEASURE_STATUSES) if text else "Draft"
        if status is None:
            sheet.report("error", row, "status", f"Unbekannter Status {text!r}.")
            continue
        if not text:
            sheet.report("warning", row, "status", "Kein Status; als Draft geführt.")
        found = _dates(sheet, row, values, need_start=True, need_end=kind == "FS")
        if found is None:
            continue
        target = resolver.target(sheet, row, values)
        if target is None:
            continue
        project = _clean(values.get("project")) or None
        if project and project not in project_ids:
            sheet.report("warning", row, "project", f"Projekt {project!r} steht nicht im Blatt Projekte.")
        details = {k: _clean(values.get(k)) or None for k in ("tso", "reason", "responsible", "comment")}
        # rows of one measure with different dates or states stay separate entries
        key = (identifier, status, found["start"], found["end"], project)
        measure = measures.get(key)
        if measure is None:
            measure = measures[key] = Measure(id=identifier, type=kind, status=status, project_id=project,
                                              start=found["start"], end=found["end"], **details)
        if any(t.element_id == target for t in measure.targets):
            sheet.report("warning", row, None, "Doppelte Zeile; nur einmal übernommen.")
            continue
        measure.targets.append(Target(element_id=target, row=row))
    return sorted(measures.values(), key=lambda m: (m.start, m.id))


def _read_projects(sheet: Optional[_Sheet], links: Optional[_Sheet], resolver: _Resolver) -> list[Project]:
    projects: dict[str, Project] = {}
    if sheet is not None and sheet.require("id"):
        for row, values in sheet.rows:
            identifier = _clean(values.get("id"))
            if not identifier:
                sheet.report("error", row, "id", "Projekt_ID fehlt.")
                continue
            if identifier in projects:
                sheet.report("error", row, "id", f"Projekt {identifier!r} ist doppelt.")
                continue
            color = _clean(values.get("color"))
            if color and not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
                sheet.report("warning", row, "color", f"Farbe {color!r} ist nicht #RRGGBB; Standardfarbe verwendet.")
                color = ""
            text = _clean(values.get("status"))
            status = _status(text, PROJECT_STATUSES) if text else "In Planning"
            if status is None:
                sheet.report("error", row, "status", f"Unbekannter Projektstatus {text!r}.")
                continue
            found = _dates(sheet, row, values, need_start=False, need_end=False)
            if found is None:
                continue
            projects[identifier] = Project(
                id=identifier, name=_clean(values.get("name")) or identifier, status=status,
                color=color.upper() or PROJECT_PALETTE[len(projects) % len(PROJECT_PALETTE)],
                start=found["start"], end=found["end"])
    if links is not None and links.require("project"):
        for row, values in links.rows:
            identifier = _clean(values.get("project"))
            if identifier not in projects:
                links.report("error", row, "project", f"Projekt {identifier!r} steht nicht im Blatt Projekte.")
                continue
            target = resolver.target(links, row, values)
            if target and target not in projects[identifier].element_ids:
                projects[identifier].element_ids.append(target)
    return list(projects.values())


# ------------------------------------------------------------------ writing

_TYPE_NAMES = {"SK": "Stromkreis", "BEIN": "Bein", "SKZ": "Abschnitt", "UA": "Umspannanlage",
               "SS": "Sammelschiene", "TR": "Transformator", "VS": "Virtuelle Station",
               "KUE": "Kabelübergang", "END": "Offenes Ende"}
_ORDER = ("SK", "BEIN", "SKZ", "UA", "SS", "TR", "VS", "KUE", "END")
_GUIDE = (
    ("Blatt Massnahmen", "Eine Zeile je Maßnahme und Betriebsmittel. Mehrere Betriebsmittel: gleiche Massnahme_ID wiederholen."),
    ("Massnahme_ID", "Pflicht. Eigene Kennung, z. B. FS-2027-001."),
    ("Typ", "Pflicht. FS (Freischaltung), ABN (Außerbetriebnahme) oder IBN (Inbetriebnahme)."),
    ("Stromkreis_ID", "Ganzer Stromkreis. Mit Equipment_ID zusammen: prüft, dass das Teil zum Stromkreis gehört."),
    ("Equipment_ID", "Einzelnes Teil: Bein (…_B1), Abschnitt, Trafo, Sammelschiene, Anlage. Auswahl: Blatt Betriebsmittel."),
    ("Beginn / Ende", "Datum oder Datum mit Uhrzeit, Zeitzone Europe/Berlin. Ende ist bei FS Pflicht; ein Ende ohne Uhrzeit gilt bis Tagesende."),
    ("Status", ", ".join(MEASURE_STATUSES) + " (leer = Draft)."),
    ("Blatt Projekte", "Projekt_ID, Projektname, Farbe (#RRGGBB, optional), Status, Beginn, Ende."),
    ("Blatt Projekt_Equipment", "Zuordnung Projekt zu Betriebsmitteln; Projekte sind auch ohne Maßnahmen sichtbar."),
    ("Hinweis", "Planungsdaten. Eine geplante Freischaltung ist kein bestätigter Schaltzustand."),
)


def _append(worksheet, values: Iterable[Any]) -> None:
    row = []
    for value in values:
        if isinstance(value, datetime) and value.tzinfo:
            value = value.astimezone(TIMEZONE).replace(tzinfo=None)
        if isinstance(value, (str, datetime)):
            # formatted before it is appended: finding the appended row again (max_row) walks
            # every cell of the sheet, which for a large map took seconds
            cell = Cell(worksheet, value=value)
            if isinstance(value, str):
                cell.data_type = "s"  # text from a map or a user is never a formula
            else:
                cell.number_format = "DD.MM.YYYY HH:MM"
            value = cell
        row.append(value)
    worksheet.append(row)


def _table(worksheet, headers: list[str], widths: list[int]) -> None:
    worksheet.append(headers)
    for column, (cell, width) in enumerate(zip(worksheet[1], widths)):
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="14344A")
        worksheet.column_dimensions[cell.column_letter].width = width
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = f"A1:{worksheet.cell(1, len(headers)).column_letter}1"


def _choice(worksheet, formula: str, column: str) -> None:
    rule = DataValidation(type="list", formula1=formula, allow_blank=True, showErrorMessage=True,
                          errorTitle="Unbekannter Wert", error="Bitte einen Wert aus der Liste wählen.")
    worksheet.add_data_validation(rule)
    rule.add(f"{column}2:{column}2000")


def write_workbook(index: MapIndex, measures: Iterable[Measure] = (), projects: Iterable[Project] = ()) -> bytes:
    """The input template for a map, optionally filled with measures and projects."""
    book = Workbook()
    sheet = book.active
    sheet.title = "Massnahmen"
    _table(sheet, [names[0] for names in MEASURE_COLUMNS.values()],
           [18, 8, 20, 24, 18, 18, 20, 14, 12, 32, 18, 32])
    for measure in measures:
        for target in measure.targets:
            element = index.elements[target.element_id]
            whole = element.type == "SK"
            _append(sheet, [measure.id, measure.type, element.circuit, None if whole else element.id,
                            measure.start, measure.end, measure.status, measure.project_id, measure.tso,
                            measure.reason, measure.responsible, measure.comment])
    project_sheet = book.create_sheet("Projekte")
    _table(project_sheet, [names[0] for names in PROJECT_COLUMNS.values()], [14, 40, 10, 16, 18, 18])
    link_sheet = book.create_sheet("Projekt_Equipment")
    _table(link_sheet, [names[0] for names in LINK_COLUMNS.values()], [14, 20, 24])
    for project in projects:
        _append(project_sheet, [project.id, project.name, project.color, project.status, project.start, project.end])
        for element_id in project.element_ids:
            element = index.elements[element_id]
            _append(link_sheet, [project.id, element.circuit, None if element.type == "SK" else element.id])
    reference = book.create_sheet("Betriebsmittel")
    _table(reference, ["Equipment_ID", "Art", "Bezeichnung", "Spannung_kV", "Stromkreis_ID", "Stationen",
                       "Betreiber", "UUID"], [24, 18, 70, 13, 20, 50, 18, 38])
    ordered = sorted(index.elements.values(),
                     key=lambda e: (_ORDER.index(e.type) if e.type in _ORDER else 99, e.name.casefold(), e.id))
    for e in ordered:
        _append(reference, [e.id, _TYPE_NAMES.get(e.type, e.type), e.name, e.voltage, e.circuit,
                            ", ".join(index.elements[s].name for s in e.stations), e.operator, e.uuid])
    guide = book.create_sheet("Anleitung")
    _table(guide, ["Feld", "Bedeutung"], [26, 120])
    for entry in _GUIDE:
        _append(guide, entry)
    for row in guide.iter_rows(min_row=2):
        row[1].alignment = Alignment(wrap_text=True, vertical="top")

    circuits = sum(1 for e in ordered if e.type == "SK")
    everything = f"Betriebsmittel!$A$2:$A${len(ordered) + 1}"
    _choice(sheet, '"FS,ABN,IBN"', "B")
    _choice(sheet, '"' + ",".join(MEASURE_STATUSES) + '"', "G")
    _choice(project_sheet, '"' + ",".join(PROJECT_STATUSES) + '"', "D")
    for worksheet, circuit_column, equipment_column in ((sheet, "C", "D"), (link_sheet, "B", "C")):
        if circuits:
            _choice(worksheet, f"Betriebsmittel!$A$2:$A${circuits + 1}", circuit_column)
        _choice(worksheet, everything, equipment_column)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
