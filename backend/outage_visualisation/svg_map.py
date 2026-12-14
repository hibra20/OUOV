"""Reading a map: sanitise the SVG and index its equipment groups.

A map follows ``gridplanner-svg/1``: every piece of equipment is one ``<g>`` with a unique
``id`` and ``data-code``, ``data-type`` (UA, SS, TR, SK, BEIN, SKZ, VS, KUE, END);
containment of groups is containment of equipment. Maps are uploaded files that end up in
the browser, so only an allow list of drawing elements and attributes survives.
"""

from __future__ import annotations

import math
import re
import sys
import xml.etree.ElementTree as ET
from typing import Optional

from defusedxml.ElementTree import fromstring
from pydantic import BaseModel, Field

from . import svg_source
from .model import Issue
from .svg_layers import arrange, drop_hops
from .svg_source import SVG_NS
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
# a name is only matched from its beginning: otherwise a long word costs its length squared
_CALL = re.compile(r"(?<![A-Za-z-])([A-Za-z-]+)\s*\(")
_RENDERER = "data-outage-visualisation-"  # what the interface draws with (frontend mapScene.ts)
_RENDERER_ID = "outage-visualisation-"
_PLAIN_PAINT = re.compile(r"#[0-9a-f]{3,8}|[a-z]+|(rgb|hsl)a?\([\d\s.,%]+\)|url\(#[\w.-]+\)", re.IGNORECASE)
# attributes the program uses to find equipment; a line break or the like has no place there
_REFERENCES = ("id", "data-for", "data-parent", "data-code", "data-uuid",
               "data-circuit", "data-from", "data-to", "data-type", "data-alias", "data-junction")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_MAX_DEPTH = 1000  # containers nest freely; a browser draws a few thousand levels at most
_SHAPES = {"path", "line", "circle", "ellipse", "rect", "polygon", "polyline"}
SHEET = "Network map"  # where the problems of a map are listed
_TEMPLATE = "Layout: docs/SVG-MAP.md; docs/map-template.svg is a loadable template."


def deep_trees() -> None:
    """Walking and writing a tree recurses once or twice per level of it. The limit is only
    ever raised: other threads may be inside such a walk."""
    if sys.getrecursionlimit() < 5 * _MAX_DEPTH:
        sys.setrecursionlimit(5 * _MAX_DEPTH)


class MapError(ValueError):
    """The file is not a map this tool can work with. ``issues`` says why, one entry per place."""

    def __init__(self, message: str, issues: list[Issue] | None = None) -> None:
        super().__init__(message)
        self.issues = issues or [Issue(severity="error", sheet=SHEET, message=message)]


def refuse_depth(root: ET.Element) -> None:
    """Without recursion, so that any file gets its answer."""
    pending = [(root, 0)]
    while pending:
        node, depth = pending.pop()
        if depth > _MAX_DEPTH:
            raise MapError(f"The map is nested deeper than {_MAX_DEPTH} levels.")
        pending.extend((child, depth + 1) for child in node)


class _Problems:
    """Everything that is wrong with one file, so that it can be corrected in one go."""

    def __init__(self, data: bytes) -> None:
        self.data, self.found = data, []
        self._lines: Optional[dict[tuple[str, str], list[int]]] = None

    def lines(self, attribute: str, value: str) -> list[int]:
        """The lines of the elements that have this attribute value."""
        if self._lines is None:
            self._lines = {}
            root = svg_source.read(self.data)
            for node in root.walk() if root else ():
                for key in ("id", "data-code"):
                    if key in node.attributes:
                        self._lines.setdefault((key, node.attributes[key]), []).append(node.line)
        return self._lines.get((attribute, value), [])

    def add(self, message: str, *, reference: Optional[str] = None, line: Optional[int] = None,
            found: Optional[str] = None, expected: Optional[str] = None, fix: Optional[str] = None) -> None:
        if line is None and reference:
            line = next(iter(self.lines("id", reference)), None)
        self.found.append(Issue(severity="error", sheet=SHEET, message=message, reference=reference, line=line,
                                found=found, expected=expected, fix=fix))

    def check(self) -> None:
        if self.found:
            more = len(self.found) - 1
            summary = self.found[0].message + (f" (and {more} more errors)" if more else "")
            raise MapError(summary, self.found)


_LONG_TEXT = 200  # longer ones are not copied into other names, and are sent to the interface once


