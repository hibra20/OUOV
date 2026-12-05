"""The loaded map and plan, kept on disk so that a restart loses nothing.

Every imported file is also kept under ``history/``; nothing there is ever overwritten.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from functools import wraps
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional
from threading import RLock

from . import places
from .excel import PlanError, read_plan
from .model import TIMEZONE, Issue, Plan
from .svg_map import MapError, MapIndex, load_map


def safe_name(name: str) -> str:
    """A file name that is safe on every system, short enough also in non-Latin scripts."""
    clean = re.sub(r"[^\w.\- ]+", "_", Path(name).name)[-100:]
    while len(clean.encode("utf-8")) > 200:  # file systems count bytes, a prefix is added later
        clean = clean[1:]
    return clean or "datei"


def tighten(path: Path, mode: int) -> None:
    """Close a file or folder to other users, where the system knows such modes."""
    try:
        os.chmod(path, mode)
    except OSError:
        pass  # not ours to change, or a file system without modes


def _replace(path: Path, data: bytes) -> None:
    # mkstemp: a name nobody can prepare, and a file only its owner can read
    handle, temporary = tempfile.mkstemp(prefix=f".{path.stem}-", suffix=".neu", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


_RECORDS = {"measures", "projects", "discussion_history", "meetings", "row_order"}


def _verified(data: bytes, plan: Plan, index: MapIndex) -> bytes:
    """What is about to be stored has to give the same plan when it is read again."""
    try:
        again = read_plan(data, plan.filename, index, imported_at=plan.imported_at)
        wanted, found = plan.model_dump(include=_RECORDS), again.model_dump(include=_RECORDS)
    except Exception as error:  # whatever the reason, a start would fail the same way
        raise PlanError(f"Der Plan konnte nicht gespeichert und zurückgelesen werden: {error}") from error
    different = sorted(name for name in _RECORDS if wanted[name] != found[name])
    if different:
        message = ("Der Plan würde nach dem Speichern anders zurückgelesen "
                   f"({', '.join(different)}). Es wurde nichts geändert.")
        raise PlanError(message, [Issue(severity="error", sheet="Speichern", message=message,
                                        found=_first_difference(wanted[different[0]], found[different[0]]),
                                        fix="Den genannten Wert in der Datei vereinfachen (z. B. Sonderzeichen oder "
                                            "sehr lange Texte) und erneut prüfen.")])
    return data


def _first_difference(wanted: list, found: list) -> str:
    if len(wanted) != len(found):
        return f"{len(wanted)} Einträge vor, {len(found)} nach dem Speichern"
    for before, after in zip(wanted, found):
        if before != after:
            if not isinstance(before, dict):
                return f"{before!r} wird zu {after!r}"
            key = next(k for k in before if before[k] != after.get(k))
            return f"{before.get('id', '')} · {key}: {before[key]!r} wird zu {after.get(key)!r}"
    return "andere Reihenfolge"


def _fault(plan: Plan, error: ValueError, where: str, fix: str) -> PlanError:
    """A fault found after reading: it comes after what reading has already found."""
    found = getattr(error, "issues", None) or [Issue(severity="error", sheet=where, message=str(error), fix=fix)]
    return PlanError(str(error), [*plan.issues, *found])


def _locked(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self.lock:
            return method(self, *args, **kwargs)
    return call


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.lock = RLock()
        self.version = 0
        self._prepare_folders()
        self.svg: Optional[str] = None
        self.map_filename: Optional[str] = None
        self.index: Optional[MapIndex] = None
        self.plan: Optional[Plan] = None
        self.problem: Optional[str] = None  # why a stored file could not be restored
        self._restore()

    def _prepare_folders(self) -> None:
        """Maps and plans are confidential: nobody but their owner gets to them. A folder
        the user named and made keeps its own mode; what the program puts there does not."""
        new = not self.root.exists()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if new or self.root.resolve() == places.data_dir().resolve():
            tighten(self.root, 0o700)
        history = self.root / "history"
        history.mkdir(mode=0o700, exist_ok=True)
        tighten(history, 0o700)
        for path in (self._map_file, self.root / "map.json", self._plan_file, self._plan_meta):
            if path.is_file():
                tighten(path, 0o600)

    @property
    def _map_file(self) -> Path:
        return self.root / "map.svg"

    @property
    def _plan_file(self) -> Path:
        return self.root / "plan.xlsx"

    @property
    def _plan_meta(self) -> Path:
        return self.root / "plan.json"

    def _restore(self) -> None:
        # a stored file must never keep the program from starting, whatever is wrong with it
        try:
            if self._map_file.exists():
                self.svg, self.index = load_map(self._map_file.read_bytes())
                try:
                    self.map_filename = json.loads((self.root / 'map.json').read_text(encoding='utf-8'))['filename']
                except (OSError, ValueError, KeyError, TypeError):
                    self.map_filename = None
        except Exception as error:
            self.svg = self.index = None
            self.problem = f"Die gespeicherte Netzkarte konnte nicht geladen werden: {error}"
        if self.index and self._plan_file.exists():
            try:
                self.plan = self._read_stored_plan(self.index)
            except Exception as error:
                self.problem = f"Der gespeicherte Plan konnte nicht geladen werden: {error}"

    def _read_stored_plan(self, index: MapIndex) -> Plan:
        filename, imported_at = "plan.xlsx", None
        try:
            meta = json.loads(self._plan_meta.read_text(encoding="utf-8"))
            filename = safe_name(str(meta["filename"]))
            imported_at = datetime.fromisoformat(meta["imported_at"])
        except (OSError, ValueError, KeyError, TypeError):
            pass  # the workbook matters, its name and time of import can be replaced
        if imported_at is None or imported_at.tzinfo is None:
            imported_at = datetime.fromtimestamp(self._plan_file.stat().st_mtime, TIMEZONE)
        return read_plan(self._plan_file.read_bytes(), filename, index, imported_at=imported_at)

    def _archive_stored_plan(self) -> None:
        """Before the stored plan is overwritten or removed: keep it if it holds more than
        its import, that is meeting records, or content that could not be read."""
        if self._plan_file.exists() and (self.plan is None or self.plan.meetings):
            name = self.plan.filename if self.plan else "plan.xlsx"
            self._archive("MYOP-" + name, self._plan_file.read_bytes())

    def _archive(self, filename: str, data: bytes) -> None:
        stamp = datetime.now(TIMEZONE).strftime("%Y%m%d-%H%M%S-%f")
        _replace(self.root / "history" / f"{stamp}-{safe_name(filename)}", data)

    @_locked
    def set_map(self, data: bytes, filename: str,
                accept: Optional[Callable[[Plan], None]] = None) -> None:
        """``accept`` sees the loaded plan checked against the new map and may refuse it."""
        svg, index = load_map(data)  # raises before anything changes
        plan, problem = None, None
        if self._plan_file.exists():
            try:
                plan = self._read_stored_plan(index)
            except Exception as error:
                if self.plan is not None:
                    raise PlanError(f"Der geladene Plan passt nicht zu dieser Karte: {error}") from error
                problem = ("Der gespeicherte Plan war nicht lesbar und liegt jetzt im Ordner "
                           f"history: {error}")
        if plan is not None and accept is not None:
            accept(plan)
        if problem:
            self._archive_stored_plan()
            self._plan_file.unlink(missing_ok=True)
            self._plan_meta.unlink(missing_ok=True)
        self._archive(filename, data)
        _replace(self._map_file, data)
        _replace(self.root / 'map.json', json.dumps({'filename': safe_name(filename)}).encode('utf-8'))
        self.map_filename = safe_name(filename)
        self.svg, self.index, self.problem = svg, index, problem
        # the same plan, checked against the new map
        self.plan = plan
        self.version += 1

    def prepare_plan(self, data: bytes, filename: str) -> tuple[Plan, bytes]:
        """Check import and workbook compatibility without replacing the current plan."""
        if self.index is None:
            raise PlanError("Zuerst eine Netzkarte laden.")
        plan = read_plan(data, safe_name(filename), self.index)
        from .myop import check_records, merge_existing
        from .myop_excel import export
        try:
            if self.plan is not None:
                merge_existing(plan, self.plan)
        except ValueError as error:
            raise _fault(plan, error, "Abgleich mit dem geladenen Plan",
                         "Die Datei ist ein anderer Stand, als GridHorizon kennt: den zuletzt exportierten Plan "
                         "bearbeiten – oder zuerst „Plan schließen“ und die Datei dann neu laden.") from error
        try:
            check_records(plan)
        except ValueError as error:
            raise _fault(plan, error, "MYOP-Daten",
                         "Die MYOP-Blätter schreibt GridHorizon selbst: einen unveränderten Export verwenden.") from error
        try:
            stored = export(data, plan)
        except ValueError as error:
            raise _fault(plan, error, "Excel-Tabelle", "Die genannte Stelle in der Mappe korrigieren.") from error
        return plan, _verified(stored, plan, self.index)

    @_locked
    def set_plan(self, data: bytes, filename: str,
                 accept: Optional[Callable[[Plan], None]] = None) -> Plan:
        plan, stored = self.prepare_plan(data, filename)
        if accept is not None:
            accept(plan)
        self._archive_stored_plan()
        self._archive(filename, data)
        _replace(self._plan_file, stored)
        _replace(self._plan_meta, json.dumps(
            {"filename": plan.filename, "imported_at": plan.imported_at.isoformat()}).encode("utf-8"))
        self.plan, self.problem = plan, None
        self.version += 1
        return plan

    @_locked
    def clear_plan(self) -> None:
        """Close the plan. The imported file stays in the history."""
        self._archive_stored_plan()
        self._plan_file.unlink(missing_ok=True)
        self._plan_meta.unlink(missing_ok=True)
        self.plan = self.problem = None
        self.version += 1

    @_locked
    def reset(self) -> None:
        """Archive the final working files before closing the map and plan."""
        if self._map_file.exists():
            self._archive(self.map_filename or "netzkarte.svg", self._map_file.read_bytes())
        if self._plan_file.exists():
            self._archive("MYOP-" + (self.plan.filename if self.plan else "plan.xlsx"),
                          self._plan_file.read_bytes())
        for path in (self._map_file, self.root / "map.json", self._plan_file, self._plan_meta):
            path.unlink(missing_ok=True)
        self.svg = self.map_filename = self.index = self.plan = self.problem = None
        self.version += 1

    def update_myop(self, change) -> Plan:
        """Persist a complete revision before making it visible to readers."""
        from .myop_excel import export
        with self.lock:
            if self.plan is None:
                raise ValueError("Kein Plan importiert.")
            updated = self.plan.model_copy(deep=True)
            change(updated)
            data = _verified(export(self._plan_file.read_bytes(), updated), updated, self.index)
            _replace(self._plan_file, data)
            self.plan = updated
            self.version += 1
            return updated

    @_locked
    def replace_plan(self, data: bytes, plan: Plan) -> None:
        """Take over an edited state of the loaded plan. The state before it stays in history."""
        data = _verified(data, plan, self.index)
        self._archive("Stand-" + self.plan.filename, self._plan_file.read_bytes())
        _replace(self._plan_file, data)
        self.plan, self.problem = plan, None
        self.version += 1

    def stored_map(self) -> Optional[bytes]:
        """The loaded map as it was imported."""
        with self.lock:
            return self._map_file.read_bytes() if self.index is not None else None

    def stored_plan(self) -> Optional[tuple[str, bytes]]:
        """Name and content of the workbook of the loaded plan, as it is kept."""
        with self.lock:
            return (self.plan.filename, self._plan_file.read_bytes()) if self.plan is not None else None

    def export_plan(self) -> bytes:
        from .myop_excel import export
        with self.lock:
            if self.plan is None:
                raise ValueError("Kein Plan importiert.")
            return export(self._plan_file.read_bytes(), self.plan)
