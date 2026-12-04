"""Reading a map: sanitise the SVG and index its equipment groups.

A map follows ``gridplanner-svg/1``: every piece of equipment is one ``<g>`` with a unique
``id`` and ``data-code``, ``data-type`` (UA, SS, TR, SK, BEIN, SKZ, VS, KUE, END);
containment of groups is containment of equipment. Maps are uploaded files that end up in
the browser, so only an allow list of drawing elements and attributes survives.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from typing import Optional

from defusedxml.ElementTree import fromstring
from pydantic import BaseModel, Field
from .svg_layers import arrange, crossings

SVG_NS = "http://www.w3.org/2000/svg"
SCHEMA_PREFIX = "gridplanner-svg/"

_TAGS = {"svg", "g", "path", "line", "circle", "ellipse", "rect", "polygon", "polyline",
         "text", "tspan", "title", "desc", "defs", "filter", "feGaussianBlur"}
_ATTRIBUTES = {
    "id", "class", "d", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width",
    "height", "viewBox", "points", "transform", "fill", "stroke", "stroke-width",
    "stroke-dasharray", "stroke-linecap", "stroke-linejoin", "fill-opacity", "stroke-opacity",
    "opacity", "paint-order", "font-family", "font-size", "font-weight", "text-anchor",
    "display", "filter", "filterUnits", "stdDeviation",
}
_LOCAL_URL = re.compile(r"^url\(#[\w.-]+\)$")
# CSS functions an attribute may use; anything else (image(), image-set(), ...) could fetch
_FUNCTIONS = {"url", "translate", "rotate", "scale", "matrix", "skewx", "skewy", "rgb", "rgba", "hsl", "hsla"}
_CALL = re.compile(r"([A-Za-z-]+)\s*\(")
_MAX_DEPTH = 100  # real maps nest about six groups
_SHAPES = {"path", "line", "circle", "ellipse", "rect", "polygon", "polyline"}


class MapError(ValueError):
    """The file is not a map this tool can work with."""


class Element(BaseModel):
    """One piece of equipment of a map."""

    id: str
    type: str
    code: str
    name: str
    uuid: Optional[str] = None
    voltage: Optional[int] = None  # voltage class, 380 or 220
    operator: Optional[str] = None
    conductor: Optional[str] = None  # overhead, cable or unknown, on branches
    parent: Optional[str] = None
    circuit: Optional[str] = None
    stations: list[str] = Field(default_factory=list)  # stations this equipment touches
    drawn: bool = True  # whether there is a symbol that could be highlighted


class MapIndex(BaseModel):
    title: str
    schema_id: str
    revision: Optional[str] = None
    line_width: float
    elements: dict[str, Element]

    def ancestors(self, element_id: str) -> list[str]:
        found = []
        parent = self.elements[element_id].parent
        while parent:
            found.append(parent)
            parent = self.elements[parent].parent
        return found


def _local(tag: str) -> Optional[str]:
    if tag.startswith("{"):
        namespace, _, name = tag[1:].partition("}")
        return name if namespace == SVG_NS else None
    return tag


def _harmless(value: str) -> bool:
    """Whether a drawing attribute can only refer to the map itself."""
    if "\\" in value:  # a CSS escape would hide a function name from the checks below
        return False
    if "url(" in value.lower():
        return bool(_LOCAL_URL.match(value.strip()))
    return all(name.lower() in _FUNCTIONS for name in _CALL.findall(value))


def _clean(source: ET.Element, depth: int = 0) -> Optional[ET.Element]:
    if depth > _MAX_DEPTH:
        raise MapError(f"Die Karte ist tiefer als {_MAX_DEPTH} Ebenen verschachtelt.")
    name = _local(source.tag)
    if name not in _TAGS:
        return None
    target = ET.Element(f"{{{SVG_NS}}}{name}")
    for key, value in source.attrib.items():
        if key in _ATTRIBUTES:
            if key not in ("id", "class") and not _harmless(value):
                continue
        elif not re.fullmatch(r"data-[a-z][a-z0-9-]*", key):
            continue
        target.set(key, value)
    target.text, target.tail = source.text, source.tail
    for child in source:
        kept = _clean(child, depth + 1)
        if kept is not None:
            target.append(kept)
    return target


def _int(value: Optional[str]) -> Optional[int]:
    return int(value) if value and value.isdigit() else None


def _line_width(value: Optional[str]) -> float:
    try:
        width = float(value or 3)
    except ValueError:
        width = math.nan
    if not (math.isfinite(width) and width > 0):
        raise MapError(f"data-line-width ist keine positive Zahl: {value!r}.")
    return width


def load_map(data: bytes) -> tuple[str, MapIndex]:
    """The sanitised SVG text and the equipment index of a map file."""
    try:
        parsed = fromstring(data)
    except Exception as error:  # defusedxml raises its own types besides ParseError
        raise MapError(f"Die Datei ist kein lesbares SVG ({type(error).__name__}).") from error
    root = _clean(parsed)
    if root is None or _local(root.tag) != "svg":
        raise MapError("Die Datei ist kein SVG.")
    schema = root.get("data-schema", "")
    if not schema.startswith(SCHEMA_PREFIX):
        raise MapError("Die Karte folgt nicht dem Gruppen-Schema gridplanner-svg (Attribut data-schema fehlt).")
    if not root.get("viewBox"):
        raise MapError("Die Karte hat keine viewBox.")
    elements, ends = _index(root)
    if not elements:
        raise MapError("Die Karte enthält keine Betriebsmittel-Gruppen (data-code, data-type).")
    _connect(elements, ends)
    arrange(root, elements)
    crossings(root, elements, MapError)
    title = root.findtext(f"{{{SVG_NS}}}title") or "Netzkarte"
    index = MapIndex(title=title, schema_id=schema, revision=root.get("data-revision"),
                     line_width=_line_width(root.get("data-line-width")), elements=elements)
    ET.register_namespace("", SVG_NS)
    return ET.tostring(root, encoding="unicode"), index


def _index(root: ET.Element) -> tuple[dict[str, Element], dict[str, list[str]]]:
    elements: dict[str, Element] = {}
    ends: dict[str, list[str]] = {}  # branch id -> codes of the busbars or nodes it joins
    raw: dict[str, dict[str, str]] = {}
    seen: set[str] = set()

    def walk(node: ET.Element, parent: Optional[str]) -> None:
        identifier = node.get("id")
        if identifier:
            if identifier in seen:
                raise MapError(f"Die Karte enthält die id {identifier!r} mehrfach.")
            seen.add(identifier)
        if _local(node.tag) == "g" and identifier and node.get("data-type") and node.get("data-code"):
            circuit = identifier if node.get("data-type") == "SK" else node.get("data-circuit")
            elements[identifier] = Element(
                id=identifier, type=node.get("data-type"), code=node.get("data-code"),
                name=node.get("data-name") or "", uuid=node.get("data-uuid"),
                voltage=_int(node.get("data-voltage")), operator=node.get("data-operator"),
                conductor=node.get("data-conductor"),
                parent=parent, circuit=circuit,
                drawn=any(_local(e.tag) in _SHAPES for e in node.iter()),
            )
            raw[identifier] = dict(node.attrib)
            if node.get("data-type") == "SKZ":
                ends[identifier] = [v for v in (node.get("data-from"), node.get("data-to")) if v]
            parent = identifier
        for child in node:
            walk(child, parent)

    walk(root, None)
    codes = {}
    for identifier, attributes in raw.items():
        code = attributes['data-code']
        if code in codes:
            raise MapError(f"Die Karte enthält data-code {code!r} mehrfach.")
        codes[code] = identifier
        parent = attributes.get('data-parent')
        if parent:
            if parent not in elements:
                raise MapError(f"data-parent von {identifier!r} verweist auf die unbekannte ID {parent!r}.")
            physical = elements[identifier].parent
            if physical and physical != parent:
                raise MapError(f"data-parent von {identifier!r} widerspricht der Betriebsmittelgruppe {physical!r}. Das Objekt für eine getrennte Zeichenebene in einen neutralen Container verschieben.")
            elements[identifier].parent = parent
    completed = set()
    for identifier in elements:
        path, current = set(), identifier
        while current and current not in completed:
            if current in path:
                raise MapError(f"data-parent enthält einen Kreis bei {current!r}.")
            path.add(current)
            current = elements[current].parent
        completed.update(path)
    return elements, ends


def _connect(elements: dict[str, Element], ends: dict[str, list[str]]) -> None:
    """Derive stations, inherited voltage and operator, and readable names."""
    by_code = {e.code: e for e in elements.values()}
    for element in elements.values():
        if element.type == "UA":
            element.stations = [element.id]
    for element in elements.values():
        if element.type in ("SS", "TR") and element.parent:
            element.stations = [element.parent]
    for branch_id, codes in ends.items():
        reached = {s for code in codes if code in by_code and by_code[code].type == "SS"
                   for s in by_code[code].stations}
        current: Optional[str] = branch_id
        while current:  # the branch, its leg and its circuit
            elements[current].stations = sorted(set(elements[current].stations) | reached)
            current = elements[current].parent
    for element in elements.values():  # a station shows the highest level of its busbars
        if element.type == "SS" and element.parent and element.voltage:
            station = elements[element.parent]
            station.voltage = max(station.voltage or 0, element.voltage)
    for element in elements.values():
        owner = elements.get(element.circuit or element.parent or "")
        if owner:
            element.voltage = element.voltage or owner.voltage
            element.operator = element.operator or owner.operator

    def station_names(ids: list[str]) -> str:
        return ", ".join(elements[i].name or elements[i].code for i in ids if i in elements)

    for element in elements.values():
        circuit = elements.get(element.circuit or "")
        of_circuit = (circuit.name or circuit.code) if circuit else ""
        if element.type == "BEIN":
            number = element.code.rsplit("_B", 1)[-1]
            toward = station_names(element.stations)
            element.name = f"{of_circuit} · Bein {number}" + (f" → {toward}" if toward else "")
        elif element.type == "SKZ":
            element.name = f"{of_circuit} · Abschnitt {element.code}"
        elif element.type in ("VS", "KUE", "END"):
            kind = {"VS": "Virtuelle Station", "KUE": "Kabelübergang", "END": "Offenes Ende"}[element.type]
            element.name = f"{kind} · {of_circuit}" if of_circuit else kind
        elif element.type in ("SS", "TR") and element.parent:
            label = f"Sammelschiene {element.voltage}" if element.type == "SS" else element.name or "Transformator"
            element.name = f"{station_names([element.parent])} · {label}"
        elif not element.name:
            element.name = element.code
