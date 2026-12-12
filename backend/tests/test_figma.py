"""The Figma layer tree: sorting a drawing into it, checking a file against it, and loading it."""

import io
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

from outage_visualisation.__main__ import main
from outage_visualisation.demo import demo_plan_items, drawing
from outage_visualisation.excel import read_plan, write_workbook
from outage_visualisation.figma_tree import check, restructure
from outage_visualisation.svg_map import MapError, load_map

from .conftest import fs, workbook
from .test_api import local, upload

NS = "{http://www.w3.org/2000/svg}"
UUID = re.compile(r"_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
CATEGORIES = ["Leitungen 52", "Leitungen 110", "Leitungen 220", "Leitungen 380", "Werke_52", "Werke_110",
              "Werke_220", "Werke_380", "Werke frame", "Grossgeraete"]
FREE = ["Grenzen", "trafo", "Legende", "loose elements"]
SHAPES = ("path", "line", "circle", "ellipse", "rect", "polygon", "polyline", "text")


def svg(*content, attributes='viewBox="0 0 400 300"') -> bytes:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" data-schema="gridplanner-svg/1" {attributes}>'
            + "".join(content) + "</svg>").encode()


def sorted_tree(data: bytes):
    return ET.fromstring(restructure(data).svg)


def named(node, name):
    return [child for child in node if child.get("data-name") == name]


def layer(root, *names):
    found = root
    for name in names:
        found = named(found, name)[0] if name != "Netzkarte-Netz1-SVG" else found.find(f"{NS}g[@id='{name}']")
    return found


def equipment(root, code):
    return next(node for node in root.iter(f"{NS}g") if node.get("data-code") == code)


def ids(root):
    return [node.get("id") for node in root.iter() if node.get("id")]


def painted(data):
    """Every drawn shape with what it looks like, inherited paint included."""
    found = []

    def walk(node, inherited):
        own = {**inherited, **{k: v for k, v in node.attrib.items() if k in (
            "fill", "stroke", "stroke-width", "stroke-dasharray", "font-size", "font-weight", "font-family")}}
        if node.tag.rsplit("}", 1)[-1] in SHAPES:
            geometry = tuple((k, v) for k, v in sorted(node.attrib.items())
                             if k in ("d", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "width", "height",
                                      "points", "transform"))
            found.append((node.tag.rsplit("}", 1)[-1], geometry, tuple(sorted(own.items())), node.text))
        for child in node:
            walk(child, own)

    walk(ET.fromstring(data), {})
    return found


def facts(data):
    _, index = load_map(data)
    code = {e.id: e.code for e in index.elements.values()}
    return {e.code: (e.type, e.voltage, e.name, e.operator, e.conductor, code.get(e.parent), code.get(e.circuit),
                     sorted(code[s] for s in e.stations), e.drawn) for e in index.elements.values()}


def test_the_demo_network_is_sorted_into_the_complete_layer_tree():
    result = restructure(drawing())
    root = ET.fromstring(result.svg)
    networks = [n for n in root if n.tag == f"{NS}g"]
    assert [n.get("id") for n in networks] == ["Netzkarte-Netz1-SVG"]
    names = [n.get("data-name") for n in networks[0]]
    assert [n for n in names if n not in FREE] == CATEGORIES
    assert set(FREE) <= set(names)
    assert check(result.svg) == []


def test_every_object_has_its_own_uuid_group_and_all_ids_are_unique():
    root = sorted_tree(drawing())
    groups = [n for n in root.iter(f"{NS}g") if n.get("data-type")]
    assert groups and all(UUID.fullmatch(n.get("id")) for n in groups)
    assert not [i for i, n in Counter(ids(root)).items() if n > 1]


def test_sorting_changes_neither_what_the_equipment_means_nor_how_it_looks():
    before, after = drawing(), restructure(drawing()).svg
    assert facts(after) == facts(before)
    assert Counter(painted(after)) == Counter(painted(before))


