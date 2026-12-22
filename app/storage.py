"""Attribute, Geschäftspartner, Beteiligungen, Notizen, Release Notes und Angaben zu Dokumenten in einer SQLite-Datei im Datenordner.

Werte hängen an der ID des Attributs, nicht am Namen: Umbenennen verliert nichts. Entfernte Attribute werden nur
ausgeblendet, ihre Werte bleiben erhalten und sind nach dem Wiederherstellen wieder da.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import config
from value_types import as_date, contacts_from_text, convert, display

DB_FILE = Path(config.DATA_DIR) / "leaper.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS attributes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, type TEXT NOT NULL, required INTEGER NOT NULL,
  options TEXT NOT NULL, position INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1, depends_on INTEGER);
CREATE TABLE IF NOT EXISTS partners (
  id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL, updated_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS shares (
  parent INTEGER NOT NULL, child INTEGER NOT NULL, percent REAL, PRIMARY KEY (parent, child));
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT, partner_id INTEGER NOT NULL, kind TEXT NOT NULL, filename TEXT NOT NULL,
  stored_as TEXT NOT NULL, size INTEGER NOT NULL, valid_until TEXT, uploaded_at TEXT NOT NULL, uploaded_by TEXT NOT NULL,
  url TEXT);
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, partner_id INTEGER NOT NULL, text TEXT NOT NULL, author TEXT NOT NULL,
  created_at TEXT, updated_at TEXT, updated_by TEXT, revision INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS releases (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, released_on TEXT NOT NULL, text TEXT NOT NULL,
  revision INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
"""

DEFAULT_ATTRIBUTES = [
    ("Name", "text", True, []),
    ("Art", "select", False, ["Kunde", "Lieferant", "Partner"]),
    ("Ansprechpartner", "contacts", False, []),
    ("Telefon", "text", False, []),
    ("Ort", "text", False, []),
]
# Seit 1.1.0. Kommen auch in vorhandene Installationen, aber nur einmal: Danach entscheidet der Admin.
ATTRIBUTES_1_1 = [
    ("Industrie A", "boolean", False, []),  # Platzhalternamen, der Admin benennt beide um
    ("Industrie B", "boolean", False, []),
    ("OPID", "links", False, []),
]
# Bis 1.3.0 waren Industrie A und B Mehrfachauswahlen mit diesen Branchen
INDUSTRIES = ["Automobil", "Energie", "Finanzen", "Gesundheit", "Handel", "IT und Telekommunikation", "Logistik",
              "Maschinenbau", "Öffentlicher Sektor"]
# Seit 1.4.0. Sektoren nach § 4 Abs. 1 KRITIS-Dachgesetz, der Admin kann die Liste ändern
KRITIS = ("KRITIS-Sektoren", "multi", False, [
    "Energie", "Transport und Verkehr", "Finanzwesen", "Sozialversicherung und Grundsicherung", "Gesundheitswesen", "Wasser",
    "Ernährung", "Informationstechnik und Telekommunikation", "Weltraum", "Siedlungsabfallentsorgung"])


class Conflict(Exception):
    """Der Stand hat sich inzwischen geändert, oder vorhandene Werte passen nicht zur Änderung."""


class Invalid(Exception):
    """Eingaben passen nicht zu den Attributen."""


class NotFound(Exception):
    pass


