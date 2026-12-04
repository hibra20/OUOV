"""Which release a run on GitHub publishes (release/plan_version.py)."""

import importlib.util
from pathlib import Path

import pytest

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
