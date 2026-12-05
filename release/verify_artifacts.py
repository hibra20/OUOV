"""Publish only what the package jobs built.

    python release/verify_artifacts.py record dist python    # in a package job
    python release/verify_artifacts.py verify dist           # before publishing

``record`` prints ``<job>=<sha256>  <file name>`` for the one file a job built; the line
travels as an output of that job. ``verify`` reads these lines from the variable DIGESTS and
accepts the folder only if it holds exactly the seven packages of VERSION, unchanged.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

NAME = "GridHorizon"
ENDINGS = ("quellcode.zip", "python.zip", "windows-browser.zip", "windows-setup.exe",
           "macos-arm64.dmg", "macos-x64.dmg", "linux-amd64.deb")


def _digest(path: Path) -> str:
    found = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            found.update(block)
    return found.hexdigest()


def record(folder: Path, job: str) -> str:
    found = list(folder.iterdir())
    if len(found) != 1 or not found[0].is_file():
        raise SystemExit(f"Erwartet wird genau eine Datei in {folder}: {sorted(p.name for p in found)}")
    return f"{job}={_digest(found[0])}  {found[0].name}"


def verify(folder: Path, digests: str, version: str) -> None:
    wanted = {f"{NAME}-{version}-{ending}" for ending in ENDINGS}
    reported: dict[str, str] = {}
    lines = [line.strip() for line in digests.splitlines() if line.strip()]
    for line in lines:
        digest, _, name = line.partition("  ")
        reported[name] = digest
    if len(lines) != len(wanted) or set(reported) != wanted:
        raise SystemExit(f"Die Paket-Jobs melden nicht genau die sieben Pakete: {sorted(reported)}")
    found = {p.name: p for p in folder.iterdir()}
    if set(found) != wanted or not all(p.is_file() and not p.is_symlink() for p in found.values()):
        raise SystemExit(f"Der Ordner enthält nicht genau die sieben Pakete: {sorted(found)}")
    for name, path in sorted(found.items()):
        if _digest(path) != reported[name]:
            raise SystemExit(f"{name} ist nicht die Datei, die gebaut wurde.")


def main(arguments: list[str]) -> None:
    if len(arguments) == 3 and arguments[0] == "record":
        print(record(Path(arguments[1]), arguments[2]))
    elif len(arguments) == 2 and arguments[0] == "verify":
        verify(Path(arguments[1]), os.environ["DIGESTS"], os.environ["VERSION"])
        print("Pakete geprüft.")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