class Forbidden(Exception):
    """Angemeldet, aber ohne Recht an diesem Eintrag."""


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
        if "url" not in {r["name"] for r in con.execute("PRAGMA table_info(documents)")}:  # Stand vor 1.3.0
            con.execute("ALTER TABLE documents ADD COLUMN url TEXT")
        if "depends_on" not in {r["name"] for r in con.execute("PRAGMA table_info(attributes)")}:  # Stand vor 1.5.0
            con.execute("ALTER TABLE attributes ADD COLUMN depends_on INTEGER")
        if con.execute("INSERT OR IGNORE INTO meta VALUES ('revision', 1)").rowcount:
            _add_defaults(con, DEFAULT_ATTRIBUTES)
        if con.execute("INSERT OR IGNORE INTO meta VALUES ('attributes_1_1', 1)").rowcount:
            _add_defaults(con, ATTRIBUTES_1_1)
        if con.execute("INSERT OR IGNORE INTO meta VALUES ('attributes_1_4', 1)").rowcount:
            _industries_to_boolean(con)
            if not any("kritis" in a["name"].casefold() for a in _attributes(con)):  # auch kein selbst angelegtes
                _add_defaults(con, [KRITIS])
        if con.execute("INSERT OR IGNORE INTO meta VALUES ('attributes_1_5', 1)").rowcount:
            _merge_contacts(con)
            _add_internal_contacts(con)
        if con.execute("INSERT OR IGNORE INTO meta VALUES ('notes_1_6', 1)").rowcount:
            _texts_to_notes(con)


def _texts_to_notes(con) -> None:
    """Seit 1.6.0 gibt es Notizen als Zettel. Bisherige Textfelder mit „Notiz“ im Namen werden je Partner zum ersten Zettel,
    ohne Autor und Datum, weil beides nicht bekannt ist. Die Felder selbst bleiben als entfernte Attribute erhalten."""
    old = [a for a in _active(con) if a["type"] == "text" and "notiz" in a["name"].casefold()]
    rows = [(r["id"], json.loads(r["data"])) for r in con.execute("SELECT id, data FROM partners ORDER BY id").fetchall()]
    for a in old:
        con.execute("UPDATE attributes SET active = 0 WHERE id = ?", (a["id"],))
        for partner_id, data in rows:
            if text := data.get(str(a["id"])):
                con.execute("INSERT INTO notes (partner_id, text, author) VALUES (?, ?, '')", (partner_id, text))
    if old:
        con.execute("UPDATE meta SET value = value + 1 WHERE key = 'revision'")


def _add_internal_contacts(con) -> None:
    """„Interne Kontakte“ direkt hinter den Ansprechpartnern, sonst am Ende. Gibt es den Namen schon, passiert nichts."""
    existing = _attributes(con)
    if any(a["name"].casefold() == "interne kontakte" for a in existing):
        return
    after = next((a["id"] for a in existing if a["active"] and a["type"] == "contacts"), None)
    row = con.execute("SELECT position FROM attributes WHERE id = ?", (after,)).fetchone()
    position = row["position"] + 1 if row else len(existing)
    con.execute("UPDATE attributes SET position = position + 1 WHERE position >= ?", (position,))
    _insert_attribute(con, {"name": "Interne Kontakte", "type": "contacts", "required": False, "options": []}, position)
    con.execute("UPDATE meta SET value = value + 1 WHERE key = 'revision'")


def _merge_contacts(con) -> None:
    """Seit 1.5.0 hat ein Partner mehrere Ansprechpartner mit E-Mail. Die Textfelder „Ansprechpartner“ und „E-Mail“ werden
    dafür zusammengeführt. Die alten Felder bleiben ausgeblendet erhalten, sofern etwas darin stand."""
    texts = {a["name"].casefold(): a for a in _active(con) if a["type"] == "text"}
    names, emails = texts.get("ansprechpartner"), texts.get("e-mail") or texts.get("email")
    if names is None:
        return
    old = [a for a in (names, emails) if a]
    rows = [(r["id"], json.loads(r["data"])) for r in con.execute("SELECT id, data FROM partners").fetchall()]
    position = con.execute("SELECT position FROM attributes WHERE id = ?", (names["id"],)).fetchone()["position"]
    for a in old:
        if any(data.get(str(a["id"])) for _, data in rows):
            con.execute("UPDATE attributes SET name = ?, active = 0 WHERE id = ?", (f"{a['name']} (Text)", a["id"]))
        else:
            con.execute("DELETE FROM attributes WHERE id = ?", (a["id"],))
    new = _insert_attribute(con, {**names, "type": "contacts"}, position)
    for partner_id, data in rows:
        texts = [data.get(str(a["id"])) if a else None for a in (names, emails)]
        if any(texts):
            data[str(new)] = convert(contacts_from_text(*texts), {"type": "contacts"})
            con.execute("UPDATE partners SET data = ?, version = version + 1 WHERE id = ?",
                        (json.dumps(data, ensure_ascii=False), partner_id))
    con.execute("UPDATE meta SET value = value + 1 WHERE key = 'revision'")


