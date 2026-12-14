"""The Figma layer tree of a map, for any number of networks in one file::

    svg
    └── Network-Map-1-SVG
        ├── Lines_380|_220|_110|_52     containers › _UUID › .{voltage}kV (vector), label, tower node › Rectangle, Text
        ├── Stations_380|_220|_110|_52  containers › _UUID › substation-large|-small, divider
        ├── Large equipment             containers › _UUID › main vectors, Text
        ├── Station frames              containers › _UUID › text, box › border
        └── Boundaries, Legend, Transformers, loose elements

The German layer names written earlier (Netzkarte-…, Leitungen, Werke, mastknoten, …) are
still understood. Containers are optional, freely named and nested to any depth. There are no shadows and no
symbols where lines cross: the higher voltage lies on top, 380 kV above all. 110 and 52 kV
are drawn only. ``restructure`` sorts a drawing into this tree, ``check`` says where a
file does not follow it. The file lists the layers from the back to the front.
"""

from __future__ import annotations

import re
import uuid
import xml.etree.ElementTree as ET
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Iterator, Optional

from defusedxml.ElementTree import fromstring

from . import svg_source
from .model import Issue
from .svg_layers import is_hop, layer_key
from .svg_map import SHEET, MapError, deep_trees, refuse_depth
from .svg_source import SVG_NS, Node


@dataclass(frozen=True)
class Category:
    name: str  # the Figma layer name
    kind: str  # line, station, frame, large or free
    layer: str = ""  # data-layer, for those the program orders
    voltage: Optional[int] = None
    legacy: str = ""  # the German layer name; it is still read and is part of derived ids


_LEVELS = (52, 110, 220, 380)  # from the back to the front
_ORDERED = (*(Category(f"Lines_{v}", "line", f"lines-{v}", v, f"Leitungen {v}") for v in _LEVELS),
            *(Category(f"Stations_{v}", "station", f"stations-{v}", v, f"Werke_{v}") for v in _LEVELS),
            Category("Station frames", "frame", "station-frames", legacy="Werke frame"),
            Category("Large equipment", "large", "large-equipment", legacy="Grossgeraete"))
_FREE = tuple(Category(name, "free", legacy=legacy) for name, legacy in (
    ("Boundaries", "Grenzen"), ("Transformers", "trafo"), ("Legend", "Legende"), ("loose elements", "")))
_BY_NAME = {c.name: c for c in (*_ORDERED, *_FREE)}
_LOOSE = _BY_NAME["loose elements"]
_BY_KEY = {layer_key(text): c for c in (*_ORDERED, *_FREE) for text in (c.name, c.layer, c.legacy) if text}
_DRAWN_ONLY = (110, 52)  # no equipment of the planning model

