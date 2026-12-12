"""Local release without GitHub Actions.

Runs the tests, commits pending work, counts the version up, tags, builds the packages this
computer can build, pushes to origin and publishes the files as a GitHub release of the
same repository.

    python release/publish.py                          preview only, nothing is changed
    python release/publish.py --publish                release of the next patch version
    python release/publish.py --publish --bump minor   next minor version
    python release/publish.py --publish --version 1.0.0
    python release/publish.py --publish --dev          pre-release of the next patch, no version commit
    python release/publish.py --publish --commit "Describe the pending changes" --draft

Run it inside the build environment (Python 3.13, pip install -c release/constraints.txt
"./backend[desktop]" pyinstaller). Release repository: OUOV_RELEASES_REPO or --repo (default: the repository itself).
Windows packages need Windows, the Debian package needs Linux; upload those afterwards with
`gh release upload vX.Y.Z dist/<file> --repo OWNER/REPO`.
"""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from plan_version import parse, source_version

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
VERSION_FILE = ROOT / "backend" / "outage_visualisation" / "__init__.py"
NOTES = ROOT / "release" / "RELEASE-NOTES.md"
NAME = "GridHorizon"
DEFAULT_REPO = "hibra20/OUOV"
NPM = "npm.cmd" if os.name == "nt" else "npm"


def run(*command, cwd=ROOT):
    subprocess.run(command, cwd=cwd, check=True)


def output(*command):
    return subprocess.check_output(command, cwd=ROOT, text=True).strip()


def succeeds(*command):
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True).returncode == 0


def choose_version(args):
    current = source_version()
    major, minor, patch = parse(current)
    if args.version:
        if parse(args.version) is None:
            raise SystemExit("--version muss die Form X.Y.Z haben.")
        return args.version
    if args.bump == "major":
        base = (major + 1, 0, 0)
    elif args.bump == "minor":
        base = (major, minor + 1, 0)
    else:
        base = (major, minor, patch + 1)
    version = ".".join(map(str, base))
    if args.dev:
        return f"{version}-dev.{output('git', 'rev-list', '--count', 'HEAD')}"
    return version


def targets():
    names = ["source", "python"]
    if sys.platform == "win32":
        names.append("windows-browser")
    names.append("desktop")
    return names


def plan(args):
    version = choose_version(args)
    steps = []
    if output("git", "status", "--porcelain"):
        steps.append(f'git add -A und committen: "{args.commit or "(--commit fehlt: Abbruch)"}"')
    if not args.dev:
        steps.append(f"Version {source_version()} -> {version} in {VERSION_FILE.relative_to(ROOT)}, Commit und Tag v{version}")
    steps += [
        "Tests: pytest, npm test, npm run build",
        "Pakete bauen: " + ", ".join(targets()),
        "SHA256SUMS.txt schreiben",
        "git push origin main" + ("" if args.dev else f" und v{version}"),
        f"GitHub-Release v{version} in {args.repo} anlegen" + (" (Vorabversion)" if args.dev else "") + (" als Entwurf" if args.draft else ""),
    ]
    if not args.draft and not args.dev and not args.keep_all:
        steps.append(f"Ältere stabile Releases in {args.repo} löschen (Dev-Releases und Tags bleiben)")
    print(f"Release: {source_version()} -> {version}")
    for number, step in enumerate(steps, 1):
        print(f"  {number}. {step}")
    return version


def preflight(args, version):
    if output("git", "branch", "--show-current") != "main":
        raise SystemExit("Bitte auf dem Branch main starten.")
    if output("git", "status", "--porcelain") and not args.commit:
        raise SystemExit('Uncommittete Änderungen vorhanden. Mit --commit "Nachricht" committen oder vorher selbst committen.')
    output("git", "var", "GIT_AUTHOR_IDENT")
    output("git", "var", "GIT_COMMITTER_IDENT")
    if not args.dev and (succeeds("git", "show-ref", "--verify", "--quiet", f"refs/tags/v{version}") or output("git", "ls-remote", "--tags", "origin", f"refs/tags/v{version}")):
        raise SystemExit(f"Der Tag v{version} existiert schon lokal oder auf origin.")
    if not succeeds("gh", "auth", "status"):
        raise SystemExit("gh ist nicht angemeldet: gh auth login (für das Konto, dem das Releases-Repo gehört)")
    if not succeeds("gh", "repo", "view", args.repo):
        raise SystemExit(f"Das Releases-Repo {args.repo} existiert nicht oder ist nicht erreichbar.")
    if succeeds("gh", "release", "view", f"v{version}", "--repo", args.repo):
        raise SystemExit(f"Das Release v{version} gibt es in {args.repo} schon.")
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit('PyInstaller fehlt: python -m pip install -c release/constraints.txt "./backend[desktop]" pyinstaller')


def set_version(version):
    text = VERSION_FILE.read_text(encoding="utf-8")
    changed, count = re.subn(r'__version__ = "[^"]*"', f'__version__ = "{version}"', text, count=1)
    if count != 1:
        raise SystemExit("Die Zeile __version__ wurde nicht gefunden.")
    VERSION_FILE.write_text(changed, encoding="utf-8")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def notes_file(version, dev):
    parts = [NOTES.read_text(encoding="utf-8").rstrip()] if NOTES.is_file() else []
    commit = output("git", "rev-parse", "HEAD")
    if dev:
        parts.append(f"**Entwicklungsstand** aus Commit {commit}. Nicht für den produktiven Einsatz.")
    else:
        parts.append(f"Quelle: Commit `{commit}`, Tag `v{version}` im Entwicklungs-Repository.")
    handle, name = tempfile.mkstemp(suffix=".md", text=True)
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write("\n\n".join(parts) + "\n")
    return Path(name)


