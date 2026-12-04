"""The loaded map and plan, kept on disk so that a restart loses nothing.

Every imported file is also kept under ``history/``; nothing there is ever overwritten.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from .excel import PlanError, read_plan
from .model import TIMEZONE, Plan
from .svg_map import MapError, MapIndex, load_map


def safe_name(name: str) -> str:
    return re.sub(r"[^\w.\- ]+", "_", Path(name).name)[-100:] or "datei"


def _replace(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + ".neu")
    temporary.write_bytes(data)
    os.replace(temporary, path)


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "history").mkdir(parents=True, exist_ok=True)
        self.svg: Optional[str] = None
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
            if self.index and self._plan_file.exists():
                self.plan = self._read_stored_plan(self.index)
        except (MapError, PlanError, OSError, KeyError, ValueError) as error:
            self.problem = str(error)

    def _read_stored_plan(self, index: MapIndex) -> Plan:
        meta = json.loads(self._plan_meta.read_text(encoding="utf-8"))
        plan = read_plan(self._plan_file.read_bytes(), meta["filename"], index)
        return plan.model_copy(update={"imported_at": datetime.fromisoformat(meta["imported_at"])})

    def _archive(self, filename: str, data: bytes) -> None:
        stamp = datetime.now(TIMEZONE).strftime("%Y%m%d-%H%M%S-%f")
        (self.root / "history" / f"{stamp}-{safe_name(filename)}").write_bytes(data)

    def set_map(self, data: bytes, filename: str) -> None:
        svg, index = load_map(data)  # raises before anything changes
        self._archive(filename, data)
        _replace(self._map_file, data)
        self.svg, self.index, self.problem = svg, index, None
        # the same plan, checked against the new map
        self.plan = self._read_stored_plan(index) if self._plan_file.exists() else None

    def set_plan(self, data: bytes, filename: str) -> Plan:
        if self.index is None:
            raise PlanError("Zuerst eine Netzkarte laden.")
        plan = read_plan(data, safe_name(filename), self.index)
        self._archive(filename, data)
        _replace(self._plan_file, data)
        _replace(self._plan_meta, json.dumps(
            {"filename": plan.filename, "imported_at": plan.imported_at.isoformat()}).encode("utf-8"))
        self.plan = plan
        return plan

    def clear_plan(self) -> None:
        """Close the plan. The imported file stays in the history."""
        self._plan_file.unlink(missing_ok=True)
        self._plan_meta.unlink(missing_ok=True)
        self.plan = None
