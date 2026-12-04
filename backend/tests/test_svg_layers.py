from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
from outage_visualisation.svg_map import load_map, MapError

EXAMPLE = Path(__file__).resolve().parents[2] / 'docs' / 'figma-netzkarte.svg'
NS = '{http://www.w3.org/2000/svg}'


def test_figma_layers_are_sorted_back_to_front_without_reparenting_equipment():
    root = ET.fromstring(EXAMPLE.read_bytes())
    layers = [node for node in root if node.get('data-layer')]
    for node in layers:
        root.remove(node)
    root.extend(reversed(layers))
    text, index = load_map(ET.tostring(root))
    rendered = ET.fromstring(text)
    assert [n.get('data-layer') for n in rendered if n.get('data-layer')] == [
        'lines-220', 'lines-380', 'crossings', 'stations-110', 'stations-220', 'stations-380',
        'station-frames', 'large-equipment']
    assert index.elements['TR-A'].parent == 'UA-A'
    assert index.elements['SS-A-220'].parent == 'UA-A'
    assert index.elements['TR-A'].stations == ['UA-A']
    assert index.elements['UA-A'].voltage == 380
    assert index.elements['_550e8400-e29b-41d4-a716-446655440220'].stations == ['UA-A', 'UA-C']
    assert rendered.find(f"{NS}g[@id='Grossgeraete']/{NS}g/{NS}g[@id='TR-A']") is not None
    assert 'Kontextwerk_110' not in index.elements


def test_380_always_crosses_over_220_and_normalization_is_idempotent():
    root = ET.fromstring(EXAMPLE.read_bytes())
    crossing = root.find(f".//{NS}g[@class='crossing']")
    crossing.set('data-over', 'SK-220-AC_1')
    crossing.set('data-under', 'SK-380-AB_1')
    crossing.set('transform', 'translate(260 70) rotate(90)')
    crossing.find(f'{NS}path').set('stroke', '#008A45')
    upper = root.find(f".//{NS}g[@id='SK-380-AB_1']")
    shadow = ET.Element(f'{NS}g', {'id': 'shadow'})
    ET.SubElement(shadow, f'{NS}path', {'d': 'M90 90 L110 70 L410 70 L430 90', 'stroke': '#49443C', 'stroke-width': '8'})
    upper.insert(0, shadow)
    text, _ = load_map(ET.tostring(root))
    result = ET.fromstring(text).find(f".//{NS}g[@class='crossing']")
    assert result.get('data-over') == 'SK-380-AB_1'
    assert result.get('data-under') == 'SK-220-AC_1'
    assert result.get('transform') == 'translate(260 70) rotate(90) rotate(90)'
    assert result.find(f'{NS}path').get('stroke') == '#D62027'
    assert load_map(text.encode())[0] == text


def test_legacy_circuit_groups_put_380_above_220():
    source = b'''<svg xmlns="http://www.w3.org/2000/svg" data-schema="gridplanner-svg/1" viewBox="0 0 100 100">
    <g id="circuits"><g id="high" data-type="SK" data-code="high" data-voltage="380"><path d="M0 50 L100 50" stroke="#D62027"/></g>
    <g id="low" data-type="SK" data-code="low" data-voltage="220"><path d="M50 0 L50 100" stroke="#008A45"/></g></g></svg>'''
    text, _ = load_map(source)
    assert [n.get('id') for n in ET.fromstring(text).find(f"{NS}g[@id='circuits']")] == ['low', 'high']


@pytest.mark.parametrize('change, message', [
    (lambda root: root.find(f".//{NS}g[@id='TR-A']").set('data-parent', 'fehlt'), 'unbekannte ID'),
    (lambda root: root.find(f".//{NS}g[@id='UA-A']").set('data-parent', 'TR-A'), 'Kreis'),
    (lambda root: root.find(f".//{NS}g[@id='TR-A']").set('data-code', 'UA-A'), 'data-code'),
    (lambda root: root.find(f".//{NS}g[@id='SS-A-380']").set('data-parent', 'UA-B'), 'widerspricht'),
    (lambda root: root.find(f".//{NS}g[@class='crossing']").set('data-under', 'fehlt'), 'Kreuzung'),
])
def test_ambiguous_or_broken_references_are_rejected(change, message):
    root = ET.fromstring(EXAMPLE.read_bytes())
    change(root)
    with pytest.raises(MapError, match=message):
        load_map(ET.tostring(root))
