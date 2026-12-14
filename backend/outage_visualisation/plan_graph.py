"""The map and a planning workbook as one graph, as a graph database would hold them:
equipment, measures and projects are nodes, every reference is an edge, and a reference
that leads nowhere ends in a node of its own. Also for workbooks that were refused."""

from __future__ import annotations

from .excel import (LINK_COLUMNS, MEASURE_COLUMNS, PROJECT_COLUMNS, PlanError, _key, _Resolver, _TYPES,
                    read_plan)
from .model import Issue
from .myop_excel import COLUMNS
from .plan_edit import _LINK_SHEETS, _PROJECT_SHEETS, _positions, AGREED
from .svg_map import MapIndex
from .tables import workbook_tables


def issues_of(data: bytes, filename: str, index: MapIndex) -> list[Issue]:
    """What the check of a workbook has to say."""
    try:
        return read_plan(data, filename, index).issues
    except PlanError as error:
        return error.issues


def combined(graph: dict, data: bytes, index: MapIndex, issues: list[Issue]) -> dict:
    """The graph of the map with the measures and projects of the workbook added to it."""
    tables = workbook_tables(data)
    nodes = {n["key"]: n for n in graph["nodes"]}
    equipment = {n["id"]: n["key"] for n in graph["nodes"] if n["id"] and n["state"] != "fehlt"}
    edges: dict[tuple[str, str, str], dict] = {}
    resolver = _Resolver(index)
    about: dict[tuple[str, int], list[str]] = {}
    for issue in issues:
        if issue.row:
            about.setdefault((issue.sheet, issue.row), []).append(issue.message)

    def node(key: str, **values) -> dict:
        if key not in nodes:
            nodes[key] = {"key": key, "id": None, "type": None, "code": None, "name": "", "voltage": None,
                          "line": None, "x": None, "y": None, "state": "ok", "attributes": {}, "problems": [],
                          **values}
        return nodes[key]

    def missing(text: str, reason: str) -> str:
        return node(f"fehlt:{text}", code=text, state="fehlt", problems=[reason])["key"]

    def join(source: str, target: str, kind: str) -> None:
        edges[source, target, kind] = {"source": source, "target": target, "kind": kind}

    def target(source: str, cells: dict, kind: str) -> None:
        text = cells.get("equipment") or cells.get("circuit")
        if not text:
            return
        found = resolver.find(text)
        join(source, equipment[found] if found in equipment else missing(text, resolver.unknown(text)), kind)

    def rows(table: dict, columns: dict):
        at = _positions(table["headers"], columns)
        for number, cells in table["rows"]:
            yield number, cells, {key: cells[i].strip() if i < len(cells) else "" for key, i in at.items()}

    def described(item: dict, table: dict, number: int, cells: list[str]) -> None:
        """The first row says what a node is; every row adds its messages."""
        if not item["attributes"]:
            for header, value in zip(table["headers"], cells):
                title = next((t for k, t in zip(COLUMNS[1:3], AGREED.values()) if header == k), None)
                if value.strip() and (title or header not in COLUMNS):
                    item["attributes"][title or header] = value
            item["attributes"]["Rows"] = str(number)
        else:
            item["attributes"]["Rows"] += f", {number}"
        for message in about.get((table["name"], number), []):
            item["state"] = "problem"
            item["problems"].append(f"Row {number}: {message}")

    named = lambda spellings: {_key(n) for n in spellings}
    projects = [t for t in tables if _key(t["name"]) in named(_PROJECT_SHEETS)]
    links = [t for t in tables if _key(t["name"]) in named(_LINK_SHEETS)]
    for table in projects:
        for number, cells, values in rows(table, PROJECT_COLUMNS):
            identifier = values.get("id")
            if not identifier:
                continue
            item = node(f"plan:p:{identifier}", type="PROJECT", code=identifier, name=values.get("name", ""),
                        sheet=table["name"], row=number)
            described(item, table, number, cells)
    for table in (t for t in tables if t["measures"]):
        for number, cells, values in rows(table, MEASURE_COLUMNS):
            identifier = values.get("id")
            key = f"plan:m:{identifier}" if identifier else f"plan:row:{table['name']}:{number}"
            kind = _TYPES.get(values.get("type", "").casefold(), "MEASURE")
            item = node(key, type=kind, code=identifier or f"Row {number}", sheet=table["name"], row=number)
            described(item, table, number, cells)
            target(key, values, "betrifft")
            project = values.get("project")
            if project:
                known = f"plan:p:{project}"
                join(key, known if known in nodes
                     else missing(project, f"Project {project!r} is not listed in the Projects sheet."), "projekt")
    for table in links:
        for number, cells, values in rows(table, LINK_COLUMNS):
            project = values.get("project")
            if not project:
                continue
            known = f"plan:p:{project}"
            if known not in nodes:
                known = missing(project, f"Project {project!r} is not listed in the Projects sheet.")
            target(known, values, "umfasst")
    return {**graph, "nodes": list(nodes.values()), "edges": [*graph["edges"], *edges.values()],
            "problems": [*graph["problems"], *(i.model_dump() for i in issues)]}