def prune_releases(repo, keep_tag):
    """Delete older stable releases; `keep_tag` stays. Pre-releases (dev), drafts and tags are never touched."""
    try:
        listing = json.loads(subprocess.run(
            ["gh", "release", "list", "--repo", repo, "--limit", "200", "--json", "tagName,isPrerelease,isDraft"],
            check=True, capture_output=True, text=True).stdout)
        old = [r["tagName"] for r in listing if not r["isPrerelease"] and not r["isDraft"] and r["tagName"] != keep_tag]
        for tag in old:
            run("gh", "release", "delete", tag, "--repo", repo, "--yes")
        print(f"Ältere stabile Releases gelöscht: {len(old)} (Dev-Releases und Tags bleiben).")
    except (subprocess.CalledProcessError, json.JSONDecodeError, KeyError) as error:
        print(f"Warnung: Ältere Releases konnten nicht aufgeräumt werden ({error}). Das neue Release ist trotzdem veröffentlicht.", file=sys.stderr)


def publish(args):
    version = plan(args)
    tag = f"v{version}"
    preflight(args, version)
    start = output("git", "rev-parse", "HEAD")
    pushed = False
    notes = None
    try:
        if output("git", "status", "--porcelain"):
            run("git", "add", "-A")
            run("git", "commit", "-m", args.commit)
        if not args.dev:
            set_version(version)
            run("git", "add", "--", str(VERSION_FILE))
            run("git", "commit", "-m", f"Release {version}", "--", str(VERSION_FILE))
            run("git", "tag", "-a", tag, "-m", f"{NAME} {version}")
        run(sys.executable, "-m", "pytest", "-q", cwd=ROOT / "backend")
        run(NPM, "ci", "--no-fund", cwd=ROOT / "frontend")
        run(NPM, "test", cwd=ROOT / "frontend")
        run(NPM, "run", "build", cwd=ROOT / "frontend")
        DIST.mkdir(exist_ok=True)
        for old in DIST.glob(f"{NAME}-{version}-*"):
            old.unlink()
        for what in targets():
            run(sys.executable, "release/build.py", what, "--version", version)
        assets = sorted(DIST.glob(f"{NAME}-{version}-*"))
        if not assets:
            raise SystemExit("Es wurden keine Pakete gebaut.")
        sums = DIST / "SHA256SUMS.txt"
        sums.write_text("".join(f"{sha256(path)}  {path.name}\n" for path in assets), encoding="utf-8")
        assets.append(sums)
        if args.dev:
            if args.commit:
                run("git", "push", "origin", "HEAD:refs/heads/main")
        else:
            run("git", "push", "--atomic", "origin", "HEAD:refs/heads/main", f"refs/tags/{tag}:refs/tags/{tag}")
        pushed = True
        notes = notes_file(version, args.dev)
        command = ["gh", "release", "create", tag, *map(str, assets), "--repo", args.repo, "--target", "main",
                   "--title", f"Dev {tag}" if args.dev else tag, "--notes-file", str(notes)]
        if args.dev:
            command += ["--prerelease", "--latest=false"]
        if args.draft:
            command.append("--draft")
        run(*command)
        if not args.draft and not args.dev and not args.keep_all:
            prune_releases(args.repo, tag)
    except (subprocess.CalledProcessError, SystemExit) as error:
        print(f"\nAbgebrochen: {error}", file=sys.stderr)
        if pushed:
            print("Gepusht ist schon alles; nur das Release fehlt. Dateien liegen in dist/:", file=sys.stderr)
            print(f"  gh release create {tag} dist/{NAME}-{version}-* dist/SHA256SUMS.txt --repo {args.repo} --target main --title {tag}", file=sys.stderr)
        else:
            print("Nichts wurde gepusht. Lokal zurücksetzen, falls nötig (löscht lokale Commits und Tag!):", file=sys.stderr)
            print(f"  git tag -d {tag}; git reset --hard {start}", file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        if notes is not None:
            notes.unlink(missing_ok=True)
    print(f"\n{tag} ist veröffentlicht: gh release view {tag} --repo {args.repo} --web")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--publish", action="store_true", help="wirklich ausführen (sonst nur Vorschau)")
    parser.add_argument("--bump", choices=["patch", "minor", "major"], default="patch")
    parser.add_argument("--version", help="genaue Versionsnummer X.Y.Z statt hochzählen")
    parser.add_argument("--dev", action="store_true", help="Vorabversion X.Y.Z-dev.N ohne Versions-Commit und Tag")
    parser.add_argument("--commit", metavar="NACHRICHT", help="uncommittete Änderungen vorher mit dieser Nachricht committen")
    parser.add_argument("--draft", action="store_true", help="Release als Entwurf anlegen")
    parser.add_argument("--keep-all", action="store_true", help="ältere stabile Releases nicht löschen")
    parser.add_argument("--repo", default=os.environ.get("OUOV_RELEASES_REPO", DEFAULT_REPO))
    args = parser.parse_args()
    if not args.publish:
        plan(args)
        print("Vorschau: nichts wurde geändert. Ausführen mit --publish.")
        return
    publish(args)


if __name__ == "__main__":
    main()
