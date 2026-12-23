"""Excel-Dateien: alle Geschäftspartner, und die Kontakte zu ausgewählten OPIDs."""
import io

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from tiers import LOWEST, tiers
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


def _new_sheet(ws, columns: list[tuple[str, int]], freeze: str = "A2") -> None:
    """Kopfzeile mit (Titel, Breite) je Spalte."""
    for col, (title, width) in enumerate(columns, 1):
        _head(ws, col, title)
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = freeze


def _fill(ws, rows: list[tuple], kinds: list[str]) -> None:
    """Zeilen unter der Kopfzeile. kinds: Art je Spalte, wie bei den Attributen."""
    for row, values in enumerate(rows, 2):
        for col, (value, kind) in enumerate(zip(values, kinds, strict=True), 1):
            _write(ws.cell(row, col), value, kind)


def _to_bytes(wb: Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _partners_sheet(ws, table: dict) -> None:
    attributes, partners, tier = table["attributes"], table["partners"], tiers(table["documents"])
    columns = [("ID", 12), ("Stufe", 12)]
    for a in attributes:
        longest = max([len(a["name"]), *(len(display(p["values"][a["id"]] or "")) for p in partners)])
        columns.append((a["name"], min(max(12, longest + 2), 60)))
    _new_sheet(ws, columns, freeze="D2")
    _fill(ws, [(p["number"], tier.get(p["id"], LOWEST), *(p["values"][a["id"]] for a in attributes)) for p in partners],
          ["text", "text", *(a["type"] for a in attributes)])
    ws.auto_filter.ref = ws.dimensions


def _shares_sheet(ws, table: dict, names: dict) -> None:
    _new_sheet(ws, [("Mutter-ID", 12), ("Mutter", 40), ("Tochter-ID", 12), ("Tochter", 40), ("Anteil in %", 14)])
    _fill(ws, [(*names[s["parent"]], *names[s["child"]], s["percent"]) for s in table["shares"]], ["text"] * 4 + ["number"])


def _documents_sheet(ws, table: dict, names: dict) -> None:
    _new_sheet(ws, [("ID", 12), ("Geschäftspartner", 40), ("Art", 22), ("Bezeichnung", 40), ("Link oder Pfad", 60), ("Gültig bis", 14)])
    _fill(ws, [(*names[d["partner_id"]], DOCUMENT_KINDS[d["kind"]], d["filename"], d["url"], d["valid_until"]) for d in table["documents"]],
          ["text"] * 5 + ["date"])
    ws.auto_filter.ref = ws.dimensions


def _notes_sheet(ws, table: dict, names: dict) -> None:
    _new_sheet(ws, [("ID", 12), ("Geschäftspartner", 40), ("Notiz", 80), ("Autor", 20), ("Datum", 14)])
    _fill(ws, [(*names[n["partner_id"]], n["text"], n["author"] or None, n["created_at"] and n["created_at"][:10]) for n in table["notes"]],
          ["text"] * 4 + ["date"])
    for row in range(2, len(table["notes"]) + 2):
        ws.cell(row, 3).alignment = Alignment(wrap_text=True, vertical="top")
    ws.auto_filter.ref = ws.dimensions


def build_workbook(table: dict) -> bytes:
    """table: alles aus storage.table.load()"""
    names = {p["id"]: (p["number"], _label(p, table["attributes"])) for p in table["partners"]}
    wb = Workbook()
    wb.active.title = "Geschäftspartner"
    _partners_sheet(wb.active, table)
    _shares_sheet(wb.create_sheet("Beteiligungen"), table, names)
    _documents_sheet(wb.create_sheet("Dokumente"), table, names)
    _notes_sheet(wb.create_sheet("Notizen"), table, names)
    return _to_bytes(wb)


def _contact_rows(table: dict, links: list[tuple[int, str]]) -> list[tuple]:
    """(OPID, ID, Unternehmen, Kontaktart, Name, E-Mail), sortiert nach OPID."""
    wanted = {(attribute, label.casefold()) for attribute, label in links}
    people = [a for a in table["attributes"] if a["type"] == "contacts"]
    rows = []
    for p in table["partners"]:
        contacts = [(a["name"], None if c["label"] == c["email"] else c["label"], c["email"] or None)
                    for a in people for c in p["values"][a["id"]] or []]
        found = [link["label"] for a in table["attributes"] if a["type"] == "links" for link in p["values"][a["id"]] or []
                 if (a["id"], link["label"].casefold()) in wanted]
        rows += [(label, p["number"], _label(p, table["attributes"]), *c)
                 for label in found for c in contacts or [("kein Kontakt hinterlegt", None, None)]]
    return sorted(rows, key=lambda r: r[0].casefold())  # stabil, innerhalb einer OPID bleibt die Reihenfolge der Partner


def build_contacts(table: dict, links: list[tuple[int, str]]) -> bytes:
    """Alle Personen der Partner, die an einem der Einträge (Attribut-ID, Bezeichnung) hängen, z. B. an einer OPID.

    Je OPID eine eigene Zeile. Partner ohne Kontakt stehen ebenfalls darin, damit auffällt, wo jemand fehlt.
    """
    rows = _contact_rows(table, links)
    wb = Workbook()
    ws = wb.active
    ws.title = "Kontakte"
    first = " / ".join(a["name"] for a in table["attributes"] if a["type"] == "links")
    _new_sheet(ws, [(first, 20), ("ID", 12), ("Unternehmen", 40), ("Kontaktart", 24), ("Name", 30), ("E-Mail", 40)])
    _fill(ws, rows, ["text"] * 6)
    for row, (*_, email) in enumerate(rows, 2):
        if email:
            ws.cell(row, 6).hyperlink = f"mailto:{email}"
    ws.auto_filter.ref = ws.dimensions
    return _to_bytes(wb)
