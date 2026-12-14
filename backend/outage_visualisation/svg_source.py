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
    equipped: Optional[bool] = field(default=None, repr=False)  # see figma_tree._holds_equipment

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
    ("mismatched tag", "start and end tag do not match"),
    ("not well-formed", "invalid character or incomplete element"),
    ("unclosed token", "an element or text is not closed"),
    ("no element found", "the file ends early"),
    ("duplicate attribute", "an attribute appears twice on the same element"),
    ("unbound prefix", "a prefix without a namespace (xmlns:…)"),
    ("junk after document element", "there is content after the end of the SVG"),
    ("undefined entity", "an unknown entity (&…;), e.g. &nbsp;"),
    ("syntax error", "this is not XML"),
)
_BINARY = ((b"\x89PNG", "a PNG image"), (b"%PDF", "a PDF file"), (b"\xff\xd8\xff", "a JPEG image"),
           (b"PK\x03\x04", "a ZIP archive"), (b"\x1f\x8b", "a compressed SVGZ file"))
_EXPORT = "Export the map from the drawing program as a normal, uncompressed SVG."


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
        return Unreadable("it is empty", found=f"{len(data)} bytes")
    for start, what in _BINARY:
        if data.startswith(start):
            return Unreadable(f"it is {what}", found=what)
    name = type(error).__name__
    if "Forbidden" in name:
        return Unreadable("it defines its own XML entities (<!ENTITY …>), which is not allowed",
                          found="<!DOCTYPE … <!ENTITY …>", fix="Remove the DOCTYPE block at the start of the file.")
    position = getattr(error, "position", None)
    if position is None:
        return Unreadable(f"{name}: {error}")
    line, column = position[0], position[1] + 1
    text = str(error)
    reason = next((words for parser, words in _REASONS if parser in text), text.split(":")[0])
    lines = data.decode("utf-8", "replace").splitlines()
    found = None
    if 0 < line <= len(lines):
        whole = lines[line - 1]
        begin = max(0, column - 80)  # a window around the place; map files have very long lines
        found = ("…" if begin else "") + whole[begin:column + 80].strip() + ("…" if len(whole) > column + 80 else "")
    return Unreadable(reason, line, column, found, fix=f"Correct line {line} in a text editor or export again.")


def short(tag: str) -> str:
    return re.sub(r"[^\w:.-]", "", tag) or "?"
