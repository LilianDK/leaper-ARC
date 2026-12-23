"""Geschäftspartner. Werte hängen an der ID des Attributs, nicht am Namen: Umbenennen verliert nichts."""
import json

from storage import contacts, history, radar
from storage.attributes import active, list_all as all_attributes
from storage.base import Conflict, Invalid, NotFound, now, transaction
from value_types import convert


def number(partner_id: int) -> str:
    """Sichtbare ID, z. B. leaper-001. Sie folgt aus dem Primärschlüssel: AUTOINCREMENT vergibt jede Nummer nur einmal,
    auch nach dem Löschen. Vorhandene Einträge haben sie damit ohne Umstellung."""
    return f"leaper-{partner_id:03d}"


def _from_row(row, attributes: list[dict]) -> dict:
    data = json.loads(row["data"])
    values = {a["id"]: data.get(str(a["id"])) for a in attributes}
    for a in attributes:
        if a["type"] == "contacts" and values[a["id"]]:
            values[a["id"]] = contacts.with_check(values[a["id"]], row["updated_at"], row["updated_by"])
    return {"id": row["id"], "number": number(row["id"]), "version": row["version"], "updated_at": row["updated_at"],
            "updated_by": row["updated_by"], "values": values}


def list_all(con, attributes: list[dict]) -> list[dict]:
    return [_from_row(r, attributes) for r in con.execute("SELECT * FROM partners ORDER BY id")]


def _plain(value):
    """Wert ohne die Prüfangaben an Personen."""
    if not isinstance(value, list):
        return value
    return [{k: x for k, x in v.items() if not k.startswith("checked_")} if isinstance(v, dict) else v for v in value]


def _merge(attributes: list[dict], data: dict, values: dict) -> dict:
    """Geprüfte neue Werte über die gespeicherten legen. Alle Probleme kommen in einer Meldung."""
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
            old = _plain(data.get(key)) == _plain(merged.get(key)) and data.get(needs) is not True
            if merged.get(key) is not None and not old:
                problems.append(f"{a['name']}: nur möglich, wenn „{by_id[a['depends_on']]['name']}“ auf Ja steht")
        elif a["required"] and merged.get(key) is None:
            problems.append(f"{a['name']}: Pflichtfeld")
    if problems:
        raise Invalid("; ".join(dict.fromkeys(problems)))
    return merged


def get(con, partner_id: int):
    row = con.execute("SELECT * FROM partners WHERE id = ?", (partner_id,)).fetchone()
    if row is None:
        raise NotFound("Diesen Geschäftspartner gibt es nicht mehr.")
    return row


def load(con, partner_id: int) -> dict:
    return _from_row(get(con, partner_id), active(con))


def _check_version(row, version: int) -> None:
    if row["version"] != version:
        raise Conflict(f"Dieser Eintrag wurde inzwischen von {row['updated_by']} geändert. Bitte neu laden.")


def create(values: dict, user: str) -> dict:
    with transaction() as con:
        attributes = active(con)
        data = _merge(attributes, {}, values)
        if all(v is None for v in data.values()):
            raise Invalid("Bitte mindestens ein Feld ausfüllen.")
        data = contacts.stamp(attributes, data, {}, now(), user, user)
        cur = con.execute("INSERT INTO partners (data, updated_at, updated_by) VALUES (?, ?, ?)",
                          (json.dumps(data, ensure_ascii=False), now(), user))
        history.track(con, cur.lastrowid, "text", {}, radar.text_sentences(attributes, data))
        return _from_row(get(con, cur.lastrowid), attributes)


def update(partner_id: int, version: int, values: dict, user: str) -> dict:
    with transaction() as con:
        attributes, row = active(con), get(con, partner_id)
        _check_version(row, version)
        before = json.loads(row["data"])
        data = contacts.stamp(all_attributes(con), _merge(attributes, before, values), before, row["updated_at"], row["updated_by"], user)
        con.execute("UPDATE partners SET data = ?, version = version + 1, updated_at = ?, updated_by = ? WHERE id = ?",
                    (json.dumps(data, ensure_ascii=False), now(), user, partner_id))
        history.track(con, partner_id, "text", radar.text_sentences(attributes, before), radar.text_sentences(attributes, data))
        return _from_row(get(con, partner_id), attributes)


def delete(partner_id: int, version: int) -> None:
    with transaction() as con:
        _check_version(get(con, partner_id), version)
        if con.execute("SELECT 1 FROM documents WHERE partner_id = ?", (partner_id,)).fetchone():
            raise Invalid("Zu diesem Geschäftspartner sind Dokumente hinterlegt. Bitte zuerst die Dokumente löschen.")
        con.execute("DELETE FROM partners WHERE id = ?", (partner_id,))
        con.execute("DELETE FROM shares WHERE parent = ? OR child = ?", (partner_id, partner_id))
        con.execute("DELETE FROM notes WHERE partner_id = ?", (partner_id,))
        con.execute("DELETE FROM radar_corrections WHERE partner_id = ?", (partner_id,))
        history.partner_deleted(con, partner_id)