def test_the_same_drawing_always_gets_the_same_uuids_and_sorting_twice_changes_nothing():
    once = restructure(drawing()).svg
    assert restructure(drawing()).svg == once
    assert restructure(once).svg == once
    moved = drawing().replace(b'x1="150" y1="200"', b'x1="151" y1="201"')
    assert moved != drawing()
    objects = lambda data: {n.get("data-code"): n.get("id") for n in ET.fromstring(data).iter() if n.get("data-code")}
    assert objects(restructure(moved).svg) == objects(once)


def test_a_uuid_the_object_already_has_is_kept():
    own = "_550e8400-e29b-41d4-a716-446655440000"
    root = sorted_tree(svg(
        f'<g id="{own}" data-type="SK" data-code="A" data-voltage="380"><path d="M0 0 L9 9" stroke="#f00"/></g>',
        '<g id="B" data-type="SK" data-code="B" data-uuid="11111111-2222-3333-4444-555555555555" '
        'data-voltage="220"><path d="M0 9 L9 0" stroke="#0f0"/></g>'))
    assert equipment(root, "A").get("id") == own
    assert equipment(root, "B").get("id") == "_11111111-2222-3333-4444-555555555555"


def test_the_parts_of_a_line_a_station_large_equipment_and_a_frame():
    source = svg(
        '<g data-name="Leitungen 380"><g data-name="LK1"><g id="L" data-type="SK" data-code="L" data-voltage="380">',
        '<path data-name=".shadow" d="M0 0 L9 0" stroke="#fff" stroke-width="9"/>',
        '<path data-name=".380kV" d="M0 0 L9 0" stroke="#f00"/><text data-name="label" x="1" y="2">L1</text>',
        '<g data-name="mastknoten"><rect x="1" y="1" width="3" height="3"/><text x="2" y="2">17</text></g>',
        '</g></g></g>',
        '<g data-name="Werke_380"><g id="U" data-type="UA" data-code="U">',
        '<g data-name=".substation-small"><rect x="5" y="5" width="8" height="8"/></g>',
        '<line data-name="divider" x1="5" y1="9" x2="13" y2="9" stroke="#000"/>',
        '<g id="S" data-type="SS" data-code="S" data-voltage="380"><line x1="5" y1="7" x2="13" y2="7"/></g>',
        '<g id="T" data-type="TR" data-code="T"><circle cx="9" cy="20" r="3"/><text x="9" y="30">T1</text></g>',
        '</g></g>',
        '<g data-name="Werke frame"><g data-for="U"><rect x="0" y="0" width="20" height="40" fill="none"/>',
        '<text x="1" y="1">Station</text></g></g>')
    result = restructure(source)
    root = ET.fromstring(result.svg)
    network = layer(root, "Netzkarte-Netz1-SVG")
    line = layer(network, "Leitungen 380", "LK1")[0]
    assert [c.get("data-name") for c in line] == [".380kV", "label", "mastknoten"]
    assert line[0].tag == f"{NS}path" and not len(line[0])
    assert [c.get("data-name") for c in layer(line, "mastknoten")] == ["Rectangle", "Text"]
    station = layer(network, "Werke_380")[0]
    assert [c.get("data-name") for c in station] == ["substation-small", "divider", "substation-small"]
    assert station[2].get("id") == "substation-small_2" and station[2][0].get("data-code") == "S"
    large = layer(network, "Grossgeraete")[0]
    assert [c.get("data-name") for c in large] == ["main vectors", "Text"]
    assert large.get("data-parent") == station.get("id")
    frame = layer(network, "Werke frame")[0]
    assert frame.get("data-for") == station.get("id")
    assert [c.get("data-name") for c in frame] == ["box", "text"]
    assert [c.get("data-name") for c in layer(frame, "box")] == ["border"]
    assert b"shadow" not in result.svg
    assert any("Schatten" in note.message for note in result.notes)
    assert check(result.svg) == []


