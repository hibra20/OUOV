"""Where openpyxl needs far more memory or time than the file in hand, done differently.

A workbook can be of any size. What must not happen is that a few bytes of it stand for
millions of objects:

* a sheet read row by row gets an empty row for every number that is not in the file,
* a merged, linked or commented range gets a cell object for every place in it,
* a text that many cells share is written into every one of them again.

The classes and functions replaced here are those of openpyxl 3.1.
"""

from __future__ import annotations

import io
import zipfile
from typing import Iterator, Optional
from xml.etree import ElementTree as ET

from defusedxml.ElementTree import fromstring
from openpyxl import load_workbook
from openpyxl.comments.comment_sheet import CommentSheet
from openpyxl.reader import excel as _reader
from openpyxl.utils.cell import range_boundaries
from openpyxl.worksheet import _writer
from openpyxl.worksheet._reader import WorkSheetParser, WorksheetReader
from openpyxl.worksheet.cell_range import CellRange, MultiCellRange
from openpyxl.xml.functions import Element, SubElement


def stored_rows(sheet, max_col: Optional[int] = None, max_row: Optional[int] = None,
                min_row: int = 1) -> Iterator[tuple[int, tuple]]:
    """(row number, values) of the rows of a read-only sheet that are in the file."""
    with sheet._get_source() as source:
        parser = WorkSheetParser(source, sheet._shared_strings, data_only=sheet.parent.data_only,
                                 epoch=sheet.parent.epoch, date_formats=sheet.parent._date_formats,
                                 timedelta_formats=sheet.parent._timedelta_formats)
        last = min_row - 1
        for number, cells in parser.parse():
            if number <= last:
                continue
            if max_row is not None and number > max_row:
                break
            last = number
            yield number, sheet._get_row(cells, 1, max_col, True)


class _RangesKept(WorksheetReader):
    """A range stays a range."""

    def bind_merged_cells(self):
        if self.parser.merged_cells:
            self.ws.merged_cells = MultiCellRange(
                {CellRange(merged.ref) for merged in self.parser.merged_cells.mergeCell})

    def bind_hyperlinks(self):
        for link in self.parser.hyperlinks.hyperlink:
            if link.id:
                link.target = self.ws._rels.get(link.id).Target
            column, row = range_boundaries(link.ref)[:2]
            if ":" not in link.ref:
                inside = next((r for r in self.ws.merged_cells.ranges if link.ref in r), None)
                if inside is not None:  # shown by the first cell of the merged range
                    column, row = inside.min_col, inside.min_row
                self.ws.cell(row, column).hyperlink = link
                continue
            cell = self.ws.cell(row, column)
            cell._hyperlink = link
            if cell._value is None and not cell.has_style:
                cell._value = ""  # an empty cell without anything would not be written


class _CommentsOnOneCell(CommentSheet):
    @property
    def comments(self):
        for ref, comment in super().comments:
            yield ref.split(":")[0], comment


_reader.WorksheetReader = _RangesKept
_reader.CommentSheet = _CommentsOnOneCell


def load_full(data: bytes):
    """The whole workbook, to change it and save it again."""
    return load_workbook(io.BytesIO(data), data_only=False)


# -- texts written once ------------------------------------------------------------------

_SHARE_FROM = 64  # shorter texts cost little where they stand
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_STRINGS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings"
_STRINGS_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"

_write_cell = _writer.write_cell


def _write(xf, worksheet, cell, styled=None):
    table = getattr(worksheet.parent, "_shared_texts", None)
    value = cell._value
    if (table is None or cell.data_type != "s" or type(value) is not str or len(value) <= _SHARE_FROM
            or "x005F_" in value):  # reading the table would change this one
        return _write_cell(xf, worksheet, cell, styled)
    attributes = {"r": cell.coordinate, "t": "s"}
    if styled:
        attributes["s"] = f"{cell.style_id}"
    if cell.hyperlink:
        worksheet._hyperlinks.append(cell.hyperlink)
    element = Element("c", attributes)
    SubElement(element, "v").text = str(table.setdefault(value, len(table)))
    xf.write(element)


_writer.write_cell = _write


def _added(part: bytes, end: bytes, entry: str) -> bytes:
    """The entry as the last one of a list that openpyxl has just written."""
    assert part.count(end) == 1
    return part.replace(end, entry.encode("ascii") + end)


def _string_table(texts: list[str]) -> bytes:
    root = ET.Element("sst", xmlns=_MAIN, uniqueCount=str(len(texts)))
    for text in texts:
        node = ET.SubElement(ET.SubElement(root, "si"), "t")
        node.text = text
        if text != text.strip():
            node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    # a carriage return written as it is would be read as a line end
    return ET.tostring(root, encoding="utf-8").replace(b"\r", b"&#13;")


def save_sharing_texts(book) -> bytes:
    """The saved workbook, with long texts in one table as Excel writes it."""
    book._shared_texts = table = {}
    out = io.BytesIO()
    book.save(out)
    if not table:
        return out.getvalue()
    result = io.BytesIO()
    with zipfile.ZipFile(out) as old, zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist():
            data = old.read(item.filename)
            if item.filename == "[Content_Types].xml":
                data = _added(data, b"</Types>",
                              f'<Override PartName="/xl/sharedStrings.xml" ContentType="{_STRINGS_TYPE}"/>')
            elif item.filename == "xl/_rels/workbook.xml.rels":
                used = {node.get("Id") for node in fromstring(data)}
                number = next(n for n in range(1, len(used) + 2) if f"rId{n}" not in used)
                data = _added(data, b"</Relationships>",
                              f'<Relationship Type="{_STRINGS_REL}" Target="sharedStrings.xml" Id="rId{number}"/>')
            new.writestr(item, data)
        new.writestr("xl/sharedStrings.xml", _string_table(list(table)))
    return result.getvalue()
