"""Attribute: die Spalten der Tabelle. Entfernte werden nur ausgeblendet und lassen sich wiederherstellen."""
import json

from storage.base import Conflict, Invalid, bump_revision, partner_values, store_values, transaction
from value_types import as_date, convert, display


def insert(con, a: dict, position: int) -> int:
    return con.execute("INSERT INTO attributes (name, type, required, options, position, depends_on) VALUES (?, ?, ?, ?, ?, ?)",
                       (a["name"], a["type"], a["required"], json.dumps(a["options"], ensure_ascii=False), position,
                        a.get("depends_on"))).lastrowid


def list_all(con) -> list[dict]:
    """Auch die ausgeblendeten."""
    rows = con.execute("SELECT * FROM attributes ORDER BY position, id")
    return [{"id": r["id"], "name": r["name"], "type": r["type"], "required": bool(r["required"]),
             "options": json.loads(r["options"]), "active": bool(r["active"]), "depends_on": r["depends_on"]} for r in rows]


def active(con) -> list[dict]:
    return [a for a in list_all(con) if a["active"]]


def schema(con) -> dict:
    attributes = list_all(con)
    revision = con.execute("SELECT value FROM meta WHERE key = 'revision'").fetchone()["value"]
    return {"revision": revision, "attributes": [a for a in attributes if a["active"]],
            "removed": [a for a in attributes if not a["active"]]}


def load() -> dict:
    with transaction() as con:
        return schema(con)


def _convert_existing(con, attribute: dict, old_type: str) -> None:
    """Vorhandene Werte auf den neuen Typ umstellen. Geht das bei einem Wert nicht, ändert sich gar nichts."""
    key, failed = str(attribute["id"]), []
    for partner_id, data in partner_values(con):
        if data.get(key) is None:
            continue
        value = as_date(data[key]).strftime("%d.%m.%Y") if old_type == "date" else data[key]
        try:
            data[key] = convert(value, attribute)
        except ValueError:
            failed.append(display(value))
            continue
        store_values(con, partner_id, data)
    if failed:
        examples = ", ".join(f"„{v[:40]}“" for v in list(dict.fromkeys(failed))[:3])
        raise Conflict(f"„{attribute['name']}“ kann so nicht geändert werden: {len(failed)} vorhandene Werte passen "
                       f"nicht, z. B. {examples}. Bitte zuerst die Werte in der Tabelle anpassen.")


def _check_dependencies(wanted: list[dict]) -> None:
    by_id = {a["id"]: a for a in wanted if a["id"] is not None}
    for a in wanted:
        if a["depends_on"] is None:
            continue
        if a["type"] == "boolean":  # hält die Regel einstufig und schließt Kreise aus
            raise Invalid(f"„{a['name']}“: Ein Ja/Nein-Attribut kann nicht von einem anderen abhängen.")
        if by_id.get(a["depends_on"], {}).get("type") != "boolean":
            raise Invalid(f"„{a['name']}“ hängt von einem Attribut ab, das es nicht als Ja/Nein gibt.")


def save(revision: int, wanted: list[dict]) -> dict:
    """Die ganze Liste speichern. Aktive Attribute, die darin fehlen, werden ausgeblendet."""
    names = [a["name"].casefold() for a in wanted]
    if len(names) != len(set(names)):
        raise Invalid("Attributnamen müssen eindeutig sein.")
    ids = [a["id"] for a in wanted if a["id"] is not None]
    if len(ids) != len(set(ids)):
        raise Invalid("Ein Attribut kommt doppelt vor.")
    _check_dependencies(wanted)
    with transaction() as con:
        if schema(con)["revision"] != revision:
            raise Conflict("Die Attribute wurden inzwischen geändert. Bitte die Seite neu laden.")
        existing = {a["id"]: a for a in list_all(con)}
        if unknown := set(ids) - existing.keys():
            raise Invalid(f"Unbekanntes Attribut: {min(unknown)}")
        con.execute("UPDATE attributes SET active = 0")
        for position, a in enumerate(wanted):
            if a["id"] is None:
                insert(con, a, position)
                continue
            old = existing[a["id"]]
            if (a["type"], a["options"]) != (old["type"], old["options"]):
                _convert_existing(con, a, old["type"])
            con.execute("UPDATE attributes SET name = ?, type = ?, required = ?, options = ?, position = ?, active = 1, "
                        "depends_on = ? WHERE id = ?",
                        (a["name"], a["type"], a["required"], json.dumps(a["options"], ensure_ascii=False), position,
                         a["depends_on"], a["id"]))
        bump_revision(con)
        return schema(con)
