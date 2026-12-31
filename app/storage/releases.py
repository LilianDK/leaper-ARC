"""Release Notes."""
from storage import migrations
from storage.base import Conflict, NotFound, transaction


def _english(title: str, text: str) -> str | None:
    """Englische Fassung einer mitgelieferten Release Note. Von Hand geänderte und eigene Einträge haben keine."""
    folder = migrations.RELEASE_NOTES
    files = {f.stem: f for f in folder.glob("*.txt")}   # der Titel kommt vom Admin, also nie als Pfad verwenden
    if title not in files or files[title].read_text(encoding="utf-8").split("\n", 1)[1].strip() != text:
        return None
    english = folder / "en" / files[title].name
    return english.read_text(encoding="utf-8").strip() if english.exists() else None


def load() -> list[dict]:
    """Neueste zuerst, mitgelieferte Einträge auch auf Englisch (text_en)."""
    with transaction() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM releases ORDER BY released_on DESC, id DESC")]
    return [{**r, "text_en": _english(r["title"], r["text"])} for r in rows]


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
