"""Which release a run on GitHub publishes (release/plan_version.py)."""

import importlib.util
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
    """docs/SVG-KARTE.md shows this file; it has to stay what the program reads."""
    _, index = load_map((RELEASE.parent / "docs" / "karten-vorlage.svg").read_bytes())
    found = index.elements.values()
    assert {e.type for e in found} == {"UA", "SS", "TR", "SK", "BEIN", "SKZ", "VS", "KUE", "END"}
    assert all(e.drawn and e.voltage in (220, 380) for e in found)
    assert index.elements["SK-380-0002"].stations == ["UA-0001", "UA-0002", "UA-0003"]
    assert [len(e.stations) for e in found if e.type == "SK"] == [2, 3, 2, 2, 1]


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
    build.download_wheels = lambda folder, requirements: folder.mkdir()  # no network in tests
    with zipfile.ZipFile(build.python_package("1.2.0")) as archive:
        names = set(archive.namelist())
    assert {f"GridHorizon/{name}" for name in (
        "app/outage_visualisation/__main__.py", "app/outage_visualisation/web/index.html", "requirements.txt",
        "start.sh", "Starten.command", "Starten.cmd", "LIESMICH.txt", "beispiele/beispielplan.xlsx")} <= names


def test_windows_gets_a_number_it_understands():
    assert load("build").numbers("1.2.1-dev.45") == "1.2.1.0"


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