class Element(BaseModel):
    """One piece of equipment of a map."""

    id: str
    type: str
    code: str
    name: str
    uuid: Optional[str] = None
    alias: Optional[str] = None  # the id it had before it was sorted into the layer tree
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
    if "\\" in value or "/*" in value:  # an escape or a comment would hide a function name below
        return False
    lowered = value.lower()
    if "url" in lowered and re.search(r"url\s*\(", lowered):
        return bool(_LOCAL_URL.match(value.strip()))
    return all(name.lower() in _FUNCTIONS for name in _CALL.findall(value))


def _as_given(attributes: dict[str, str]) -> dict[str, str]:
    """The attributes without what the program's own drawing had changed: a view that was
    exported can be loaded again, and a map cannot pose as a drawing of the program."""
    result = dict(attributes)
    if _RENDERER + "hidden" in result:
        result.pop("display", None)
        before = result.get(_RENDERER + "opacity")
        if before:
            result["opacity"] = before
        else:
            result.pop("opacity", None)
    for paint in ("stroke", "fill"):
        before = result.get(f"{_RENDERER}grey-{paint}")
        if before is None:
            continue
        if _PLAIN_PAINT.fullmatch(before):
            result[paint] = before
        else:
            result.pop(paint, None)
    return {k: v for k, v in result.items() if not k.startswith(_RENDERER) and k != "data-tour"}


def _clean(source: ET.Element, problems: _Problems) -> Optional[ET.Element]:
    name = _local(source.tag)
    if name not in _TAGS:
        return None
    attributes = _as_given(source.attrib)
    for key in _REFERENCES:
        if _CONTROL.search(attributes.get(key, "")):
            value = attributes.pop(key)
            identifier = attributes.get("id")
            problems.add(f"The attribute {key} contains control characters: {value!r}.", reference=identifier,
                         found=repr(value), expected="text without line breaks and tabs",
                         fix=f"Remove line breaks and tabs from {key}.")
    identifier = attributes.get("id", "")
    if identifier.startswith(_RENDERER_ID):
        return None
    layer = identifier == "highlights"  # the program draws its shadows there
    if layer:
        if "data-type" in attributes:
            problems.add("The id highlights is reserved for the drawing layer, not for equipment.",
                         reference=identifier, found=f'data-type="{attributes.pop("data-type")}"',
                         fix="Give the equipment a different id.")
        attributes.pop("filter", None)
    target = ET.Element(f"{{{SVG_NS}}}{name}")
    for key, value in attributes.items():
        if key in _ATTRIBUTES:
            if key not in ("id", "class") and not _harmless(value):
                continue
        elif not re.fullmatch(r"data-[a-z][a-z0-9-]*", key):
            continue
        target.set(key, value)
    target.text, target.tail = source.text, source.tail
    if layer:
        target.text = None
        return target
    for child in source:
        kept = _clean(child, problems)
        if kept is not None:
            target.append(kept)
    return target


def _int(value: Optional[str]) -> Optional[int]:
    if not value or not re.fullmatch(r"[0-9]+", value):
        return None
    try:
        return int(value)
    except ValueError:  # thousands of digits
        return None


def _line_width(value: Optional[str]) -> float:
    try:
        width = float(value or 3)
    except ValueError:
        width = math.nan
    if not (math.isfinite(width) and width > 0):
        raise MapError(f"data-line-width is not a positive number: {value!r}.")
    return width


