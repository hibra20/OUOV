"""Build what users download. Every release has three kinds of files:

    python release/build.py source            # the sources
    python release/build.py python            # Python sources, frontend/dist and venv start scripts
    python release/build.py windows-browser   # the same with the signed Python from python.org (Windows)
    python release/build.py desktop           # an installable program: Windows setup, macOS disk image
                                              # or Debian package, depending on the system it runs on

All but ``source`` need the built interface (``cd frontend && npm ci && npm run build``).
``desktop`` also needs ``pip install -c release/constraints.txt "./backend[desktop]" pyinstaller``
(on Linux ``./backend`` without the extra), on Windows Inno Setup 6, on Linux dpkg-deb.
Installers are installed and started with ``--selftest`` on GitHub (where ``CI`` is set);
the other packages are started before they are zipped.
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

# pinned in constraints.txt but only needed for the program with its own window
WINDOW_ONLY = ("bottle", "proxy_tools", "pywebview", "pyobjc")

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
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:[.-]?[0-9A-Za-z])*", wanted):
            raise SystemExit(f"Not a version number: {wanted!r} (expected e.g. 1.2.0)")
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


def listed(folder: Path, *selection: str) -> list[Path]:
    """The files git names in ``folder``, all of them where there is no git. Never a link:
    what it points to is no part of the project."""
    try:
        names = subprocess.run(["git", "ls-files", "-z", *selection, "--", "."], cwd=folder, check=True,
                               capture_output=True).stdout.decode("utf-8")
    except (OSError, subprocess.CalledProcessError):
        found = folder.rglob("*")
    else:
        found = (folder / name for name in names.split("\0") if name)
    return [p for p in found if p.is_file() and not p.is_symlink()]


def tracked(folder: Path) -> list[Path]:
    """The files under version control in ``folder``."""
    return listed(folder)


def extras(bundle: Path, start: str, windows: bool) -> None:
    # examples are what the repository holds: never a workbook somebody tried out there
    for path in tracked(ROOT / "examples"):
        target = bundle / "examples" / path.relative_to(ROOT / "examples")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, target)
    shutil.copy(ROOT / "LICENSE", bundle / "LICENSE.txt")
    shutil.copy(ROOT / "frontend" / "src" / "assets" / "Manrope-LICENSE.txt", bundle / "Manrope-LICENSE.txt")
    guide = (ROOT / "release" / "README.txt").read_text(encoding="utf-8")
    text(bundle / "README.txt", guide.replace("{START}", start), windows)


def runtime_requirements() -> list[str]:
    """The pinned packages the tool needs when it shows itself in the browser."""
    pins = [line.strip() for line in CONSTRAINTS.read_text(encoding="utf-8").splitlines()]
    return [pin for pin in pins if pin and not pin.startswith(("#", *WINDOW_ONLY))]


def copy_backend(app: Path) -> None:
    """Only Python sources, without local data or interpreter caches."""
    code = ROOT / "backend" / "outage_visualisation"
    # nothing else that may lie in a working copy; a new module counts before it is committed
    for path in (p for p in listed(code, "--cached", "--others", "--exclude-standard") if p.suffix == ".py"):
        target = app / "outage_visualisation" / path.relative_to(code)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, target)


def copy_tool(app: Path) -> None:
    """Our code with the built interface inside it."""
    copy_backend(app)
    shutil.copytree(WEB, app / "outage_visualisation" / "web")


def source(release: str) -> Path:
    """The files under version control, as they are now (with the version written into them).

    Without .github: the workflows belong to the repository, not to what users download.
    """
    names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout
    DIST.mkdir(parents=True, exist_ok=True)
    target = DIST / f"{NAME}-{release}-source.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in filter(None, names.decode("utf-8").split("\0")):
            path = ROOT / name
            if path.is_file() and not path.is_symlink() and not name.startswith(".github/"):
                archive.write(ROOT / name, f"{NAME}-{release}/{name}")
    print(f"Done: {target}")
    return target


START_SH = """#!/bin/sh
# The first start creates a virtual environment and installs the dependencies
# with pip. After that the tool starts in the browser.
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/ready ]; then
  PY=""
  for p in python3.12 python3.13 python3.14 python3; do
    if "$p" -c 'import sys; sys.exit(not (3, 12) <= sys.version_info[:2] <= (3, 14))' 2>/dev/null; then
      PY="$p"
      break
    fi
  done
  [ -n "$PY" ] || { echo "Python 3.12 to 3.14 is required (python.org)."; exit 1; }
  echo "First setup: installing the virtual environment and Python dependencies …"
  rm -rf .venv
  "$PY" -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt --disable-pip-version-check
  : > .venv/ready
