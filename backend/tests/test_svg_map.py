import pytest

from outage_visualisation.demo import CIRCUITS, STATIONS, drawing
from outage_visualisation.svg_map import MapError, load_map


def test_equipment_is_indexed_with_containment_and_stations(index):
    fork = index.elements["SK-380-DEMO0003"]
    legs = [e for e in index.elements.values() if e.type == "BEIN" and e.parent == fork.id]
    assert [e.id for e in legs] == [f"{fork.id}_B{k}" for k in (1, 2, 3)]
    assert fork.stations == ["UA-DEMO0002", "UA-DEMO0003", "UA-DEMO0004"]
    assert [leg.stations for leg in legs] == [["UA-DEMO0002"], ["UA-DEMO0003"], ["UA-DEMO0004"]]
    assert index.elements[f"{fork.id}_4"].parent == f"{fork.id}_B3"  # the cable section of leg 3
    assert index.ancestors(f"{fork.id}_4") == [f"{fork.id}_B3", fork.id]
    assert index.elements["VS-DEMO0001"].parent == fork.id
    trafo = index.elements["TR-DEMO0002"]
    assert trafo.parent == "UA-DEMO0003" and trafo.stations == ["UA-DEMO0003"]
    assert index.elements["UA-DEMO0003"].voltage == 380
    assert legs[0].voltage == 380 and legs[0].operator == "Example Grid AG"
    assert "Weidenfeld" in legs[0].name and "Leg 1" in legs[0].name


def test_the_example_map_keeps_the_drawing_rules():
    for _, (_, _, branches, _) in CIRCUITS.items():
        for start, end, _, points in branches:
            for (ax, ay), (bx, by) in zip(points, points[1:]):
                assert ax == bx or ay == by or abs(bx - ax) == abs(by - ay), (points, (ax, ay), (bx, by))
            for code, (x, y), (nx, ny) in ((start, points[0], points[1]), (end, points[-1], points[-2])):
                if code.startswith("SS"):  # on its busbar, leaving at 45 degrees
                    _, left, width, levels, _, _ = STATIONS["UA-" + code[3:-4]]
                    assert left <= x <= left + width and y == levels[int(code[-3:])]
                    assert abs(nx - x) == abs(ny - y) > 0


def test_active_content_is_removed_from_uploaded_maps():
    dirty = drawing().decode().replace(
        '<g id="highlights"></g>',
        '<g id="highlights"></g><script>alert(1)</script><foreignObject><body/></foreignObject>'
        '<image href="http://example.org/x.png"/><a href="javascript:alert(1)"><path d="M0 0"/></a>'
        '<rect onload="alert(1)" style="x:y" fill="url(http://example.org/a)" width="1" height="1"/>')
    clean, _ = load_map(dirty.encode())
    for word in ("script", "foreignObject", "image", "javascript", "onload", "style=", "example.org", "<a "):
        assert word not in clean.replace("data-schema", "")


@pytest.mark.parametrize("content,message", [
    (b"no xml", "not a readable SVG"),
    (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>', "group schema"),
    (b'<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg">&a;</svg>', "not a readable SVG"),
])
def test_unusable_files_are_refused(content, message):
    with pytest.raises(MapError, match=message):
        load_map(content)


def test_duplicate_ids_are_refused():
    broken = drawing().decode().replace('id="SK-380-DEMO0002"', 'id="SK-380-DEMO0001"')
    with pytest.raises(MapError, match="more than once"):
        load_map(broken.encode())
