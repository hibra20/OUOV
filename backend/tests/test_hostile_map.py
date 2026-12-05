"""What a map file may not bring into the program (security audit 2026-12-04, points 14
and 15 and the notes on the sanitiser). No limits on size: these are about content and
about work that must not grow out of proportion."""

from time import perf_counter

import pytest

from outage_visualisation.svg_map import MapError, load_map

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" data-schema="gridplanner-svg/1" %s>'


def drawing(inner: str = "", root: str = "") -> bytes:
    return (HEAD % root + '<g id="A" data-type="UA" data-code="A"><circle cx="1" cy="1" r="1" fill="#000"/></g>'
            + inner + "</svg>").encode()


def test_the_root_brings_no_class_of_its_own():
    svg, _ = load_map(drawing(root='class="tour dim"'))
    assert "tour dim" not in svg


@pytest.mark.parametrize("value", [
    "url (http://example.org/a)", "URL\t(http://example.org/a)", "rgb/**/(http://example.org/a)",
    "image/**/('http://example.org/a')",
])
def test_no_disguised_reference_survives(value):
    svg, _ = load_map(drawing(f'<rect width="1" height="1" fill="{value}"/>'))
    assert "example.org" not in svg


def test_a_very_long_attribute_is_checked_quickly():
    started = perf_counter()
    load_map(drawing(f'<rect width="1" height="1" font-family="{"a" * 200_000}"/>'))
    assert perf_counter() - started < 2


@pytest.mark.parametrize("voltage", ["²", "9" * 5000, "3x"])
def test_a_voltage_that_is_no_number_is_just_missing(voltage):
    _, index = load_map(drawing(f'<g id="B" data-type="UA" data-code="B" data-voltage="{voltage}"><circle r="1"/></g>'))
    assert index.elements["B"].voltage is None


@pytest.mark.parametrize("attribute", ["id", "data-for", "data-over", "data-code", "data-parent"])
def test_identifiers_with_control_characters_are_refused(attribute):
    other = "" if attribute == "id" else 'id="t" '
    with pytest.raises(MapError, match="Steuerzeichen"):
        load_map(drawing(f'<text {other}{attribute}="a&#10;b">x</text>'))


def test_what_the_program_draws_itself_is_not_taken_over():
    """An exported view may be loaded again; a map must not pose as the program either."""
    exported = drawing(
        '<defs id="outage-visualisation-defs"><filter id="outage-visualisation-soft"/></defs>'
        '<g id="highlights" filter="url(#outage-visualisation-soft)"><path d="M0 0" data-kind="FS"/></g>'
        '<g id="outage-visualisation-selection"><path d="M1 1"/></g>'
        '<g id="B" data-type="UA" data-code="B" data-tour="help" display="none" data-outage-visualisation-hidden="">'
        '<circle r="1" stroke="#9AA0A8" data-outage-visualisation-grey-stroke="#D62027" fill="#9AA0A8" '
        'data-outage-visualisation-grey-fill=""/></g>'
        '<g id="C" data-type="UA" data-code="C" opacity="0.15" data-outage-visualisation-hidden="" '
        'data-outage-visualisation-opacity="0.8"><circle r="1" stroke="#9AA0A8" '
        'data-outage-visualisation-grey-stroke="url(http://example.org/x)"/></g>')
    svg, index = load_map(exported)
    assert {"A", "B", "C"} <= set(index.elements)
    for word in ("outage-visualisation", "data-tour", "display", "M0 0", "M1 1", "#9AA0A8", "example.org", "0.15"):
        assert word not in svg, word
    assert 'stroke="#D62027"' in svg and 'opacity="0.8"' in svg and 'id="highlights"' in svg


def test_equipment_cannot_be_the_highlight_layer():
    with pytest.raises(MapError, match="highlights"):
        load_map(drawing('<g id="highlights" data-type="UA" data-code="H"><circle r="1"/></g>'))


def test_many_crossings_of_one_large_line_are_painted_quickly():
    parts = "".join(f'<path d="M{n} 0 L{n} 1"/>' for n in range(3000))
    lines = (f'<g id="U" data-type="SK" data-code="U" data-voltage="380"><g>{parts}<path d="M0 0" stroke="#D62027"/></g></g>'
             '<g id="L" data-type="SK" data-code="L" data-voltage="220"><path d="M0 1" stroke="#008A45"/></g>')
    crossing = '<g class="crossing" data-over="L" data-under="U"><path d="M0 0" stroke="#008A45"/></g>'
    started = perf_counter()
    svg, _ = load_map(drawing(lines + crossing * 3000))
    assert perf_counter() - started < 3
    assert svg.count('data-over="U"') == 3000


def test_a_long_chain_of_logical_parents_is_connected_quickly():
    chain = "".join(f'<g id="p{n}" data-type="BEIN" data-code="p{n}" data-parent="p{n - 1}"><circle r="1"/></g>'
                    for n in range(1, 9000))
    bus = '<g id="S" data-type="SS" data-code="S" data-parent="A"><circle r="1"/></g>'
    ends = "".join(f'<g id="z{n}" data-type="SKZ" data-code="z{n}" data-parent="p8999" data-from="S"><circle r="1"/></g>'
                   for n in range(9000))
    started = perf_counter()
    _, index = load_map(drawing('<g id="p0" data-type="SK" data-code="p0"><circle r="1"/></g>' + chain + bus + ends))
    assert perf_counter() - started < 3
    assert index.elements["p0"].stations == ["A"]
