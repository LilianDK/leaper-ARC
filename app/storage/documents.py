"""Angaben zu Dokumenten. Links, Pfade und ältere Dateien behandelt documents.py eine Ebene höher."""
from storage import history, partners
from storage.base import NotFound, now, transaction


def _from_row(row) -> dict:
    return {k: row[k] for k in ("id", "partner_id", "kind", "filename", "size", "valid_until", "uploaded_at", "uploaded_by", "url")}


def list_all(con) -> list[dict]:
    return [_from_row(r) for r in con.execute("SELECT * FROM documents ORDER BY id")]


def _get(con, document_id: int):
    row = con.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    if row is None:
        raise NotFound("Dieses Dokument gibt es nicht mehr.")
    return row


def add(partner_id: int, kind: str, name: str, valid_until: str | None, user: str, url: str) -> dict:
    """url: Link oder Pfad. stored_as und size füllten nur die bis 1.3.0 hochgeladenen Dateien."""
    with transaction() as con:
        partners.get(con, partner_id)
        cur = con.execute("INSERT INTO documents (partner_id, kind, filename, stored_as, size, valid_until, uploaded_at, "
                          "uploaded_by, url) VALUES (?, ?, ?, '', 0, ?, ?, ?, ?)",
                          (partner_id, kind, name, valid_until, now(), user, url))
        return _from_row(_get(con, cur.lastrowid))


def update(document_id: int, kind: str, valid_until: str | None) -> dict:
    with transaction() as con:
        _get(con, document_id)
        con.execute("UPDATE documents SET kind = ?, valid_until = ? WHERE id = ?", (kind, valid_until, document_id))
        return _from_row(_get(con, document_id))


def stored_file(document_id: int) -> tuple[str, str]:
    """(Name auf der Platte, ursprünglicher Dateiname)"""
    with transaction() as con:
        row = _get(con, document_id)
        return row["stored_as"], row["filename"]


def delete(document_id: int) -> str:
    with transaction() as con:
        row = _get(con, document_id)
        con.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        history.document_deleted(con, _from_row(row))
        return row["stored_as"]
