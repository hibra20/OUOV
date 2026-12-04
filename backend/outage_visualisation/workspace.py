"""The loaded map and plan, kept on disk so that a restart loses nothing.

Every imported file is also kept under ``history/``; nothing there is ever overwritten.
"""

from __future__ import annotations

import json
import os
import re
from functools import wraps
from datetime import datetime
from pathlib import Path
from typing import Optional
from threading import RLock

from .excel import PlanError, read_plan
from .model import TIMEZONE, Plan
from .svg_map import MapError, MapIndex, load_map


def safe_name(name: str) -> str:
    return re.sub(r"[^\w.\- ]+", "_", Path(name).name)[-100:] or "datei"


def _replace(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + ".neu")
    temporary.write_bytes(data)
    os.replace(temporary, path)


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
        (root / "history").mkdir(parents=True, exist_ok=True)
        self.svg: Optional[str] = None
        self.map_filename: Optional[str] = None
        self.index: Optional[MapIndex] = None
        self.plan: Optional[Plan] = None
        self.problem: Optional[str] = None  # why a stored file could not be restored
        self._restore()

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
        try:
            if self._map_file.exists():
                self.svg, self.index = load_map(self._map_file.read_bytes())
                try:
                    self.map_filename = json.loads((self.root / 'map.json').read_text(encoding='utf-8'))['filename']
                except (OSError, ValueError, KeyError, TypeError):
                    self.map_filename = None
            if self.index and self._plan_file.exists():
                self.plan = self._read_stored_plan(self.index)
        except (MapError, PlanError, OSError, KeyError, ValueError) as error:
            self.problem = str(error)

    def _read_stored_plan(self, index: MapIndex) -> Plan:
        meta = json.loads(self._plan_meta.read_text(encoding="utf-8"))
        return read_plan(self._plan_file.read_bytes(), meta["filename"], index,
                         imported_at=datetime.fromisoformat(meta["imported_at"]))

    def _archive(self, filename: str, data: bytes) -> None:
        stamp = datetime.now(TIMEZONE).strftime("%Y%m%d-%H%M%S-%f")
        (self.root / "history" / f"{stamp}-{safe_name(filename)}").write_bytes(data)

    @_locked
    def set_map(self, data: bytes, filename: str) -> None:
        svg, index = load_map(data)  # raises before anything changes
        plan = self._read_stored_plan(index) if self._plan_file.exists() else None
        self._archive(filename, data)
        _replace(self._map_file, data)
        _replace(self.root / 'map.json', json.dumps({'filename': safe_name(filename)}).encode('utf-8'))
        self.map_filename = safe_name(filename)
        self.svg, self.index, self.problem = svg, index, None
        # the same plan, checked against the new map
        self.plan = plan
        self.version += 1

    def prepare_plan(self, data: bytes, filename: str) -> tuple[Plan, bytes]:
        """Check import and workbook compatibility without replacing the current plan."""
        if self.index is None:
            raise PlanError("Zuerst eine Netzkarte laden.")
        plan = read_plan(data, safe_name(filename), self.index)
        from .myop import merge_existing
        from .myop_excel import export
        try:
            if self.plan is not None:
                merge_existing(plan, self.plan)
            return plan, export(data, plan)
        except ValueError as error:
            raise PlanError(str(error)) from error

    @_locked
    def set_plan(self, data: bytes, filename: str) -> Plan:
        plan, stored = self.prepare_plan(data, filename)
        if self.plan and self.plan.meetings:
            self._archive("MYOP-" + self.plan.filename, self._plan_file.read_bytes())
        self._archive(filename, data)
        _replace(self._plan_file, stored)
        _replace(self._plan_meta, json.dumps(
            {"filename": plan.filename, "imported_at": plan.imported_at.isoformat()}).encode("utf-8"))
        self.plan = plan
        self.version += 1
        return plan

    @_locked
    def clear_plan(self) -> None:
        """Close the plan. The imported file stays in the history."""
        if self.plan and self.plan.meetings and self._plan_file.exists():
            self._archive("MYOP-" + self.plan.filename, self._plan_file.read_bytes())
        self._plan_file.unlink(missing_ok=True)
        self._plan_meta.unlink(missing_ok=True)
        self.plan = None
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
            data = export(self._plan_file.read_bytes(), updated)
            _replace(self._plan_file, data)
            self.plan = updated
            self.version += 1
            return updated

    def export_plan(self) -> bytes:
        from .myop_excel import export
        with self.lock:
            if self.plan is None:
                raise ValueError("Kein Plan importiert.")
            return export(self._plan_file.read_bytes(), self.plan)