def _industries_to_boolean(con) -> None:
    """Industrie A und B sind ab 1.4.0 Ja/Nein. Wer dort Branchen eingetragen hatte, bekommt „Ja“.

    Die Branchen selbst bleiben in einem ausgeblendeten Attribut erhalten, das der Admin wiederherstellen kann.
    """
    old = [a for a in _active(con) if a["type"] == "multi" and "kritis" not in a["name"].casefold()
           and (a["name"].casefold() in ("industrie a", "industrie b") or a["options"] == INDUSTRIES)][:2]
    for a in old:
        rows = [(r["id"], json.loads(r["data"])) for r in con.execute("SELECT id, data FROM partners").fetchall()]
        used = [(partner_id, data) for partner_id, data in rows if data.get(str(a["id"]))]
        if not used:
            con.execute("UPDATE attributes SET type = 'boolean', options = '[]' WHERE id = ?", (a["id"],))
            continue
        position = con.execute("SELECT position FROM attributes WHERE id = ?", (a["id"],)).fetchone()["position"]
        con.execute("UPDATE attributes SET name = ?, active = 0 WHERE id = ?", (f"{a['name']} (Branchen)", a["id"]))
        new = _insert_attribute(con, {**a, "type": "boolean", "options": []}, position)
        for partner_id, data in used:
            data[str(new)] = True
            con.execute("UPDATE partners SET data = ?, version = version + 1 WHERE id = ?",
                        (json.dumps(data, ensure_ascii=False), partner_id))
    if old:
        con.execute("UPDATE meta SET value = value + 1 WHERE key = 'revision'")


def _add_defaults(con, defaults: list[tuple]) -> None:
    existing = _attributes(con)
    names = {a["name"].casefold() for a in existing}
    for position, (name, kind, required, options) in enumerate(defaults, len(existing)):
        if name.casefold() not in names:
            _insert_attribute(con, {"name": name, "type": kind, "required": required, "options": options}, position)
    con.execute("UPDATE meta SET value = value + 1 WHERE key = 'revision'")


# ---------- Attribute ----------
def _insert_attribute(con, a: dict, position: int) -> int:
    return con.execute("INSERT INTO attributes (name, type, required, options, position, depends_on) VALUES (?, ?, ?, ?, ?, ?)",
                       (a["name"], a["type"], a["required"], json.dumps(a["options"], ensure_ascii=False), position,
                        a.get("depends_on"))).lastrowid


def _attributes(con) -> list[dict]:
    rows = con.execute("SELECT * FROM attributes ORDER BY position, id")
    return [{"id": r["id"], "name": r["name"], "type": r["type"], "required": bool(r["required"]),
             "options": json.loads(r["options"]), "active": bool(r["active"]), "depends_on": r["depends_on"]} for r in rows]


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
            failed.append(display(value))
            continue
        con.execute("UPDATE partners SET data = ?, version = version + 1 WHERE id = ?",
                    (json.dumps(data, ensure_ascii=False), row["id"]))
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


