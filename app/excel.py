"""Geschäftspartner als Excel-Datei."""
import io

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from value_types import as_date


def _write(cell, value, kind: str) -> None:
    if value is None:
        return
    if kind == "date":
        cell.value = as_date(value)
        cell.number_format = "DD.MM.YYYY"
    elif kind == "boolean":
        cell.value = "Ja" if value else "Nein"
    elif kind == "number":
        cell.value = value
    else:
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
        cell.data_type = "s"  # Text, der mit = beginnt, darf keine Formel werden


def build_workbook(attributes: list[dict], partners: list[dict]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Geschäftspartner"
    for col, a in enumerate(attributes, 1):
        head = ws.cell(1, col)
        _write(head, a["name"], "text")
        head.font = Font(bold=True, color="FFFFFF")
        head.fill = PatternFill("solid", fgColor="0A2A5C")
        head.alignment = Alignment(vertical="center")
        width = len(a["name"])
        for row, p in enumerate(partners, 2):
            value = p["values"][a["id"]]
            _write(ws.cell(row, col), value, a["type"])
            width = max(width, len(str(value or "")))
        ws.column_dimensions[get_column_letter(col)].width = min(max(12, width + 2), 60)
    ws.freeze_panes = "B2"
    if attributes:
        ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
