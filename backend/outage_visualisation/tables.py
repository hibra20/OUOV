"""A workbook as tables of text, to look at it as it is: all sheets, all columns, with the
row numbers Excel shows."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any

from .excel import PlanError, _open, measure_sheet_name
from .openpyxl_fixes import stored_rows


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return f"{value:%d.%m.%Y}" if value.time() == time(0) else f"{value:%d.%m.%Y %H:%M}"
    if isinstance(value, date):
        return f"{value:%d.%m.%Y}"
    if isinstance(value, bool):
        return "WAHR" if value else "FALSCH"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _sheet(worksheet) -> dict:
    worksheet.reset_dimensions()  # what a file claims about its size need not be true
    rows: list[tuple[int, list[str]]] = []
    header: list[str] = []
    width = 0
    for number, values in stored_rows(worksheet):
        cells = [_text(v) for v in values]
        while cells and not cells[-1].strip():
            cells.pop()
        width = max(width, len(cells))
        if number == 1:
            header = cells
        elif cells:
            rows.append((number, cells))
    # rows end with their last text: one wide row must not widen all the others
    return {"name": worksheet.title, "headers": header + [""] * (width - len(header)),
            "rows": [[number, cells] for number, cells in rows]}


def workbook_tables(data: bytes) -> list[dict]:
    book = _open(data)
    try:
        try:
            measures = measure_sheet_name(book.sheetnames)
        except PlanError:  # several candidates: the check says so, looking is still possible
            measures = None
        return [{**_sheet(worksheet), "measures": worksheet.title == measures} for worksheet in book.worksheets]
    except PlanError:
        raise
    except Exception as error:
        raise PlanError(f"The workbook cannot be read completely: {type(error).__name__}: {error}") from error
    finally:
        book.close()