def load_map(data: bytes) -> tuple[str, MapIndex]:
    """The sanitised SVG text and the equipment index of a map file."""
    deep_trees()
    try:
        parsed = fromstring(data)
    except Exception as error:  # defusedxml raises its own types besides ParseError
        why = svg_source.why_unreadable(data, error)
        place = f" (line {why.line}, column {why.column})" if why.line else ""
        message = f"The file is not a readable SVG: {why.reason}{place}."
        raise MapError(message, [Issue(severity="error", sheet=SHEET, message=message, line=why.line,
                                       found=why.found, expected="an SVG file (XML)", fix=why.fix)]) from error
    refuse_depth(parsed)
    problems = _Problems(data)
    # Discard decorative copies before indexing their ids or geometry. Import locally:
    # the Figma converter also uses this module's map model and depth checks.
    from .figma_tree import _remove_shadows

    _remove_shadows(parsed, keep_highlights=True)
    root = _clean(parsed, problems)
    if root is None or _local(root.tag) != "svg":
        namespace, _, name = parsed.tag.rpartition("}")
        shown = f"<{svg_source.short(name)}>" + (f" from the namespace {namespace[1:]}" if namespace else "")
        message = f"The file is not an SVG: its first element is {shown}."
        raise MapError(message, [Issue(severity="error", sheet=SHEET, message=message, line=1, found=shown,
                                       expected=f'<svg xmlns="{SVG_NS}">', fix="Choose an SVG file.")])
    root.attrib.pop("class", None)  # in the interface it would take over styles of the program
    # anywhere else the drawing layer would never be shown, and no highlight with it
    for element in root.iter():
        for child in element:
            if child.get("id") == "highlights" and (element is not root or _local(child.tag) != "g"):
                del child.attrib["id"]
    schema = root.get("data-schema", "")
    if not schema.startswith(SCHEMA_PREFIX):
        problems.add("The map does not follow the group schema gridplanner-svg (the data-schema attribute is "
                     "missing or does not match).", line=1,
                     found=f'data-schema="{schema}"' if schema else "no data-schema", expected=SCHEMA_PREFIX + "1",
                     fix='Add data-schema="gridplanner-svg/1" to the <svg> element. An unchanged export from a '
                         "drawing program also needs the data attributes of each piece of equipment. " + _TEMPLATE)
    if not root.get("viewBox"):
        size = " ".join(f'{k}="{root.get(k)}"' for k in ("width", "height") if root.get(k))
        problems.add("The map has no viewBox.", line=1, found=size or "neither viewBox nor width/height",
                     expected='viewBox="minX minY width height", e.g. viewBox="0 0 1600 1000"',
                     fix="Add a viewBox to the <svg> element.")
    drop_hops(root)
    elements, ends = _index(root, problems)
    if not elements:
        _nothing(root, problems)
    _connect(elements, ends)
    arrange(root, elements)
    try:
        width = _line_width(root.get("data-line-width"))
    except MapError as error:
        problems.add(str(error), line=1, found=root.get("data-line-width"), expected="a number greater than 0, e.g. 3",
                     fix="Correct or remove data-line-width on the <svg> element.")
    problems.check()
    title = root.findtext(f"{{{SVG_NS}}}title") or "Network map"
    index = MapIndex(title=title, schema_id=schema, revision=root.get("data-revision"),
                     line_width=width, elements=elements)
    ET.register_namespace("", SVG_NS)
    return ET.tostring(root, encoding="unicode"), index


def _nothing(root: ET.Element, problems: _Problems) -> None:
    groups = [node for node in root.iter() if _local(node.tag) == "g"]
    having = ", ".join(f"{sum(1 for g in groups if g.get(name))} with {name}"
                       for name in ("id", "data-type", "data-code"))
    problems.add("The map contains no equipment groups (data-code, data-type).",
                 found=f"{len(groups)} <g> groups, of them {having}",
                 expected="one <g> group per piece of equipment with id, data-type and data-code",
                 fix="Add the attributes to the equipment groups. " + _TEMPLATE)


