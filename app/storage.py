"""Attribute, Geschäftspartner und Beteiligungen in einer SQLite-Datei im Datenordner.

Werte hängen an der ID des Attributs, nicht am Namen: Umbenennen verliert nichts. Entfernte Attribute werden nur
ausgeblendet, ihre Werte bleiben erhalten und sind nach dem Wiederherstellen wieder da.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import config
from value_types import as_date, convert

DB_FILE = Path(config.DATA_DIR) / "leaper.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS attributes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, type TEXT NOT NULL, required INTEGER NOT NULL,
  options TEXT NOT NULL, position INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS partners (
  id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL, updated_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS shares (
  parent INTEGER NOT NULL, child INTEGER NOT NULL, percent REAL, PRIMARY KEY (parent, child));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
"""

DEFAULT_ATTRIBUTES = [
    ("Name", "text", True, []),
    ("Art", "select", False, ["Kunde", "Lieferant", "Partner"]),
    ("Ansprechpartner", "text", False, []),
    ("E-Mail", "text", False, []),
    ("Telefon", "text", False, []),
    ("Ort", "text", False, []),
]


class Conflict(Exception):
    """Der Stand hat sich inzwischen geändert, oder vorhandene Werte passen nicht zur Änderung."""


class Invalid(Exception):
    """Eingaben passen nicht zu den Attributen."""


class NotFound(Exception):
    pass


@contextmanager
def _db():
    """Eine Transaktion. BEGIN IMMEDIATE, damit Prüfen und Schreiben nicht von anderen unterbrochen werden."""
    con = sqlite3.connect(DB_FILE, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def init() -> None:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_FILE)
    con.executescript(SCHEMA)
    con.close()
    with _db() as con:
        if con.execute("SELECT 1 FROM meta WHERE key = 'revision'").fetchone():
            return
        con.execute("INSERT INTO meta VALUES ('revision', 1)")
        for position, (name, kind, required, options) in enumerate(DEFAULT_ATTRIBUTES):
            _insert_attribute(con, {"name": name, "type": kind, "required": required, "options": options}, position)


# ---------- Attribute ----------
def _insert_attribute(con, a: dict, position: int) -> None:
    con.execute("INSERT INTO attributes (name, type, required, options, position) VALUES (?, ?, ?, ?, ?)",
                (a["name"], a["type"], a["required"], json.dumps(a["options"], ensure_ascii=False), position))


def _attributes(con) -> list[dict]:
    rows = con.execute("SELECT * FROM attributes ORDER BY position, id")
    return [{"id": r["id"], "name": r["name"], "type": r["type"], "required": bool(r["required"]),
             "options": json.loads(r["options"]), "active": bool(r["active"])} for r in rows]


def _active(con) -> list[dict]:
    return [a for a in _attributes(con) if a["active"]]


def _schema(con) -> dict:
    attributes = _attributes(con)
    revision = con.execute("SELECT value FROM meta WHERE key = 'revision'").fetchone()["value"]
    return {"revision": revision, "attributes": [a for a in attributes if a["active"]],
            "removed": [a for a in attributes if not a["active"]]}


def load_schema() -> dict:
    with _db() as con:
        return _schema(con)


def _convert_existing(con, attribute: dict, old_type: str) -> None:
    """Vorhandene Werte auf den neuen Typ umstellen. Geht das bei einem Wert nicht, ändert sich gar nichts."""
    key, failed = str(attribute["id"]), []
    for row in con.execute("SELECT id, data FROM partners").fetchall():
        data = json.loads(row["data"])
        if data.get(key) is None:
            continue
        value = as_date(data[key]).strftime("%d.%m.%Y") if old_type == "date" else data[key]
        try:
            data[key] = convert(value, attribute)
        except ValueError:
            failed.append(str(value))
            continue
        con.execute("UPDATE partners SET data = ?, version = version + 1 WHERE id = ?",
                    (json.dumps(data, ensure_ascii=False), row["id"]))
    if failed:
        examples = ", ".join(f"„{v[:40]}“" for v in list(dict.fromkeys(failed))[:3])
        raise Conflict(f"„{attribute['name']}“ kann so nicht geändert werden: {len(failed)} vorhandene Werte passen "
                       f"nicht, z. B. {examples}. Bitte zuerst die Werte in der Tabelle anpassen.")


def save_attributes(revision: int, wanted: list[dict]) -> dict:
    """Die ganze Liste speichern. Aktive Attribute, die darin fehlen, werden ausgeblendet."""
    names = [a["name"].casefold() for a in wanted]
    if len(names) != len(set(names)):
        raise Invalid("Attributnamen müssen eindeutig sein.")
    ids = [a["id"] for a in wanted if a["id"] is not None]
    if len(ids) != len(set(ids)):
        raise Invalid("Ein Attribut kommt doppelt vor.")
    with _db() as con:
        if _schema(con)["revision"] != revision:
            raise Conflict("Die Attribute wurden inzwischen geändert. Bitte die Seite neu laden.")
        existing = {a["id"]: a for a in _attributes(con)}
        if unknown := set(ids) - existing.keys():
            raise Invalid(f"Unbekanntes Attribut: {min(unknown)}")
        con.execute("UPDATE attributes SET active = 0")
        for position, a in enumerate(wanted):
            if a["id"] is None:
                _insert_attribute(con, a, position)
                continue
            old = existing[a["id"]]
            if (a["type"], a["options"]) != (old["type"], old["options"]):
                _convert_existing(con, a, old["type"])
            con.execute("UPDATE attributes SET name = ?, type = ?, required = ?, options = ?, position = ?, active = 1 "
                        "WHERE id = ?", (a["name"], a["type"], a["required"],
                                         json.dumps(a["options"], ensure_ascii=False), position, a["id"]))
        con.execute("UPDATE meta SET value = value + 1 WHERE key = 'revision'")
        return _schema(con)