def test_labels_drawn_apart_move_into_the_object_they_name():
    root = sorted_tree(svg(
        '<g id="circuits"><g id="L" data-type="SK" data-code="L" data-voltage="220"><path d="M0 0 L9 0"/></g></g>',
        '<g id="stations"><g id="U" data-type="UA" data-code="U">'
        '<g id="S" data-type="SS" data-code="S" data-voltage="220"><line x1="0" y1="0" x2="9" y2="0"/></g></g></g>',
        '<g id="labels"><text x="1" y="1" data-for="L">Leitung</text><text x="2" y="2" data-for="U">Werk</text>',
        '<text x="3" y="3">Hinweis</text></g>'))
    network = layer(root, "Netzkarte-Netz1-SVG")
    line = layer(network, "Leitungen 220")[0]
    assert [t.text for t in layer(line, "label")] == ["Leitung"]
    frame = layer(network, "Werke frame")[0]
    assert layer(frame, "text")[0].text == "Werk" and frame.get("data-for") == equipment(root, "U").get("id")
    assert [t.text for t in named(network, "loose elements")[-1]] == ["Hinweis"]


@pytest.mark.parametrize("voltage", [380, 220, 110, 52])
def test_voltage_vectors_are_direct_named_shapes_without_an_extra_group(voltage):
    source = svg(f'<g id="L" data-type="SK" data-code="L" data-voltage="{voltage}">'
                 f'<path id="vector-a" data-name=".{voltage}kV" d="M0 0 L9 0" stroke="#D62027" stroke-width="3"/>'
                 '<path id="vector-b" d="M0 1 L9 1" stroke="#008A45" stroke-width="2"/></g>',
                 '<g id="context" data-type="SK" data-code="context" data-voltage="380">'
                 '<path d="M0 2 L9 2"/></g>')
    result = restructure(source)
    root = ET.fromstring(result.svg)
    line = layer(root, "Netzkarte-Netz1-SVG", f"Leitungen {voltage}")[0]
    assert [c.tag for c in line] == [f"{NS}path", f"{NS}path"]
    assert [c.get("data-name") for c in line] == [f".{voltage}kV"] * 2
    assert [c.get("id") for c in line] == ["vector-a", "vector-b"]
    assert painted(source) == painted(result.svg)
    assert check(result.svg) == []
    assert restructure(result.svg).svg == result.svg
    for vector in line:
        vector.attrib.pop("data-part")
    data = ET.tostring(root)
    assert check(data) == []
    assert load_map(data)[1] == load_map(result.svg)[1]


def test_existing_voltage_groups_remain_compatible_and_keep_their_paint():
    source = svg('<g id="L" data-type="SK" data-code="L" data-voltage="380">'
                 '<g data-name="380kV" stroke="#D62027" stroke-width="3">'
                 '<path d="M0 0 L9 0"/><path d="M0 1 L9 1"/></g></g>')
    result = restructure(source)
    assert check(result.svg) == []
    line = equipment(ET.fromstring(result.svg), "L")
    assert line[0].tag == f"{NS}g" and line[0].get("data-part") == "voltage"
    assert painted(source) == painted(result.svg)


def test_110_and_52_kv_are_drawn_only_and_52_kv_lines_lose_label_and_mast():
    result = restructure(svg(
        '<g id="A" data-type="SK" data-code="A" data-voltage="110"><path d="M0 0 L9 0"/>'
        '<text data-name="label" x="1" y="1">110er</text></g>',
        '<g data-name="Leitungen 52"><g data-name="_alt"><path data-name=".52kV" d="M0 5 L9 5"/>'
        '<text data-name="label" x="1" y="1">weg</text><g data-name="mastknoten"><rect width="2" height="2"/></g></g></g>',
        '<g data-name="Werke_52"><rect x="1" y="1" width="4" height="4"/></g>',
        '<g id="K" data-type="SK" data-code="K" data-voltage="380"><path d="M0 7 L9 7"/></g>'))
    root = ET.fromstring(result.svg)
    network = layer(root, "Netzkarte-Netz1-SVG")
    drawn = layer(network, "Leitungen 110")[0]
    assert UUID.fullmatch(drawn.get("id")) and drawn.get("data-type") is None
    assert [c.get("data-name") for c in drawn] == [".110kV", "label"]
    low = layer(network, "Leitungen 52")[0]
    assert [c.get("data-name") for c in low] == [".52kV"]
    assert UUID.fullmatch(layer(network, "Werke_52")[0].get("id"))
    assert list(load_map(result.svg)[1].elements) == [equipment(root, "K").get("id")]
    assert b"weg" not in result.svg
    assert any("52" in note.message for note in result.notes)
    assert check(result.svg) == []


