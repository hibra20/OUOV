"""Decide what a run on GitHub publishes.

* The version in the sources was counted up (it is above every release): a release of it.
* Any other push: a dev release of the next patch, e.g. 1.2.1-dev.45 after 1.2.0.
* A pushed tag ``vX.Y.Z``, or a number typed into "Run workflow" on main: a release of that.
* Only the highest release is marked as the latest one.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Iterable, Optional

ROOT = Path(__file__).resolve().parents[1]
_NUMBER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


def parse(text: str) -> Optional[tuple[int, int, int]]:
    """The three numbers of a release version; None for anything else, dev versions included."""
    found = _NUMBER.fullmatch(text.strip())
    return tuple(map(int, found.groups())) if found else None


def source_version() -> str:
    text = (ROOT / "backend" / "outage_visualisation" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]*)"', text).group(1)


def _name(version: tuple[int, int, int]) -> str:
    return ".".join(map(str, version))


def decide(source: str, tags: Iterable[str], ref: str, wanted: str, run: str) -> tuple[str, str, str]:
    """(version, "release" or "dev", tag of the release before, for the notes)."""
    released = sorted(filter(None, map(parse, tags)))

    def release(version: tuple[int, int, int]) -> tuple[str, str, str]:
        before = [v for v in released if v < version]
        return _name(version), "release", f"v{_name(before[-1])}" if before else ""

    def required(text: str) -> tuple[int, int, int]:
        version = parse(text)
        if version is None:
            raise SystemExit(f"Keine Versionsnummer der Form 1.2.3: {text!r}")
        return version

    if ref.startswith("refs/tags/"):
        return release(required(ref.removeprefix("refs/tags/")))
    if wanted.strip():
        if ref != "refs/heads/main":
            raise SystemExit("Eine Version wird nur auf main oder mit einem Tag veröffentlicht.")
        version = required(wanted)
        if version in released:
            raise SystemExit(f"Version {_name(version)} ist schon veröffentlicht.")
        return release(version)
    version = required(source)
    if ref == "refs/heads/main" and (not released or version > released[-1]):
        return release(version)
    major, minor, patch = max([*released, version]) if released else version
    return f"{major}.{minor}.{patch + 1}-dev.{run}", "dev", ""


def is_latest(version: str, tags: Iterable[str]) -> bool:
    """Whether a release of ``version`` is above everything released before."""
    own = parse(version)
    return own is not None and all(own > other for other in filter(None, map(parse, tags)))


def main() -> None:
    tags = subprocess.run(["git", "tag", "--list", "v*"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.split()
    ref = os.environ["GITHUB_REF"]
    if ref.startswith("refs/tags/"):
        tags = [t for t in tags if f"refs/tags/{t}" != ref]
    version, kind, previous = decide(source_version(), tags, ref, os.environ.get("WANTED", ""),
                                     os.environ["GITHUB_RUN_NUMBER"])
    print(f"{kind}: {version}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        latest = "true" if kind == "release" and is_latest(version, tags) else "false"
        out.write(f"version={version}\nkind={kind}\nprevious={previous}\nlatest={latest}\n")


if __name__ == "__main__":
    main()