# ---------- Geschäftspartner ----------
def _partner(row, attributes: list[dict]) -> dict:
    data = json.loads(row["data"])
    return {"id": row["id"], "version": row["version"], "updated_at": row["updated_at"], "updated_by": row["updated_by"],
            "values": {a["id"]: data.get(str(a["id"])) for a in attributes}}


def load_table() -> dict:
    """Attribute und Partner aus demselben Stand, damit Spalten und Werte immer zusammenpassen."""
    with _db() as con:
        schema = _schema(con)
        rows = con.execute("SELECT * FROM partners ORDER BY id").fetchall()
        return {**schema, "partners": [_partner(r, schema["attributes"]) for r in rows], "shares": _shares(con)}


def _merge(attributes: list[dict], data: dict, values: dict) -> dict:
    by_id = {a["id"]: a for a in attributes}
    if values.keys() - by_id.keys():
        raise Conflict("Die Attribute wurden inzwischen geändert. Bitte die Seite neu laden.")
    problems, merged = [], dict(data)
    for key, value in values.items():
        try:
            merged[str(key)] = convert(value, by_id[key])
        except ValueError as exc:
            problems.append(f"{by_id[key]['name']}: {exc}")
    for a in attributes:
        if a["required"] and merged.get(str(a["id"])) is None:
            problems.append(f"{a['name']}: Pflichtfeld")
    if problems:
        raise Invalid("; ".join(dict.fromkeys(problems)))
    return merged


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _get(con, partner_id: int):
    row = con.execute("SELECT * FROM partners WHERE id = ?", (partner_id,)).fetchone()
    if row is None:
        raise NotFound("Diesen Geschäftspartner gibt es nicht mehr.")
    return row


def _check_version(row, version: int) -> None:
    if row["version"] != version:
        raise Conflict(f"Dieser Eintrag wurde inzwischen von {row['updated_by']} geändert. Bitte neu laden.")


def create_partner(values: dict, user: str) -> dict:
    with _db() as con:
        attributes = _active(con)
        data = _merge(attributes, {}, values)
        if all(v is None for v in data.values()):
            raise Invalid("Bitte mindestens ein Feld ausfüllen.")
        cur = con.execute("INSERT INTO partners (data, updated_at, updated_by) VALUES (?, ?, ?)",
                          (json.dumps(data, ensure_ascii=False), _now(), user))
        return _partner(_get(con, cur.lastrowid), attributes)


def update_partner(partner_id: int, version: int, values: dict, user: str) -> dict:
    with _db() as con:
        attributes, row = _active(con), _get(con, partner_id)
        _check_version(row, version)
        data = _merge(attributes, json.loads(row["data"]), values)
        con.execute("UPDATE partners SET data = ?, version = version + 1, updated_at = ?, updated_by = ? WHERE id = ?",
                    (json.dumps(data, ensure_ascii=False), _now(), user, partner_id))
        return _partner(_get(con, partner_id), attributes)


def delete_partner(partner_id: int, version: int) -> None:
    with _db() as con:
        _check_version(_get(con, partner_id), version)
        con.execute("DELETE FROM partners WHERE id = ?", (partner_id,))
        con.execute("DELETE FROM shares WHERE parent = ? OR child = ?", (partner_id, partner_id))


# ---------- Beteiligungen (Mutter -> Tochter) ----------
def _shares(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT parent, child, percent FROM shares ORDER BY parent, child")]


def _owns(con, parent: int, child: int) -> bool:
    """Hält parent direkt oder über mehrere Ebenen Anteile an child?"""
    return con.execute("""
        WITH RECURSIVE below(id) AS (SELECT child FROM shares WHERE parent = ?
                                     UNION SELECT s.child FROM shares s JOIN below b ON s.parent = b.id)
        SELECT 1 FROM below WHERE id = ?""", (parent, child)).fetchone() is not None


def save_share(parent: int, child: int, percent: float | None) -> list[dict]:
    """Beteiligung anlegen oder den Anteil ändern. percent = None: Anteil unbekannt."""
    if parent == child:
        raise Invalid("Ein Geschäftspartner kann nicht seine eigene Tochter sein.")
    with _db() as con:
        _get(con, parent), _get(con, child)
        if _owns(con, child, parent):
            raise Invalid("Das ergäbe einen Kreis: Die Tochter ist bereits direkt oder indirekt Mutter.")
        others = con.execute("SELECT COALESCE(SUM(percent), 0) FROM shares WHERE child = ? AND parent != ?",
                             (child, parent)).fetchone()[0]
        if round(others + (percent or 0), 4) > 100:
            free = f"{round(100 - others, 4):g}".replace(".", ",")
            raise Invalid(f"Zusammen wären das mehr als 100 %. Frei sind noch {free} %.")
        con.execute("INSERT INTO shares VALUES (?, ?, ?) ON CONFLICT (parent, child) DO UPDATE SET percent = excluded.percent",
                    (parent, child, percent))
        return _shares(con)


def delete_share(parent: int, child: int) -> list[dict]:
    with _db() as con:
        con.execute("DELETE FROM shares WHERE parent = ? AND child = ?", (parent, child))
        return _shares(con)
