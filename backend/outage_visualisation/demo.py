"""A small fictional network and a plan for it, to try the tool without real data.

Stations, circuits and measures are invented. The map follows the same group schema as
real maps: busbars horizontal, ports at 45 degrees, a forked circuit with one group per leg.
"""

from __future__ import annotations

import io
from datetime import datetime
from xml.sax.saxutils import escape, quoteattr

from openpyxl import load_workbook
from .excel import write_workbook
from .figma_tree import restructure
from .model import TIMEZONE, Measure, Project, Target
from .svg_map import SVG_NS, load_map

_PAINT = {380: "#D62027", 220: "#008A45"}
_LEAD, _CHAMFER, _LINE, _BUS = 24, 12, 3, 12

# code -> (name, busbar left end, busbar width, {voltage: y}, transformer x positions, name position)
STATIONS = {
    "UA-DEMO0001": ("Nordhafen", 150, 240, {380: 200, 220: 300}, (350,), (20, 244)),
    "UA-DEMO0002": ("Weidenfeld", 690, 240, {380: 200}, (), (948, 190)),
    "UA-DEMO0003": ("Steinbrück", 1140, 250, {380: 620, 220: 720}, (1292, 1346), (1404, 660)),
    "UA-DEMO0004": ("Hochmoor", 150, 240, {380: 620}, (), (150, 636)),
    "UA-DEMO0005": ("Erlenbach", 500, 260, {220: 860}, (), (500, 878)),
    "UA-DEMO0006": ("Sandberg", 850, 230, {220: 900}, (), (850, 918)),
}


def _bus(station: str, volt: int) -> str:
    return f"SS-{station[3:]}-{volt}"


def port(station: str, volt: int, x: int, side: str, toward: int):
    """Anchor on a busbar and the end of its 45 degree lead; ``toward`` is -1 or 1."""
    y = STATIONS[station][3][volt]
    return (x, y), (x + toward * _LEAD, y + (-_LEAD if side == "top" else _LEAD))


