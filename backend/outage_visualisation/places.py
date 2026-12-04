"""Where the interface lies and where loaded files are kept."""

from __future__ import annotations

import os
import sys
from pathlib import Path

NAME = "MYOP-Outage-Visualisation"
_PACKAGE = Path(__file__).resolve().parent
_SOURCE = _PACKAGE.parents[1]  # the repository, when run from a checkout


def web_dir() -> Path:
    """The built interface: shipped inside the package, or built in the checkout."""
    shipped = _PACKAGE / "web"
    return shipped if shipped.is_dir() else _SOURCE / "frontend" / "dist"


def data_dir() -> Path:
    """A checkout keeps its files in ``var``. An installed copy uses the folder of the user,
    which needs no rights and survives replacing the program by a newer one."""
    if (_SOURCE / "frontend" / "package.json").is_file():
        return _SOURCE / "var"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / NAME
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / NAME
