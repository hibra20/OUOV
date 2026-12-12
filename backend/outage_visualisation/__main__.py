"""Start the tool, or write the example files.

    python -m outage_visualisation                      # opens it in the browser
    python -m outage_visualisation --window             # opens it in its own window
    python -m outage_visualisation --examples beispiele # example map and example workbook
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

from .demo import demo_map, demo_plan
from .figma_tree import check, restructure
from .offline import forbid_network
from .places import NAME, data_dir
from .server import PORT, Server
from .svg_map import MapError, load_map
from .svg_structure import warnings
from .workspace import Workspace

DEV_PORT = 8000  # where the development server of the interface looks (frontend/vite.config.ts)


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="GridHorizon", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--browser", action="store_true", help="open in the default browser")
    how.add_argument("--window", action="store_true", help="open in an own window")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--workspace", type=Path, help="where loaded files are kept")
    parser.add_argument("--map", type=Path, help="load this SVG map at start")
    parser.add_argument("--examples", type=Path, help="write example map and workbook into this folder and exit")
    parser.add_argument("--figma", type=Path, nargs=2, metavar=("EINGABE", "AUSGABE"),
                        help="sort a map into the Figma layer tree, check it and exit")
    parser.add_argument("--figma-check", type=Path, metavar="DATEI",
                        help="check XML, layer tree and ids of a map and exit")
    parser.add_argument("--no-browser", action="store_true", help="only serve; print the address")
    parser.add_argument("--dev", action="store_true", help="port 8000 without key, for the development server")
    parser.add_argument("--selftest", action="store_true", help="check that this copy works, then exit")
    return parser.parse_args(argv)


def _private_file(path: Path):
    """A new file for its owner only. What was there is removed, not written through."""
    try:
        path.unlink(missing_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        return open(os.open(path, flags, 0o600), "w", encoding="utf-8", buffering=1)
    except OSError:  # held by another copy of the program: do without
        return open(os.devnull, "w", encoding="utf-8")


def _keep_output(folder: Path) -> None:
    """A program without a console has nowhere to write; keep it in a file."""
    if sys.stdout is None or sys.stderr is None:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        log = _private_file(folder / "protokoll.txt")
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log


def _system_libraries() -> None:
    """On Linux the packaged program brings its own libraries; the browser it opens must not get them."""
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        os.environ.pop("LD_LIBRARY_PATH", None)
        if original is not None:
            os.environ["LD_LIBRARY_PATH"] = original


def _in_browser(server: Server, announce: bool, console: bool) -> None:
    server.start()
    opened = announce and webbrowser.open(server.address)
    note = ("\n\nHinweis: Der gewohnte Anschluss war belegt. Alte Lesezeichen und Tabs führen zu "
            "einem anderen Programm; bitte schließen." if server.moved else "")
    if not console and sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None, f"Das Werkzeug läuft jetzt im Browser.\n\nMit OK wird es beendet.{note}", NAME, 0x40)
    else:
        # without a console this goes into the log: there the key belongs only if it is needed
        where = ("Es wurde im Browser geöffnet." if opened and not console
                 else f"Adresse (gilt einmal):\n  {server.address}")
        print(f"{NAME} läuft. {where}\n"
              f"Zum Beenden dieses Fenster schließen oder Strg+C drücken.{note}", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
    server.stop()


def _report(issues) -> None:
    for issue in issues:
        place = f"Zeile {issue.line}: " if issue.line else ""
        print(f"{'Fehler' if issue.severity == 'error' else 'Hinweis'} – {place}{issue.message}")


def _check_tree(path: Path, data: bytes) -> None:
    """XML structure, layer tree, unique ids and whether the program can load the file."""
    found = check(data)
    if not any(i.severity == "error" for i in found):
        try:
            load_map(data)
        except MapError as error:
            found.extend(error.issues)
        else:
            found.extend(i for i in warnings(data) if i.severity == "warning" and i not in found)
            _report(found)
            print(f"{path}: XML, Ebenenstruktur und ids sind in Ordnung.")
            return
    _report(found)
    print(f"{path}: {sum(i.severity == 'error' for i in found)} Fehler.")
    raise SystemExit(1)


def _figma(source: Path, target: Path) -> None:
    if target.exists() and target.samefile(source):
        raise SystemExit("Die Ausgabe würde die Eingabe überschreiben; bitte einen anderen Namen wählen.")
    try:
        result = restructure(source.read_bytes())
    except MapError as error:
        _report(error.issues)
        raise SystemExit(1) from None
    target.write_bytes(result.svg)
    _report(result.notes)
    _check_tree(target, result.svg)


def main(argv: list[str] | None = None) -> None:
    args = _arguments(argv)
    console = sys.stdout is not None
    if args.figma:
        return _figma(*args.figma)
    if args.figma_check:
        return _check_tree(args.figma_check, args.figma_check.read_bytes())
    if args.examples:
        args.examples.mkdir(parents=True, exist_ok=True)
        (args.examples / "beispielnetz.svg").write_bytes(demo_map())
        (args.examples / "beispielplan.xlsx").write_bytes(demo_plan())
        print(f"Beispiele geschrieben nach {args.examples}")
        return
    _system_libraries()
    forbid_network()
    if args.selftest:
        from .selftest import run

        # a window program has no console: whoever wants to read the log says where it goes
        if sys.stdout is None or sys.stderr is None:
            _keep_output(args.workspace or Path(tempfile.mkdtemp(prefix="gridhorizon-protokoll-")))
        sys.exit(run(window=args.window))
    if args.dev and getattr(sys, "frozen", False):
        sys.exit("--dev gibt es nur beim Start aus dem Quellcode.")
    folder = args.workspace or data_dir()
    _keep_output(folder)
    workspace = Workspace(folder)
    if args.map:
        workspace.set_map(args.map.read_bytes(), args.map.name)
    if args.dev:
        server = Server(workspace, port=DEV_PORT, key=False, strict=True)  # the proxy knows only this one
        print(f"Entwicklungsmodus ohne Sitzungsschlüssel auf Anschluss {server.port}: jeder Benutzer und "
              "jedes Programm dieses Rechners kann die Daten lesen und ändern.", file=sys.stderr, flush=True)
        server.run()
        return
    # a packaged program is a window program unless asked otherwise; the Linux package has no window
    packaged_window = getattr(sys, "frozen", False) and not sys.platform.startswith("linux")
    if args.window or (packaged_window and not (args.browser or args.no_browser)):
        try:
            from . import desktop

            desktop.run(workspace, port=args.port)
            return
        except Exception as error:  # no web view on this machine: the browser still works
            print(f"Eigenes Fenster nicht möglich ({error}); öffne den Browser.", file=sys.stderr)
    server = Server(workspace, port=args.port)
    _in_browser(server, announce=not args.no_browser, console=console)


if __name__ == "__main__":
    main()
