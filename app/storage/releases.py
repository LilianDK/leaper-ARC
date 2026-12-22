"""Release Notes."""
from storage.base import Conflict, NotFound, transaction


def load() -> list[dict]:
    """Neueste zuerst."""
    with transaction() as con:
        return [dict(r) for r in con.execute("SELECT * FROM releases ORDER BY released_on DESC, id DESC")]


def _check(con, release_id: int, revision: int) -> None:
    row = con.execute("SELECT revision FROM releases WHERE id = ?", (release_id,)).fetchone()
    if row is None:
        raise NotFound("Diesen Eintrag gibt es nicht mehr.")
    if row["revision"] != revision:
        raise Conflict("Dieser Eintrag wurde inzwischen geändert. Bitte die Seite neu laden.")


def create(title: str, released_on: str, text: str) -> dict:
    with transaction() as con:
        cur = con.execute("INSERT INTO releases (title, released_on, text) VALUES (?, ?, ?)", (title, released_on, text))
        return dict(con.execute("SELECT * FROM releases WHERE id = ?", (cur.lastrowid,)).fetchone())


def update(release_id: int, revision: int, title: str, released_on: str, text: str) -> dict:
    with transaction() as con:
        _check(con, release_id, revision)
        con.execute("UPDATE releases SET title = ?, released_on = ?, text = ?, revision = revision + 1 WHERE id = ?",
                    (title, released_on, text, release_id))
        return dict(con.execute("SELECT * FROM releases WHERE id = ?", (release_id,)).fetchone())


def delete(release_id: int, revision: int) -> None:
    with transaction() as con:
        _check(con, release_id, revision)
        con.execute("DELETE FROM releases WHERE id = ?", (release_id,))