def test_any_number_of_networks_and_containers_nested_to_any_depth():
    def network(number):
        inner = (f'<g id="L{number}" data-type="SK" data-code="L{number}" data-voltage="380">'
                 f'<path d="M0 {number} L9 {number}"/></g>')
        for depth in range(250, 0, -1):
            inner = f'<g data-name="Zone {depth % 3}">{inner}</g>'
        return f'<g id="Netzkarte-Netz{number}-SVG"><g data-name="Leitungen 380">{inner}</g></g>'

    result = restructure(svg(*(network(n) for n in (1, 2, 7))))
    root = ET.fromstring(result.svg)
    assert [n.get("id") for n in root] == ["Netzkarte-Netz1-SVG", "Netzkarte-Netz2-SVG", "Netzkarte-Netz7-SVG"]
    assert [n.get("id") for n in named(root[1], "Leitungen 380")] == ["Leitungen_380_2"]
    assert not [i for i, n in Counter(ids(root)).items() if n > 1]
    node, depth = named(root[2], "Leitungen 380")[0], 0
    while not node[0].get("data-type"):
        node, depth = node[0], depth + 1
    assert depth == 250 and node[0].get("data-code") == "L7"
    assert sorted(e.code for e in load_map(result.svg)[1].elements.values()) == ["L1", "L2", "L7"]
    assert check(result.svg) == []


def test_what_the_dissolved_layers_passed_down_stays_on_the_objects():
    result = restructure(svg(
        '<g id="circuits" fill="none" stroke="#123456"><g transform="translate(10 20)">',
        '<g id="L" data-type="SK" data-code="L" data-voltage="380"><path d="M0 0 L9 0 C1 1 2 2 3 3 Z"/>'
        '<circle cx="1" cy="1" r="2"/></g></g></g>'))
    root = ET.fromstring(result.svg)
    line = equipment(root, "L")
    assert line.get("fill") == "none" and line.get("stroke") == "#123456"
    assert line.find(f".//{NS}path").get("d") == "M10 20 L19 20 C11 21 12 22 13 23 Z"
    circle = line.find(f".//{NS}circle")
    assert (circle.get("cx"), circle.get("cy")) == ("11", "21")
    assert not [n for n in root.iter() if n.get("transform")]


def test_references_follow_the_new_ids_and_plans_with_the_old_ones_still_work():
    result = restructure(svg(
        '<g id="SK_1" data-type="SK" data-code="SK/1" data-voltage="380">'
        '<g id="SKZ_a" data-type="SKZ" data-code="SKZ/a" data-circuit="SK_1"><path d="M0 0 L9 0"/></g></g>',
        '<g id="other" data-type="SK" data-code="other" data-voltage="220"><path d="M5 -5 L5 5"/></g>'))
    root = ET.fromstring(result.svg)
    section = equipment(root, "SKZ/a")
    assert section.get("data-circuit") == equipment(root, "SK/1").get("id")
    _, index = load_map(result.svg)
    plan = read_plan(workbook([fs("M1", equipment="SKZ_a", start=datetime(2027, 1, 1), end=datetime(2027, 1, 2))]),
                     "p.xlsx", index)
    assert [t.element_id for m in plan.measures for t in m.targets] == [section.get("id")]


def test_there_are_no_crossing_symbols_and_lines_simply_cross():
    result = restructure(svg(
        '<g id="H" data-type="SK" data-code="H" data-voltage="380"><path d="M0 0 L9 0" stroke="#D62027"/></g>',
        '<g id="L" data-type="SK" data-code="L" data-voltage="220"><path d="M5 -5 L5 5" stroke="#008A45"/></g>',
        '<g id="crossings"><g class="crossing" data-over="H" data-under="L"><path d="M4 0 C4 -2 6 -2 6 0"/></g></g>',
        '<g class="crossing" transform="translate(5 0)"><rect width="2" height="2" fill="#FFFFFF"/></g>'))
    assert b"crossing" not in result.svg and b"data-over" not in result.svg
    assert [i.message for i in result.notes] == [
        "Kreuzungsbögen entfernt: 2. Leitungen kreuzen sich ohne Bogen, 380 kV liegt oben."]
    root = ET.fromstring(result.svg)
    names = [n.get("data-name") for n in layer(root, "Netzkarte-Netz1-SVG")]
    assert names.index("Leitungen 380") > names.index("Leitungen 220") > names.index("Leitungen 110")
    assert check(result.svg) == []