fi
PYTHONPATH=backend exec .venv/bin/python -m outage_visualisation --browser "$@"
"""

START_CMD = """@echo off
title GridHorizon
cd /d "%~dp0"
rem search for py and python only in PATH, not in the folder of this file
set "NoDefaultCurrentDirectoryInExePath=1"
if exist ".venv\\ready" goto start
set "PY="
for %%v in (3.12 3.13 3.14) do if not defined PY py -%%v -c "" >nul 2>&1 && set "PY=py -%%v"
if not defined PY python -c "import sys; sys.exit(not (3, 12) <= sys.version_info[:2] <= (3, 14))" >nul 2>&1 && set "PY=python"
if not defined PY goto missing
echo First setup: installing the virtual environment and Python dependencies ...
if exist .venv rmdir /s /q .venv
%PY% -m venv .venv || goto failed
.venv\\Scripts\\python.exe -m pip install -r requirements.txt --disable-pip-version-check || goto failed
type nul > .venv\\ready
:start
set "PYTHONPATH=%~dp0backend"
.venv\\Scripts\\python.exe -m outage_visualisation --browser %*
if errorlevel 1 goto failed
exit /b 0
:missing
echo Python 3.12 to 3.14 is required (python.org).
:failed
pause
exit /b 1
"""


def powershell_start(bundle: Path) -> None:
    """start.ps1 of the repository serves the packages too: it sees which one it is in."""
    text(bundle / "Start.ps1", (ROOT / "start.ps1").read_text(encoding="utf-8"), windows=True)


def python_package(release: str) -> Path:
    """Python source and the built frontend; dependencies are installed on first start."""
    bundle = fresh(BUILD / "python") / NAME
    copy_backend(bundle / "backend")
    shutil.copy(ROOT / "backend" / "pyproject.toml", bundle / "backend" / "pyproject.toml")
    shutil.copytree(WEB, bundle / "frontend" / "dist")
    requirements = bundle / "requirements.txt"
    text(requirements, "\n".join(runtime_requirements()) + "\n", windows=False)
    text(bundle / "Start.cmd", START_CMD, windows=True)
    powershell_start(bundle)
    for name, content in (("start.sh", START_SH),
                          ("Start.command", '#!/bin/sh\nexec "$(dirname "$0")/start.sh" "$@"\n')):
        text(bundle / name, content, windows=False)
        (bundle / name).chmod(0o755)
    extras(bundle, "Python 3.12 to 3.14 must be installed. Unpack the whole ZIP, then\n"
                   "Windows: Start.cmd or Start.ps1   Mac: Start.command   Linux: ./start.sh\n"
                   "The first start creates .venv and pip installs the dependencies from\n"
                   "requirements.txt. That needs internet access or a configured package server.\n"
                   "Then the application opens in the browser. Node.js is not needed.", windows=False)
    return zipped(bundle, f"{NAME}-{release}-python")


def windows_browser(release: str) -> Path:
    """No program of our own: python.exe as published, our code next to it."""
    if sys.platform != "win32" or sys.version_info[:2] != tuple(map(int, EMBED_VERSION.split(".")[:2])):
        raise SystemExit(f"windows-browser is built on Windows with Python {EMBED_VERSION[:4]}.")
    archive = BUILD / "cache" / f"python-{EMBED_VERSION}-embed-amd64.zip"
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(EMBED_URL, archive)
    found = hashlib.sha256(archive.read_bytes()).hexdigest()
    if found != EMBED_SHA256:
        archive.unlink()
        raise SystemExit(f"Checksum of {archive.name} does not match: {found}")
    bundle = fresh(BUILD / "windows-browser") / NAME
    with zipfile.ZipFile(archive) as source:
        source.extractall(bundle / "python")
    app = bundle / "app"
    run(sys.executable, "-m", "pip", "install", "--target", app, "--only-binary=:all:", "--no-compile",
        "--constraint", CONSTRAINTS, "fastapi", "uvicorn", "openpyxl", "defusedxml", "python-multipart", "tzdata")
    shutil.rmtree(app / "bin", ignore_errors=True)  # console scripts that point at this build machine
    copy_tool(app)
    # the embeddable Python looks only where this file says
    paths = next((bundle / "python").glob("python*._pth"))
    text(paths, paths.read_text(encoding="utf-8").rstrip() + "\n..\\app\n", windows=True)
    text(bundle / "Start.cmd", f'@echo off\ntitle {NAME}\n"%~dp0python\\python.exe" -m outage_visualisation --browser\n'
                                 "if errorlevel 1 pause\n", windows=True)
    powershell_start(bundle)
    extras(bundle, "Unpack the whole ZIP, then double-click  Start.cmd  (PowerShell: Start.ps1)\n"
                   "Nothing has to be installed and no administrator rights are needed.", windows=True)
    run(bundle / "python" / "python.exe", "-m", "outage_visualisation", "--selftest", timeout=180)
    # compiled once here, so that the first start on the user's machine is quick
    run(bundle / "python" / "python.exe", "-m", "compileall", "-q", app, timeout=600)
    return zipped(bundle, f"{NAME}-{release}-windows-browser")


def desktop(release: str) -> Path:
    """The program with its own Python, packed into what the system installs."""
    windows, mac = sys.platform == "win32", sys.platform == "darwin"
    work = fresh(BUILD / "desktop")
    icon = ["--icon", ICONS / ("gridhorizon.ico" if windows else "gridhorizon.icns")] if windows or mac else []
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", NAME, "--distpath", work / "dist", "--workpath", work / "work", "--specpath", work,
        "--paths", ROOT / "backend", "--add-data", f"{WEB}{os.pathsep}outage_visualisation/web",
        "--collect-submodules", "uvicorn", "--collect-data", "tzdata", *icon,
        *(["--osx-bundle-identifier", "de.gridhorizon.app"] if mac else []),
        ROOT / "release" / "entry.py")
    if windows:
        bundle = work / "dist" / NAME
        # .NET otherwise refuses to load the window library from a file that came from the internet
        text(bundle / f"{NAME}.exe.config",
             '<?xml version="1.0" encoding="utf-8"?>\n<configuration>\n  <runtime>\n'
             '    <loadFromRemoteSources enabled="true"/>\n  </runtime>\n</configuration>\n', windows=True)
        extras(bundle, f'Run the setup, then open "{NAME}" from the Start menu. It is installed for the\n'
                       "signed-in user only, without administrator rights. Remove it under Settings, Apps.",
               windows=True)
        selftest(bundle / f"{NAME}.exe")
        return setup(bundle, release)
    if mac:
        bundle = work / NAME
        bundle.mkdir()
        shutil.move(work / "dist" / f"{NAME}.app", bundle / f"{NAME}.app")
        extras(bundle, f'Drag {NAME}.app onto "Applications" and start it there.', windows=False)
        selftest(bundle / f"{NAME}.app" / "Contents" / "MacOS" / NAME)
        return disk_image(bundle, f"{NAME}-{release}-macos-{'arm64' if platform.machine() == 'arm64' else 'x64'}")
    bundle = work / "dist" / NAME
    extras(bundle, f'sudo apt install ./{NAME}-{release}-linux-amd64.deb, then open "{NAME}" from the\n'
                   "application menu. The tool opens in the browser; closing the terminal window\n"
                   "quits it.", windows=False)
    selftest(bundle / NAME, window=False)
    return debian_package(bundle, release)


def selftest(program: Path, window: bool = True) -> None:
    with tempfile.TemporaryDirectory(prefix="gridhorizon-log-") as folder:
        try:
            run(program, "--selftest", "--workspace", folder, *(["--window"] if window else []), timeout=180)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            log = Path(folder) / "log.txt"  # a window program has no console
            if log.exists():
                print(log.read_text(encoding="utf-8", errors="replace"), flush=True)
            raise


def numbers(release: str) -> str:
    """The four numbers Windows wants for a file version."""
    return re.match(r"\d+\.\d+\.\d+", release).group(0) + ".0"


def inno_setup() -> str:
    found = shutil.which("iscc")
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if base and not found:
            folder = Path(base) / "Programs" if variable == "LOCALAPPDATA" else Path(base)
            candidate = folder / "Inno Setup 6" / "ISCC.exe"
            found = str(candidate) if candidate.exists() else None
    if not found:
        raise SystemExit("Inno Setup 6 is missing (https://jrsoftware.org/isdl.php).")
    return found


def setup(bundle: Path, release: str) -> Path:
    """A Windows setup program that installs for one user and needs no rights."""
    DIST.mkdir(parents=True, exist_ok=True)
    name = f"{NAME}-{release}-windows-setup"
    run(inno_setup(), f"/DVersion={release}", f"/DNumbers={numbers(release)}", f"/DSource={bundle}",
        f"/DOut={DIST}", f"/DOutputName={name}", f"/DIcon={ICONS / 'gridhorizon.ico'}", ROOT / "release" / "installer.iss")
    target = DIST / f"{name}.exe"
    if os.environ.get("CI"):  # never on somebody's own computer: this really installs
        installed = BUILD / "installed"
        quiet = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
        run(target, *quiet, "/CURRENTUSER", f"/DIR={installed}", timeout=300)
        selftest(installed / f"{NAME}.exe")
        run(installed / "unins000.exe", *quiet, timeout=300)
    print(f"Done: {target}")
    return target


def disk_image(bundle: Path, name: str) -> Path:
    """A macOS disk image with the program next to a link to the Applications folder."""
    (bundle / "Applications").symlink_to("/Applications")
    DIST.mkdir(parents=True, exist_ok=True)
    target = DIST / f"{name}.dmg"
    run("hdiutil", "create", "-volname", NAME, "-srcfolder", bundle, "-ov", "-format", "UDZO", target)
    # as a user would: open the image, copy the program out of it, start the copy
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        mounted, installed = Path(folder) / "image", Path(folder) / f"{NAME}.app"
        run("hdiutil", "attach", target, "-nobrowse", "-readonly", "-mountpoint", mounted)
        try:
            run("ditto", mounted / f"{NAME}.app", installed)
        finally:
            run("hdiutil", "detach", mounted, "-force")
        selftest(installed / "Contents" / "MacOS" / NAME)
    print(f"Done: {target}")
    return target


def debian_tree(bundle: Path, tree: Path, release: str) -> None:
    """The files of the Debian package, laid out as they are installed."""
    command = NAME.lower()
    program = tree / "opt" / command
    shutil.copytree(bundle, program, symlinks=True)
    for folder in ("usr/bin", "usr/share/applications", "usr/share/icons/hicolor/scalable/apps", "DEBIAN"):
        (tree / folder).mkdir(parents=True, exist_ok=True)
    (tree / "usr/bin" / command).symlink_to(f"/opt/{command}/{NAME}")
    shutil.copy(ICONS / "gridhorizon.svg", tree / "usr/share/icons/hicolor/scalable/apps" / f"{command}.svg")
    text(tree / "usr/share/applications" / f"{command}.desktop",
         f"[Desktop Entry]\nType=Application\nName={NAME}\nComment=Multi-Year Outage Coordination\n"
         f"Exec=/opt/{command}/{NAME} --browser\nIcon={command}\nTerminal=true\nCategories=Office;Engineering;\n",
         windows=False)
    version_ = release.replace("-", "~", 1)  # so that 1.2.1~dev.45 counts as older than 1.2.1
    text(tree / "DEBIAN" / "control",
         f"Package: {command}\nVersion: {version_}\nArchitecture: amd64\nMaintainer: {NAME} <{command}@localhost>\n"
         "Depends: libc6 (>= 2.39), xdg-utils\nSection: utils\nPriority: optional\n"
         "Description: Multi-Year Outage Coordination\n"
         " Highlights planned outages on schematic grid maps. Works on this computer only.\n", windows=False)


def debian_package(bundle: Path, release: str) -> Path:
    tree = fresh(BUILD / "debian")
    debian_tree(bundle, tree, release)
    tree.chmod(0o755)
    DIST.mkdir(parents=True, exist_ok=True)
    target = DIST / f"{NAME}-{release}-linux-amd64.deb"
    run("dpkg-deb", "--root-owner-group", "--build", tree, target)
    if os.environ.get("CI"):  # never on somebody's own computer: this really installs
        run("sudo", "apt-get", "install", "-y", target.resolve(), timeout=600)
        selftest(Path("/usr/bin") / NAME.lower(), window=False)
        run("sudo", "apt-get", "remove", "-y", NAME.lower(), timeout=600)
    print(f"Done: {target}")
    return target


def zipped(bundle: Path, name: str) -> Path:
    DIST.mkdir(parents=True, exist_ok=True)
    target = DIST / f"{name}.zip"
    target.unlink(missing_ok=True)
    if sys.platform == "darwin":  # keeps the links and permissions inside the application
        run("ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", bundle, target)
    else:
        shutil.make_archive(str(target.with_suffix("")), "zip", bundle.parent, bundle.name)
    print(f"Done: {target}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["source", "python", "windows-browser", "desktop"])
    parser.add_argument("--version", help="release number; default: the one in the sources")
    args = parser.parse_args()
    if args.what != "source" and not (WEB / "index.html").exists():
        raise SystemExit("Build the interface first: cd frontend && npm ci && npm run build")
    build = {"source": source, "python": python_package, "windows-browser": windows_browser, "desktop": desktop}
    build[args.what](version(args.version))


if __name__ == "__main__":
    main()