def save_attributes(revision: int, wanted: list[dict]) -> dict:
    """Die ganze Liste speichern. Aktive Attribute, die darin fehlen, werden ausgeblendet."""
    names = [a["name"].casefold() for a in wanted]
    if len(names) != len(set(names)):
        raise Invalid("Attributnamen müssen eindeutig sein.")
    ids = [a["id"] for a in wanted if a["id"] is not None]
    if len(ids) != len(set(ids)):
        raise Invalid("Ein Attribut kommt doppelt vor.")
    _check_dependencies(wanted)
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
            con.execute("UPDATE attributes SET name = ?, type = ?, required = ?, options = ?, position = ?, active = 1, "
                        "depends_on = ? WHERE id = ?", (a["name"], a["type"], a["required"],
                                         json.dumps(a["options"], ensure_ascii=False), position, a["depends_on"], a["id"]))
        con.execute("UPDATE meta SET value = value + 1 WHERE key = 'revision'")
        return _schema(con)


# ---------- Geschäftspartner ----------
def number(partner_id: int) -> str:
    """Sichtbare ID, z. B. leaper-001. Sie folgt aus dem Primärschlüssel: AUTOINCREMENT vergibt jede Nummer nur einmal,
    auch nach dem Löschen. Vorhandene Einträge haben sie damit ohne Umstellung."""
    return f"leaper-{partner_id:03d}"


def _partner(row, attributes: list[dict]) -> dict:
    data = json.loads(row["data"])
    return {"id": row["id"], "number": number(row["id"]), "version": row["version"], "updated_at": row["updated_at"],
            "updated_by": row["updated_by"], "values": {a["id"]: data.get(str(a["id"])) for a in attributes}}


def load_table() -> dict:
    """Attribute und Partner aus demselben Stand, damit Spalten und Werte immer zusammenpassen."""
    with _db() as con:
        schema = _schema(con)
        rows = con.execute("SELECT * FROM partners ORDER BY id").fetchall()
        return {**schema, "partners": [_partner(r, schema["attributes"]) for r in rows], "shares": _shares(con),
                "documents": [_document(r) for r in con.execute("SELECT * FROM documents ORDER BY id")],
                "notes": [dict(r) for r in con.execute("SELECT * FROM notes ORDER BY id")]}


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
        key, needs = str(a["id"]), a["depends_on"] and str(a["depends_on"])
        if needs and merged.get(needs) is not True:
            # Werte aus der Zeit vor der Regel dürfen stehen bleiben, solange sich an ihnen nichts ändert
            old = data.get(key) == merged.get(key) and data.get(needs) is not True
            if merged.get(key) is not None and not old:
                problems.append(f"{a['name']}: nur möglich, wenn „{by_id[a['depends_on']]['name']}“ auf Ja steht")
        elif a["required"] and merged.get(key) is None:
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
        if con.execute("SELECT 1 FROM documents WHERE partner_id = ?", (partner_id,)).fetchone():
            raise Invalid("Zu diesem Geschäftspartner sind Dokumente hinterlegt. Bitte zuerst die Dokumente löschen.")
        con.execute("DELETE FROM partners WHERE id = ?", (partner_id,))
        con.execute("DELETE FROM shares WHERE parent = ? OR child = ?", (partner_id, partner_id))
        con.execute("DELETE FROM notes WHERE partner_id = ?", (partner_id,))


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


# ---------- Dokumente (die Dateien selbst liegen in documents.py) ----------
def _document(row) -> dict:
    return {k: row[k] for k in ("id", "partner_id", "kind", "filename", "size", "valid_until", "uploaded_at", "uploaded_by", "url")}


def _get_document(con, document_id: int):
    row = con.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    if row is None:
        raise NotFound("Dieses Dokument gibt es nicht mehr.")
    return row


def add_document(partner_id: int, kind: str, name: str, valid_until: str | None, user: str, url: str) -> dict:
    """url: Link oder Pfad. stored_as und size füllten nur die bis 1.3.0 hochgeladenen Dateien."""
    with _db() as con:
        _get(con, partner_id)
        cur = con.execute("INSERT INTO documents (partner_id, kind, filename, stored_as, size, valid_until, uploaded_at, "
                          "uploaded_by, url) VALUES (?, ?, ?, '', 0, ?, ?, ?, ?)",
                          (partner_id, kind, name, valid_until, _now(), user, url))
        return _document(_get_document(con, cur.lastrowid))