_NETWORK = re.compile(r"(netzkarte|network[-_ ]?map)[-_ ].*svg(_\d+)?", re.IGNORECASE)
_LEGACY_NETWORK = re.compile(r"Netzkarte-Netz(\d+)-SVG")  # the name the program gave a network earlier
_OBJECT = re.compile(r"_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "gridhorizon:figma")  # never change: the ids derive from it
_SHADOW = re.compile(r"\.?(drop[-_ ]?)?(shadows?|schatten)([-_ ]?\d+)?", re.IGNORECASE)
_BLURS = ("feGaussianBlur", "feDropShadow")
_SHAPES = ("path", "line", "circle", "ellipse", "rect", "polygon", "polyline")
_NOT_DRAWN = ("title", "desc", "defs", "metadata", "style")
_EQUIPMENT = ("data-type", "data-code", "data-circuit", "data-from", "data-to", "data-conductor",
              "data-voltage", "data-uuid", "data-operator", "data-parent", "data-alias")
# what a group hands down to its content; kept on the content when the group goes
_DEFAULTS = {"fill": "#000000", "stroke": "none", "stroke-width": "1", "stroke-dasharray": "none",
             "stroke-linecap": "butt", "stroke-linejoin": "miter", "fill-opacity": "1", "stroke-opacity": "1",
             "font-family": "serif", "font-size": "16", "font-weight": "normal", "text-anchor": "start",
             "paint-order": "normal", "display": "inline"}

# part kind -> (layer name pattern); which kinds an object of a category may have
_PARTS = {"voltage": r"\.?(380|220|110|52)\s*kV", "label": r"\.?label",
          "tower-node": r"\.?(tower[-_ ]?node|mastknoten).*",
          "substation": r"\.?substation[-_ ](large|small)", "divider": r"\.?divider",
          "vectors": r"\.?main[-_ ]vectors", "text": r"\.?text", "box": r"\.?box", "border": r"\.?border",
          "rectangle": r"\.?rectangle"}
_ALLOWED = {"line": ("voltage", "label", "tower-node"), "station": ("substation", "divider"),
            "large": ("vectors", "text"), "frame": ("text", "box"), "tower-node": ("rectangle", "text"),
            "box": ("border",)}
_NAMES = {"label": "label", "tower-node": "tower node", "divider": "divider", "vectors": "main vectors",
          "box": "box", "border": "border", "rectangle": "Rectangle"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _tag(name: str) -> str:
    return f"{{{SVG_NS}}}{name}"


def _is_equipment(attributes) -> bool:
    return bool(attributes.get("data-type"))


def _is_network(attributes) -> bool:
    return any(_NETWORK.fullmatch(attributes.get(name, "")) for name in ("id", "data-name"))


def _is_shadow(attributes) -> bool:
    if attributes.get("data-type") or attributes.get("data-code"):
        return False  # a station may well be called Schatten (shadow)
    identifier = attributes.get("id", "")
    if identifier == "highlights" or identifier.startswith(("highlights_", "Shadow_")):
        return True
    return (any(_SHADOW.fullmatch(attributes.get(name, "")) for name in ("id", "data-name", "data-layer"))
            or "shadow" in attributes.get("class", "").lower().split())


def _category(attributes) -> Optional[Category]:
    identifier = attributes.get("id", "")
    for text in (attributes.get("data-layer", ""), attributes.get("data-name", ""), identifier,
                 re.sub(r"_\d+$", "", identifier)):
        found = _BY_KEY.get(layer_key(text))
        if found:
            return found
    return None


def _role(attributes, kind: str) -> Optional[str]:
    """Which part of an object of this kind a layer is, by its name."""
    if _is_equipment(attributes):
        return None
    name = attributes.get("data-name") or re.sub(r"_\d+$", "", attributes.get("id", "")).lstrip("_")
    return next((part for part in _ALLOWED[kind] if re.fullmatch(_PARTS[part], name, re.IGNORECASE)), None)


def _number(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


_TRANSLATE = re.compile(r"\s*translate\(\s*(-?[\d.eE+-]+)(?:[\s,]+(-?[\d.eE+-]+))?\s*\)\s*")
_PATH = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_AXES = {"line": (("x1", "x2"), ("y1", "y2")), "circle": (("cx",), ("cy",)), "ellipse": (("cx",), ("cy",)),
         "rect": (("x",), ("y",)), "text": (("x",), ("y",)), "tspan": (("x",), ("y",))}


def _translation(value: str) -> Optional[tuple[float, float]]:
    """The sum of a transform that only translates, None for any other."""
    x, y, at = 0.0, 0.0, 0
    while at < len(value):
        found = _TRANSLATE.match(value, at)
        if not found:
            return None
        try:
            x, y, at = x + float(found[1]), y + float(found[2] or 0), found.end()
        except ValueError:
            return None
    return x, y


def _moved_geometry(node: ET.Element, x: float, y: float) -> bool:
    """Write the offset into the coordinates of one shape; False if they cannot be followed."""
    name = _local(node.tag)
    changes: dict[str, str] = {}
    try:
        if name in _AXES:
            for axis, offset in zip(_AXES[name], (x, y)):
                for key in axis:
                    if name == "tspan" and key not in node.attrib:
                        continue
                    changes[key] = " ".join(_number(float(v) + offset) for v in node.get(key, "0").replace(",", " ").split())
        elif name in ("polygon", "polyline"):
            values = [float(v) for v in node.get("points", "").replace(",", " ").split()]
            changes["points"] = " ".join(f"{_number(a + x)},{_number(b + y)}" for a, b in zip(values[::2], values[1::2]))
        elif name == "path":
            text = node.get("d", "")
            tokens = _PATH.findall(text)
            if _PATH.sub("", text).strip(" ,\t\r\n") or any(t.isalpha() and t not in "MLCSQTZ" for t in tokens):
                return False  # relative commands, arcs and the like
            out, count = [], 0
            for token in tokens:
                if token.isalpha():
                    out.append(token)
                    count = 0
                    continue
                moved = _number(float(token) + (x if count % 2 == 0 else y))
                if count == 0:
                    out[-1] += moved
                else:
                    out.append(moved)
                count += 1
            changes["d"] = " ".join(out)
    except (ValueError, IndexError):
        return False
    node.attrib.update(changes)
    return True


def _flatten(node: ET.Element, x: float = 0.0, y: float = 0.0) -> None:
    """Replace translations by coordinates: zooming to equipment reads those."""
    own = node.get("transform", "")
    shift = _translation(own)
    if shift is None:
        if x or y:
            node.set("transform", f"translate({_number(x)} {_number(y)}) {own}".strip())
        return
    node.attrib.pop("transform", None)
    x, y = x + shift[0], y + shift[1]
    if not (x or y):
        for child in node:
            _flatten(child)
        return
    name = _local(node.tag)
    if name in (*_SHAPES, "text", "tspan"):
        if not _moved_geometry(node, x, y):
            node.set("transform", f"translate({_number(x)} {_number(y)})")
            return
        if name != "text":
            return
    if name not in _NOT_DRAWN:
        for child in node:
            _flatten(child, x, y)


def _hand_down(node: ET.Element, inherited: dict[str, str]) -> None:
    """Keep what dissolved layers around a node had given it."""
    for key, value in inherited.items():
        if key == "transform":
            node.set(key, f"{value} {node.get(key, '')}".strip())
        elif key == "opacity":
            try:
                node.set(key, _number(float(value) * float(node.get(key, "1"))))
            except ValueError:
                node.set(key, node.get(key, value))
        elif key not in node.attrib:
            node.set(key, value)


def _passing(node: ET.Element, inherited: dict[str, str]) -> dict[str, str]:
    """What a layer that is dissolved passes on to its content."""
    result = dict(inherited)
    for key, value in node.attrib.items():
        if key == "transform":
            result[key] = f"{result.get(key, '')} {value}".strip()
        elif key == "opacity":
            try:
                result[key] = _number(float(result.get(key, "1")) * float(value))
            except ValueError:
                result[key] = value
        elif key in _DEFAULTS:
            result[key] = value
    return result


@dataclass(frozen=True)
class _Place:
    """Where in the source an element was found."""

    category: Optional[Category] = None
    containers: tuple[ET.Element, ...] = ()
    inherited: dict[str, str] = field(default_factory=dict)

    def below(self, node: ET.Element) -> "_Place":
        """Inside a layer that is dissolved."""
        return _Place(self.category, self.containers, _passing(node, self.inherited))

    def inside(self, container: ET.Element) -> "_Place":
        """Inside a container, which is kept, with what was handed down to it. A group
        without a name is no container; it goes and only hands down its attributes."""
        if not (container.get("id") or container.get("data-name")):
            return self.below(container)
        kept = ET.Element(_tag("g"), dict(container.attrib))
        _hand_down(kept, self.inherited)
        return _Place(self.category, (*self.containers, kept), {})


class _Network:
    """One network being built."""

    def __init__(self, source: Optional[ET.Element]) -> None:
        self.group = ET.Element(_tag("g"), dict(source.attrib) if source is not None else {})
        self.before: dict[Category, list[ET.Element]] = {}  # free layers drawn below the equipment
        self.after: dict[Category, list[ET.Element]] = {}
        self.layers: dict[Category, ET.Element] = {}
        # elements, not id(), as keys: a number is given out again once its element is gone
        self.containers: dict[tuple[Category, ET.Element], ET.Element] = {}
        self.started = False  # whether equipment has been drawn

    def parent(self, category: Category, containers: tuple[ET.Element, ...]) -> ET.Element:
        """The group in a category that mirrors the containers of the source."""
        self.started = True
        found = self.layers.get(category)
        if found is None:
            found = self.layers[category] = _layer(category.name, category.layer)
        for container in containers:
            key = (category, container)
            inner = self.containers.get(key)
            if inner is None:
                inner = self.containers[key] = ET.SubElement(found, _tag("g"), dict(container.attrib))
                inner.set("data-name", container.get("data-name") or container.get("id") or "Container")
                inner.attrib.pop("id", None)
                inner.set(_PENDING, "")
            found = inner
        return found

    def free(self, category: Category) -> list[ET.Element]:
        table = self.after if self.started else self.before
        return table.setdefault(category, [])

    def finish(self) -> ET.Element:
        def free(table, category):
            if category in table:
                group = _layer(category.name)
                group.extend(table[category])
                self.group.append(group)

        for category in _FREE:
            free(self.before, category)
        for category in _ORDERED:
            if category in self.layers:
                self.group.append(self.layers[category])
            else:
                self.group.append(_layer(category.name, category.layer))
        for category in _FREE:
            if category not in self.before and category not in self.after:
                self.after[category] = []
            free(self.after, category)
        _flatten(self.group)  # translations of containers
        return self.group


_PENDING = "data-figma-layer"  # marks groups whose id is given at the end, in document order


def _layer(name: str, data_layer: str = "") -> ET.Element:
    group = ET.Element(_tag("g"), {"data-name": name, _PENDING: ""})
    if data_layer:
        group.set("data-layer", data_layer)
    return group


def _part(kind: str, name: str) -> ET.Element:
    group = _layer(name)
    group.set("data-part", kind)
    return group


class _Equipment:
    def __init__(self, node: ET.Element, outer: Optional["_Equipment"]) -> None:
        self.node, self.outer = node, outer
        self.old = node.get("id", "")
        self.code = node.get("data-code") or self.old
        self.type = node.get("data-type", "")
        self.voltage: Optional[int] = None


class _Sorter:
    def __init__(self, root: ET.Element) -> None:
        self.root = root
        self.notes: Counter = Counter()
        self.networks: list[_Network] = []
        self.equipment: dict[ET.Element, _Equipment] = {}
        self.references: dict[str, _Equipment] = {}  # id, code and uuid
        self.taken: dict[str, ET.Element] = {}  # lowered _UUID id -> the element that has it
        self.renamed: dict[str, str] = {}
        self.labels: list[tuple[ET.Element, _Place, _Network]] = []
        self.built: dict[ET.Element, tuple[ET.Element, Category]] = {}  # equipment -> its new group

    # ---- reading the source

    def index(self) -> None:
        pending = [(self.root, None)]
        found: list[_Equipment] = []
        while pending:
            node, outer = pending.pop()
            identifier = node.get("id", "")
            if _OBJECT.fullmatch(identifier):
                self.taken.setdefault(identifier.lower(), node)
            if _is_equipment(node.attrib):
                outer = self.equipment[node] = _Equipment(node, outer)
                found.append(outer)
            pending.extend((child, outer) for child in reversed(list(node)))
        for item in found:
            for key in (item.node.get("data-uuid"), item.code, item.old):
                if key:
                    self.references[key] = item
        self._voltages(found)

    def _voltages(self, found: list[_Equipment]) -> None:
        def own(item):
            value = item.node.get("data-voltage", "")
            return int(value) if value in ("380", "220", "110", "52") else None

        for item in found:
            item.voltage = own(item)
        for item in found:  # a station shows the highest of its busbars
            if item.type == "SS" and item.voltage:
                station = self.references.get(item.node.get("data-parent", "")) or item.outer
                while station and station.type != "UA":
                    station = station.outer
                if station and not own(station):
                    station.voltage = max(station.voltage or 0, item.voltage)
        for item in found:
            if item.voltage or item.type in ("UA", "SK"):
                continue
            circuit = self.references.get(item.node.get("data-circuit", ""))
            above = item.outer
            while above and not above.voltage:
                above = above.outer
            item.voltage = (circuit and circuit.voltage) or (above.voltage if above else None)

    # ---- sorting

    def new_id(self, node: ET.Element, key: str) -> str:
        """The persistent id of an object: its own, its data-uuid, or one derived from ``key``."""
        own = node.get("id", "")
        if _OBJECT.fullmatch(own) and self.taken.get(own.lower()) is node:
            return own
        given = "_" + node.get("data-uuid", "")
        if _OBJECT.fullmatch(given) and self.taken.get(given.lower(), node) is node:
            self.taken[given.lower()] = node
            return given
        candidate, number = f"_{uuid.uuid5(_NAMESPACE, key)}", 0
        while candidate.lower() in self.taken:
            number += 1
            candidate = f"_{uuid.uuid5(_NAMESPACE, f'{key}#{number}')}"
        self.taken[candidate.lower()] = node
        return candidate

    def walk(self, node: ET.Element, place: _Place, network: _Network) -> None:
        for child in node:
            self.sort(child, place, network)

    def sort(self, node: ET.Element, place: _Place, network: _Network) -> None:
        name, category = _local(node.tag), place.category
        if name in _NOT_DRAWN:
            return
        if _is_equipment(node.attrib):
            self.place_equipment(node, place, network)
        elif category is None and name == "g" and _category(node.attrib):
            self.walk(node, _Place(_category(node.attrib), place.containers, _passing(node, place.inherited)), network)
        elif node.get("data-for") and (category is None or category.kind != "free"):
            self.labels.append((node, place, network))
        elif category is None:
            if name == "g" and node.get("id") in ("circuits", "stations", "labels"):
                self.walk(node, place.below(node), network)
            elif name == "g" and any(_is_equipment(e.attrib) or "data-for" in e.attrib or _category(e.attrib)
                                     for e in node.iter() if e is not node):
                self.walk(node, place.inside(node), network)
            else:
                _hand_down(node, place.inherited)
                _flatten(node)
                network.free(_LOOSE).append(node)
        elif category.kind == "free":
            _hand_down(node, place.inherited)
            _flatten(node)
            network.free(category).append(node)
        elif name != "g":
            self.place_drawing(node, place, network, category)
        elif self.is_object(node):
            self.place_drawing(node, place, network, category)
        else:
            self.walk(node, place.inside(node), network)

    @staticmethod
    def is_object(node: ET.Element) -> bool:
        """Whether a group without equipment attributes is a drawn object, not a container."""
        if node.get("id", "").startswith("_") or node.get("data-name", "").startswith("_"):
            return True
        direct = any("data-for" not in c.attrib and (_local(c.tag) in (*_SHAPES, "text") or _role(c.attrib, "line"))
                     for c in node)
        return direct and not any(_is_equipment(e.attrib) or "data-for" in e.attrib
                                  or e.get("data-name", "").startswith("_") for e in node.iter() if e is not node)

    def place_equipment(self, node: ET.Element, place: _Place, network: _Network) -> None:
        item = self.equipment[node]
        given = place.category
        if item.voltage is None and given and given.voltage:
            item.voltage = given.voltage
        if item.type == "TR":
            category = _BY_NAME["Large equipment"]
        elif item.voltage is None:
            raise MapError(f"No voltage is known for {item.code!r}.", [Issue(
                severity="error", sheet=SHEET, reference=item.old or item.code,
                message=f"No voltage is known for {item.code!r}, so its category is open.",
                expected='data-voltage="380", "220", "110" or "52"', fix="Add data-voltage.")])
        else:
            kind = "Stations_" if item.type in ("UA", "SS") else "Lines_"
            category = _BY_NAME[f"{kind}{item.voltage}"]
        _hand_down(node, place.inherited)
        parent = network.parent(category, place.containers)
        parent.append(self.build(node, category, network, place.containers, nested=False))

    def place_drawing(self, node: ET.Element, place: _Place, network: _Network, category: Category) -> None:
        """A drawn object without equipment attributes: it gets a group of its own."""
        _hand_down(node, place.inherited)
        if _local(node.tag) != "g":
            wrapper = ET.Element(_tag("g"))
            if node.get("data-name"):
                wrapper.set("data-name", node.get("data-name") if not _role(node.attrib, "line") else category.name)
            wrapper.append(node)
            node = wrapper
        shapes = ";".join(" ".join(f"{k}={v}" for k, v in sorted(e.attrib.items())) for e in node.iter())
        old = node.get("id", "")
        given = node.get("data-name")
        if given == category.name:
            given = category.legacy or category.name
        key = f"drawing:{category.legacy or category.name}:{old or given or shapes}"
        identifier = self.new_id(node, key)
        if old and old != identifier:
            self.renamed[old] = identifier
            node.attrib.setdefault("data-name", old)
        node.set("id", identifier)
        built = self.build(node, category, network, place.containers, nested=False)
        network.parent(category, place.containers).append(built)

    def build(self, node: ET.Element, category: Category, network: _Network,
              containers: tuple[ET.Element, ...], nested: bool) -> ET.Element:
        """The new group of one object, with its drawing sorted into its parts."""
        item = self.equipment.get(node)
        target = ET.Element(_tag("g"), dict(node.attrib))
        if item:
            identifier = self.new_id(node, f"equipment:{item.code}")
            target.set("id", identifier)
            if item.old and item.old != identifier:
                self.renamed[item.old] = identifier
                if item.old != item.code:
                    target.attrib.setdefault("data-alias", item.old)
            if item.voltage in _DRAWN_ONLY:
                self.notes["drawn"] += 1
                target.attrib.setdefault("data-name", item.code)
                for key in _EQUIPMENT:
                    target.attrib.pop(key, None)
            else:
                target.set("data-code", item.code)
                target.attrib.setdefault("data-uuid", identifier[1:])
                if item.type in ("SK", "SS"):
                    target.set("data-voltage", str(item.voltage))
                elif target.get("data-voltage") not in (None, "380", "220"):
                    del target.attrib["data-voltage"]
            self.built[node] = (target, category)
        small = any(re.fullmatch(r"\.?substation[-_ ]small", c.get("data-name", ""), re.IGNORECASE) for c in node)
        parts = category.kind != "station" or not nested  # busbars inside a station draw directly
        self.fill(target, node, category, network, containers, parts, small, {})
        _flatten(target)
        return target

    def fill(self, target: ET.Element, source: ET.Element, category: Category, network: _Network,
             containers: tuple[ET.Element, ...], parts: bool, small: bool, inherited: dict[str, str]) -> None:
        run: list = [None, None]  # kind and group of the part being collected

        def collect(kind: str, name: str, content: ET.Element) -> None:
            if kind == "voltage" and _local(content.tag) in _SHAPES:
                target.append(self.part(kind, content, category))
                return
            if run[0] != (kind, name) or run[1] is not (target[-1] if len(target) else None):
                run[0], run[1] = (kind, name), _part(kind, name)
                target.append(run[1])
            run[1].append(content)

        default = {"line": ("voltage", f"{category.voltage}kV"), "large": ("vectors", "main vectors"),
                   "station": ("substation", f"substation-{'small' if small else 'large'}"),
                   "frame": ("box", "box")}[category.kind]
        writing = {"line": ("label", "label"), "large": ("text", "Text"), "frame": ("text", "text"),
                   "station": default}[category.kind]
        for child in list(source):
            name = _local(child.tag)
            if name in _NOT_DRAWN:
                target.append(child)
                continue
            _hand_down(child, inherited)
            if _is_equipment(child.attrib):
                inner = self.equipment[child]
                if inner.voltage is None:
                    inner.voltage = category.voltage
                if inner.type == "TR" and category.kind == "station":  # large equipment has its own layer
                    _hand_down(child, _passing(target, {}))
                    child.attrib.setdefault("data-parent", target.get("id"))
                    large = _BY_NAME["Large equipment"]
                    network.parent(large, containers).append(self.build(child, large, network, containers, False))
                    continue
                built = self.build(child, category, network, containers, nested=True)
                if category.kind == "station" and parts:
                    collect(*default, built)
                else:
                    target.append(built)
                continue
            role = _role(child.attrib, category.kind) if parts else None
            if category.voltage == 52 and category.kind == "line" and (role in ("label", "tower-node") or name == "text"):
                self.notes["low"] += 1
                continue
            if role:
                target.append(self.part(role, child, category))
            elif name == "g" and any(_is_equipment(e.attrib) for e in child.iter()):
                self.fill(target, child, category, network, containers, parts, small, _passing(child, {}))
            elif not parts:
                target.append(child)
            elif category.kind == "frame" and name != "text":
                if run[0] != ("box", "box") or run[1] is not (target[-1] if len(target) else None):
                    run[0], run[1] = ("box", "box"), _part("box", "box")
                    run[1].append(_part("border", "border"))
                    target.append(run[1])
                run[1][0].append(child)
            else:
                if category.kind == "frame" and target.get("data-for"):
                    child.attrib.setdefault("data-for", target.get("data-for"))  # follows "station names"
                collect(*(writing if name == "text" else default), child)

    def part(self, kind: str, node: ET.Element, category: Category) -> ET.Element:
        """A layer the source already names as a part."""
        given = node.get("data-name") or re.sub(r"_\d+$", "", node.get("id", "")).lstrip("_")
        if kind == "voltage":
            name = f"{category.voltage}kV"
            if _local(node.tag) in _SHAPES:
                node.attrib.update({"data-name": f".{name}", "data-part": kind})
                return node
        elif kind == "substation":
            name = "substation-small" if "small" in given.lower() else "substation-large"
        elif kind == "text":
            name = "text" if category.kind == "frame" else "Text"
        else:
            name = _NAMES[kind]
        if _local(node.tag) == "g":
            group = node
            group.attrib.pop("id", None)
            group.attrib.update({"data-name": name, "data-part": kind, _PENDING: ""})
        else:
            node.attrib.pop("data-name", None)
            group = _part(kind, name)
            group.append(node)
        if kind in ("tower-node", "box"):
            children = list(group)
            for child in children:
                group.remove(child)
            for child in children:
                inner = _role(child.attrib, kind)
                if inner is None:
                    inner = ("border" if kind == "box" else
                             {"rect": "rectangle", "text": "text"}.get(_local(child.tag)))
                if inner is None:
                    group.append(child)
                    continue
                shown = "Text" if inner == "text" else _NAMES[inner]
                if kind == "box" and len(group) and group[-1].get("data-part") == "border" and not _role(child.attrib, kind):
                    group[-1].append(child)
                else:
                    group.append(self.part_named(inner, shown, child))
        return group

    @staticmethod
    def part_named(kind: str, name: str, node: ET.Element) -> ET.Element:
        if _local(node.tag) == "g":
            node.attrib.pop("id", None)
            node.attrib.update({"data-name": name, "data-part": kind, _PENDING: ""})
            return node
        node.attrib.pop("data-name", None)
        group = _part(kind, name)
        group.append(node)
        return group

    # ---- labels drawn apart from what they name

    def place_labels(self) -> None:
        frames: dict[tuple[_Network, ET.Element], ET.Element] = {}
        for node, place, network in self.labels:
            item = self.references.get(node.get("data-for", ""))
            if item is None or item.node not in self.built:
                if place.category and place.category.kind == "frame":
                    self.place_frame(node, place, network, f"frame:{node.get('data-for')}")
                else:
                    _hand_down(node, place.inherited)
                    _flatten(node)
                    network.free(_LOOSE).append(node)
                continue
            target, category = self.built[item.node]
            in_frames = bool(place.category and place.category.kind == "frame")
            if category.kind == "station" and item.type == "UA" or in_frames:
                if _local(node.tag) == "g":
                    self.place_frame(node, place, network, f"frame:{item.code}")
                    continue
                key = (network, item.node)
                frame = frames.get(key)
                if frame is None:
                    holder = ET.Element(_tag("g"), {"data-for": node.get("data-for")})
                    holder.set("id", self.new_id(holder, f"frame:{item.code}"))
                    frame = frames[key] = holder
                    network.parent(_BY_NAME["Station frames"], place.containers).append(frame)
                _hand_down(node, place.inherited)
                _flatten(node)
                if not len(frame) or frame[-1].get("data-part") != "text":
                    frame.append(_part("text", "text"))
                frame[-1].append(node)
                continue
            if category.voltage == 52:
                self.notes["low"] += 1
                continue
            kind, name = {"line": ("label", "label"), "large": ("text", "Text")}.get(
                category.kind, ("substation", "substation-large"))
            _hand_down(node, place.inherited)
            self.keep_paint(node, target)
            _flatten(node)
            if not len(target) or target[-1].get("data-part") != kind:
                target.append(_part(kind, name))
            target[-1].append(node)

    def keep_paint(self, node: ET.Element, target: ET.Element) -> None:
        """A label moved into an object must not take on the paint of that object."""
        for key, default in _DEFAULTS.items():
            if key not in node.attrib and key in target.attrib:
                node.set(key, self.root.get(key, default))

    def place_frame(self, node: ET.Element, place: _Place, network: _Network, key: str) -> None:
        frames = _BY_NAME["Station frames"]
        _hand_down(node, place.inherited)
        if _local(node.tag) != "g":
            wrapper = ET.Element(_tag("g"), {"data-for": node.get("data-for")})
            wrapper.append(node)
            node = wrapper
        old = node.get("id", "")
        identifier = self.new_id(node, key)
        if old and old != identifier:
            self.renamed[old] = identifier
            node.attrib.setdefault("data-name", old)
        node.set("id", identifier)
        built = self.build(node, frames, network, place.containers, nested=False)
        network.parent(frames, place.containers).append(built)

    # ---- the whole file

    def run(self) -> ET.Element:
        root = self.root
        result = ET.Element(_tag("svg"), dict(root.attrib))
        result.attrib.setdefault("data-schema", "gridplanner-svg/1")
        if not result.get("viewBox") and root.get("width") and root.get("height"):
            result.set("viewBox", f"0 0 {root.get('width').removesuffix('px')} {root.get('height').removesuffix('px')}")
        self.index()
        children = list(root)
        networks: list[ET.Element] = []

        def outermost(node):
            for child in node:
                if _local(child.tag) == "g" and _is_network(child.attrib):
                    networks.append(child)
                elif _local(child.tag) == "g" and not _is_equipment(child.attrib):
                    outermost(child)

        outermost(root)
        background = self.background(children, networks, result.get("viewBox", ""))
        result.extend(c for c in children if _local(c.tag) in _NOT_DRAWN)
        if background is not None:
            background.set("id", "background")
            result.append(background)
        loose = _Network(None)
        self.networks = [_Network(network) for network in networks]
        order: list[_Network] = []

        def top(node, place):
            for child in node:
                if _local(child.tag) in _NOT_DRAWN or child is background:
                    continue
                if child in networks:
                    built = self.networks[networks.index(child)]
                    _hand_down(built.group, place.inherited)
                    self.walk(child, _Place(), built)
                    order.append(built)
                elif any(e in networks for e in child.iter()):
                    top(child, place.below(child))
                else:
                    self.sort(child, place, loose)
                    if loose not in order:
                        order.append(loose)

        top(root, _Place())
        if not order:
            order.append(loose)
        self.place_labels()
        number = 0
        used = {n.get("id") for n in networks}
        for network in order:
            for key in ("id", "data-name"):
                renamed = _LEGACY_NETWORK.sub(r"Network-Map-\1-SVG", network.group.get(key, ""))
                if renamed and (key != "id" or renamed not in used):
                    network.group.set(key, renamed)
            if not network.group.get("id"):
                if network.group.get("data-name") and _NETWORK.fullmatch(network.group.get("data-name")):
                    identifier = network.group.get("data-name").replace(" ", "_")
                else:
                    number += 1
                    while f"Network-Map-{number}-SVG" in used:
                        number += 1
                    identifier = f"Network-Map-{number}-SVG"
                used.add(identifier)
                network.group.set("id", identifier)
                network.group.attrib.setdefault("data-name", identifier)
            result.append(network.finish())
        self.rewrite(result)
        self.number(result)
        return result

    @staticmethod
    def background(children, networks, view_box) -> Optional[ET.Element]:
        """The sheet below everything: it stays outside the networks."""
        try:
            x, y, width, height = (float(v) for v in view_box.replace(",", " ").split())
        except ValueError:
            return None
        candidates = [c for c in children if _local(c.tag) not in _NOT_DRAWN]
        for node in candidates[:1]:
            if node.get("id") == "background":
                return node
            if _local(node.tag) != "rect" or node.get("data-for"):
                return None
            try:
                covers = (float(node.get("x", "0")) <= x and float(node.get("y", "0")) <= y
                          and float(node.get("width", "0")) >= width and float(node.get("height", "0")) >= height)
            except ValueError:
                return None
            return node if covers else None
        return None

    def rewrite(self, result: ET.Element) -> None:
        """References by id follow the new ids."""
        for node in result.iter():
            for key in ("data-circuit", "data-parent", "data-for"):
                value = node.get(key)
                if value in self.renamed:
                    node.set(key, self.renamed[value])

    @staticmethod
    def number(result: ET.Element) -> None:
        """Ids for the layers, and no id twice: repeated names are numbered."""
        used = {n.get("id") for n in result.iter() if n.get("id") and (
            _OBJECT.fullmatch(n.get("id")) or _is_network(n.attrib))}

        def free(base: str) -> str:
            candidate, number = base, 1
            while candidate in used:
                number += 1
                candidate = f"{base}_{number}"
            used.add(candidate)
            return candidate

        for node in result.iter():
            identifier = node.get("id", "")
            if _PENDING in node.attrib:
                del node.attrib[_PENDING]
                base = re.sub(r"[^\w.-]+", "_", node.get("data-name", "")).strip("_") or "Layer"
                node.set("id", free(base if base[0].isalpha() else f"_{base}"))
            elif identifier and not (_OBJECT.fullmatch(identifier) or _is_network(node.attrib)):
                node.set("id", free(identifier))
            if "id" in node.attrib and next(iter(node.attrib)) != "id":  # first, as a reader expects it
                attributes = dict(node.attrib)
                node.attrib.clear()
                node.attrib.update({"id": attributes.pop("id"), **attributes})


def _remove_shadows(root: ET.Element, *, keep_highlights: bool = False) -> int:
    """Take out shadow layers and blurred filters; how many drawings went."""
    removed = 0
    blurs = {node.get("id") for node in root.iter() if _local(node.tag) == "filter"
             and any(_local(e.tag) in _BLURS for e in node.iter())}
    pending = [root]
    while pending:
        node = pending.pop()
        for child in list(node):
            if _is_shadow(child.attrib) and not any(
                    e.get("data-type") or e.get("data-code") for e in child.iter()):
                removed += bool(len(child)) or _local(child.tag) in _SHAPES
                if keep_highlights and child.get("id") == "highlights":
                    child[:] = []
                    child.text = None
                else:
                    node.remove(child)
            elif _local(child.tag) == "filter" and child.get("id") in blurs:
                node.remove(child)
            else:
                pending.append(child)
        found = re.fullmatch(r"url\(#(.+)\)", node.get("filter", "").strip())
        if found and found[1] in blurs:
            del node.attrib["filter"]
            removed += 1
    for node in list(root):
        if _local(node.tag) == "defs" and not len(node):
            root.remove(node)
    return removed


def _remove_hops(root: ET.Element) -> int:
    """Take out the symbols where lines cross, and a layer that only held them."""
    removed = 0
    pending = [root]
    while pending:
        node = pending.pop()
        for child in list(node):
            if is_hop(child.attrib):
                removed += 1
                node.remove(child)
            elif (layer_key(child.get("data-name") or child.get("id", "")) == "crossings"
                  and not any(_is_equipment(e.attrib) for e in child.iter())):
                removed += len(child)
                node.remove(child)
            else:
                pending.append(child)
    return removed


def _indent(node: ET.Element, level: int = 0) -> None:
    """One element per line, without touching what is written text."""
    if _local(node.tag) in ("text", "title", "desc", "style"):
        return
    if not len(node):
        if node.text and not node.text.strip():
            node.text = None
        return
    inner = "\n" + "  " * (level + 1)
    node.text = inner
    for child in node:
        _indent(child, level + 1)
        child.tail = inner
    node[-1].tail = "\n" + "  " * level


@dataclass
class Sorted:
    svg: bytes
    notes: list[Issue]  # what was taken out or changed in meaning


def restructure(data: bytes) -> Sorted:
    """A drawing sorted into the layer tree. Geometry, paint, labels and the order within a
    layer stay; shadows and crossing symbols go. The same input always gives the same ids."""
    deep_trees()
    try:
        root = fromstring(data)
    except Exception as error:  # defusedxml raises its own types besides ParseError
        why = svg_source.why_unreadable(data, error)
        raise MapError(f"The file is not a readable SVG: {why.reason}.") from error
    if root.tag != _tag("svg"):
        raise MapError(f"The file is not an SVG: its first element is <{_local(root.tag)}>.")
    refuse_depth(root)
    sorter = _Sorter(root)
    shadows = _remove_shadows(root)
    hops = _remove_hops(root)
    result = sorter.run()
    refuse_depth(result)  # the layers add a few levels
    result.tail = None
    _indent(result)
    ET.register_namespace("", SVG_NS)
    messages = ((shadows, "Shadow drawings removed: {}."),
                (hops, "Crossing arcs removed: {}. Lines cross without an arc, 380 kV lies on top."),
                (sorter.notes["low"], "52 kV: labels and tower nodes removed: {}."),
                (sorter.notes["drawn"], "Equipment at 110/52 kV that is now drawing only (without data-type "
                                        "and data-code) and can no longer be planned: {}."))
    notes = [Issue(severity="warning", sheet=SHEET, message=text.format(count)) for count, text in messages if count]
    return Sorted(ET.tostring(result, encoding="utf-8") + b"\n", notes)


# ---------------------------------------------------------------- checking


def has_tree(root: Node) -> bool:
    return any(_is_network(child.attributes) for child in root.children)


def _holds_equipment(node: Node) -> bool:
    """Whether this node or anything below it is equipment. Every node is looked at once,
    however often the question is asked."""
    pending = [node]
    while pending:
        current = pending[-1]
        if current.equipped is None:
            if current.attributes.get("data-type") or current.attributes.get("data-code"):
                current.equipped = True
            elif waiting := [child for child in current.children if child.equipped is None]:
                pending.extend(waiting)
                continue
            else:
                current.equipped = any(child.equipped for child in current.children)
        pending.pop()
    return node.equipped


def _shadow_layer(node: Node) -> bool:
    """Only disposable decoration; a named container may hold real equipment."""
    return _is_shadow(node.attributes) and not _holds_equipment(node)


def check_tree(root: Node) -> Iterator[Issue]:
    """Where a readable file does not follow the layer tree."""

    def problem(message: str, node: Node, **about) -> Issue:
        return Issue(severity="error", sheet=SHEET, message=message, line=node.line,
                     reference=node.attributes.get("id"), **about)

    def shown(node: Node) -> str:
        return repr(node.attributes.get("data-name") or node.attributes.get("id") or f"<{node.tag}>")

    lines: dict[str, list[Node]] = {}
    pending = [root]
    while pending:
        node = pending.pop()
        identifier = node.attributes.get("id")
        if is_hop(node.attributes):
            yield Issue(severity="warning", sheet=SHEET, line=node.line, reference=identifier,
                        message=f"{shown(node)} is an outdated crossing arc and is removed on loading.")
            continue
        if node.tag == "filter" and any(e.tag in _BLURS for e in node.walk()):
            yield Issue(severity="warning", sheet=SHEET, line=node.line, reference=identifier,
                        message=f"{shown(node)} is a shadow filter and is removed on loading.")
            continue
        empty = identifier == "highlights" and not node.children
        if node is not root and _shadow_layer(node):
            if not empty:
                yield Issue(severity="warning", sheet=SHEET, line=node.line, reference=identifier,
                            message=f"{shown(node)} is a shadow layer and is removed on loading.")
            continue  # discarded geometry and ids cannot invalidate equipment
        pending.extend(reversed(node.children))
        if identifier:
            lines.setdefault(identifier, []).append(node)
        if node.tag in _BLURS:
            yield Issue(severity="warning", sheet=SHEET, line=node.line, reference=identifier,
                        message=f"{shown(node)} is a shadow filter and is removed on loading.")
    for identifier, nodes in lines.items():
        if len(nodes) > 1:
            yield problem(f"The id {identifier!r} is used more than once.", nodes[1],
                          found="lines " + ", ".join(str(n.line) for n in nodes), expected="each id only once")
    networks = []
    for child in root.children:
        if child.tag in _NOT_DRAWN or child.attributes.get("id") in ("background", "highlights") \
                or _shadow_layer(child) or is_hop(child.attributes):
            continue
        if child.tag == "g" and _is_network(child.attributes):
            networks.append(child)
        else:
            yield problem(f"{shown(child)} belongs in a Network-Map group.", child,
                          expected="directly below <svg> only title, desc, defs, background and Network-Map-…-SVG")
    if not networks:
        yield problem("There is no Network-Map-…-SVG group.", root, expected="e.g. Network-Map-1-SVG",
                      fix="Rebuild the file with --figma.")
    for network in networks:
        present = set()
        top: Optional[Category] = None  # the highest voltage of lines drawn so far
        for child in network.children:
            if is_hop(child.attributes) or _shadow_layer(child):
                continue  # already named
            category = _category(child.attributes) if child.tag == "g" else None
            if category is None:
                yield problem(f"{shown(child)} lies in {shown(network)} outside every category.", child,
                              expected=", ".join(c.name for c in (*_ORDERED, *_FREE)))
                continue
            present.add(category)
            if category.kind == "line":
                if top and category.voltage < top.voltage:
                    yield problem(f"In {shown(network)}, {category.name!r} lies above {top.name!r}; the higher "
                                  "voltage goes on top, 380 kV topmost.", child,
                                  expected="from back to front: lines 52, 110, 220, 380",
                                  fix="Reorder the layers (--figma does that).")
                else:
                    top = category
            if category.kind != "free":
                yield from _check_category(child, category, problem, shown)
        for category in (*_ORDERED, *_FREE):
            if category not in present:
                yield problem(f"Category {category.name!r} is missing in {shown(network)}.", network,
                              fix="Add an (empty) group with this name.")


def _check_category(layer: Node, category: Category, problem, shown) -> Iterator[Issue]:
    pending = list(reversed(layer.children))
    while pending:
        node = pending.pop()
        identifier = node.attributes.get("id", "")
        if node.tag in _NOT_DRAWN or is_hop(node.attributes) or _shadow_layer(node):
            continue
        if node.tag == "g" and _OBJECT.fullmatch(identifier):
            yield from _check_object(node, category, problem, shown)
        elif node.tag != "g":
            yield problem(f"<{node.tag}> in {category.name!r} lies outside a _UUID group.", node,
                          fix="Move the shape into the group of its object.")
        elif _is_equipment(node.attributes):
            yield problem(f"The equipment {shown(node)} has no id in the _UUID format.", node,
                          found=f'id="{identifier}"', expected="_ and a UUID")
        else:
            pending.extend(reversed(node.children))


_TYPES = {"line": ("SK", "SKZ", "BEIN", "VS", "KUE", "END"), "station": ("UA", "SS"), "large": ("TR",), "frame": ()}


def _check_object(top: Node, category: Category, problem, shown) -> Iterator[Issue]:
    pending = [(top, False)]
    while pending:
        node, nested = pending.pop()
        if is_hop(node.attributes) or _shadow_layer(node):
            continue
        kind = node.attributes.get("data-type")
        if kind:
            voltage = node.attributes.get("data-voltage")
            if category.voltage in _DRAWN_ONLY:
                yield problem(f"{shown(node)} has equipment attributes in {category.name!r}; 110 and 52 kV "
                              "are drawing only.", node, fix="Remove data-type and data-code.")
            elif kind not in _TYPES[category.kind]:
                yield problem(f"{shown(node)} ({kind}) does not belong in {category.name!r}.", node)
            elif voltage in ("380", "220", "110", "52") and category.voltage and int(voltage) != category.voltage \
                    and not (nested and category.kind == "station"):
                home = ("Stations_" if category.kind == "station" else "Lines_") + voltage
                yield problem(f"{shown(node)} ({voltage} kV) belongs in {home!r} but lies in "
                              f"{category.name!r}.", node)
        plain = nested and category.kind == "station"  # busbars inside a station draw directly
        inside = deque(node.children)
        while inside:
            child = inside.popleft()
            if child.tag in _NOT_DRAWN or _shadow_layer(child) or is_hop(child.attributes):
                continue
            if child.tag == "g" and _OBJECT.fullmatch(child.attributes.get("id", "")):
                pending.append((child, True))
                continue
            if child.tag == "g" and _is_equipment(child.attributes):
                yield problem(f"The equipment {shown(child)} has no id in the _UUID format.", child,
                              expected="_ and a UUID")
                continue
            if plain:
                continue
            role = _role(child.attributes, category.kind) if child.tag == "g" or (
                category.kind == "line" and child.tag in _SHAPES) else None
            if child.tag != "g" and role != "voltage":
                role = None
            if role is None:
                yield problem(f"{shown(child)} lies directly in the object {shown(node)} instead of in a sublayer.", child,
                              expected=_expected(category))
                continue
            name = child.attributes.get("data-name", "")
            if role == "voltage" and not name.lstrip(".").startswith(str(category.voltage)):
                yield problem(f"The sublayer {name!r} does not belong in {category.name!r}.", child)
            if category.voltage == 52 and role in ("label", "tower-node"):
                yield problem(f"52 kV lines have neither labels nor tower nodes: {shown(node)}.", child)
            for part in child.walk():  # objects may sit inside the parts of a station
                if part is not child and part.tag == "g" and _OBJECT.fullmatch(part.attributes.get("id", "")) \
                        and not _OBJECT.fullmatch(part.parent.attributes.get("id", "")):
                    pending.append((part, True))


def _expected(category: Category) -> str:
    return {"line": f".{category.voltage}kV (vector), label, tower node", "station": "substation-large/-small, divider",
            "large": "main vectors, Text", "frame": "text, box"}[category.kind]


def check(data: bytes) -> list[Issue]:
    """XML structure, layer hierarchy and uniqueness of all ids of a file."""
    root = svg_source.read(data)
    if root is None:
        try:
            fromstring(data)
            error: Exception = ValueError("not readable")
        except Exception as found:
            error = found
        why = svg_source.why_unreadable(data, error)
        return [Issue(severity="error", sheet=SHEET, message=f"The file is not readable XML: {why.reason}.",
                      line=why.line, found=why.found, fix=why.fix)]
    if root.tag != "svg" or root.foreign:
        return [Issue(severity="error", sheet=SHEET, message=f"The first element is <{root.tag}>, not <svg>.", line=1)]
    return list(check_tree(root))
