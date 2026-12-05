from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
from outage_visualisation import svg_structure
from outage_visualisation.svg_map import load_map, MapError

EXAMPLE = Path(__file__).resolve().parents[2] / 'docs' / 'figma-netzkarte.svg'
NS = '{http://www.w3.org/2000/svg}'


def by(root, code):
    return root.find(f".//{NS}g[@data-code='{code}']")


def ids():
    """The ids of the example by their codes."""
    return {n.get('data-code'): n.get('id') for n in ET.fromstring(EXAMPLE.read_bytes()).iter() if n.get('data-code')}


def test_figma_layers_are_sorted_back_to_front_without_reparenting_equipment():
    root = ET.fromstring(EXAMPLE.read_bytes())
    network = root.find(f"{NS}g[@id='Netzkarte-Netz1-SVG']")
    layers = [node for node in network if node.get('data-layer')]
    for node in layers:
        network.remove(node)
    network.extend(reversed(layers))
    text, index = load_map(ET.tostring(root))
    rendered = ET.fromstring(text).find(f"{NS}g[@id='Netzkarte-Netz1-SVG']")
    assert [n.get('data-layer') for n in rendered if n.get('data-layer')] == [
        'lines-52', 'lines-110', 'lines-220', 'lines-380', 'stations-52', 'stations-110',
        'stations-220', 'stations-380', 'station-frames', 'large-equipment']
    code = ids()
    transformer, station = index.elements[code['TR-A']], code['UA-A']
    assert transformer.parent == station and transformer.stations == [station]
    assert index.elements[code['SS-A-220']].parent == station
    assert index.elements[station].voltage == 380
    assert index.elements['_550e8400-e29b-41d4-a716-446655440220'].stations == sorted([station, code['UA-C']])
    assert by(rendered.find(f"{NS}g[@id='Grossgeraete']"), 'TR-A') is not None
    assert not [e for e in index.elements.values() if e.voltage == 110]


def test_hops_of_older_maps_are_not_drawn_and_the_map_says_so():
    source = b'''<svg xmlns="http://www.w3.org/2000/svg" data-schema="gridplanner-svg/1" viewBox="0 0 100 100">
    <g id="circuits"><g id="high" data-type="SK" data-code="high" data-voltage="380"><path d="M0 50 L100 50" stroke="#D62027"/></g>
    <g id="low" data-type="SK" data-code="low" data-voltage="220"><path d="M50 0 L50 100" stroke="#008A45"/></g></g>
    <g id="crossings"><g class="crossing" data-over="low" data-under="gone"><rect width="9" height="9" fill="#FFFFFF"/></g></g></svg>'''
    text, _ = load_map(source)
    assert 'crossing"' not in text and 'data-over' not in text and '<ns0:rect' not in text and '<rect' not in text
    assert [n.get('id') for n in ET.fromstring(text).find(f"{NS}g[@id='circuits']")] == ['low', 'high']
    assert load_map(text.encode())[0] == text
    said = [i for i in svg_structure.warnings(source) if 'Kreuzungsbögen' in i.message]
    assert len(said) == 1 and said[0].line == 4


def test_legacy_circuit_groups_put_380_above_220():
    source = b'''<svg xmlns="http://www.w3.org/2000/svg" data-schema="gridplanner-svg/1" viewBox="0 0 100 100">
    <g id="circuits"><g id="high" data-type="SK" data-code="high" data-voltage="380"><path d="M0 50 L100 50" stroke="#D62027"/></g>
    <g id="low" data-type="SK" data-code="low" data-voltage="220"><path d="M50 0 L50 100" stroke="#008A45"/></g></g></svg>'''
    text, _ = load_map(source)
    assert [n.get('id') for n in ET.fromstring(text).find(f"{NS}g[@id='circuits']")] == ['low', 'high']


@pytest.mark.parametrize('change, message', [
    (lambda root: by(root, 'TR-A').set('data-parent', 'fehlt'), 'unbekannte ID'),
    (lambda root: by(root, 'UA-A').set('data-parent', ids()['TR-A']), 'Kreis'),
    (lambda root: by(root, 'TR-A').set('data-code', 'UA-A'), 'data-code'),
    (lambda root: by(root, 'SS-A-380').set('data-parent', ids()['UA-B']), 'widerspricht'),
])
def test_ambiguous_or_broken_references_are_rejected(change, message):
    root = ET.fromstring(EXAMPLE.read_bytes())
    change(root)
    with pytest.raises(MapError, match=message):
        load_map(ET.tostring(root))