def chamfered(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Cut every right angle into two 45 degree bends."""
    result = [points[0]]
    for before, corner, after in zip(points, points[1:], points[2:]):
        into = (corner[0] - before[0], corner[1] - before[1])
        out = (after[0] - corner[0], after[1] - corner[1])
        if into[0] * out[0] + into[1] * out[1] == 0 and 0 in into and 0 in out:
            for neighbour in (before, after):
                dx, dy = neighbour[0] - corner[0], neighbour[1] - corner[1]
                length = abs(dx) + abs(dy)
                result.append((corner[0] + dx * _CHAMFER // length, corner[1] + dy * _CHAMFER // length))
        else:
            result.append(corner)
    return result + [points[-1]]


def route(a, corners, b) -> list[tuple[int, int]]:
    """Polyline between two ends; an end is a port (anchor, lead end) or a single node."""
    head = list(a) if isinstance(a[0], tuple) else [a]
    tail = list(b)[::-1] if isinstance(b[0], tuple) else [b]
    return chamfered(head + corners + tail)


_VS, _KUE = (620, 420), (450, 444)
NODES = {"VS-DEMO0001": ("VS", 380, _VS), "KUE-DEMO0001": ("KUE", 380, _KUE)}


def _circuits():
    """code -> (name, voltage, [(from, to, conductor, points)], legs as lists of branch numbers)"""
    nh, wf, sb, hm, er, sa = STATIONS

    def line(a_station, b_station, volt, a, corners, b, cable=False):
        return (_bus(a_station, volt), _bus(b_station, volt), "cable" if cable else "overhead", route(a, corners, b))

    return {
        "SK-380-DEMO0001": ("Nordhafen – Weidenfeld 1", 380, [line(
            nh, wf, 380, port(nh, 380, 320, "top", 1), [(344, 136), (716, 136)], port(wf, 380, 740, "top", -1))], []),
        "SK-380-DEMO0002": ("Nordhafen – Weidenfeld 2", 380, [line(
            nh, wf, 380, port(nh, 380, 276, "top", 1), [(300, 116), (760, 116)], port(wf, 380, 784, "top", -1))], []),
        "SK-380-DEMO0003": ("Weidenfeld – Steinbrück – Hochmoor", 380, [
            (_bus(wf, 380), "VS-DEMO0001", "overhead",
             [*port(wf, 380, 780, "bottom", -1), (756, 396), (732, 420), _VS]),
            ("VS-DEMO0001", _bus(sb, 380), "overhead",
             [_VS, (644, 444), (1152, 444), (1176, 468), (1176, 596), (1200, 620)]),
            ("VS-DEMO0001", "KUE-DEMO0001", "overhead", [_VS, (596, 444), _KUE]),
            ("KUE-DEMO0001", _bus(hm, 380), "cable", [_KUE, (306, 444), (294, 456), (294, 596), (270, 620)]),
        ], [[1], [2], [3, 4]]),
        "SK-380-DEMO0004": ("Hochmoor – Steinbrück", 380, [line(
            hm, sb, 380, port(hm, 380, 340, "top", 1), [(364, 540), (1224, 540)], port(sb, 380, 1248, "top", -1))], []),
        "SK-220-DEMO0001": ("Nordhafen – Erlenbach 1", 220, [line(
            nh, er, 220, port(nh, 220, 200, "bottom", -1), [(176, 380), (96, 380), (96, 780), (544, 780)],
            port(er, 220, 568, "top", -1))], []),
        "SK-220-DEMO0002": ("Nordhafen – Erlenbach 2", 220, [line(
            nh, er, 220, port(nh, 220, 236, "bottom", -1), [(212, 364), (80, 364), (80, 796), (528, 796)],
            port(er, 220, 552, "top", -1))], []),
        "SK-220-DEMO0003": ("Erlenbach – Sandberg", 220, [line(
            er, sa, 220, port(er, 220, 700, "top", 1), [(724, 780), (880, 780)], port(sa, 220, 904, "top", -1))], []),
        "SK-220-DEMO0004": ("Sandberg – Steinbrück (Kabel)", 220, [line(
            sa, sb, 220, port(sa, 220, 1030, "top", 1), [(1054, 800), (1200, 800)],
            port(sb, 220, 1176, "bottom", 1), cable=True)], []),
    }


CIRCUITS = _circuits()


def _group(code: str, kind: str, type_: str, **data) -> str:
    extra = "".join(f" data-{k.replace('_', '-')}={quoteattr(str(v))}" for k, v in data.items() if v is not None)
    return f'<g id="{code.replace("/", "_")}" class="{kind}" data-type="{type_}" data-code="{code}"{extra}>'


def _path(points, volt: int, cable: bool) -> str:
    d = "M" + " L".join(f"{x} {y}" for x, y in points)
    dash = ' stroke-dasharray="8 5"' if cable else ""
    return f'<path d="{d}" stroke="{_PAINT[volt]}" stroke-width="{_LINE}"{dash}/>'


def _text(x, y, content: str, size: int, code: str | None = None, colour: str = "#1A1F27", bold=False) -> str:
    weight = ' font-weight="600"' if bold else ""
    target = f' data-for="{code}"' if code else ""
    return f'<text x="{x}" y="{y + 0.8 * size:g}" font-size="{size}" fill="{colour}"{weight}{target}>{escape(content)}</text>'


def _node(code: str, circuit: str, *, drawing_only: bool = False) -> str:
    kind, volt, (x, y) = NODES[code]
    shape = (f'<circle cx="{x}" cy="{y}" r="8" fill="{_PAINT[volt]}"/>' if kind == "VS" else
             f'<path d="M{x} {y - 7} L{x + 7} {y} L{x} {y + 7} L{x - 7} {y} Z" fill="#FFFFFF" stroke="{_PAINT[volt]}" '
             f'stroke-width="{_LINE}"/><line x1="{x}" y1="{y - 5}" x2="{x}" y2="{y + 5}" stroke="{_PAINT[volt]}" stroke-width="2"/>')
    if drawing_only:
        symbol = "junction" if kind == "VS" else "transition"
        return shape.replace("<circle ", f'<circle data-symbol="{symbol}" data-name=".{volt}kV" ').replace(
            "<path ", f'<path data-symbol="{symbol}" data-name=".{volt}kV" ').replace(
            "<line ", f'<line data-symbol="{symbol}" data-name=".{volt}kV" ')
    return _group(code, "node", kind, circuit=circuit, voltage=volt) + shape + "</g>"


def demo_map() -> bytes:
    """The network in the Figma layer tree, as it is handed out."""
    return restructure(drawing(independent_legs=True)).svg


def drawing(*, independent_legs: bool = False) -> bytes:
    """The network as drawn, before it is sorted into the layer tree; ids read as codes."""
    out = [f'<svg xmlns="{SVG_NS}" viewBox="0 0 1560 1090" width="1560" height="1090" '
           'font-family="Inter, Helvetica, Arial, sans-serif" data-schema="gridplanner-svg/1" '
           f'data-revision="demo-1" data-line-width="{_LINE}">',
           "<title>Beispielnetz (frei erfunden)</title>",
           '<rect id="background" x="0" y="0" width="1560" height="1090" fill="#FFFFFF"/>',
           '<g id="highlights"></g>', '<g id="circuits" fill="none">']
    for code, (name, volt, branches, legs) in CIRCUITS.items():
        if independent_legs and legs:
            out.append('<g data-name="LK1">')
            for position, numbers in enumerate(legs, start=1):
                station = next(end for n in numbers for end in branches[n - 1][:2] if end.startswith("SS"))
                out.append(_group(f"{code}_B{position}", "circuit", "SK", name=f"{name} · Bein {position}",
                                  voltage=volt, operator="Beispielnetz AG", junction="VS-DEMO0001",
                                  **{"from": station}))
                out.append(_node("VS-DEMO0001", code, drawing_only=True))
                used = set()
                for n in numbers:
                    start, end, conductor, points = branches[n - 1]
                    out.append(_path(points, volt, conductor == "cable").replace(
                        '<path ', f'<path data-conductor="{conductor}" '))
                    for endpoint in (start, end):
                        if endpoint.startswith("KUE") and endpoint not in used:
                            used.add(endpoint)
                for endpoint in sorted(used):
                    out.append(_node(endpoint, code, drawing_only=True))
                out.append('</g>')
            out.append('</g>')
            continue
        out.append(_group(code, "circuit", "SK", name=name, voltage=volt, operator="Beispielnetz AG",
                          legs=len(legs) or None))

        def branch(number: int) -> str:
            start, end, conductor, points = branches[number - 1]
            return (_group(f"{code}/{number}", "branch", "SKZ", circuit=code, voltage=volt, conductor=conductor,
                           **{"from": start, "to": end})
                    + _path(points, volt, conductor == "cable") + "</g>")

        used: set[str] = set()
        for position, numbers in enumerate(legs, start=1):
            out.append(_group(f"{code}_B{position}", "leg", "BEIN", circuit=code))
            out += [branch(n) for n in numbers]
            for n in numbers:
                for end in branches[n - 1][:2]:
                    if end.startswith("KUE") and end not in used:
                        used.add(end)
                        out.append(_node(end, code))
            out.append("</g>")
        if not legs:
            out += [branch(n) for n in range(1, len(branches) + 1)]
        for start, end, _, _ in branches:
            for node in (start, end):
                if node.startswith("VS") and node not in used:
                    used.add(node)
                    out.append(_node(node, code))
        out.append("</g>")
    out.append('</g><g id="stations">')
    number = 0
    for code, (name, left, width, levels, transformers, _) in STATIONS.items():
        out.append(_group(code, "station", "UA", name=name, operator="Beispielnetz AG"))
        for position, x in enumerate(transformers, start=1):
            number += 1
            top, bottom = levels[380], levels[220]
            middle = (top + bottom) // 2
            out.append(_group(f"TR-DEMO{number:04d}", "transformer", "TR", name=f"T{position}", station=code,
                              hv=_bus(code, 380), lv=_bus(code, 220)))
            for volt, end, sign in ((380, top, -1), (220, bottom, 1)):
                centre = middle + sign * 8
                out.append(f'<line x1="{x}" y1="{end}" x2="{x}" y2="{centre + sign * 11}" stroke="{_PAINT[volt]}" stroke-width="{_LINE}"/>'
                           f'<circle cx="{x}" cy="{centre}" r="11" fill="none" stroke="{_PAINT[volt]}" stroke-width="{_LINE}"/>')
            out.append(_text(x + 16, middle - 8, f"T{position}", 16) + "</g>")
        for volt, y in levels.items():
            out.append(_group(_bus(code, volt), "busbar", "SS", station=code, voltage=volt)
                       + f'<line x1="{left}" y1="{y}" x2="{left + width}" y2="{y}" stroke="{_PAINT[volt]}" stroke-width="{_BUS}"/></g>')
        out.append("</g>")
    out.append('</g>')
    out.append('<g id="labels">')
    for code, (name, *_, (x, y)) in STATIONS.items():
        out.append(_text(x, y, name, 22, code, bold=True))
    out.append(_text(634, 390, "VS-DEMO0001", 13,
                     "SK-380-DEMO0003_B1" if independent_legs else "VS-DEMO0001", "#5B6472"))
    out.append('</g><g id="legend">')
    out.append(_text(40, 1000, "Beispielnetz · frei erfunden, keine realen Anlagen", 18, bold=True))
    out.append(_text(40, 1030, "380 kV rot · 220 kV grün · Kabel gestrichelt · Planungsdarstellung, kein Netzführungsdokument", 14,
                     colour="#5B6472"))
    out.append("</g></svg>")
    return "\n".join(out).encode("utf-8")


def _at(day: str, clock: str = "07:00") -> datetime:
    return datetime.strptime(f"{day} {clock}", "%d.%m.%Y %H:%M").replace(tzinfo=TIMEZONE)


def demo_plan_items() -> tuple[list[Measure], list[Project]]:
    def measure(identifier, kind, status, start, end, elements, **extra) -> Measure:
        return Measure(id=identifier, type=kind, status=status, start=_at(start),
                       end=_at(end, "18:00") if end else None,
                       targets=[Target(element_id=e, row=0) for e in elements], tso="Beispielnetz AG", **extra)

    measures = [
        measure("FS-2027-001", "FS", "Confirmed", "08.03.2027", "19.03.2027", ["SK-380-DEMO0001"],
                reason="Seiltausch"),
        measure("FS-2027-002", "FS", "Requested", "15.03.2027", "26.03.2027", ["SK-380-DEMO0002"],
                reason="Isolatorenwechsel"),
        measure("FS-2027-003", "FS", "Coordinated", "05.04.2027", "09.04.2027", ["SK-380-DEMO0003_B1"],
                reason="Mastarbeiten auf einem Bein"),
        measure("FS-2027-004", "FS", "Under Coordination", "12.04.2027", "16.04.2027", ["TR-DEMO0002"],
                reason="Stufenschalter"),
        measure("FS-2027-005", "FS", "Draft", "19.04.2027", "23.04.2027",
                ["SK-220-DEMO0001", "SK-220-DEMO0002", "SK-220-DEMO0003"], reason="Korrosionsschutz"),
        measure("FS-2027-006", "FS", "Postponed", "03.05.2027", "07.05.2027", ["SK-220-DEMO0004"]),
        measure("ABN-2027-001", "ABN", "Confirmed", "01.06.2027", None, ["SK-220-DEMO0003"], project_id="P-RUECKBAU"),
        measure("IBN-2027-001", "IBN", "Coordinated", "01.07.2027", None, ["SK-380-DEMO0004"], project_id="P-NEUBAU"),
    ]
    projects = [
        Project(id="P-NEUBAU", name="Neubau 380 kV Hochmoor – Steinbrück", color="#7C3AED", status="In Execution",
                start=_at("01.02.2027"), end=_at("15.07.2027", "18:00"), element_ids=["SK-380-DEMO0004"]),
        Project(id="P-RUECKBAU", name="Rückbau 220 kV Erlenbach – Sandberg", color="#0891B2", status="Approved",
                start=_at("01.05.2027"), end=_at("30.09.2027", "18:00"), element_ids=["SK-220-DEMO0003"]),
        Project(id="P-NORDHAFEN", name="Verstärkung Nordhafen", color="#4338CA", status="In Planning",
                start=_at("01.03.2027"), end=_at("31.12.2027", "18:00"), element_ids=["UA-DEMO0001"]),
    ]
    return measures, projects


def demo_plan() -> bytes:
    _, index = load_map(drawing())  # so that the cells show codes, which every version of the map knows
    book = load_workbook(io.BytesIO(write_workbook(index, *demo_plan_items())))
    # A leg is addressed on its own. Leaving the optional circuit column empty also
    # keeps this plan compatible with older maps where that leg belonged to a parent SK.
    leg_codes = {e.code for e in index.elements.values() if e.type == "BEIN"}
    for row in book["Massnahmen"].iter_rows(min_row=2):
        if row[3].value in leg_codes:
            row[2].value = None
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