GOOD = restructure(drawing()).svg


def broken(change):
    ET.register_namespace("", NS[1:-1])
    root = ET.fromstring(GOOD)
    change(root, layer(root, "Netzkarte-Netz1-SVG"))
    return ET.tostring(root)


def first_line(network):
    return layer(network, "Leitungen 380")[0]


@pytest.mark.parametrize("change, words", [
    (lambda root, net: first_line(net).set("id", layer(net, "Werke_380")[0].get("id")), "mehrfach"),
    (lambda root, net: ET.SubElement(layer(net, "Leitungen 380"), f"{NS}path", d="M0 0"), "außerhalb"),
    (lambda root, net: ET.SubElement(first_line(net), f"{NS}path", d="M0 0"), "Unterebene"),
    (lambda root, net: first_line(net).set("id", "ohne-uuid"), "_UUID"),
    (lambda root, net: (layer(net, "Leitungen 220").append(first_line(net)),
                        layer(net, "Leitungen 380").remove(first_line(net))), "gehört"),
    (lambda root, net: ET.SubElement(first_line(net), f"{NS}g", {"id": "s", "data-name": ".shadow"}), "Schatten"),
    (lambda root, net: net.remove(layer(net, "Werke_52")), "fehlt"),
    (lambda root, net: ET.SubElement(root, f"{NS}rect", width="1", height="1"), "Netzkarte"),
    (lambda root, net: ET.SubElement(layer(net, "Leitungen 52"), f"{NS}g",
                                     {"id": "_550e8400-e29b-41d4-a716-446655440999", "data-type": "SK",
                                      "data-code": "x"}), "52"),
    (lambda root, net: ET.SubElement(layer(net, "loose elements"), f"{NS}g", {"class": "crossing"}),
     "Kreuzungsbogen"),
    (lambda root, net: (lambda top: (net.remove(top), net.insert(0, top)))(layer(net, "Leitungen 380")), "oben"),
])
def test_the_check_names_what_does_not_fit_the_tree(change, words):
    found = check(broken(change))
    assert any(words in issue.message for issue in found), [i.message for i in found]


def test_the_check_says_why_a_file_is_no_xml():
    found = check(b"<svg><g></svg>")
    assert found and "lesbar" in found[0].message and found[0].line == 1


def test_a_map_in_the_tree_that_breaks_its_rules_still_loads_but_says_so():
    from outage_visualisation import svg_structure

    damaged = broken(lambda root, net: ET.SubElement(first_line(net), f"{NS}path", d="M0 0"))
    load_map(damaged)
    assert any("Unterebene" in i.message for i in svg_structure.warnings(damaged))


def test_maps_without_crossings_need_no_crossing_layer_or_message(tmp_path, capsys):
    from outage_visualisation.svg_structure import warnings

    assert check(GOOD) == []
    assert not any("Kreuzungs" in i.message for i in warnings(GOOD))
    source = tmp_path / "without-crossings.svg"
    source.write_bytes(GOOD)
    main(["--figma-check", str(source)])
    output = capsys.readouterr().out
    assert "in Ordnung" in output and "Kreuzungs" not in output


@pytest.mark.parametrize("position", ["root", "free", "object", "voltage"])
def test_legacy_crossings_are_nonblocking_advice(tmp_path, capsys, position):
    root = ET.fromstring(GOOD)
    net = layer(root, "Netzkarte-Netz1-SVG")
    line = first_line(net)
    parent = {"root": root, "free": layer(net, "loose elements"), "object": line,
              "voltage": next(c for c in line.iter() if c.get("data-part") == "voltage")}[position]
    hop = ET.SubElement(parent, f"{NS}g", {"id": line.get("id"), "class": "crossing"})
    ET.SubElement(hop, f"{NS}path", {"id": line.get("id"), "d": "M0 0 L9 0"})
    data = ET.tostring(root)
    found = check(data)
    assert len(found) == 1 and found[0].severity == "warning"
    assert "Kreuzungsbogen" in found[0].message
    drawn, index = load_map(data)
    assert index == load_map(GOOD)[1]
    assert 'class="crossing"' not in drawn
    source = tmp_path / "legacy-crossing.svg"
    source.write_bytes(data)
    main(["--figma-check", str(source)])
    assert "in Ordnung" in capsys.readouterr().out


