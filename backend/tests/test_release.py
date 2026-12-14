"""Which release a run on GitHub publishes (release/plan_version.py)."""

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from outage_visualisation.svg_map import load_map

RELEASE = Path(__file__).resolve().parents[2] / "release"


def load(name):
    spec = importlib.util.spec_from_file_location(name, RELEASE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


planner = load("plan_version")
needs_workflows = pytest.mark.skipif(not (RELEASE.parent / ".github").is_dir(), reason="the source ZIP has no .github")


def decide(source="1.2.0", tags=(), ref="refs/heads/main", wanted="", run="45"):
    return planner.decide(source, tags, ref, wanted, run)


def test_the_first_push_releases_the_version_in_the_sources():
    assert decide() == ("1.2.0", "release", "")


def test_counting_the_version_up_makes_a_release():
    assert decide("1.3.0", ["v1.1.0", "v1.2.0", "v1.2.1-dev.7"]) == ("1.3.0", "release", "v1.2.0")
    assert decide("1.10.0", ["v1.9.0"])[1] == "release"  # compared as numbers, not as text


def test_every_other_push_makes_a_dev_release_of_what_comes_next():
    assert decide("1.2.0", ["v1.2.0"]) == ("1.2.1-dev.45", "dev", "")
    assert decide("1.2.0", ["v1.2.0", "v1.2.1-dev.44"]) == ("1.2.1-dev.45", "dev", "")


def test_a_version_below_what_is_released_never_becomes_a_release():
    assert decide("0.1.0", ["v1.0.0"]) == ("1.0.1-dev.45", "dev", "")


def test_a_failed_release_is_made_up_by_the_next_push():
    # the version was counted up, the build failed, so no tag exists yet
    assert decide("1.3.0", ["v1.2.0"], run="46")[:2] == ("1.3.0", "release")


def test_other_branches_only_make_dev_releases():
    assert decide("2.0.0", ["v1.2.0"], ref="refs/heads/test")[1] == "dev"


def test_a_pushed_tag_or_a_typed_number_is_a_release():
    assert decide("1.2.0", ["v1.2.0"], ref="refs/tags/v1.5.0") == ("1.5.0", "release", "v1.2.0")
    assert decide("1.2.0", ["v1.2.0"], wanted="v2.0.0") == ("2.0.0", "release", "v1.2.0")


@pytest.mark.parametrize("arguments", [
    {"source": "1.2"}, {"wanted": "latest"}, {"wanted": "1.2.0", "tags": ["v1.2.0"]},
    {"ref": "refs/tags/v1.2.0-dev.1"},
])
def test_nonsense_is_refused(arguments):
    with pytest.raises(SystemExit):
        decide(**arguments)


def test_the_build_accepts_the_number_of_a_dev_release(tmp_path):
    build = load("build")
    build.VERSION_FILE = tmp_path / "__init__.py"
    build.VERSION_FILE.write_text('__version__ = "0.1.0"\n', encoding="utf-8")
    assert build.version("1.2.1-dev.45") == "1.2.1-dev.45"
    assert 'version__ = "1.2.1-dev.45"' in build.VERSION_FILE.read_text(encoding="utf-8")


def test_the_version_in_the_sources_can_be_read():
    assert planner.parse(planner.source_version())


def test_the_template_map_of_the_guide_holds_every_kind_of_equipment():
    """docs/SVG-MAP.md shows this file; it has to stay what the program reads."""
    _, index = load_map((RELEASE.parent / "docs" / "map-template.svg").read_bytes())
    found = index.elements.values()
    assert {e.type for e in found} == {"UA", "SS", "TR", "SK", "BEIN", "SKZ", "VS", "KUE", "END"}
    assert all(e.drawn and e.voltage in (220, 380) for e in found)
    code = {e.id: e.code for e in found}
    fork = next(e for e in found if e.code == "SK-380-0002")
    assert sorted(code[s] for s in fork.stations) == ["UA-0001", "UA-0002", "UA-0003"]
    assert {e.code: len(e.stations) for e in found if e.type == "SK"} == {
        "SK-380-0001": 2, "SK-380-0002": 3, "SK-380-0003": 2, "SK-220-0001": 2, "SK-220-0002": 1}


def test_the_python_package_brings_what_the_tool_needs_and_nothing_for_the_window():
    pins = load("build").runtime_requirements()
    names = {pin.split("==")[0] for pin in pins}
    assert {"fastapi", "uvicorn", "openpyxl", "defusedxml", "python-multipart", "tzdata", "colorama",
            "pydantic_core"} <= names
    assert not any(name.startswith(("pywebview", "pyobjc", "bottle")) for name in names)
    assert all("==" in pin for pin in pins)


def test_the_python_package_holds_sources_interface_and_start_files(tmp_path):
    build = load("build")
    build.BUILD, build.DIST, build.WEB = tmp_path / "build", tmp_path / "dist", tmp_path / "web"
    build.WEB.mkdir()
    (build.WEB / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    with zipfile.ZipFile(build.python_package("1.2.0")) as archive:
        names = set(archive.namelist())
        requirements = archive.read("GridHorizon/requirements.txt").decode()
        shell = archive.read("GridHorizon/start.sh").decode()
        command = archive.read("GridHorizon/Start.cmd").decode()
        powershell = archive.read("GridHorizon/Start.ps1")
    assert {f"GridHorizon/{name}" for name in (
        "backend/outage_visualisation/__main__.py", "backend/pyproject.toml", "frontend/dist/index.html", "requirements.txt",
        "start.sh", "Start.command", "Start.cmd", "README.txt", "examples/example-plan.xlsx")} <= names
    assert not any(n.endswith(".whl") or "/wheels/" in n or "/.venv/" in n or "/node_modules/" in n for n in names)
    assert "fastapi==" in requirements and "pywebview" not in requirements
    # Windows PowerShell 5.1 reads a file without byte order mark as ANSI, so only ASCII is safe
    assert powershell.isascii() and b"\r\n" in powershell
    for starter in (shell, command):
        assert "-m venv .venv" in starter
        assert "pip install -r requirements.txt" in starter
        assert "--browser" in starter and "--no-index" not in starter


def test_the_source_package_leaves_the_workflows_out(tmp_path):
    build = load("build")
    root = tmp_path / "repo"
    for name in (".github/workflows/ci.yml", ".gitignore", "start.ps1"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("content", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    build.ROOT, build.DIST = root, tmp_path / "dist"
    with zipfile.ZipFile(build.source("1.2.0")) as archive:
        assert sorted(archive.namelist()) == ["GridHorizon-1.2.0/.gitignore", "GridHorizon-1.2.0/start.ps1"]


def test_windows_gets_a_number_it_understands():
    assert load("build").numbers("1.2.1-dev.45") == "1.2.1.0"


def test_windows_setup_uses_an_output_name_without_an_inline_directive(tmp_path, monkeypatch):
    build = load("build")
    build.DIST = tmp_path / "dist"
    calls = []
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setattr(build, "inno_setup", lambda: "ISCC.exe")
    monkeypatch.setattr(build, "run", lambda *args, **kwargs: calls.append(args))
    target = build.setup(tmp_path / "app with spaces", "1.2.1-dev.45")
    definitions = dict(str(arg)[2:].split("=", 1) for arg in calls[0][1:] if str(arg).startswith("/D"))
    script = (RELEASE / "installer.iss").read_text(encoding="utf-8")
    output = next(line.partition("=")[2] for line in script.splitlines() if line.startswith("OutputBaseFilename="))
    assert output.startswith("{#") and output.endswith("}")
    identifier = output[2:-1]
    # #file is an inline directive that expects an expression, not a variable lookup.
    assert identifier.casefold() != "file"
    assert target.name == definitions[identifier] + ".exe"
    assert definitions["Source"] == str(tmp_path / "app with spaces")
    assert definitions["Version"] == "1.2.1-dev.45"


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need rights on Windows")
def test_the_debian_package_installs_a_command_and_a_menu_entry(tmp_path):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "GridHorizon").write_text("program", encoding="utf-8")
    tree = tmp_path / "tree"
    load("build").debian_tree(bundle, tree, "1.2.1-dev.45")
    assert "Version: 1.2.1~dev.45\n" in (tree / "DEBIAN" / "control").read_text(encoding="utf-8")
    assert (tree / "usr/bin/gridhorizon").readlink() == Path("/opt/gridhorizon/GridHorizon")
    assert (tree / "opt/gridhorizon/GridHorizon").is_file()
    entry = (tree / "usr/share/applications/gridhorizon.desktop").read_text(encoding="utf-8")
    assert "Exec=/opt/gridhorizon/GridHorizon --browser\n" in entry


verifier = load("verify_artifacts")

LEGS = {"source": "source.zip", "python": "python.zip", "windows-browser": "windows-browser.zip",
        "linux-amd64": "linux-amd64.deb"}


def packages(folder, version="1.2.0"):
    """What the five package jobs leave behind, and the digests they report."""
    folder.mkdir()
    digests = []
    for leg, ending in LEGS.items():
        own = folder.parent / leg
        own.mkdir()
        (own / f"GridHorizon-{version}-{ending}").write_bytes(leg.encode())
        digests.append(verifier.record(own, leg))
        (folder / f"GridHorizon-{version}-{ending}").write_bytes(leg.encode())
    return "\n".join(line.partition("=")[2] for line in digests)


def test_exactly_the_packages_that_were_built_are_published(tmp_path):
    folder = tmp_path / "dist"
    digests = packages(folder)
    verifier.verify(folder, digests, "1.2.0")


@pytest.mark.parametrize("change", [
    lambda folder: (folder / "GridHorizon-marker").write_bytes(b"x"),
    lambda folder: (folder / "GridHorizon-1.2.0-python.zip").write_bytes(b"swapped"),
    lambda folder: (folder / "GridHorizon-1.2.0-linux-amd64.deb").unlink(),
    lambda folder: (folder / "sub").mkdir(),
])
def test_anything_else_is_not_published(tmp_path, change):
    folder = tmp_path / "dist"
    digests = packages(folder)
    change(folder)
    with pytest.raises(SystemExit):
        verifier.verify(folder, digests, "1.2.0")


@pytest.mark.parametrize("spoil", [
    lambda lines: lines[:-1],  # a job reported nothing
    lambda lines: lines + [lines[0]],
    lambda lines: [lines[0].replace("source.zip", "other.zip"), *lines[1:]],
])
def test_the_report_of_the_jobs_has_to_be_complete(tmp_path, spoil):
    folder = tmp_path / "dist"
    lines = packages(folder).split("\n")
    with pytest.raises(SystemExit):
        verifier.verify(folder, "\n".join(spoil(lines)), "1.2.0")


def test_a_package_job_has_to_leave_exactly_one_file(tmp_path):
    (tmp_path / "a").write_bytes(b"1")
    (tmp_path / "b").write_bytes(b"2")
    with pytest.raises(SystemExit):
        verifier.record(tmp_path, "python")


def test_a_release_cannot_be_asked_for_from_another_branch():
    with pytest.raises(SystemExit):
        decide("1.2.0", ["v1.2.0"], ref="refs/heads/versuch", wanted="2.0.0")


def test_only_the_highest_version_is_marked_as_latest():
    assert planner.is_latest("2.0.0", ["v1.2.0"]) and planner.is_latest("1.2.0", [])
    assert not planner.is_latest("1.0.1", ["v1.2.0"])
    assert not planner.is_latest("1.2.1-dev.4", ["v1.2.0"])


@needs_workflows
def test_the_workflows_use_fixed_tools_and_check_what_they_publish():
    workflows = RELEASE.parent / ".github" / "workflows"
    build = (workflows / "build.yml").read_text(encoding="utf-8")
    release = (workflows / "release.yml").read_text(encoding="utf-8")
    assert "-latest" not in build and 'PYTHON_VERSION: "3.13.17"' in build and 'NODE_VERSION: "26.13.1"' in build
    assert build.count("release/constraints-test.txt") == 1
    for leg in LEGS:
        assert f"steps.digest.outputs.{leg} " in build and f"jobs.package.outputs.{leg} " in build
    assert "environment: release" in release and "verify_artifacts.py verify" in release
    assert "--latest=\"$LATEST\"" in release and "persist-credentials: false" in release.split("publish:")[1]


@needs_workflows
@pytest.mark.parametrize("system, expected", [
    ("darwin", ["source", "python"]),
    ("linux", ["source", "python", "desktop"]),
    ("win32", ["source", "python", "windows-browser"]),
])
def test_no_mac_program_is_released(monkeypatch, system, expected):
    monkeypatch.syspath_prepend(str(RELEASE))
    publish = load("publish")
    monkeypatch.setattr(publish.sys, "platform", system)
    assert publish.targets() == expected
    for name in (".github/workflows/build.yml", ".github/workflows/release.yml", "release/RELEASE-NOTES.md", "README.md"):
        text = (RELEASE.parent / name).read_text(encoding="utf-8")
        assert ".dmg" not in text and "macos-arm64" not in text and "macos-x64" not in text, name


def test_starting_from_the_sources_installs_no_test_tools():
    script = (RELEASE.parent / "start.sh").read_text(encoding="utf-8")
    assert "[test]" not in script and "constraints.txt" in script


def test_files_somebody_left_in_the_folders_do_not_end_up_in_a_package(tmp_path):
    build = load("build")
    root = tmp_path / "repo"
    for name in ("examples/example-plan.xlsx", "examples/real-plan.xlsx", "backend/outage_visualisation/__init__.py",
                 "backend/outage_visualisation/secret.xlsx", "LICENSE", "release/README.txt",
                 "frontend/src/assets/Manrope-LICENSE.txt", "web/index.html"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(name, encoding="utf-8")
    build.ROOT, build.WEB = root, root / "web"
    build.tracked = lambda folder: [root / "examples" / "example-plan.xlsx"]
    bundle = tmp_path / "bundle"
    build.copy_tool(bundle / "app")
    build.extras(bundle, "Start", windows=False)
    found = {p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()}
    assert "examples/example-plan.xlsx" in found and "app/outage_visualisation/__init__.py" in found
    assert not [n for n in found if "secret" in n or "real" in n]


@pytest.mark.parametrize("given", ["1.2.3", "v1.2.3", "1.2.1-dev.45", "1.2.3rc1"])
def test_usual_version_numbers_are_accepted(tmp_path, given):
    build = load("build")
    build.VERSION_FILE = tmp_path / "__init__.py"
    build.VERSION_FILE.write_text('__version__ = "0"\n', encoding="utf-8")
    assert build.version(given) == given.removeprefix("v")


@pytest.mark.parametrize("given", ["1.2", "1.2.3 x", '1.2.3"', "1.2.3-" + "a" * 40 + "!"])
def test_other_version_texts_are_refused_quickly(tmp_path, given):
    build = load("build")
    build.VERSION_FILE = tmp_path / "__init__.py"
    build.VERSION_FILE.write_text('__version__ = "0"\n', encoding="utf-8")
    with pytest.raises(SystemExit):
        build.version(given)


def test_the_start_file_for_windows_does_not_search_its_own_folder_for_python():
    command = load("build").START_CMD
    assert command.index("NoDefaultCurrentDirectoryInExePath=1") < command.index("py -%%v")


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("pwsh"), reason="needs pwsh and shell stubs")
def test_the_powershell_start_sets_up_with_python_3_12(tmp_path):
    """The python package with stubs for Python; the .venv in it comes from another computer."""
    shutil.copy(RELEASE.parent / "start.ps1", tmp_path / "Start.ps1")
    (tmp_path / "requirements.txt").write_text("", encoding="utf-8")
    calls = tmp_path / "calls"
    note = f'echo "${{0##*/}} $*" >> "{calls}"\n'
    venv = tmp_path / ".venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "ready").touch()
    stubs = {".venv/bin/python": "exit 1\n"}
    for version in ("3.14", "3.12"):
        stubs[f"bin/python{version}"] = (
            f'case "$1 $2" in "-c "*) echo {version};; "-m venv") {note.strip()}; mkdir -p "$3/bin"; '
            f'printf \'#!/bin/sh\\necho "venv $*" >> "{calls}"\\n\' > "$3/bin/python"; '
            'chmod +x "$3/bin/python";; esac\n')
    for name, body in stubs.items():
        stub = tmp_path / name
        stub.parent.mkdir(parents=True, exist_ok=True)
        stub.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        stub.chmod(0o755)
    done = subprocess.run(["pwsh", "-NoProfile", "-File", str(tmp_path / "Start.ps1"), "--port", "8100"],
                          capture_output=True, text=True, timeout=120,
                          env={**os.environ, "CI": "1", "HOME": str(tmp_path), "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}"})
    assert done.returncode == 0, done.stdout + done.stderr
    assert calls.read_text(encoding="utf-8").splitlines() == [
        f"python3.12 -m venv {venv}",
        "venv -m pip install -r requirements.txt --disable-pip-version-check",
        "venv -m outage_visualisation --browser --port 8100"]


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("pwsh"), reason="needs pwsh and shell stubs")
def test_the_powershell_start_from_the_sources_says_what_it_is_doing(tmp_path):
    """Installing and building take minutes; without a word the start looks stuck."""
    shutil.copy(RELEASE.parent / "start.ps1", tmp_path / "start.ps1")
    (tmp_path / "frontend").mkdir()
    calls = tmp_path / "calls"
    stubs = {
        "bin/npm": "exit 0\n",
        "bin/python3.12": 'case "$1 $2" in "-c "*) echo 3.12;; "-m venv") mkdir -p "$3/bin"; '
                          f'printf \'#!/bin/sh\\necho "$*" >> "{calls}"\\ncase "$*" in "-c import out"*) exit 1;; esac\\n\' '
                          '> "$3/bin/python"; chmod +x "$3/bin/python";; esac\n',
    }
    for name, body in stubs.items():
        stub = tmp_path / name
        stub.parent.mkdir(parents=True, exist_ok=True)
        stub.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        stub.chmod(0o755)
    done = subprocess.run(["pwsh", "-NoProfile", "-File", str(tmp_path / "start.ps1")],
                          capture_output=True, text=True, timeout=120,
                          env={**os.environ, "CI": "1", "HOME": str(tmp_path), "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}"})
    assert done.returncode == 0, done.stdout + done.stderr
    for step in ("Installing the Python packages", "Installing the interface packages",
                 "Building the interface", "Starting GridHorizon"):
        assert step in done.stdout
    install = next(line for line in calls.read_text(encoding="utf-8").splitlines() if "pip install" in line)
    assert "-q" not in install.split()  # pip shows how far it is


def test_the_first_start_prints_no_warnings():
    # pip advertises its own upgrades, npm warns about install scripts nobody has decided on
    build = load("build")
    starters = {"start.sh": (RELEASE.parent / "start.sh").read_text(encoding="utf-8"),
                "python package start.sh": build.START_SH, "Start.cmd": build.START_CMD,
                "start.ps1": (RELEASE.parent / "start.ps1").read_text(encoding="utf-8")}
    for name, script in starters.items():
        installs = [line for line in script.splitlines() if re.search(r"-m'?,? '?pip'?,? '?install", line)]
        assert installs and all("--disable-pip-version-check" in line for line in installs), name
    frontend = RELEASE.parent / "frontend"
    decided = json.loads((frontend / "package.json").read_text(encoding="utf-8")).get("allowScripts", {})
    locked = json.loads((frontend / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    scripted = {path.rpartition("node_modules/")[2] for path, entry in locked.items() if entry.get("hasInstallScript")}
    assert scripted <= set(decided)


def stubbed_release(tmp_path, answer, *arguments, state="active", publishing_fails=False):
    """release.sh with git, gh and Python replaced by scripts that only note their arguments."""
    calls = tmp_path / "calls"
    calls.write_text("", encoding="utf-8")
    note = f'echo "${{0##*/}} $*" >> "{calls}"\n'
    stubs = {
        "bin/git": 'case "$1 $2" in "status --short") echo " M file.py";; "branch --show-current") echo main;; '
                   f'*) {note.strip()};; esac\n',
        "bin/gh": f'case "$1 $2" in "workflow list") echo {state};; *) {note.strip()};; esac\n',
        ".venv/bin/python": note + ('case "$*" in *--publish*) exit 1;; esac\n' if publishing_fails else ""),
    }
    for name, body in stubs.items():
        stub = tmp_path / name
        stub.parent.mkdir(parents=True, exist_ok=True)
        stub.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        stub.chmod(0o755)
    shutil.copy(RELEASE.parent / "release.sh", tmp_path / "release.sh")
    done = subprocess.run(["sh", str(tmp_path / "release.sh"), *arguments], input=answer, text=True, capture_output=True,
                          env={**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}"})
    return done, calls.read_text(encoding="utf-8").splitlines()


PREVIEW = "python release/publish.py --bump minor --keep-all --commit Small fixes"
PUBLISH = "python release/publish.py --publish --bump minor --keep-all"


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script")
def test_release_script_commits_and_publishes_without_github_actions(tmp_path):
    done, calls = stubbed_release(tmp_path, "y\n", "minor", "Small fixes")
    assert done.returncode == 0, done.stderr
    assert calls == [PREVIEW, "git add -A", "git commit -m Small fixes", "gh workflow disable release.yml", PUBLISH,
                     "gh workflow enable release.yml"]


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script")
def test_release_script_does_nothing_without_a_yes(tmp_path):
    done, calls = stubbed_release(tmp_path, "\n", "minor", "Small fixes")
    assert done.returncode == 0 and calls == [PREVIEW]


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script")
def test_release_script_switches_the_workflow_on_again_after_a_failure(tmp_path):
    done, calls = stubbed_release(tmp_path, "y\n", "minor", "Small fixes", publishing_fails=True)
    assert done.returncode != 0 and calls[-2:] == [PUBLISH, "gh workflow enable release.yml"]


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script")
def test_release_script_leaves_a_switched_off_workflow_alone(tmp_path):
    done, calls = stubbed_release(tmp_path, "y\n", "minor", "Small fixes", state="disabled_manually")
    assert done.returncode == 0 and not [c for c in calls if c.startswith("gh ")]


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script")
def test_release_script_refuses_an_unknown_step(tmp_path):
    done, calls = stubbed_release(tmp_path, "y\n", "huge")
    assert done.returncode == 2 and calls == [] and "patch|minor|major" in done.stderr


def release_repository(tmp_path, build):
    root = tmp_path / "repo"
    for name in ("backend/outage_visualisation/__init__.py", "backend/outage_visualisation/new.py",
                 "backend/outage_visualisation/local_secret.py", "LICENSE"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(name, encoding="utf-8")
    (root / ".gitignore").write_text("local_secret.py\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "LICENSE", "backend/outage_visualisation/__init__.py"], cwd=root, check=True)
    (tmp_path / "outside.py").write_text("password", encoding="utf-8")
    (root / "backend/outage_visualisation/link.py").symlink_to(tmp_path / "outside.py")
    subprocess.run(["git", "add", "backend/outage_visualisation/link.py"], cwd=root, check=True)
    build.ROOT, build.DIST = root, tmp_path / "dist"
    return root


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need extra rights there")
def test_packages_take_no_ignored_files_and_follow_no_links(tmp_path):
    build = load("build")
    release_repository(tmp_path, build)
    build.copy_backend(tmp_path / "app")
    assert sorted(p.name for p in (tmp_path / "app").rglob("*.py")) == ["__init__.py", "new.py"]
    with zipfile.ZipFile(build.source("1.0.0")) as archive:
        assert not [n for n in archive.namelist() if n.endswith(("link.py", "local_secret.py"))]


@pytest.mark.parametrize("name, ignored", [
    ("plan.csv", True), ("plan.xls", True), ("plan.xlsm", True), ("data/netz.svg", True), ("netz.svg", True),
    ("docs/map-template.svg", False), ("examples/example-network.svg", False), ("equipment-library.svg", False),
    ("release/icons/gridhorizon.svg", False), ("backend/tests/data/german-layers.svg", False),
    ("frontend/src/assets/new-icon.svg", False)])
def test_real_maps_and_plans_are_not_added_by_git_add(name, ignored):
    if not (RELEASE.parent / ".git").exists():
        pytest.skip("not a checkout")
    done = subprocess.run(["git", "check-ignore", "-q", "--no-index", name], cwd=RELEASE.parent)
    assert (done.returncode == 0) is ignored


def test_a_dev_release_is_tagged_at_the_commit_that_was_built(tmp_path, monkeypatch):
    publish = load("publish")
    commands = []

    def run(*command, cwd=None):
        commands.append(list(command))
        if "release/build.py" in command:
            (tmp_path / "GridHorizon-9.9.9-dev.1-source.zip").write_bytes(b"x")

    monkeypatch.setattr(publish, "DIST", tmp_path)
    monkeypatch.setattr(publish, "run", run)
    monkeypatch.setattr(publish, "plan", lambda args: "9.9.9-dev.1")
    monkeypatch.setattr(publish, "preflight", lambda args, version: None)
    monkeypatch.setattr(publish, "targets", lambda: ["source"])
    monkeypatch.setattr(publish, "output", lambda *command: "abc123" if "rev-parse" in command else "")
    publish.publish(argparse.Namespace(dev=True, draft=False, keep_all=True, commit=None, repo="o/r"))
    create = next(c for c in commands if c[:3] == ["gh", "release", "create"])
    assert create[create.index("--target") + 1] == "abc123"


@pytest.mark.parametrize("pushed", [True, False])
def test_a_dev_release_needs_its_commit_on_origin(monkeypatch, pushed):
    publish = load("publish")
    monkeypatch.setattr(publish, "output", lambda *command: "main" if "branch" in command else "")
    monkeypatch.setattr(publish, "succeeds",
                        lambda *command: pushed if "merge-base" in command else "view" not in command or "repo" in command)
    monkeypatch.setattr(publish.importlib.util, "find_spec", lambda name: True)
    args = argparse.Namespace(dev=True, commit=None, repo="o/r")
    if pushed:
        publish.preflight(args, "1.0.0-dev.1")
    else:
        with pytest.raises(SystemExit, match="origin"):
            publish.preflight(args, "1.0.0-dev.1")


@needs_workflows
def test_the_workflows_run_only_named_revisions_and_versions():
    workflows = RELEASE.parent / ".github" / "workflows"
    for path in workflows.glob("*.yml"):
        for used in re.findall(r"uses:\s*(\S+)", path.read_text(encoding="utf-8")):
            assert used.startswith("./") or re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", used), f"{path.name}: {used}"
    build = (workflows / "build.yml").read_text(encoding="utf-8")
    package = build.split("\n  package:", 1)[1].split("\n  python-package:", 1)[0]
    assert "cache:" not in package and "constraints-build.txt" in package
    assert re.search(r"pip-audit==\d", build)
    pins = (RELEASE / "constraints-build.txt").read_text(encoding="utf-8")
    assert re.search(r"^pyinstaller==\d", pins, re.M) and re.search(r"^pyinstaller-hooks-contrib==\d", pins, re.M)