def update_document(document_id: int, kind: str, valid_until: str | None) -> dict:
    with _db() as con:
        _get_document(con, document_id)
        con.execute("UPDATE documents SET kind = ?, valid_until = ? WHERE id = ?", (kind, valid_until, document_id))
        return _document(_get_document(con, document_id))


def document_file(document_id: int) -> tuple[str, str]:
    """(Name auf der Platte, ursprünglicher Dateiname)"""
    with _db() as con:
        row = _get_document(con, document_id)
        return row["stored_as"], row["filename"]


def delete_document(document_id: int) -> str:
    with _db() as con:
        stored_as = _get_document(con, document_id)["stored_as"]
        con.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        return stored_as


# ---------- Notizen ----------
def _get_note(con, note_id: int) -> dict:
    row = con.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if row is None:
        raise NotFound("Diese Notiz gibt es nicht mehr.")
    return dict(row)


def _check_note(con, note_id: int, revision: int, user: str, admin: bool) -> None:
    row = _get_note(con, note_id)
    if not admin and row["author"] != user:
        raise Forbidden("Diese Notiz kann nur ändern, wer sie geschrieben hat, oder ein Admin.")
    if row["revision"] != revision:
        raise Conflict("Diese Notiz wurde inzwischen geändert. Bitte die Seite neu laden.")


def create_note(partner_id: int, text: str, user: str) -> dict:
    with _db() as con:
        _get(con, partner_id)
        cur = con.execute("INSERT INTO notes (partner_id, text, author, created_at) VALUES (?, ?, ?, ?)", (partner_id, text, user, _now()))
        return _get_note(con, cur.lastrowid)


def update_note(note_id: int, revision: int, text: str, user: str, admin: bool) -> dict:
    with _db() as con:
        _check_note(con, note_id, revision, user, admin)
        con.execute("UPDATE notes SET text = ?, updated_at = ?, updated_by = ?, revision = revision + 1 WHERE id = ?",
                    (text, _now(), user, note_id))
        return _get_note(con, note_id)


def delete_note(note_id: int, revision: int, user: str, admin: bool) -> None:
    with _db() as con:
        _check_note(con, note_id, revision, user, admin)
        con.execute("DELETE FROM notes WHERE id = ?", (note_id,))


# ---------- Release Notes ----------
def load_releases() -> list[dict]:
    """Neueste zuerst."""
    with _db() as con:
        return [dict(r) for r in con.execute("SELECT * FROM releases ORDER BY released_on DESC, id DESC")]


def _check_release(con, release_id: int, revision: int) -> None:
    row = con.execute("SELECT revision FROM releases WHERE id = ?", (release_id,)).fetchone()
    if row is None:
        raise NotFound("Diesen Eintrag gibt es nicht mehr.")
    if row["revision"] != revision:
        raise Conflict("Dieser Eintrag wurde inzwischen geändert. Bitte die Seite neu laden.")


def create_release(title: str, released_on: str, text: str) -> dict:
    with _db() as con:
        cur = con.execute("INSERT INTO releases (title, released_on, text) VALUES (?, ?, ?)", (title, released_on, text))
        return dict(con.execute("SELECT * FROM releases WHERE id = ?", (cur.lastrowid,)).fetchone())


def update_release(release_id: int, revision: int, title: str, released_on: str, text: str) -> dict:
    with _db() as con:
        _check_release(con, release_id, revision)
        con.execute("UPDATE releases SET title = ?, released_on = ?, text = ?, revision = revision + 1 WHERE id = ?",
                    (title, released_on, text, release_id))
        return dict(con.execute("SELECT * FROM releases WHERE id = ?", (release_id,)).fetchone())


def delete_release(release_id: int, revision: int) -> None:
    with _db() as con:
        _check_release(con, release_id, revision)
        con.execute("DELETE FROM releases WHERE id = ?", (release_id,))
