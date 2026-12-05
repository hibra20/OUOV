"""A map file as it was written: its elements with their line numbers.

For explaining what is wrong with a file. It is only used on files that the protected parser
has accepted, or has accepted as far as the fault.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator, Optional
from xml.parsers import expat

from defusedxml.ElementTree import fromstring

SVG_NS = "http://www.w3.org/2000/svg"


@dataclass(eq=False)
class Node:
    tag: str  # the local name; foreign namespaces keep theirs in front
    foreign: bool
    attributes: dict[str, str]
    line: int
    parent: Optional["Node"] = None
    children: list["Node"] = field(default_factory=list)

    def walk(self) -> Iterator["Node"]:
        """This node and everything below it, in the order of the file."""
        pending = [self]
        while pending:
            node = pending.pop()
            yield node
            pending.extend(reversed(node.children))


def read(data: bytes) -> Optional[Node]:
    """The tree of a well-formed file, None for anything else."""
    try:
        fromstring(data)  # refuses what could harm the parser below
    except Exception:
        return None
    parser = expat.ParserCreate(namespace_separator="}")
    root: list[Node] = []
    open_nodes: list[Node] = []

    def start(name: str, attributes: dict[str, str]) -> None:
        namespace, _, local = name.rpartition("}")
        foreign = bool(namespace) and namespace != SVG_NS
        node = Node(local, foreign, attributes, parser.CurrentLineNumber, open_nodes[-1] if open_nodes else None)
        (open_nodes[-1].children if open_nodes else root).append(node)
        open_nodes.append(node)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda name: open_nodes.pop()
    try:
        parser.Parse(data, True)
    except expat.ExpatError:
        return None
    return root[0] if root else None


_REASONS = (
    ("mismatched tag", "Start- und End-Tag passen nicht zusammen"),
    ("not well-formed", "ungültiges Zeichen oder unvollständiges Element"),
    ("unclosed token", "ein Element oder Text ist nicht abgeschlossen"),
    ("no element found", "die Datei bricht vorzeitig ab"),
    ("duplicate attribute", "ein Attribut steht zweimal am selben Element"),
    ("unbound prefix", "ein Präfix ohne Namensraum (xmlns:…)"),
    ("junk after document element", "hinter dem Ende des SVG steht noch Inhalt"),
    ("undefined entity", "eine unbekannte Entity (&…;), z. B. &nbsp;"),
    ("syntax error", "das ist kein XML"),
)
_BINARY = ((b"\x89PNG", "ein PNG-Bild"), (b"%PDF", "eine PDF-Datei"), (b"\xff\xd8\xff", "ein JPEG-Bild"),
           (b"PK\x03\x04", "ein ZIP-Archiv"), (b"\x1f\x8b", "eine komprimierte SVGZ-Datei"))
_EXPORT = "Die Karte im Zeichenprogramm als normales, unkomprimiertes SVG exportieren."


@dataclass
class Unreadable:
    reason: str
    line: Optional[int] = None
    column: Optional[int] = None
    found: Optional[str] = None
    fix: str = _EXPORT


def why_unreadable(data: bytes, error: Exception) -> Unreadable:
    """What keeps a file from being read as XML."""
    if not data.strip():
        return Unreadable("sie ist leer", found=f"{len(data)} Bytes")
    for start, what in _BINARY:
        if data.startswith(start):
            return Unreadable(f"es ist {what}", found=what)
    name = type(error).__name__
    if "Forbidden" in name:
        return Unreadable("sie definiert eigene XML-Entities (<!ENTITY …>), das ist nicht erlaubt",
                          found="<!DOCTYPE … <!ENTITY …>", fix="Den DOCTYPE-Block am Anfang der Datei entfernen.")
    position = getattr(error, "position", None)
    if position is None:
        return Unreadable(f"{name}: {error}")
    line, column = position[0], position[1] + 1
    text = str(error)
    reason = next((german for english, german in _REASONS if english in text), text.split(":")[0])
    lines = data.decode("utf-8", "replace").splitlines()
    found = None
    if 0 < line <= len(lines):
        whole = lines[line - 1]
        begin = max(0, column - 80)  # a window around the place; map files have very long lines
        found = ("…" if begin else "") + whole[begin:column + 80].strip() + ("…" if len(whole) > column + 80 else "")
    return Unreadable(reason, line, column, found, fix=f"Zeile {line} im Texteditor korrigieren oder neu exportieren.")


def short(tag: str) -> str:
    return re.sub(r"[^\w:.-]", "", tag) or "?"
