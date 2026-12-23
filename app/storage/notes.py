"""Notizen zu Geschäftspartnern. Ändern und löschen darf sie, wer sie geschrieben hat, und ein Admin."""
from storage import history, partners, radar
from storage.base import Conflict, Forbidden, NotFound, now, transaction


def list_all(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT * FROM notes ORDER BY id")]


def _get(con, note_id: int) -> dict:
    row = con.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if row is None:
        raise NotFound("Diese Notiz gibt es nicht mehr.")
    return dict(row)


def _check(con, note_id: int, revision: int, user: str, admin: bool) -> None:
    row = _get(con, note_id)
    if not admin and row["author"] != user:
        raise Forbidden("Diese Notiz kann nur ändern, wer sie geschrieben hat, oder ein Admin.")
    if row["revision"] != revision:
        raise Conflict("Diese Notiz wurde inzwischen geändert. Bitte die Seite neu laden.")


def create(partner_id: int, text: str, user: str) -> dict:
    with transaction() as con:
        partners.get(con, partner_id)
        cur = con.execute("INSERT INTO notes (partner_id, text, author, created_at) VALUES (?, ?, ?, ?)", (partner_id, text, user, now()))
        return _get(con, cur.lastrowid)


def update(note_id: int, revision: int, text: str, user: str, admin: bool) -> dict:
    with transaction() as con:
        _check(con, note_id, revision, user, admin)
        partner_id = _get(con, note_id)["partner_id"]
        before = radar.note_sentences(con, partner_id)
        con.execute("UPDATE notes SET text = ?, updated_at = ?, updated_by = ?, revision = revision + 1 WHERE id = ?",
                    (text, now(), user, note_id))
        history.track(con, partner_id, "note", before, radar.note_sentences(con, partner_id))
        return _get(con, note_id)


def delete(note_id: int, revision: int, user: str, admin: bool) -> None:
    with transaction() as con:
        _check(con, note_id, revision, user, admin)
        partner_id = _get(con, note_id)["partner_id"]
        before = radar.note_sentences(con, partner_id)
        con.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        history.track(con, partner_id, "note", before, radar.note_sentences(con, partner_id))