def _index(root: ET.Element, problems: _Problems) -> tuple[dict[str, Element], dict[str, list[str]]]:
    elements: dict[str, Element] = {}
    ends: dict[str, list[str]] = {}  # branch id -> codes of the busbars or nodes it joins
    raw: dict[str, dict[str, str]] = {}
    seen: dict[str, int] = {}  # id -> how often

    def walk(node: ET.Element, parent: Optional[str]) -> None:
        identifier = node.get("id")
        again = False
        if identifier:
            seen[identifier] = seen.get(identifier, 0) + 1
            again = seen[identifier] > 1
        if _local(node.tag) == "g" and identifier and node.get("data-type") and node.get("data-code"):
            if not again:
                circuit = identifier if node.get("data-type") == "SK" else node.get("data-circuit")
                elements[identifier] = Element(
                    id=identifier, type=node.get("data-type"), code=node.get("data-code"),
                    name=node.get("data-name") or "", uuid=node.get("data-uuid"), alias=node.get("data-alias"),
                    voltage=_int(node.get("data-voltage")), operator=node.get("data-operator"),
                    conductor=node.get("data-conductor"),
                    parent=parent, circuit=circuit,
                    drawn=any(_local(e.tag) in _SHAPES for e in node.iter()),
                )
                raw[identifier] = dict(node.attrib)
                if node.get("data-type") in ("SK", "SKZ"):
                    ends[identifier] = [v for v in (node.get("data-from"), node.get("data-to")) if v]
            parent = identifier
        for child in node:
            walk(child, parent)

    walk(root, None)
    for identifier, count in seen.items():
        if count > 1:
            lines = problems.lines("id", identifier)
            problems.add(f"The map contains the id {identifier!r} more than once.", reference=identifier,
                         line=lines[1] if len(lines) > 1 else None,
                         found=f"{count} times" + (" in " + ", ".join(f"line {n}" for n in dict.fromkeys(lines))
                                                 if lines else ""),
                         expected="each id exactly once in the whole file",
                         fix="Give the duplicate elements their own ids (and update references to them).")
    codes: dict[str, str] = {}
    for identifier, attributes in raw.items():
        code = attributes['data-code']
        if code in codes:
            problems.add(f"The map contains data-code {code!r} more than once.", reference=identifier,
                         found=f"on {codes[code]!r} and on {identifier!r}",
                         expected="each data-code belongs to exactly one piece of equipment",
                         fix="Give one of the two pieces its own data-code.")
        codes.setdefault(code, identifier)
    # All codes must be indexed before checking references, including forward references.
    for identifier, attributes in raw.items():
        parent = attributes.get('data-parent')
        if parent:
            if parent not in elements:
                by_code = codes.get(parent)
                problems.add(f"data-parent of {identifier!r} refers to the unknown id {parent!r}.",
                             reference=identifier, found=f'data-parent="{parent}"',
                             expected="the id of a piece of equipment in the map",
                             fix=(f'{parent!r} is a data-code; the id {by_code!r} belongs here.' if by_code
                                  else "Enter the id of the parent equipment."))
                continue
            physical = elements[identifier].parent
            if physical and physical != parent:
                problems.add(f"data-parent of {identifier!r} contradicts the equipment group {physical!r}.",
                             reference=identifier, found=f'data-parent="{parent}", but lies in {physical!r}',
                             fix="For a separate drawing layer move the object into a neutral container, "
                                 "or remove data-parent.")
                continue
            elements[identifier].parent = parent
    completed = set()
    for identifier in elements:
        path, current = [], identifier
        members = set()
        while current and current not in completed:
            if current in members:
                problems.add(f"data-parent forms a cycle at {current!r}.", reference=current,
                             found=" → ".join([*path[path.index(current):], current]),
                             expected="a chain that ends at equipment without data-parent",
                             fix="Remove one of the data-parent references in this cycle.")
                elements[path[-1]].parent = None  # open the ring, so that the rest can be checked
                break
            members.add(current)
            path.append(current)
            current = elements[current].parent
        completed.update(members)
    # Equipment can own its drawing across paint layers through data-parent. Propagate
    # visible geometry upwards just as physical nesting does, without repeated tree scans.
    drawn = [element for element in elements.values() if element.drawn]
    while drawn:
        parent = elements.get(drawn.pop().parent or "")
        if parent is not None and not parent.drawn:
            parent.drawn = True
            drawn.append(parent)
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
    collected: dict[str, set[str]] = {}  # sorted once at the end, however many add to them
    for branch_id, codes in ends.items():
        reached = {s for code in codes if code in by_code and by_code[code].type == "SS"
                   for s in by_code[code].stations}
        current: Optional[str] = branch_id
        while current:  # the branch, its leg and its circuit
            known = collected.get(current)
            if known is None:
                known = collected[current] = set(elements[current].stations)
            if reached <= known:  # then those above know them too
                break
            known |= reached
            current = elements[current].parent
    for identifier, known in collected.items():
        elements[identifier].stations = sorted(known)
    for element in elements.values():  # a station shows the highest level of its busbars
        if element.type == "SS" and element.parent and element.voltage:
            station = elements[element.parent]
            station.voltage = max(station.voltage or 0, element.voltage)
    for element in elements.values():
        owner = elements.get(element.circuit or element.parent or "")
        if owner:
            element.voltage = element.voltage or owner.voltage
            element.operator = element.operator or owner.operator

    def within(element: Element) -> str:
        """What stands for an element within the names of others. Many names contain the
        same one, so a very long text stays with its own element."""
        return next((t for t in (element.name, element.code, element.id) if 0 < len(t) <= _LONG_TEXT),
                    "(long name)")

    def station_names(ids: list[str]) -> str:
        return ", ".join(within(elements[i]) for i in ids if i in elements)

    for element in elements.values():
        circuit = elements.get(element.circuit or "")
        of_circuit = within(circuit) if circuit else ""
        if element.type == "BEIN":
            number = element.code.rsplit("_B", 1)[-1]
            toward = station_names(element.stations)
            element.name = f"{of_circuit} · Leg {number}" + (f" → {toward}" if toward else "")
        elif element.type == "SKZ":
            element.name = f"{of_circuit} · Section {element.code}"
        elif element.type in ("VS", "KUE", "END"):
            kind = {"VS": "Junction", "KUE": "Cable transition", "END": "Open end"}[element.type]
            element.name = f"{kind} · {of_circuit}" if of_circuit else kind
        elif element.type in ("SS", "TR") and element.parent:
            label = f"Busbar {element.voltage}" if element.type == "SS" else element.name or "Transformer"
            element.name = f"{station_names([element.parent])} · {label}"
        elif not element.name:
            element.name = element.code
