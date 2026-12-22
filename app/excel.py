"""Geschäftspartner als Excel-Datei."""
import io

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from tiers import tiers
from value_types import DOCUMENT_KINDS, as_date, display


def _write(cell, value, kind: str) -> None:
    if value is None:
        return
    if kind == "date":
        cell.value = as_date(value)
        cell.number_format = "DD.MM.YYYY"
    elif kind == "boolean":
        cell.value = "Ja" if value else "Nein"
    elif kind in ("multi", "links", "contacts"):
        _write(cell, display(value), "text")
        if kind == "links" and len(value) == 1 and value[0]["url"]:
            cell.hyperlink = value[0]["url"]
    elif kind == "number":
        cell.value = value
    else:
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)
        cell.data_type = "s"  # Text, der mit = beginnt, darf keine Formel werden


def _head(ws, col: int, title: str) -> None:
    head = ws.cell(1, col)
    _write(head, title, "text")
    head.font = Font(bold=True, color="FFFFFF")
    head.fill = PatternFill("solid", fgColor="0A2A5C")
    head.alignment = Alignment(vertical="center")


def _label(partner: dict, attributes: list[dict]) -> str:
    """Bezeichnung eines Partners: das erste Textattribut, wie in der Oberfläche (js/shares.js)."""
    first = next((a for a in attributes if a["type"] == "text"), None)
    return (first and partner["values"][first["id"]]) or partner["number"]


def _shares_sheet(ws, attributes: list[dict], partners: list[dict], shares: list[dict]) -> None:
    names = {p["id"]: (p["number"], _label(p, attributes)) for p in partners}
    columns = [("Mutter-ID", 12), ("Mutter", 40), ("Tochter-ID", 12), ("Tochter", 40), ("Anteil in %", 14)]
    for col, (title, width) in enumerate(columns, 1):
        _head(ws, col, title)
        ws.column_dimensions[get_column_letter(col)].width = width
    for row, s in enumerate(shares, 2):
        for col, text in enumerate(names[s["parent"]] + names[s["child"]], 1):
            _write(ws.cell(row, col), text, "text")
        _write(ws.cell(row, 5), s["percent"], "number")
    ws.freeze_panes = "A2"


def _documents_sheet(ws, attributes: list[dict], partners: list[dict], documents: list[dict]) -> None:
    names = {p["id"]: (p["number"], _label(p, attributes)) for p in partners}
    columns = [("ID", 12), ("Geschäftspartner", 40), ("Art", 22), ("Bezeichnung", 40), ("Link oder Pfad", 60), ("Gültig bis", 14)]
    for col, (title, width) in enumerate(columns, 1):
        _head(ws, col, title)
        ws.column_dimensions[get_column_letter(col)].width = width
    for row, d in enumerate(documents, 2):
        for col, text in enumerate((*names[d["partner_id"]], DOCUMENT_KINDS[d["kind"]], d["filename"], d["url"]), 1):
            _write(ws.cell(row, col), text, "text")
        _write(ws.cell(row, 6), d["valid_until"], "date")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def _notes_sheet(ws, attributes: list[dict], partners: list[dict], notes: list[dict]) -> None:
    names = {p["id"]: (p["number"], _label(p, attributes)) for p in partners}
    columns = [("ID", 12), ("Geschäftspartner", 40), ("Notiz", 80), ("Autor", 20), ("Datum", 14)]
    for col, (title, width) in enumerate(columns, 1):
        _head(ws, col, title)
        ws.column_dimensions[get_column_letter(col)].width = width
    for row, n in enumerate(notes, 2):
        for col, text in enumerate((*names[n["partner_id"]], n["text"], n["author"] or None), 1):
            _write(ws.cell(row, col), text, "text")
        ws.cell(row, 3).alignment = Alignment(wrap_text=True, vertical="top")
        _write(ws.cell(row, 5), n["created_at"] and n["created_at"][:10], "date")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def build_workbook(attributes: list[dict], partners: list[dict], shares: list[dict], documents: list[dict],
                   notes: list[dict]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Geschäftspartner"
    _head(ws, 1, "ID")
    _head(ws, 2, "Stufe")
    ws.column_dimensions["A"].width = ws.column_dimensions["B"].width = 12
    tier = tiers(documents)
    for row, p in enumerate(partners, 2):
        _write(ws.cell(row, 1), p["number"], "text")
        _write(ws.cell(row, 2), tier.get(p["id"], "Stein"), "text")
    for col, a in enumerate(attributes, 3):
        _head(ws, col, a["name"])
        width = len(a["name"])
        for row, p in enumerate(partners, 2):
            value = p["values"][a["id"]]
            _write(ws.cell(row, col), value, a["type"])
            width = max(width, len(str(value or "")))
        ws.column_dimensions[get_column_letter(col)].width = min(max(12, width + 2), 60)
    ws.freeze_panes = "D2"
    ws.auto_filter.ref = ws.dimensions
    _shares_sheet(wb.create_sheet("Beteiligungen"), attributes, partners, shares)
    _documents_sheet(wb.create_sheet("Dokumente"), attributes, partners, documents)
    _notes_sheet(wb.create_sheet("Notizen"), attributes, partners, notes)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
