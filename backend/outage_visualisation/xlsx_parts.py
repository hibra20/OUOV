"""Where the parts of an .xlsx package lie."""

import posixpath
from zipfile import ZipFile

from defusedxml.ElementTree import fromstring

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _target(value: str) -> str:
    return (value.lstrip("/") if value.startswith("/") else posixpath.normpath(posixpath.join("xl", value)))


def relationships(archive: ZipFile) -> list:
    return list(fromstring(archive.read("xl/_rels/workbook.xml.rels")))


def sheet_paths(archive: ZipFile) -> dict[str, str]:
    """Sheet title -> name of its part."""
    targets = {r.attrib["Id"]: r.attrib["Target"] for r in relationships(archive)}
    sheets = fromstring(archive.read("xl/workbook.xml")).find(f"{NS}sheets")
    return {s.attrib["name"]: _target(targets[s.attrib[_ID]]) for s in sheets}


def shared_strings(archive: ZipFile) -> list[str]:
    found = next((r for r in relationships(archive) if r.attrib["Type"].endswith("/sharedStrings")), None)
    if found is None:
        return []
    table = fromstring(archive.read(_target(found.attrib["Target"])))
    return ["".join(t.text or "" for t in item.iter(f"{NS}t")) for item in table.findall(f"{NS}si")]