def test_decorative_shadows_are_only_advice_even_with_duplicate_equipment_ids(tmp_path, capsys):
    root = ET.fromstring(GOOD)
    net = layer(root, "Netzkarte-Netz1-SVG")
    line = first_line(net)
    shadow = ET.SubElement(line, f"{NS}g", {"id": "shadow"})
    ET.SubElement(shadow, f"{NS}path", {"id": line.get("id"), "d": "M0 0 L9 0"})
    ET.SubElement(layer(net, "Leitungen 380"), f"{NS}path",
                  {"id": "shadow_2", "d": "M0 0 L9 0"})
    highlights = ET.Element(f"{NS}g", {"id": "highlights"})
    ET.SubElement(highlights, f"{NS}path", {"id": line.get("id"), "d": "M0 0 L9 0"})
    root.insert(0, highlights)
    definitions = ET.SubElement(root, f"{NS}defs")
    blur = ET.SubElement(definitions, f"{NS}filter", {"id": line.get("id")})
    ET.SubElement(blur, f"{NS}feGaussianBlur", {"stdDeviation": "3"})
    data = ET.tostring(root)
    found = check(data)
    assert found and all(i.severity == "warning" for i in found)
    assert any("Schatten" in i.message for i in found)
    drawn, index = load_map(data)
    assert index == load_map(GOOD)[1]
    loaded = ET.fromstring(drawn)
    assert loaded.find(f"{NS}g[@id='highlights']") is not None
    assert not len(loaded.find(f"{NS}g[@id='highlights']"))
    assert not any(e.get("id", "").startswith("shadow") for e in loaded.iter())
    source = tmp_path / "shadow.svg"
    source.write_bytes(data)
    main(["--figma-check", str(source)])
    assert "in Ordnung" in capsys.readouterr().out


def test_shadow_advice_does_not_hide_invalid_equipment(tmp_path, capsys):
    root = ET.fromstring(GOOD)
    line = first_line(layer(root, "Netzkarte-Netz1-SVG"))
    ET.SubElement(line, f"{NS}g", {"id": "shadow"})
    other = next(e for e in root.iter() if e.get("data-code") and e is not line)
    line.set("data-code", other.get("data-code"))
    source = tmp_path / "invalid.svg"
    source.write_bytes(ET.tostring(root))
    with pytest.raises(SystemExit) as stopped:
        main(["--figma-check", str(source)])
    assert stopped.value.code == 1
    assert "mehrfach" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["shadow", "Schatten", "Shadow_station"])
def test_shadow_names_do_not_discard_real_equipment_or_its_container(name):
    data = svg(f'<g id="{name}" data-name="{name}">'
               '<g id="real" data-type="SK" data-code="real" data-voltage="380">'
               '<path d="M0 0 L9 0" stroke="#D62027" stroke-width="3"/></g></g>')
    drawn, index = load_map(data)
    assert index.elements['real'].drawn
    assert ET.fromstring(drawn).find(f"{NS}g[@id='{name}']") is not None
    equipment_data = svg(f'<g id="{name}" data-type="SK" data-code="{name}" data-voltage="380">'
                         '<path d="M0 0 L9 0" stroke="#D62027" stroke-width="3"/></g>')
    assert load_map(equipment_data)[1].elements[name].drawn


