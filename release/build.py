"""Build what users download. Run on the system the package is for.

    python release/build.py windows-browser   # signed Python from python.org plus the tool
    python release/build.py desktop           # the tool as its own program with a window

The interface must be built first (``cd frontend && npm ci && npm run build``). The desktop
build also needs ``pip install -c release/constraints.txt "./backend[desktop]" pyinstaller``.
Every package is started once with ``--selftest`` before it is zipped.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DIST = ROOT / "dist"
NAME = "GridHorizon"
VERSION_FILE = ROOT / "backend" / "outage_visualisation" / "__init__.py"
WEB = ROOT / "frontend" / "dist"
CONSTRAINTS = ROOT / "release" / "constraints.txt"
ICONS = ROOT / "release" / "icons"

# the official embeddable Python for Windows; its programs are signed by the Python Software Foundation
EMBED_VERSION = "3.13.17"
EMBED_SHA256 = "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
EMBED_URL = f"https://www.python.org/ftp/python/{EMBED_VERSION}/python-{EMBED_VERSION}-embed-amd64.zip"


def run(*command, **options) -> None:
    print("+", " ".join(str(part) for part in command), flush=True)
    subprocess.run([str(part) for part in command], check=True, **options)


def version(wanted: str | None) -> str:
    """The version of the tool; a given one is written into the sources before building."""
    text = VERSION_FILE.read_text(encoding="utf-8")
    if wanted:
        wanted = wanted.removeprefix("v")
        if not re.fullmatch(r"\d+\.\d+\.\d+([.-]?[0-9A-Za-z]+)*", wanted):
            raise SystemExit(f"Keine Versionsnummer: {wanted!r} (erwartet z. B. 1.2.0)")
        text = re.sub(r'__version__ = "[^"]*"', f'__version__ = "{wanted}"', text)
        VERSION_FILE.write_text(text, encoding="utf-8", newline="\n")
    return re.search(r'__version__ = "([^"]*)"', text).group(1)


def fresh(folder: Path) -> Path:
    if folder.exists():
        shutil.rmtree(folder)  # only ever inside build/
    folder.mkdir(parents=True)
    return folder


def text(path: Path, content: str, windows: bool) -> None:
    path.write_text(content, encoding="utf-8", newline="\r\n" if windows else "\n")


def extras(bundle: Path, start: str, windows: bool) -> None:
    shutil.copytree(ROOT / "beispiele", bundle / "beispiele")
    shutil.copy(ROOT / "LICENSE", bundle / "LICENSE.txt")
    shutil.copy(ROOT / "frontend" / "src" / "assets" / "Manrope-LICENSE.txt", bundle / "Manrope-LICENSE.txt")
    guide = (ROOT / "release" / "LIESMICH.txt").read_text(encoding="utf-8")
    text(bundle / "LIESMICH.txt", guide.replace("{START}", start), windows)


def windows_browser(release: str) -> Path:
    """No program of our own: python.exe as published, our code next to it."""
    if sys.platform != "win32" or sys.version_info[:2] != tuple(map(int, EMBED_VERSION.split(".")[:2])):
        raise SystemExit(f"windows-browser wird unter Windows mit Python {EMBED_VERSION[:4]} gebaut.")
    archive = BUILD / "cache" / f"python-{EMBED_VERSION}-embed-amd64.zip"
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(EMBED_URL, archive)
    found = hashlib.sha256(archive.read_bytes()).hexdigest()
    if found != EMBED_SHA256:
        archive.unlink()
        raise SystemExit(f"Prüfsumme von {archive.name} stimmt nicht: {found}")
    bundle = fresh(BUILD / "windows-browser") / NAME
    with zipfile.ZipFile(archive) as source:
        source.extractall(bundle / "python")
    app = bundle / "app"
    run(sys.executable, "-m", "pip", "install", "--target", app, "--only-binary=:all:", "--no-compile",
        "--constraint", CONSTRAINTS, "fastapi", "uvicorn", "openpyxl", "defusedxml", "python-multipart", "tzdata")
    shutil.rmtree(app / "bin", ignore_errors=True)  # console scripts that point at this build machine
    shutil.copytree(ROOT / "backend" / "outage_visualisation", app / "outage_visualisation",
                    ignore=shutil.ignore_patterns("__pycache__", "web"))
    shutil.copytree(WEB, app / "outage_visualisation" / "web")
    # the embeddable Python looks only where this file says
    paths = next((bundle / "python").glob("python*._pth"))
    text(paths, paths.read_text(encoding="utf-8").rstrip() + "\n..\\app\n", windows=True)
    text(bundle / "Starten.cmd", f'@echo off\ntitle {NAME}\n"%~dp0python\\python.exe" -m outage_visualisation --browser\n'
                                 "if errorlevel 1 pause\n", windows=True)
    extras(bundle, "Doppelklick auf  Starten.cmd", windows=True)
    run(bundle / "python" / "python.exe", "-m", "outage_visualisation", "--selftest", timeout=180)
    # compiled once here, so that the first start on the user's machine is quick
    run(bundle / "python" / "python.exe", "-m", "compileall", "-q", app, timeout=600)
    return zipped(bundle, f"{NAME}-{release}-windows-browser")


def desktop(release: str) -> Path:
    windows, mac = sys.platform == "win32", sys.platform == "darwin"
    if not (windows or mac):
        raise SystemExit("Die Desktop-Variante wird unter Windows oder macOS gebaut.")
    work = fresh(BUILD / "desktop")
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", NAME, "--distpath", work / "dist", "--workpath", work / "work", "--specpath", work,
        "--paths", ROOT / "backend", "--add-data", f"{WEB}{os.pathsep}outage_visualisation/web",
        "--collect-submodules", "uvicorn", "--collect-data", "tzdata",
        "--icon", ICONS / ("gridhorizon.ico" if windows else "gridhorizon.icns"),
        *(["--osx-bundle-identifier", "de.gridhorizon.app"] if mac else []),
        ROOT / "release" / "entry.py")
    if windows:
        bundle = work / "dist" / NAME
        program = bundle / f"{NAME}.exe"
        # .NET otherwise refuses to load the window library from a ZIP that came from the internet
        text(bundle / f"{NAME}.exe.config",
             '<?xml version="1.0" encoding="utf-8"?>\n<configuration>\n  <runtime>\n'
             '    <loadFromRemoteSources enabled="true"/>\n  </runtime>\n</configuration>\n', windows=True)
        extras(bundle, f"Doppelklick auf  {NAME}.exe", windows=True)
        target = f"{NAME}-{release}-windows-desktop"
    else:
        bundle = work / NAME
        bundle.mkdir()
        shutil.move(work / "dist" / f"{NAME}.app", bundle / f"{NAME}.app")
        program = bundle / f"{NAME}.app" / "Contents" / "MacOS" / NAME
        command = bundle / "Im Browser starten.command"
        text(command, f'#!/bin/sh\nexec "$(dirname "$0")/{NAME}.app/Contents/MacOS/{NAME}" --browser\n', windows=False)
        command.chmod(0o755)
        extras(bundle, f"Doppelklick auf  {NAME}.app  (oder: Im Browser starten.command)", windows=False)
        target = f"{NAME}-{release}-macos-{'arm64' if platform.machine() == 'arm64' else 'x64'}"
    selftest(program)
    return zipped(bundle, target)


def selftest(program: Path) -> None:
    try:
        run(program, "--selftest", "--window", timeout=180)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        log = Path(tempfile.gettempdir()) / NAME / "protokoll.txt"  # a window program has no console
        if log.exists():
            print(log.read_text(encoding="utf-8", errors="replace"), flush=True)
        raise


def zipped(bundle: Path, name: str) -> Path:
    DIST.mkdir(exist_ok=True)
    target = DIST / f"{name}.zip"
    target.unlink(missing_ok=True)
    if sys.platform == "darwin":  # keeps the links and permissions inside the application
        run("ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", bundle, target)
    else:
        shutil.make_archive(str(target.with_suffix("")), "zip", bundle.parent, bundle.name)
    print(f"Fertig: {target}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["windows-browser", "desktop"])
    parser.add_argument("--version", help="release number; default: the one in the sources")
    args = parser.parse_args()
    if not (WEB / "index.html").exists():
        raise SystemExit("Zuerst die Oberfläche bauen: cd frontend && npm ci && npm run build")
    {"windows-browser": windows_browser, "desktop": desktop}[args.what](version(args.version))


if __name__ == "__main__":
    main()
