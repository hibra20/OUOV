"""The structure of a map file as written: its equipment, how it hangs together, and what in
it the program cannot use.

Unlike the loader this also reads files that are refused, to show why.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Iterator, Optional

from . import figma_tree, svg_source
from .model import Issue
from .svg_layers import is_hop
from .svg_map import _SHAPES, _TAGS, SHEET, MapError, load_map
from .svg_source import Node

TYPES = {"UA": "Umspannanlage", "SS": "Sammelschiene", "TR": "Transformator", "SK": "Stromkreis",
         "BEIN": "Bein", "SKZ": "Abschnitt", "VS": "Virtuelle Station", "KUE": "Kabelübergang",
         "END": "Offenes Ende"}
_ENDPOINTS = ("SS", "VS", "KUE", "END")  # where a section may end
_VOLTAGES = ("380", "220")
_SILENT = {"metadata", "style"}  # nothing is drawn with them; styles are reported by their use
_NUMBER = re.compile(r"-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_COMMANDS = re.compile(r"[A-DF-Za-df-z]")


@dataclass(eq=False)
class Item:
    """A group that is equipment, or was probably meant to be."""

    node: Node
    key: str
    parent: Optional["Item"]  # the equipment group around it
    drawn: bool = False
    points: list[float] = field(default_factory=lambda: [0.0, 0.0, 0])  # sum x, sum y, count

    def get(self, name: str) -> str:
        return self.node.attributes.get(name, "")

    @property
    def missing(self) -> list[str]:
        missing = [name for name in ("id", "data-type", "data-code") if not self.get(name)]
        return missing if self.node.tag == "g" else [*missing, "<g>"]


@dataclass
class Structure:
    root: Node
    items: list[Item]
    removed: dict[str, list[Node]]  # elements the program drops, by tag
    styled: list[Node]
    labels: list[Node]  # elements with data-for
    transformed: list[Item]
    commands: list[Node]  # paths with commands whose points cannot be followed
    by_id: dict[str, Item] = field(default_factory=dict)
    by_code: dict[str, Item] = field(default_factory=dict)
    by_uuid: dict[str, Item] = field(default_factory=dict)

    @property
    def equipment(self) -> Iterator[Item]:
        return (item for item in self.items if not item.missing)


def _finite(text: str) -> float:
    value = float(text)
    return value if math.isfinite(value) and abs(value) < 1e12 else 0.0  # nothing is drawn out there


def _coordinates(node: Node) -> list[tuple[float, float]]:
    values = node.attributes

    def number(name: str) -> float:
        found = _NUMBER.match(values.get(name, "").strip())
        return _finite(found.group()) if found else 0.0

    if node.tag == "line":
        return [(number("x1"), number("y1")), (number("x2"), number("y2"))]
    if node.tag in ("circle", "ellipse"):
        return [(number("cx"), number("cy"))]
    if node.tag == "rect":
        return [(number("x") + number("width") / 2, number("y") + number("height") / 2)]
    text = values.get("d" if node.tag == "path" else "points", "")
    numbers = [_finite(n) for n in _NUMBER.findall(text)]
    return list(zip(numbers[::2], numbers[1::2]))


def read(data: bytes) -> Optional[Structure]:
    root = svg_source.read(data)
    if root is None:
        return None
    found = Structure(root, [], {}, [], [], [], [])
    anonymous = 0
    pending: list[tuple[Node, Optional[Item], bool]] = [(root, None, False)]
    while pending:
        node, parent, dropped = pending.pop()
        if node is not root and not dropped and (figma_tree._shadow_layer(node) or is_hop(node.attributes)):
            dropped = True
        if node is not root and not dropped and (node.foreign or node.tag not in _TAGS):
            dropped = True
            if not node.foreign and node.tag not in _SILENT:
                found.removed.setdefault(node.tag, []).append(node)
        item = None
        if not dropped:
            values = node.attributes
            if "style" in values or node.tag == "style":
                found.styled.append(node)
            if "data-for" in values:
                found.labels.append(node)
            if "data-type" in values or "data-code" in values:
                anonymous += 1
                item = Item(node, values.get("id") or f"zeile-{node.line}-{anonymous}", parent)
                if item.key in found.by_id:
                    item.key = f"{item.key}#{anonymous}"
                found.items.append(item)
                if not item.missing:
                    found.by_id.setdefault(item.get("id"), item)
                    found.by_code.setdefault(item.get("data-code"), item)
                    if item.get("data-uuid"):
                        found.by_uuid.setdefault(item.get("data-uuid"), item)
            if node.tag in _SHAPES:
                points = _coordinates(node)
                owner = item or parent
                while owner:
                    owner.drawn = True
                    for x, y in points:
                        owner.points[0] += x
                        owner.points[1] += y
                        owner.points[2] += 1
                    owner = owner.parent
            if "transform" in values and (item or parent) and not is_hop(values):
                found.transformed.append(item or parent)
            if node.tag == "path" and _COMMANDS.search(re.sub(r"[MLCZ]", " ", values.get("d", ""))):
                found.commands.append(node)
        for child in reversed(node.children):
            pending.append((child, item or parent, dropped))
    drawn = [item for item in found.items if item.drawn]
    while drawn:
        item = drawn.pop()
        parent = found.by_id.get(item.get("data-parent")) or item.parent
        if parent is not None and not parent.drawn:
            parent.drawn = True
            drawn.append(parent)
    return found


def _warnings(structure: Structure) -> Iterator[tuple[Optional[str], Issue]]:
    """(key of the item it is about, the warning)"""

    busbars_by_parent: dict[Item, list[str]] = {}
    for item in structure.equipment:
        if item.get("data-type") == "SS" and item.parent is not None:
            busbars_by_parent.setdefault(item.parent, []).append(item.get("data-code"))

    def warning(message: str, node: Optional[Node] = None, reference: Optional[str] = None, **about) -> Issue:
        return Issue(severity="warning", sheet=SHEET, message=message, line=node.line if node else None,
                     reference=reference, **about)

    for item in structure.items:
        name = item.get("id") or item.get("data-code") or f"<{item.node.tag}>"
        if item.missing:
            lacking = ", ".join(item.missing)
            yield item.key, warning(
                f"{name!r} wird nicht als Betriebsmittel erkannt: es fehlt {lacking}.", item.node, name,
                found=" ".join(f'{k}="{v}"' for k, v in item.node.attributes.items() if k.startswith("data-") or k == "id")
                      or f"<{item.node.tag}>",
                expected="eine Gruppe <g> mit id, data-type und data-code",
                fix=f"{lacking} ergänzen – oder die data-Attribute entfernen, wenn es nur Zeichnung ist.")
            continue
        kind = item.get("data-type")
        if kind not in TYPES:
            yield item.key, warning(f"{name!r} hat den unbekannten data-type {kind!r}.", item.node, name,
                                    found=kind, expected=", ".join(TYPES), fix="Einen der Typen eintragen.")
        if kind in ("SK", "SS") and item.get("data-voltage") not in _VOLTAGES:
            yield item.key, warning(f"{name!r} hat keine Spannung 380 oder 220.", item.node, name,
                                    found=item.get("data-voltage") or "kein data-voltage", expected="380 oder 220",
                                    fix='data-voltage="380" oder data-voltage="220" ergänzen.')
        if not item.drawn:
            yield item.key, warning(f"{name!r} hat kein Symbol und kann nicht hervorgehoben werden.", item.node, name,
                                    expected="mindestens eine Form: path, line, circle, rect, polygon, polyline",
                                    fix="Die Zeichnung in die Gruppe dieses Betriebsmittels legen.")
        if kind in ("SKZ", "BEIN", "VS", "KUE", "END"):
            circuit = item.get("data-circuit")
            target = structure.by_id.get(circuit)
            if not target or target.get("data-type") != "SK":
                by_code = structure.by_code.get(circuit)
                around = item.parent
                while around and around.get("data-type") != "SK":
                    around = around.parent
                right = (by_code or around)
                if circuit:
                    problem = f"{name!r}: data-circuit verweist auf keinen Stromkreis."
                else:
                    problem = f"{name!r} hat kein data-circuit und gehört damit zu keinem Stromkreis."
                yield item.key, warning(
                    problem, item.node, name, found=f'data-circuit="{circuit}"' if circuit else "kein data-circuit",
                    expected="data-circuit = id der Gruppe des Stromkreises (SK)",
                    fix=f'data-circuit="{right.get("id")}" eintragen.' if right
                    else "Die id des Stromkreises eintragen.")
        if kind in ("SK", "SKZ"):
            ends = [(side, item.get(side)) for side in ("data-from", "data-to")]
            absent = [side for side, value in ends if not value]
            if absent and kind == "SKZ":
                yield item.key, warning(
                    f"Abschnitt {name!r} ist ohne {' und '.join(absent)}: diese Verbindung fehlt im Netz.",
                    item.node, name, expected="data-code der Sammelschiene (SS), VS, KUE oder END",
                    fix=f"{' und '.join(absent)} ergänzen.")
            for side, value in ends:
                if not value:
                    continue
                target = structure.by_code.get(value)
                if target and target.get("data-type") in _ENDPOINTS:
                    continue
                shown = f'{side}="{value}"'
                if target:
                    busbars = busbars_by_parent.get(target, [])
                    yield item.key, warning(
                        f"Abschnitt {name!r}: {side} zeigt auf {TYPES.get(target.get('data-type'), 'ein anderes Betriebsmittel')}, "
                        "nicht auf eine Sammelschiene oder einen Knoten.", item.node, name, found=shown,
                        expected="data-code der Sammelschiene (SS), VS, KUE oder END",
                        fix=("Eine Sammelschiene der Anlage eintragen: " + ", ".join(busbars) + ".") if busbars
                        else "Den data-code einer Sammelschiene oder eines Knotens eintragen.")
                else:
                    by_id = structure.by_id.get(value)
                    yield item.key, warning(
                        f"Abschnitt {name!r}: {side} verweist auf den unbekannten Code {value!r}; "
                        "diese Verbindung fehlt im Netz.", item.node, name, found=shown,
                        expected="data-code eines vorhandenen Betriebsmittels (SS, VS, KUE, END)",
                        fix=f'Das ist eine id; hier gehört der data-code {by_id.get("data-code")!r} hin.' if by_id
                        else "Schreibweise prüfen oder das Betriebsmittel in der Karte ergänzen.")
    for node in structure.labels:
        wanted = node.attributes["data-for"]
        if not (wanted in structure.by_id or wanted in structure.by_code or wanted in structure.by_uuid):
            yield None, warning(f"Beschriftung oder Rahmen verweist mit data-for auf {wanted!r}, das es nicht gibt.",
                                node, node.attributes.get("id"), found=f'data-for="{wanted}"',
                                expected="id, data-code oder data-uuid eines Betriebsmittels",
                                fix="Den Verweis korrigieren, sonst bleibt der Text beim Ausblenden stehen.")
    for tag, nodes in structure.removed.items():
        inside = sum(1 for node in nodes for child in node.walk() if "data-type" in child.attributes)
        also = f", darin {inside} Betriebsmittel" if inside else ""
        yield None, warning(f"{len(nodes)} Element(e) <{svg_source.short(tag)}> werden samt Inhalt entfernt{also}.",
                            nodes[0], found=f"<{svg_source.short(tag)}> ab Zeile {nodes[0].line}",
                            expected="svg, g, path, line, circle, ellipse, rect, polygon, polyline, text, tspan",
                            fix="Im Zeichenprogramm in einfache Formen umwandeln.")
    if structure.styled:
        first = structure.styled[0]
        yield None, warning(f"{len(structure.styled)} Element(e) mit style=\"…\" oder <style>: das wird entfernt, "
                            "Farben und Linien können fehlen.", first,
                            found=first.attributes.get("style") or "<style>",
                            expected='Attribute wie stroke="…", stroke-width="…", fill="…"',
                            fix="Beim Export Stile in XML-Attribute umwandeln.")
    if structure.transformed:
        first = structure.transformed[0]
        yield first.key, warning(f"{len(structure.transformed)} Betriebsmittel mit transform: „zur Auswahl zoomen“ "
                                 "trifft dort daneben.", first.node, first.get("id") or None,
                                 fix="Transformationen beim Export auflösen.")
    if structure.commands:
        first = structure.commands[0]
        yield None, warning(f"{len(structure.commands)} Pfad(e) nutzen andere Befehle als M, L, C, Z: „zur Auswahl "
                            "zoomen“ trifft dort daneben.", first, expected="nur M, L, C, Z (absolut)",
                            fix="Pfade beim Export in absolute Befehle umwandeln.")


def warnings(data: bytes) -> list[Issue]:
    """What does not stop a map from loading but is missing or wrong in it afterwards."""
    structure = read(data)
    if structure is None or structure.root.tag != "svg":
        return []
    found = [issue for _, issue in _warnings(structure)]
    if not figma_tree.has_tree(structure.root):  # in the tree the check below names each of them
        shadows = [node for node in structure.root.walk() if figma_tree._shadow_layer(node)
                   and not (node.attributes.get("id") == "highlights" and not node.children)]
        if shadows:
            found.append(Issue(severity="warning", sheet=SHEET, line=shadows[0].line,
                               message=f"Schatten-Ebenen werden beim Laden entfernt: {len(shadows)}."))
        hops = [node for node in structure.root.walk() if is_hop(node.attributes)]
        if hops:
            found.append(Issue(severity="warning", sheet=SHEET, line=hops[0].line,
                               message=f"Kreuzungsbögen werden nicht mehr gezeichnet: {len(hops)}. Leitungen "
                                       "kreuzen sich ohne Bogen, 380 kV liegt oben.",
                               fix='Die Gruppen mit class="crossing" entfernen (--figma tut das).'))
    else:  # it loads anyway, but should say where it deviates
        found += [i.model_copy(update={"severity": "warning"}) for i in figma_tree.check_tree(structure.root)]
    return found


def _voltages(structure: Structure) -> dict[str, int]:
    """As the loader derives it: a station shows the highest of its busbars, the parts of a
    circuit take that of the circuit."""
    found = {item.key: int(item.get("data-voltage")) for item in structure.items
             if item.get("data-voltage") in _VOLTAGES}
    for item in structure.items:
        parent = structure.by_id.get(item.get("data-parent")) or item.parent
        if item.get("data-type") == "SS" and parent and parent.get("data-type") == "UA" and item.key in found:
            found[parent.key] = max(found.get(parent.key, 0), found[item.key])
    for item in structure.items:
        circuit = structure.by_id.get(item.get("data-circuit")) or item.parent
        if item.key not in found and item.get("data-type") in ("BEIN", "SKZ", "VS", "KUE", "END"):
            while circuit and circuit.key not in found:
                circuit = circuit.parent
            if circuit:
                found[item.key] = found[circuit.key]
    return found


def graph(data: bytes) -> dict:
    """The equipment of a file as nodes and its references as edges, also for refused files."""
    structure = read(data)
    try:
        load_map(data)
        errors: list[Issue] = []
    except MapError as error:
        errors = error.issues
    if structure is None:
        return {"title": "", "nodes": [], "edges": [], "problems": [i.model_dump() for i in errors]}
    found = list(_warnings(structure))
    about: dict[str, list[str]] = {}
    for key, issue in found:
        if key:
            about.setdefault(key, []).append(issue.message)
    for issue in errors:
        item = structure.by_id.get(issue.reference or "")
        if item:
            about.setdefault(item.key, []).append(issue.message)
    nodes, edges = [], []
    ghosts: dict[str, str] = {}
    junctions: dict[str, str] = {}

    def ghost(value: str) -> str:
        if value not in ghosts:
            ghosts[value] = f"fehlt:{value}"
            nodes.append({"key": ghosts[value], "id": None, "type": None, "code": value, "name": "", "voltage": None,
                          "line": None, "x": None, "y": None, "state": "fehlt", "attributes": {},
                          "problems": [f"Auf {value!r} wird verwiesen, es steht aber nicht in der Karte."]})
        return ghosts[value]

    def edge(source: Item, value: str, table: dict[str, Item], kind: str) -> None:
        if value:
            target = table.get(value)
            edges.append({"source": source.key, "target": target.key if target else ghost(value), "kind": kind})

    voltages = _voltages(structure)
    for item in structure.items:
        voltage = voltages.get(item.key)
        x, y, count = item.points
        problems = about.get(item.key, [])
        nodes.append({"key": item.key, "id": item.get("id") or None, "type": item.get("data-type") or None,
                      "code": item.get("data-code") or None, "name": item.get("data-name"),
                      "voltage": voltage, "line": item.node.line,
                      "x": round(x / count, 1) if count else None, "y": round(y / count, 1) if count else None,
                      "state": "unvollstaendig" if item.missing else "problem" if problems else "ok",
                      "attributes": dict(item.node.attributes), "problems": problems})
        if item.get("data-parent"):
            edge(item, item.get("data-parent"), structure.by_id, "teil")
        elif item.parent:
            edges.append({"source": item.key, "target": item.parent.key, "kind": "teil"})
        if item.get("data-circuit") and item.get("data-type") != "SK":
            edge(item, item.get("data-circuit"), structure.by_id, "stromkreis")
        if item.get("data-type") in ("SK", "SKZ"):
            edge(item, item.get("data-from"), structure.by_code, "von")
            edge(item, item.get("data-to"), structure.by_code, "nach")
        junction = item.get("data-junction") if item.get("data-type") == "SK" else ""
        if junction:
            if junction not in junctions:
                key = junctions[junction] = f"junction:{junction}"
                circle = next((n for n in item.node.walk() if n.tag == "circle"
                               and n.attributes.get("data-symbol") == "junction"), None)
                point = _coordinates(circle)[0] if circle is not None else (None, None)
                nodes.append({"key": key, "id": None, "type": "VS", "code": junction, "name": junction,
                              "voltage": voltage, "line": None, "x": point[0], "y": point[1], "state": "ok",
                              "attributes": {"data-junction": junction}, "problems": []})
            edges.append({"source": item.key, "target": junctions[junction], "kind": "nach"})
    title = next((i for i in structure.root.children if i.tag == "title"), None)
    return {"title": _text(data) if title else "", "nodes": nodes, "edges": edges,
            "problems": [i.model_dump() for i in [*errors, *(issue for _, issue in found)]]}


def _text(data: bytes) -> str:
    from defusedxml.ElementTree import fromstring

    return fromstring(data).findtext(f"{{{svg_source.SVG_NS}}}title") or ""