def test_shadow_filters_are_removed_without_losing_equipment():
    data = svg('<defs><filter id="blur"><feGaussianBlur stdDeviation="3"/></filter>'
               '<filter id="drop"><feDropShadow dx="2" dy="2"/></filter></defs>'
               '<g id="real" data-type="SK" data-code="real" filter="url(#blur)">'
               '<path d="M0 0 L9 0" stroke="#D62027" stroke-width="3" filter="url(#drop)"/></g>')
    drawn, index = load_map(data)
    assert index.elements['real'].drawn
    assert 'filter' not in drawn and 'feGaussianBlur' not in drawn
    assert 'stroke="#D62027"' in drawn and 'd="M0 0 L9 0"' in drawn


def test_the_command_line_sorts_a_file_and_checks_it(tmp_path, capsys):
    source, target = tmp_path / "karte.svg", tmp_path / "figma.svg"
    source.write_bytes(drawing())
    main(["--figma", str(source), str(target)])
    assert target.read_bytes() == GOOD and source.read_bytes() == drawing()
    main(["--figma-check", str(target)])
    assert "in Ordnung" in capsys.readouterr().out
    with pytest.raises(SystemExit) as stopped:
        main(["--figma-check", str(source)])
    assert stopped.value.code == 1
    with pytest.raises(SystemExit, match="überschreiben"):
        main(["--figma", str(source), str(source)])
    assert source.read_bytes() == drawing()


def test_a_container_of_frames_stays_a_container():
    root = sorted_tree(svg(
        '<g id="stations"><g id="U" data-type="UA" data-code="U">'
        '<g id="S" data-type="SS" data-code="S" data-voltage="380"><line x1="0" y1="0" x2="9" y2="0"/></g></g>'
        '<g id="V" data-type="UA" data-code="V">'
        '<g id="R" data-type="SS" data-code="R" data-voltage="380"><line x1="0" y1="9" x2="9" y2="9"/></g></g></g>',
        '<g data-name="Werke frame"><g data-name="LK1">'
        '<g id="Rahmen" data-for="U"><rect width="9" height="9"/><text x="1" y="1">U</text></g>'
        '<text x="2" y="2" data-for="V">V</text></g></g>'))
    zone = layer(root, "Netzkarte-Netz1-SVG", "Werke frame", "LK1")
    assert [UUID.fullmatch(c.get("id")) is not None for c in zone] == [True, True]
    assert [c.get("data-for") for c in zone] == [equipment(root, code).get("id") for code in ("U", "V")]
    assert [c.get("data-name") for c in zone[0]] == ["box", "text"]
    assert [c.get("data-name") for c in zone[1]] == ["text"]


def test_containers_beside_each_other_stay_apart():
    """LK1 … LK7 side by side: each keeps its name, its place and exactly its own objects."""
    zones = [f'<g data-name="LK{n}" transform="translate(0 {n * 10})">'
             f'<g id="L{n}" data-type="SK" data-code="L{n}" data-voltage="380"><path d="M0 0 L9 0"/></g></g>'
             for n in range(1, 41)]
    for source in (svg('<g data-name="Leitungen 380">', *zones, "</g>"), svg(*zones)):
        result = restructure(source)
        lines = layer(ET.fromstring(result.svg), "Netzkarte-Netz1-SVG", "Leitungen 380")
        assert [z.get("data-name") for z in lines] == [f"LK{n}" for n in range(1, 41)]
        assert [[line.get("data-code") for line in zone] for zone in lines] == [[f"L{n}"] for n in range(1, 41)]
        assert [zone.find(f".//{NS}path").get("d") for zone in lines] == [f"M0 {n * 10} L9 {n * 10}" for n in range(1, 41)]


