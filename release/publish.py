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
"./backend[desktop]" pyinstaller, with -c release/constraints-build.txt). Release repository: OUOV_RELEASES_REPO or --repo (default: the repository itself).
The windows-browser package needs Windows, the Debian package needs Linux; upload those afterwards with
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
            raise SystemExit("--version must have the form X.Y.Z.")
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
    if sys.platform == "linux":  # no Mac program is released, the Windows setup is built by hand if wanted
        names.append("desktop")
    return names


def plan(args):
    version = choose_version(args)
    steps = []
    if output("git", "status", "--porcelain"):
        steps.append(f'git add -A and commit: "{args.commit or "(--commit missing: abort)"}"')
    if not args.dev:
        steps.append(f"Version {source_version()} -> {version} in {VERSION_FILE.relative_to(ROOT)}, commit and tag v{version}")
    steps += [
        "Tests: pytest, npm test, npm run build",
        "Build packages: " + ", ".join(targets()),
        "Write SHA256SUMS.txt",
        "git push origin main" + ("" if args.dev else f" and v{version}"),
        f"Create GitHub release v{version} in {args.repo}" + (" (pre-release)" if args.dev else "") + (" as a draft" if args.draft else ""),
    ]
    if not args.draft and not args.dev and not args.keep_all:
        steps.append(f"Delete older stable releases in {args.repo} (dev releases and tags stay)")
    print(f"Release: {source_version()} -> {version}")
    for number, step in enumerate(steps, 1):
        print(f"  {number}. {step}")
    return version


def preflight(args, version):
    if output("git", "branch", "--show-current") != "main":
        raise SystemExit("Please run this on the main branch.")
    if output("git", "status", "--porcelain") and not args.commit:
        raise SystemExit('There are uncommitted changes. Commit them with --commit "message" or commit them yourself first.')
    # such a release pushes nothing: its tag can only be set on a commit that origin already has
    if args.dev and not args.commit and not (succeeds("git", "fetch", "origin", "main")
                                             and succeeds("git", "merge-base", "--is-ancestor", "HEAD", "FETCH_HEAD")):
        raise SystemExit("The commit to be released is not on origin/main yet: push it first.")
    output("git", "var", "GIT_AUTHOR_IDENT")
    output("git", "var", "GIT_COMMITTER_IDENT")
    if not args.dev and (succeeds("git", "show-ref", "--verify", "--quiet", f"refs/tags/v{version}") or output("git", "ls-remote", "--tags", "origin", f"refs/tags/v{version}")):
        raise SystemExit(f"The tag v{version} already exists locally or on origin.")
    if not succeeds("gh", "auth", "status"):
        raise SystemExit("gh is not signed in: gh auth login (for the account that owns the releases repository)")
    if not succeeds("gh", "repo", "view", args.repo):
        raise SystemExit(f"The releases repository {args.repo} does not exist or cannot be reached.")
    if succeeds("gh", "release", "view", f"v{version}", "--repo", args.repo):
        raise SystemExit(f"The release v{version} already exists in {args.repo}.")
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit("PyInstaller is missing: python -m pip install -c release/constraints.txt "
                         '-c release/constraints-build.txt "./backend[desktop]" pyinstaller')


def set_version(version):
    text = VERSION_FILE.read_text(encoding="utf-8")
    changed, count = re.subn(r'__version__ = "[^"]*"', f'__version__ = "{version}"', text, count=1)
    if count != 1:
        raise SystemExit("The __version__ line was not found.")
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
        parts.append(f"**Development build** from commit {commit}. Not for production use.")
    else:
        parts.append(f"Source: commit `{commit}`, tag `v{version}` in the development repository.")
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
        print(f"Older stable releases deleted: {len(old)} (dev releases and tags stay).")
    except (subprocess.CalledProcessError, json.JSONDecodeError, KeyError) as error:
        print(f"Warning: older releases could not be cleaned up ({error}). The new release has been published nevertheless.", file=sys.stderr)


def publish(args):
    version = plan(args)
    tag = f"v{version}"
    preflight(args, version)
    start = built = output("git", "rev-parse", "HEAD")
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
        built = output("git", "rev-parse", "HEAD")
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
            raise SystemExit("No packages were built.")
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
        command = ["gh", "release", "create", tag, *map(str, assets), "--repo", args.repo, "--target", built,
                   "--title", f"Dev {tag}" if args.dev else tag, "--notes-file", str(notes)]
        if args.dev:
            command += ["--prerelease", "--latest=false"]
        if args.draft:
            command.append("--draft")
        run(*command)
        if not args.draft and not args.dev and not args.keep_all:
            prune_releases(args.repo, tag)
    except (subprocess.CalledProcessError, SystemExit) as error:
        print(f"\nAborted: {error}", file=sys.stderr)
        if pushed:
            print("Everything is already pushed; only the release is missing. The files are in dist/:", file=sys.stderr)
            print(f"  gh release create {tag} dist/{NAME}-{version}-* dist/SHA256SUMS.txt --repo {args.repo} --target {built} --title {tag}", file=sys.stderr)
        else:
            print("Nothing was pushed. Reset locally if needed (deletes local commits and the tag!):", file=sys.stderr)
            print(f"  git tag -d {tag}; git reset --hard {start}", file=sys.stderr)
        raise SystemExit(1) from error
    finally:
        if notes is not None:
            notes.unlink(missing_ok=True)
    print(f"\n{tag} is published: gh release view {tag} --repo {args.repo} --web")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--publish", action="store_true", help="really run (otherwise preview only)")
    parser.add_argument("--bump", choices=["patch", "minor", "major"], default="patch")
    parser.add_argument("--version", help="exact version number X.Y.Z instead of counting up")
    parser.add_argument("--dev", action="store_true", help="pre-release X.Y.Z-dev.N without version commit and tag")
    parser.add_argument("--commit", metavar="MESSAGE", help="commit pending changes with this message first")
    parser.add_argument("--draft", action="store_true", help="create the release as a draft")
    parser.add_argument("--keep-all", action="store_true", help="do not delete older stable releases")
    parser.add_argument("--repo", default=os.environ.get("OUOV_RELEASES_REPO", DEFAULT_REPO))
    args = parser.parse_args()
    if not args.publish:
        plan(args)
        print("Preview: nothing was changed. Run with --publish.")
        return
    publish(args)


if __name__ == "__main__":
    main()
