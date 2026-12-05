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
from typing import Any, Iterable, Iterator, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import Cell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils.cell import get_column_letter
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
_STATUS_WORDS = ("Entwurf, Beantragt, In Abstimmung, Abgestimmt, Bestätigt, In Durchführung, Abgeschlossen, "
                 "Verschoben, Abgelehnt, Storniert")
MEASURE_SHEETS = ("Massnahmen", "Maßnahmen", "Outage_Visualisation_Outages", "Measures")


_DATE = "Datum oder Datum mit Uhrzeit, z. B. 01.03.2027 07:00 (oder eine echte Excel-Datumszelle)"
_HEADER_SEARCH = 30  # rows looked through for headers that are not in the first one


class PlanError(ValueError):
    """The workbook cannot be taken over. ``issues`` says why, one entry per place."""

    def __init__(self, message: str, issues: list[Issue] | None = None) -> None:
        super().__init__(message)
        self.issues = issues or [Issue(severity="error", sheet="Arbeitsmappe", message=message)]


def shown(value: Any) -> str:
    """The content of a cell, as one would read it."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return "(leer)"
    if isinstance(value, datetime):
        return f"{value:%d.%m.%Y %H:%M}"
    if isinstance(value, date):
        return f"{value:%d.%m.%Y}"
    return str(value).strip()


def _key(value: Any) -> str:
    return re.sub(r"[\s_\-]+", "", str(value or "")).casefold()


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


def measure_sheet_name(names: Iterable[str]) -> Optional[str]:
    """The sheet that holds the measures. Reading and writing have to mean the same one, so a
    workbook with more than one candidate is refused."""
    wanted = {_key(n) for n in MEASURE_SHEETS}
    found = [n for n in names if _key(n) in wanted]
    if len(found) > 1:
        listed = ", ".join(repr(n) for n in found)
        message = f"Die Arbeitsmappe enthält mehrere Maßnahmenblätter ({listed}). Bitte nur eines behalten."
        raise PlanError(message, [Issue(severity="error", sheet="Arbeitsmappe", message=message, found=listed,
                                        expected="genau ein Blatt mit Maßnahmen",
                                        fix="Die anderen Blätter umbenennen oder löschen.")])
    return found[0] if found else None


class _Sheet:
    """A worksheet addressed by column keys; collects issues with their position."""

    def __init__(self, worksheet, columns: dict[str, tuple[str, ...]], issues: list[Issue]) -> None:
        self.name, self.issues = worksheet.title, issues
        self.columns = columns
        self.titles = {k: names[0] for k, names in columns.items()}
        rows = worksheet.iter_rows(values_only=True)
        header = next(rows, ()) or ()
        self.header = header
        positions = {_key(cell): i for i, cell in enumerate(header) if cell is not None}
        self.positions = {}
        for key, names in columns.items():
            found = next((positions[_key(n)] for n in names if _key(n) in positions), None)
            if found is not None:
                self.positions[key] = found
                self.titles[key] = str(header[found]).strip()  # as the file calls it
        self.rows = []
        self.values: dict[int, dict] = {}
        self.first: list[tuple] = []  # to point out headers that stand further down
        for number, row in enumerate(rows, start=2):
            if number <= _HEADER_SEARCH:
                self.first.append(row)
            values = {k: row[i] if i < len(row) else None for k, i in self.positions.items()}
            if any(_clean(v) for v in values.values()):
                self.rows.append((number, values))
                self.values[number] = values

    def require(self, *keys: str) -> bool:
        missing = [k for k in keys if k not in self.positions]
        if missing:
            self.headers_missing("Pflichtspalte fehlt: " + ", ".join(self.titles[k] for k in missing), missing)
        return not missing

    def headers_missing(self, message: str, keys: list[str]) -> None:
        present = [repr(_clean(c)) for c in self.header if _clean(c)]
        expected = "; ".join(self.columns[k][0] + (f" (auch {', '.join(self.columns[k][1:])})"
                                                   if len(self.columns[k]) > 1 else "") for k in keys)
        wanted = {_key(n) for names in self.columns.values() for n in names}
        elsewhere = next((number for number, row in enumerate(self.first, start=2)
                          if sum(_key(c) in wanted for c in row if c is not None) >= 2), None)
        fix = (f"Die Spaltenüberschriften stehen offenbar in Zeile {elsewhere}. Die Zeilen darüber löschen, "
               "damit sie in Zeile 1 stehen." if elsewhere else
               "Die Spalte in Zeile 1 ergänzen oder umbenennen. Die „Excel-Vorlage“ zeigt den Aufbau.")
        self.issues.append(Issue(severity="error", sheet=self.name, row=1, message=message, fix=fix,
                                 expected=f"in Zeile 1: {expected}",
                                 found="in Zeile 1: " + (", ".join(present) if present else "keine Überschriften")))

    def report(self, severity: str, row: Optional[int], key: Optional[str], message: str, **about) -> None:
        position = self.positions.get(key) if key else None
        if row and position is not None:
            about.setdefault("cell", f"{get_column_letter(position + 1)}{row}")
            about.setdefault("found", shown(self.values.get(row, {}).get(key)))
        self.issues.append(Issue(severity=severity, sheet=self.name, row=row,
                                 column=self.titles.get(key) if key else None, message=message, **about))


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def _unpadded(text: str) -> str:
    """The plain spelling without the leading zeros of its numbers."""
    return _plain(re.sub(r"(?<!\d)0+(?=\d)", "", text))


def _typos(text: str, letters: str) -> Iterator[str]:
    """Every spelling one typing error away: a character missing, too many, wrong or swapped.
    Looking these up costs the same for a map of any size, unlike comparing with every identifier."""
    for at in range(len(text) + 1):
        head, tail = text[:at], text[at:]
        for letter in letters:
            yield head + letter + tail
        if tail:
            yield head + tail[1:]
            for letter in letters:
                yield head + letter + tail[1:]
        if len(tail) > 1:
            yield head + tail[1] + tail[0] + tail[2:]


# an id that is only a UUID, as in the Figma layer tree: nobody types that into a cell
_UUID_ID = re.compile(r"_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)


def _written(index: MapIndex, element_id: Optional[str]) -> Optional[str]:
    """What stands for a piece of equipment in a cell."""
    if not element_id or element_id not in index.elements:
        return element_id
    return index.elements[element_id].code if _UUID_ID.fullmatch(element_id) else element_id


class _Resolver:
    """Finds the equipment a row means. Ids are matched exactly, never by similarity."""

    def __init__(self, index: MapIndex) -> None:
        self.index = index
        self.exact: dict[str, set[str]] = {}
        self.folded: dict[str, set[str]] = {}
        for element in index.elements.values():
            for alias in (element.code, element.uuid):
                if alias:
                    self.exact.setdefault(alias, set()).add(element.id)
                    self.folded.setdefault(alias.casefold(), set()).add(element.id)
        for element in index.elements.values():  # an earlier id, where nothing else reads so
            if element.alias and element.alias not in self.exact:
                self.exact[element.alias] = {element.id}
                self.folded.setdefault(element.alias.casefold(), set()).add(element.id)
        ids: dict[str, set[str]] = {}
        for element_id in index.elements:  # an id wins over a code or UUID that reads the same
            self.exact[element_id] = {element_id}
            ids.setdefault(element_id.casefold(), set()).add(element_id)
        self.folded.update(ids)
        # only needed to explain what was not found
        self._similar: Optional[tuple[dict, dict, dict, str, int]] = None
        self._hints: dict[str, str] = {}

    def candidates(self, text: str) -> set[str]:
        spellings = (text, text.replace("/", "_"))
        for table, spelt in ((self.exact, spellings), (self.folded, tuple(s.casefold() for s in spellings))):
            for wanted in spelt:
                if wanted in table:
                    return table[wanted]
        return set()

    def find(self, text: str) -> Optional[str]:
        """The equipment meant, or None if there is none or more than one."""
        found = self.candidates(text)
        return next(iter(found)) if len(found) == 1 else None

    def unknown(self, text: str) -> str:
        if len(self.candidates(text)) > 1:
            return f"{text!r} ist mehrdeutig: mehrere Betriebsmittel der Karte passen dazu."
        return f"{text!r} ist in der geladenen Karte nicht vorhanden."

    def hint(self, text: str) -> str:
        """What to enter instead. Suggestions only: nothing is matched by similarity."""
        if text not in self._hints:
            self._hints[text] = self._hint(text)
        return self._hints[text]

    def _hint(self, text: str) -> str:
        several = self.candidates(text)
        if len(several) > 1:
            return "Eine eindeutige id angeben: " + ", ".join(sorted(several)) + "."
        if self._similar is None:
            plain, names, unpadded = {}, {}, {}
            for element in self.index.elements.values():
                for alias in (element.code, element.id, element.uuid):
                    if alias:
                        plain.setdefault(_plain(alias), element)
                        unpadded.setdefault(_unpadded(alias), {})[element.id] = element
                if element.name:
                    names.setdefault(_plain(element.name), []).append(element)
            letters = "".join(sorted(set().union(*plain))) if plain else ""
            self._similar = plain, names, unpadded, letters, max(map(len, plain), default=0)
        plain, names, unpadded, letters, longest = self._similar
        wanted = _plain(text)

        def label(element) -> str:
            return f"{element.code!r}" + (f" ({element.name})" if element.name and element.name != element.code else "")

        if wanted in plain:
            return f"Meinten Sie {label(plain[wanted])}? Die Schreibweise weicht ab."
        if wanted in names:
            return ("Das ist der Name. In die Zelle gehört die Kennung: "
                    + " oder ".join(label(e) for e in names[wanted][:5]) + ".")
        close = list(unpadded.get(_unpadded(text), {}).values())
        if not close and wanted and len(wanted) <= longest + 1:  # a longer text is no typing error
            found = {plain[spelling].id: plain[spelling] for spelling in _typos(wanted, letters) if spelling in plain}
            close = list(found.values())
        if close:
            close.sort(key=lambda element: element.code)
            return "Ähnliche Kennungen in der Karte: " + ", ".join(label(e) for e in close[:3]) + "."
        return ("Die Kennung in der Karte nachsehen (Netzgraph oder Blatt „Betriebsmittel“ der Excel-Vorlage) "
                "oder das Betriebsmittel in der Karte ergänzen.")

    def target(self, sheet: _Sheet, row: int, values: dict) -> Optional[str]:
        circuit_text, equipment_text = _clean(values.get("circuit")), _clean(values.get("equipment"))
        entry = _clean(values.get("id") or values.get("project")) or None
        wanted = "Kennung eines Betriebsmittels der Karte (id, data-code oder data-uuid)"

        def fail(kind: str, key: str, text: str, message: str, fix: str, expected: str = wanted) -> None:
            sheet.report("error", row, key, message, kind=kind, reference=text, entry=entry, fix=fix,
                         expected=expected)

        if not circuit_text and not equipment_text:
            sheet.report("error", row, "equipment" if "equipment" in sheet.positions else "circuit",
                         "Weder Stromkreis_ID noch Equipment_ID angegeben.", entry=entry, expected=wanted,
                         fix="Mindestens eine der beiden Zellen ausfüllen.")
            return None
        circuit = None
        if circuit_text:
            circuit = self.find(circuit_text)
            if circuit is None:
                return fail("missing", "circuit", circuit_text, self.unknown(circuit_text), self.hint(circuit_text))
            if self.index.elements[circuit].type != "SK":
                return fail("mismatch", "circuit", circuit_text, f"{circuit_text!r} ist kein Stromkreis.",
                            "Einzelne Teile gehören in die Spalte Equipment_ID.", "Kennung eines Stromkreises (SK)")
        found, key, text = circuit, "circuit", circuit_text
        if equipment_text:
            found, key, text = self.find(equipment_text), "equipment", equipment_text
            if found is None:
                return fail("missing", key, text, self.unknown(text), self.hint(text))
            if circuit and self.index.elements[found].circuit != circuit:
                belongs = self.index.elements[found].circuit
                return fail("mismatch", key, text, f"{text!r} gehört nicht zum Stromkreis {circuit_text!r}.",
                            f"Laut Karte gehört es zu {_written(self.index, belongs)!r}." if belongs
                            else "Es gehört zu keinem Stromkreis: Stromkreis_ID leer lassen.",
                            f"ein Teil des Stromkreises {circuit_text!r}")
        if not self.index.elements[found].drawn:
            return fail("undrawn", key, text, f"{text!r} steht in der Karte, hat dort aber kein Symbol.",
                        "In der Karte eine Form (path, line, …) in die Gruppe dieses Betriebsmittels legen.")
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
    """Both dates are checked, so that a row says at once everything that is wrong with them."""
    found: dict[str, Optional[datetime]] = {"start": None, "end": None}
    usable = True
    for key, required in (("start", need_start), ("end", need_end)):
        value = values.get(key)
        if not _clean(value):
            if required:
                if key in sheet.positions:
                    sheet.report("error", row, key, "Datum fehlt.", expected=_DATE,
                                 fix="Datum eintragen. Steht dort eine Formel, die Datei in Excel öffnen und speichern.")
                else:
                    sheet.headers_missing(f"Pflichtspalte fehlt: {sheet.titles[key]}", [key])
                usable = False
            continue
        try:
            found[key] = _moment(value, key == "end")
        except ValueError as error:
            number = isinstance(value, (int, float))
            sheet.report("error", row, key, str(error), expected=_DATE,
                         fix="Die Zelle ist eine Zahl. In Excel die Zelle als Datum formatieren." if number
                         else "Als Datum im Format TT.MM.JJJJ oder TT.MM.JJJJ HH:MM eintragen.")
            usable = False
    if usable and found["start"] and found["end"] and found["end"] < found["start"]:
        sheet.report("error", row, "end", "Ende liegt vor Beginn.",
                     found=f"Beginn {shown(found['start'])} · Ende {shown(found['end'])}",
                     expected="Ende gleich oder nach dem Beginn", fix="Beginn oder Ende korrigieren.")
        usable = False
    return found if usable else None


def _inspect(archive: zipfile.ZipFile) -> None:
    """A workbook is packed the way Excel packs it. There is no limit on its size."""
    if any(i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for i in archive.infolist()):
        raise PlanError("Die Arbeitsmappe verwendet ein unübliches Kompressionsverfahren.")


def _what(data: bytes, error: Exception) -> str:
    """What a file is that cannot be opened as a workbook."""
    if not data:
        return "leer (0 Bytes)"
    start = data[:512].lstrip().lower()
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        return "eine alte .xls-Datei oder eine mit Kennwort geschützte Mappe"
    if start.startswith((b"<html", b"<!doctype html", b"<table")):
        return "eine HTML-Seite (Export aus dem Browser), keine Excel-Mappe"
    if start.startswith(b"<?xml"):
        return "eine XML-Datei, keine .xlsx-Mappe"
    if data.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "xl/workbook.xml" not in archive.namelist():
                    return "ein ZIP-Archiv ohne Excel-Inhalt (zum Beispiel .ods oder .numbers)"
        except Exception:
            return "ein beschädigtes oder unvollständig heruntergeladenes Paket"
        return f"beschädigt ({type(error).__name__}: {error})"
    if b"\x00" not in data[:4096] and any(mark in data[:4096] for mark in (b";", b",", b"\t")):
        return "eine Text- oder CSV-Datei, die nur auf .xlsx umbenannt wurde"
    return "in keinem bekannten Excel-Format"


def _open(data: bytes):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            _inspect(archive)
        return load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except PlanError:
        raise
    except Exception as error:
        message = f"Die Datei ist keine lesbare Excel-Arbeitsmappe (.xlsx): sie ist {_what(data, error)}."
        raise PlanError(message, [Issue(
            severity="error", sheet="Arbeitsmappe", message=message, found=_what(data, error),
            expected="eine Excel-Arbeitsmappe (.xlsx) ohne Kennwort",
            fix="In Excel öffnen und mit „Speichern unter → Excel-Arbeitsmappe (*.xlsx)“ neu speichern, "
                "ein Kennwort vorher entfernen.")]) from error


def read_plan(data: bytes, filename: str, index: MapIndex, imported_at: Optional[datetime] = None) -> Plan:
    book = _open(data)
    sheets = {_key(name): name for name in book.sheetnames}
    issues: list[Issue] = []

    def sheet(columns, *names) -> Optional[_Sheet]:
        name = next((sheets[_key(n)] for n in names if _key(n) in sheets), None)
        return _Sheet(book[name], columns, issues) if name else None

    chosen = measure_sheet_name(book.sheetnames)
    measures_sheet = _Sheet(book[chosen], MEASURE_COLUMNS, issues) if chosen else None
    projects_sheet = sheet(PROJECT_COLUMNS, "Projekte", "Outage_Visualisation_Projects", "Projects")
    links_sheet = sheet(LINK_COLUMNS, "Projekt_Equipment", "Project_Equipment")
    if measures_sheet is None and projects_sheet is None:
        message = "Die Arbeitsmappe enthält weder ein Blatt 'Massnahmen' noch 'Projekte'."
        raise PlanError(message, [Issue(
            severity="error", sheet="Arbeitsmappe", message=message,
            found="Blätter: " + ", ".join(repr(n) for n in book.sheetnames),
            expected="ein Blatt „Massnahmen“ (auch: " + ", ".join(MEASURE_SHEETS[1:]) + ") oder „Projekte“",
            fix="Das Blatt mit den Maßnahmen in „Massnahmen“ umbenennen.")])
    resolver = _Resolver(index)
    projects = _read_projects(projects_sheet, links_sheet, resolver)
    measures = _read_measures(measures_sheet, resolver, {p.id for p in projects})
    plan = Plan(filename=filename, imported_at=imported_at or datetime.now(TIMEZONE), measures=measures, projects=projects,
                issues=issues)
    try:
        from .myop_excel import restore
        restore(book, plan, measures_sheet.name if measures_sheet else None)
    except PlanError as error:  # it names its place; what was found before stays part of the answer
        raise PlanError(str(error), [*error.issues, *issues]) from error
    except (ValueError, TypeError, KeyError, IndexError) as error:
        message = f"MYOP-Daten können nicht verlustfrei gelesen werden: {error}"
        raise PlanError(message, [Issue(severity="error", sheet="MYOP-Daten", message=message), *issues]) from error
    finally:
        book.close()
    return plan


def _read_measures(sheet: Optional[_Sheet], resolver: _Resolver, project_ids: set[str]) -> list[Measure]:
    if sheet is None or not sheet.require("id", "type", "start"):
        return []
    if "circuit" not in sheet.positions and "equipment" not in sheet.positions:
        sheet.headers_missing("Es fehlt die Spalte Stromkreis_ID oder Equipment_ID.", ["circuit", "equipment"])
        return []
    measures: dict[tuple, Measure] = {}
    types: dict[str, str] = {}
    for row, values in sheet.rows:
        identifier = _clean(values.get("id"))
        if not identifier:
            sheet.report("error", row, "id", "Massnahme_ID fehlt.", expected="eine eigene Kennung, z. B. FS-2027-001",
                         fix="Kennung eintragen; leere Reste der Zeile sonst löschen.")
            continue
        kind = _TYPES.get(_clean(values.get("type")).casefold())
        if kind is None:
            sheet.report("error", row, "type", f"Unbekannter Typ {_clean(values.get('type'))!r} (FS, ABN oder IBN).",
                         expected="FS, ABN oder IBN (auch: Freischaltung, Außerbetriebnahme, Inbetriebnahme)",
                         fix="Einen dieser Werte eintragen.")
            continue
        if types.setdefault(identifier, kind) != kind:
            sheet.report("error", row, "type", f"{identifier} ist bereits als {types[identifier]} geführt.",
                         expected=f"in allen Zeilen von {identifier} derselbe Typ",
                         fix="Den Typ angleichen oder eine eigene Massnahme_ID vergeben.")
            continue
        text = _clean(values.get("status"))
        status = _status(text, MEASURE_STATUSES) if text else "Draft"
        if status is None:
            sheet.report("error", row, "status", f"Unbekannter Status {text!r}.",
                         expected=", ".join(MEASURE_STATUSES) + f" (auch deutsch: {_STATUS_WORDS}) oder leer",
                         fix="Einen dieser Werte eintragen.")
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
                sheet.report("error", row, "id", "Projekt_ID fehlt.", expected="eine eigene Kennung",
                             fix="Kennung eintragen; leere Reste der Zeile sonst löschen.")
                continue
            if identifier in projects:
                sheet.report("error", row, "id", f"Projekt {identifier!r} ist doppelt.",
                             expected="jede Projekt_ID in genau einer Zeile", fix="Die doppelte Zeile löschen.")
                continue
            color = _clean(values.get("color"))
            if color and not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
                sheet.report("warning", row, "color", f"Farbe {color!r} ist nicht #RRGGBB; Standardfarbe verwendet.")
                color = ""
            text = _clean(values.get("status"))
            status = _status(text, PROJECT_STATUSES) if text else "In Planning"
            if status is None:
                sheet.report("error", row, "status", f"Unbekannter Projektstatus {text!r}.",
                             expected=", ".join(PROJECT_STATUSES) + " oder leer", fix="Einen dieser Werte eintragen.")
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
                links.report("error", row, "project", f"Projekt {identifier!r} steht nicht im Blatt Projekte.",
                             expected="eine Projekt_ID aus dem Blatt Projekte"
                             + (": " + ", ".join(projects) if projects and len(projects) <= 20 else ""),
                             fix="Das Projekt im Blatt Projekte anlegen (fehlerfreie Zeile) oder die Kennung korrigieren.")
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
            _append(sheet, [measure.id, measure.type, _written(index, element.circuit),
                            None if whole else _written(index, element.id),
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
            _append(link_sheet, [project.id, _written(index, element.circuit),
                                 None if element.type == "SK" else _written(index, element.id)])
    reference = book.create_sheet("Betriebsmittel")
    _table(reference, ["Equipment_ID", "Art", "Bezeichnung", "Spannung_kV", "Stromkreis_ID", "Stationen",
                       "Betreiber", "UUID"], [24, 18, 70, 13, 20, 50, 18, 38])
    ordered = sorted(index.elements.values(),
                     key=lambda e: (_ORDER.index(e.type) if e.type in _ORDER else 99, e.name.casefold(), e.id))
    for e in ordered:
        _append(reference, [_written(index, e.id), _TYPE_NAMES.get(e.type, e.type), e.name, e.voltage,
                            _written(index, e.circuit),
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