ROOT = Path(__file__).resolve().parents[2]
def test_demo_legs_are_three_independent_equipment_groups_in_one_lk():
    from outage_visualisation.demo import demo_map
    from outage_visualisation.svg_structure import graph, warnings

    data = demo_map()
    root = ET.fromstring(data)
    lk = layer(root, "Netzkarte-Netz1-SVG", "Leitungen 380", "LK1")
    assert len(lk) == 3
    legacy = ET.fromstring(GOOD)
    for number, leg in enumerate(lk, 1):
        code = f"SK-380-DEMO0003_B{number}"
        assert leg.get("data-code") == code and leg.get("data-type") == "SK"
        assert leg.get("id") == equipment(legacy, code).get("id")
        assert not any(e.get("data-type") or UUID.fullmatch(e.get("id", "")) for e in leg.iter() if e is not leg)
        assert not any(e.get("id") for e in leg if e.tag in (f"{NS}path", f"{NS}circle"))
        assert leg.find(f"{NS}circle") is not None and leg.find(f"{NS}path") is not None
    assert check(data) == [] and warnings(data) == []
    assert restructure(data).svg == data
    _, index = load_map(data)
    assert all(index.elements[e.get("id")].parent is None for e in lk)
    assert not any(e.code == "SK-380-DEMO0003" for e in index.elements.values())
    network = graph(data)
    junctions = [n for n in network["nodes"] if n["attributes"].get("data-junction") and n["id"] is None]
    assert len(junctions) == 1 and not junctions[0]["problems"]
    assert len([e for e in network["edges"] if e["target"] == junctions[0]["key"]]) == 3


HANDED_OUT = ["beispiele/beispielnetz.svg", "docs/figma-netzkarte.svg", "docs/karten-vorlage.svg",
              "betriebsmittel-bibliothek.svg"]


@pytest.mark.parametrize("path", HANDED_OUT)
@pytest.mark.parametrize("newline", [b"\n", b"\r\n"], ids=["LF", "CRLF"])
def test_every_map_that_comes_with_the_program_follows_the_tree(path, newline):
    data = (ROOT / path).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", newline)
    assert check(data) == []
    _, index = load_map(data)
    assert index.elements and all(UUID.fullmatch(i) and e.drawn for i, e in index.elements.items())
    # XML serialization normalizes line endings, including those from a Windows checkout.
    actual = restructure(data).svg.replace(b"\r\n", b"\n")
    expected = data.replace(b"\r\n", b"\n")
    assert actual.split(b">", 1)[1] == expected.split(b">", 1)[1] or path.startswith("docs/figma")


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"], ids=["LF", "CRLF"])
def test_the_example_network_is_the_one_the_program_makes(newline):
    data = (ROOT / "beispiele/beispielnetz.svg").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", newline)
    from outage_visualisation.demo import demo_map

    assert data.replace(b"\r\n", b"\n") == demo_map()


def test_the_template_of_a_sorted_map_holds_readable_codes_not_uuids():
    _, index = load_map(GOOD)
    flat = load_map(drawing())[1]
    ids = {e.code: e.id for e in index.elements.values()}
    measures, projects = demo_plan_items()
    for item in measures:
        for target in item.targets:
            target.element_id = ids[flat.elements[target.element_id].code]
    for project in projects:
        project.element_ids = [ids[flat.elements[i].code] for i in project.element_ids]
    data = write_workbook(index, measures, projects)
    book = load_workbook(io.BytesIO(data))
    cells = [str(c) for name in ("Massnahmen", "Projekt_Equipment", "Betriebsmittel")
             for row in book[name].iter_rows(min_row=2, values_only=True) for c in row[:5]]
    assert "SK-380-DEMO0001" in cells and not [c for c in cells if UUID.fullmatch(c)]
    read = read_plan(data, "p.xlsx", index)
    assert read.issues == [] and [m.targets[0].element_id for m in read.measures] == [m.targets[0].element_id for m in measures]
    wrong = read_plan(workbook([fs("X", circuit="SK-380-DEMO0001", equipment="SK-380-DEMO0003_B1")]), "p.xlsx", index)
    assert "'SK-380-DEMO0003'" in wrong.issues[0].fix


def nested(depth):
    return svg('<g data-name="z">' * depth
               + '<g id="L" data-type="SK" data-code="L" data-voltage="380"><path d="M0 0 L9 0"/></g>' + "</g>" * depth)


def test_very_deep_containers_work_through_upload_check_and_graph(tmp_path):
    result = restructure(nested(990))
    assert check(result.svg) == []
    client = local(tmp_path)
    assert upload(client, "/api/map", "tief.svg", result.svg).status_code == 200
    assert client.get("/api/map/graph").json()["nodes"]


def test_nesting_beyond_what_a_browser_draws_is_refused_with_the_reason():
    for read in (restructure, load_map):
        with pytest.raises(MapError, match="Ebenen verschachtelt"):
            read(nested(20_000))
